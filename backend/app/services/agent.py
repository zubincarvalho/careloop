"""Visit agent: a Claude tool-use loop that turns a visit transcript into a draft care plan.

The agent only drafts. It saves items, a summary and staff questions to a plan that stays
"draft"; staff approval is still the only path to reminders. Every tool call is saved to
AgentStep as it runs. In mock LLM mode the agent replays fixtures/agent_runs/ instead of
calling Claude, so the demo and tests run offline.
"""

import hashlib
import json
import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import cache
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import AgentStep, CarePlan, Item, StaffQuestion, Visit
from app.services import llm
from app.services.agent_tools import (
    TOOL_SCHEMAS,
    AgentContext,
    ToolResult,
    input_summary,
    run_tool,
)
from app.services.clock import get_now
from app.services.transcript import parse_transcript, squash

log = logging.getLogger(__name__)

PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "agent.md"


@dataclass
class Call:
    id: str
    name: str
    args: dict


# ---------- planners: who decides the next tool call ----------


class ClaudePlanner:
    """Real mode: Claude picks tools in a manual loop so every call can be logged and capped."""

    mode = "real"

    def __init__(self, ctx: AgentContext, client_create=None) -> None:
        numbered = "\n".join(f"[{i}] {ln.speaker}: {ln.text}" for i, ln in enumerate(ctx.lines))
        self.messages: list[dict] = [{
            "role": "user",
            "content": f"Visit date: {ctx.visit_day:%Y-%m-%d}. due_in_days counts from this day."
                       f"\n\n<transcript>\n{numbered}\n</transcript>",
        }]
        self.create = client_create or llm.create_message
        self.final_text = ""

    def next_calls(self) -> list[Call] | None:
        response = self.create(
            system=PROMPT.read_text(), tools=TOOL_SCHEMAS, messages=self.messages
        )
        self.messages.append({"role": "assistant", "content": response.content})
        calls = [Call(b.id, b.name, dict(b.input)) for b in response.content
                 if b.type == "tool_use"]
        if not calls:
            self.final_text = "".join(b.text for b in response.content if b.type == "text").strip()
            return None
        return calls

    def give_results(self, results: list[tuple[Call, ToolResult]]) -> None:
        self.messages.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": call.id,
             "content": json.dumps(result.content), "is_error": result.status == "error"}
            for call, result in results
        ]})


def _transcript_key(text: str) -> str:
    return hashlib.sha256(squash(text).encode()).hexdigest()[:16]


@cache
def _runs_index() -> dict[str, Path]:
    index = {}
    for path in sorted((settings.fixtures_dir / "agent_runs").glob("*.json")):
        index[json.loads(path.read_text())["transcript_key"]] = path
    return index


def saved_run(transcript: str) -> dict | None:
    path = _runs_index().get(_transcript_key(transcript))
    return json.loads(path.read_text()) if path else None


class ReplayPlanner:
    """Mock mode: replays the tool calls saved in fixtures/agent_runs/. The tools still run."""

    mode = "replay"

    def __init__(self, transcript: str) -> None:
        run = saved_run(transcript)
        if run is None:
            raise llm.LLMError("mock mode only replays the transcripts in fixtures/transcripts/")
        self.calls = [
            Call(f"replay_{i}", c["tool"], c["input"]) for i, c in enumerate(run["calls"])
        ]
        self.final_text = run["final_text"]
        self.source = run["source"]
        self.position = 0

    def next_calls(self) -> list[Call] | None:
        if self.position >= len(self.calls):
            return None
        self.position += 1
        return [self.calls[self.position - 1]]

    def give_results(self, results: list[tuple[Call, ToolResult]]) -> None:
        pass


def agent_mode() -> str:
    return "real" if llm.mode() == "real" else "replay"


# ---------- the loop ----------


def _run_step(db: Session, visit: Visit, number: int, call: Call, ctx: AgentContext,
              now: datetime, note: str = "") -> ToolResult:
    """Save the step as running, run the tool, then save its result."""
    row = AgentStep(visit_id=visit.id, step=number, tool=call.name,
                    input_summary=note or input_summary(call.name, call.args), status="running")
    db.add(row)
    db.commit()
    if visit.agent_mode == "replay" and settings.agent_replay_delay > 0:
        time.sleep(settings.agent_replay_delay)
    started = time.perf_counter()
    result = run_tool(ctx, call.name, call.args, now)
    row.duration_ms = round((time.perf_counter() - started) * 1000)
    row.status, row.output_summary = result.status, result.summary
    if call.name == "get_soap_draft" and ctx.soap is not None:
        visit.soap_json = json.dumps(ctx.soap)
    db.commit()
    return result


def _save_draft(db: Session, plan: CarePlan, ctx: AgentContext) -> None:
    """Write the verified items, summary and questions. The plan stays a draft."""
    for it in ctx.items:
        due = ctx.visit_day + timedelta(days=it.due_in_days) if it.due_in_days is not None else None
        plan.items.append(Item(type=it.type, description=it.description, due_date=due,
                               frequency=it.frequency, source_quote=it.source_quote))
    plan.summary_text, plan.summary_grade = ctx.summary_text, ctx.summary_grade
    for q in ctx.questions:
        db.add(StaffQuestion(plan_id=plan.id, question=q["question"],
                             item_description=q["item_description"]))
    if plan.status != "draft":
        raise RuntimeError("the agent may only write to draft plans")


def run_agent(db: Session, visit: Visit, planner=None) -> Visit:
    """Run the loop for one visit, capped at settings.agent_max_steps tool calls."""
    plan = db.get(CarePlan, visit.plan_id)
    now = get_now(db)
    ctx = AgentContext(
        lines=parse_transcript(visit.transcript), visit_day=plan.note.created_at.date()
    )
    steps = 0
    capped = False
    try:
        if planner is None:
            planner = (ClaudePlanner(ctx) if visit.agent_mode == "real"
                       else ReplayPlanner(visit.transcript))
        while (calls := planner.next_calls()) is not None:
            results = []
            for call in calls:
                if steps >= settings.agent_max_steps:
                    capped = True
                    break
                steps += 1
                results.append((call, _run_step(db, visit, steps, call, ctx, now)))
            if capped:
                break
            planner.give_results(results)
        if ctx.items and not ctx.verified:
            # Guardrail: quotes are always checked before anything is saved, even if the
            # agent skipped verify_quotes or hit the step cap.
            steps += 1
            _run_step(db, visit, steps, Call("enforced", "verify_quotes", {}), ctx, now,
                      note="enforced before saving the draft")
        _save_draft(db, plan, ctx)
        visit.status = "done"
        visit.final_message = (
            f"Stopped at the {settings.agent_max_steps}-step cap. " if capped else ""
        ) + (planner.final_text or "Draft ready for staff review.")
    except Exception as e:  # noqa: BLE001 - any failure ends the run and is shown to staff
        log.exception("visit agent failed")
        db.rollback()
        visit = db.get(Visit, visit.id)
        visit.status = "error"
        visit.final_message = f"Agent stopped: {e}"
    db.commit()
    return visit


def run_visit_in_background(visit_id: int) -> None:
    """Run a claimed visit in its own session, from the events stream. Never raises."""
    with SessionLocal() as db:
        visit = db.get(Visit, visit_id)
        if visit is not None:
            run_agent(db, visit)
