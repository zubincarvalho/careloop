"""POST /visits/transcript queues a visit; GET /visits/{id}/events runs the agent and streams it.

The run happens inside the events request, not after a response, so it also works on
serverless hosts that may stop an instance once a response is sent. The first events
request claims a queued visit atomically; later ones only watch.
"""

import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, get_db
from app.models import AgentStep, CarePlan, Note, Patient, StaffQuestion, Visit
from app.services import soap_client
from app.services.agent import agent_mode, run_visit_in_background, saved_run
from app.services.clock import get_now
from app.services.transcript import TranscriptError, parse_transcript, transcript_text

router = APIRouter(tags=["visits"])


class TranscriptIn(BaseModel):
    patient_id: int
    transcript: str = Field(min_length=1, max_length=50_000)
    title: str | None = None


class AnswerIn(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)


def step_out(s: AgentStep) -> dict:
    return {"id": s.id, "step": s.step, "tool": s.tool, "input_summary": s.input_summary,
            "output_summary": s.output_summary, "duration_ms": s.duration_ms, "status": s.status}


def visit_out(db: Session, visit: Visit) -> dict:
    lines = parse_transcript(visit.transcript)
    soap = json.loads(visit.soap_json) if visit.soap_json else None
    return {
        "id": visit.id,
        "patient_id": visit.patient_id,
        "plan_id": visit.plan_id,
        "status": visit.status,
        "agent_mode": visit.agent_mode,
        "replay_source": (saved_run(visit.transcript) or {}).get("source")
        if visit.agent_mode == "replay" else None,
        "final_message": visit.final_message,
        "lines": [
            {"index": i, "speaker": ln.speaker, "text": ln.text} for i, ln in enumerate(lines)
        ],
        "soap": soap,
        "steps": [step_out(s) for s in visit.steps],
    }


@router.post("/visits/transcript")
def start_visit(body: TranscriptIn, db: Session = Depends(get_db)) -> dict:
    if db.get(Patient, body.patient_id) is None:
        raise HTTPException(404, "patient not found")
    try:
        lines = parse_transcript(body.transcript)
    except TranscriptError as e:
        raise HTTPException(422, str(e)) from e
    now = get_now(db)
    text = transcript_text(lines)
    note = Note(patient_id=body.patient_id, text=text, created_at=now)
    plan = CarePlan(note=note, title=body.title or f"Visit {now:%b} {now.day}", status="draft")
    db.add(plan)
    db.flush()
    visit = Visit(patient_id=body.patient_id, plan_id=plan.id, transcript=text,
                  agent_mode=agent_mode(), created_at=now, status="queued")
    db.add(visit)
    db.commit()
    return {"visit_id": visit.id, "plan_id": plan.id, "agent_mode": visit.agent_mode}


def get_visit_or_404(db: Session, visit_id: int) -> Visit:
    visit = db.get(Visit, visit_id)
    if visit is None:
        raise HTTPException(404, "visit not found")
    return visit


@router.get("/visits/{visit_id}")
def get_visit(visit_id: int, db: Session = Depends(get_db)) -> dict:
    return visit_out(db, get_visit_or_404(db, visit_id))


@router.get("/visits/{visit_id}/routing")
def visit_routing(visit_id: int, router_name: str = Query("greedy", alias="router"),
                  db: Session = Depends(get_db)) -> dict:
    """Routing only, for comparing routers side by side. No generation."""
    visit = get_visit_or_404(db, visit_id)
    try:
        soap = soap_client.get_soap(parse_transcript(visit.transcript), router_name, generate=False)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    except soap_client.SoapError as e:
        raise HTTPException(502, str(e)) from e
    return {"router": router_name, "source": soap["source"],
            "sections": [r["section"] for r in soap["routed"]]}


def _snapshot(visit_id: int) -> tuple[str, list[dict]]:
    with SessionLocal() as db:
        visit = db.get(Visit, visit_id)
        steps = db.scalars(select(AgentStep).where(AgentStep.visit_id == visit_id)
                           .order_by(AgentStep.step)).all()
        return visit.status, [step_out(s) for s in steps]


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


def claim(visit_id: int) -> bool:
    """Move a queued visit to running. True for exactly one caller, even across instances."""
    with SessionLocal() as db:
        result = db.execute(
            update(Visit)
            .where(Visit.id == visit_id, Visit.status == "queued")
            .values(status="running")
        )
        db.commit()
        return result.rowcount == 1


@router.get("/visits/{visit_id}/events")
async def visit_events(visit_id: int, db: Session = Depends(get_db)) -> StreamingResponse:
    """Server-sent events: one `step` event per new or changed step, then `done`.

    If the visit is still queued, this request runs the agent while it streams.
    """
    get_visit_or_404(db, visit_id)
    db.close()

    async def stream():
        run = None
        if await asyncio.to_thread(claim, visit_id):
            run = asyncio.create_task(asyncio.to_thread(run_visit_in_background, visit_id))
        sent: dict[int, str] = {}
        deadline = asyncio.get_running_loop().time() + settings.agent_stream_timeout_s
        while True:
            status, steps = await asyncio.to_thread(_snapshot, visit_id)
            for s in steps:
                if sent.get(s["id"]) != s["status"]:
                    sent[s["id"]] = s["status"]
                    yield _sse("step", s)
            if status not in ("queued", "running"):
                yield _sse("done", {"status": status})
                break
            if asyncio.get_running_loop().time() > deadline:
                yield _sse("done", {"status": status, "detail": "stream timed out"})
                break
            await asyncio.sleep(0.2)
        if run is not None:
            await run

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache"})


@router.post("/questions/{question_id}/answer")
def answer_question(question_id: int, body: AnswerIn, db: Session = Depends(get_db)) -> dict:
    q = db.get(StaffQuestion, question_id)
    if q is None:
        raise HTTPException(404, "question not found")
    plan = db.get(CarePlan, q.plan_id)
    if plan.status != "draft":
        raise HTTPException(409, "plan is approved and locked")
    q.answer = body.answer.strip()
    q.answered_by = settings.staff_user
    q.answered_at = get_now(db)
    db.commit()
    return {"id": q.id, "answer": q.answer, "answered_by": q.answered_by,
            "answered_at": datetime.isoformat(q.answered_at)}


@router.get("/soapnote/health")
def soapnote_health() -> dict:
    return {"mode": settings.soap_mode, **soap_client.health()}
