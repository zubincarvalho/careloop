"""GET /dashboard and GET /patients."""

from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CarePlan, MessageLog, Note, Patient, StaffAlert
from app.schemas import TASK_TYPES, PatientOut
from app.services.clock import get_now
from app.services.reminders import is_overdue

router = APIRouter(tags=["dashboard"])


@router.get("/patients", response_model=list[PatientOut])
def list_patients(db: Session = Depends(get_db)) -> list[Patient]:
    return list(db.scalars(select(Patient).order_by(Patient.id)).all())


def _latest_plan(db: Session, patient: Patient) -> CarePlan | None:
    """The patient's newest approved plan, else their newest draft."""
    plans = db.scalars(
        select(CarePlan)
        .join(Note)
        .where(Note.patient_id == patient.id)
        .order_by(CarePlan.id.desc())
    ).all()
    return next((p for p in plans if p.status == "approved"), plans[0] if plans else None)


@router.get("/dashboard")
def dashboard(
    flag: Literal["overdue", "needs_reply"] | None = None, db: Session = Depends(get_db)
) -> dict:
    """Clinic overview: totals plus one row per patient. `flag` filters the rows."""
    now = get_now(db)
    today = now.date()
    week_ago = now - timedelta(days=7)
    flagged = db.scalars(
        select(MessageLog)
        .where(MessageLog.needs_staff_reply.is_(True))
        .order_by(MessageLog.created_at, MessageLog.id)
    ).all()

    alerts = db.scalars(
        select(StaffAlert).where(StaffAlert.resolved.is_(False)).order_by(StaffAlert.id)
    ).all()
    bodies = {m.id: m.body for m in db.scalars(
        select(MessageLog).where(MessageLog.id.in_([a.message_id for a in alerts]))).all()}

    rows = []
    totals = {"active_plans": 0, "open_items": 0, "completed_this_week": 0, "overdue_items": 0}
    for patient in db.scalars(select(Patient).order_by(Patient.id)).all():
        plan = _latest_plan(db, patient)
        row = {
            "patient": PatientOut.model_validate(patient).model_dump(),
            "plan_id": plan.id if plan else None,
            "plan_title": plan.title if plan else None,
            "plan_status": plan.status if plan else None,
            "done": 0,
            "total": 0,
            "next_due": None,
            "overdue": [],
            "needs_reply": any(m.patient_id == patient.id for m in flagged),
            "replies": [
                {"id": m.id, "body": m.body, "created_at": m.created_at}
                for m in flagged
                if m.patient_id == patient.id
            ],
            "alerts": [
                {"id": a.id, "kind": a.kind, "detail": a.detail,
                 "message": bodies.get(a.message_id),
                 "created_at": a.created_at}
                for a in alerts
                if a.patient_id == patient.id
            ],
        }
        if plan and plan.status == "approved":
            tasks = [i for i in plan.items if i.type in TASK_TYPES]
            procedures = [i for i in plan.items if i.type == "procedure"]
            row["done"] = sum(i.status == "done" for i in tasks)
            row["total"] = len(tasks)
            upcoming = sorted(
                (i for i in tasks + procedures
                 if i.status == "pending" and i.due_date and i.due_date >= today),
                key=lambda i: i.due_date,
            )
            nxt = next((i for i in upcoming if i.type != "medication"), None)
            if nxt:
                row["next_due"] = {"description": nxt.description, "due_date": nxt.due_date}
            row["overdue"] = [
                {"item_id": i.id, "description": i.description, "due_date": i.due_date}
                for i in tasks
                if is_overdue(i, today)
            ]
            totals["active_plans"] += 1
            totals["open_items"] += row["total"] - row["done"]
            totals["completed_this_week"] += sum(
                1 for i in tasks if i.completed_at and i.completed_at >= week_ago
            )
            totals["overdue_items"] += len(row["overdue"])
        rows.append(row)

    if flag == "overdue":
        rows = [r for r in rows if r["overdue"]]
    elif flag == "needs_reply":
        rows = [r for r in rows if r["needs_reply"]]
    totals["replies_needing_staff"] = len(flagged)
    totals["alerts"] = len(alerts)
    return {"now": now, "totals": totals, "rows": rows}
