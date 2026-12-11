"""Write fixtures/agent_runs/, which the visit agent replays in mock mode.

--real   runs the real Claude agent on each transcript fixture and saves its tool calls,
         labeled source "recorded". Needs ANTHROPIC_API_KEY and costs API calls.
--scripted  builds a fixed tool sequence from each transcript's expected items, labeled
         source "scripted". It stands in until a real recording exists; it is not Claude output.
"""

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import settings  # noqa: E402
from app.services import agent  # noqa: E402
from app.services.llm import _best_quote  # noqa: E402
from app.services.transcript import parse_transcript  # noqa: E402

TRANSCRIPTS = settings.fixtures_dir / "transcripts"
RUNS = settings.fixtures_dir / "agent_runs"

# Questions a careful reviewer would raise for these fixtures, keyed by item index.
SCRIPTED_QUESTIONS = {
    "001_ent_sinusitis": [
        ("The doctor said to come back after the CT scan but gave no date. "
         "When should the return visit be?", 3),
    ],
    "005_edge_conflicting_instructions": [
        ("The doctor first said to keep taking ibuprofen, then said to stop it. "
         "Please confirm ibuprofen is stopped.", 2),
    ],
}

# Lines the word-overlap matcher picks wrongly, keyed by item index.
QUOTE_OVERRIDES = {
    "001_ent_sinusitis": {3: "Come back after the scan so we can go over the results."},
    "004_pc_diabetes_labs": {4: "Come back to see me in three months."},
}


def scripted_run(stem: str) -> dict:
    lines = parse_transcript((TRANSCRIPTS / f"{stem}.txt").read_text())
    expected = json.loads((TRANSCRIPTS / f"{stem}.expected.json").read_text())
    doctor = [ln.text for ln in lines if ln.speaker == "Doctor"]
    items = []
    overrides = QUOTE_OVERRIDES.get(stem, {})
    for n, row in enumerate(expected):
        quote = overrides.get(n) or _best_quote(row["description"], doctor)
        line = next(i for i, ln in enumerate(lines) if ln.text == quote)
        items.append({**row, "source_quote": quote, "source_line": line})
    calls = [
        {"tool": "get_soap_draft", "input": {"router": "viterbi"}},
        {"tool": "extract_items", "input": {"items": items}},
        {"tool": "verify_quotes", "input": {}},
        {"tool": "check_conflicts", "input": {}},
    ]
    questions = SCRIPTED_QUESTIONS.get(stem, [])
    calls += [{"tool": "ask_staff", "input": {"question": q, "item_index": i}}
              for q, i in questions]
    calls += [{"tool": "rewrite_summary", "input": {}}, {"tool": "propose_schedule", "input": {}}]
    asks = f" and left {len(questions)} question for staff" if questions else ""
    return {
        "source": "scripted",
        "note": "Fixed tool sequence built from the expected items, not a recorded Claude run.",
        "calls": calls,
        "final_text": f"Drafted {len(items)} items with quotes from the transcript{asks}.",
    }


def recorded_run(stem: str) -> dict:
    """Run the real agent against an in-memory database and keep its tool calls."""
    from app.db import Base, SessionLocal, engine
    from app.models import CarePlan, Note, Patient, Visit
    from app.services.clock import get_now

    Base.metadata.create_all(engine)
    text = (TRANSCRIPTS / f"{stem}.txt").read_text()
    with SessionLocal() as db:
        patient = Patient(display_name="Recorder Test", phone="+15550100999")
        now = get_now(db)
        plan = CarePlan(note=Note(patient=patient, text=text, created_at=now), status="draft")
        db.add(plan)
        db.flush()
        visit = Visit(patient_id=patient.id, plan_id=plan.id, transcript=text,
                      agent_mode="real", created_at=now)
        db.add(visit)
        db.commit()
        planner = RecordingPlanner(agent.ClaudePlanner(
            agent.AgentContext(lines=parse_transcript(text), visit_day=now.date())))
        visit = agent.run_agent(db, visit, planner)
        if visit.status != "done":
            raise SystemExit(f"{stem}: agent failed: {visit.final_message}")
        return {
            "source": "recorded",
            "model": settings.careloop_model,
            "recorded_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "calls": planner.calls,
            "final_text": planner.inner.final_text,
        }


class RecordingPlanner:
    def __init__(self, inner) -> None:
        self.inner, self.calls = inner, []

    @property
    def final_text(self) -> str:
        return self.inner.final_text

    def next_calls(self):
        calls = self.inner.next_calls()
        for c in calls or []:
            self.calls.append({"tool": c.name, "input": c.args})
        return calls

    def give_results(self, results) -> None:
        self.inner.give_results(results)


def main() -> None:
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--real", action="store_true")
    group.add_argument("--scripted", action="store_true")
    parser.add_argument("--only", help="one transcript stem")
    args = parser.parse_args()
    RUNS.mkdir(exist_ok=True)
    for path in sorted(TRANSCRIPTS.glob("*.txt")):
        if args.only and path.stem != args.only:
            continue
        run = recorded_run(path.stem) if args.real else scripted_run(path.stem)
        run = {"transcript": path.stem,
               "transcript_key": agent._transcript_key(path.read_text()), **run}
        (RUNS / f"{path.stem}.json").write_text(json.dumps(run, indent=1) + "\n")
        print(f"{path.stem}: {run['source']}, {len(run['calls'])} calls")


if __name__ == "__main__":
    main()
