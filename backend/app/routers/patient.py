"""GET /p/{token} and POST /p/{token}/items/{id}/done. Only approved plans are ever visible."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import CarePlan, Item
from app.schemas import TASK_TYPES
from app.services.clock import get_now

router = APIRouter(tags=["patient"])


def approved_plan_for_token(db: Session, token: str) -> CarePlan:
    """404 for unknown tokens and for any plan not approved by staff."""
    plan = db.scalars(select(CarePlan).where(CarePlan.patient_token == token)).first()
    if plan is None or plan.status != "approved":
        raise HTTPException(404, "plan not found")
    return plan


def _task(item: Item) -> dict:
    return {
        "id": item.id,
        "type": item.type,
        "description": item.description,
        "due_date": item.due_date,
        "frequency": item.frequency,
        "status": item.status,
        "completed_at": item.completed_at,
    }


@router.get("/p/{token}")
def patient_view(token: str, db: Session = Depends(get_db)) -> dict:
    """The patient's approved plan: summary, checklist and warning signs. No staff-only data."""
    plan = approved_plan_for_token(db, token)
    return {
        "clinic_name": settings.clinic_name,
        "approved_at": plan.approved_at,
        "now": get_now(db),
        "summary_text": plan.summary_text,
        "tasks": [_task(i) for i in plan.items if i.type in TASK_TYPES],
        "procedures": [_task(i) for i in plan.items if i.type == "procedure"],
        "instructions": [i.description for i in plan.items if i.type == "instruction"],
        "warning_signs": [i.description for i in plan.items if i.type == "warning_sign"],
    }


@router.post("/p/{token}/items/{item_id}/done")
def mark_done(token: str, item_id: int, db: Session = Depends(get_db)) -> dict:
    plan = approved_plan_for_token(db, token)
    item = db.get(Item, item_id)
    if item is None or item.plan_id != plan.id or item.type not in TASK_TYPES:
        raise HTTPException(404, "item not found")
    if item.status != "done":
        item.status = "done"
        item.completed_at = get_now(db)
        db.commit()
    return _task(item)
