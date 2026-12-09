"""GET /plans/{id}, POST /plans/{id}/summary, POST /plans/{id}/approve."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CarePlan, Reminder
from app.schemas import ItemOut, PatientOut, PlanOut, ReminderOut

router = APIRouter(tags=["plans"])


def get_plan_or_404(db: Session, plan_id: int) -> CarePlan:
    plan = db.get(CarePlan, plan_id)
    if plan is None:
        raise HTTPException(404, "plan not found")
    return plan


def plan_out(db: Session, plan: CarePlan) -> PlanOut:
    reminders = db.scalars(
        select(Reminder)
        .where(Reminder.item_id.in_([i.id for i in plan.items]))
        .order_by(Reminder.send_at, Reminder.id)
    ).all()
    return PlanOut(
        id=plan.id,
        status=plan.status,
        title=plan.title,
        note_id=plan.note_id,
        note_text=plan.note.text,
        patient=PatientOut.model_validate(plan.patient),
        summary_text=plan.summary_text,
        summary_grade=plan.summary_grade,
        approved_by=plan.approved_by,
        approved_at=plan.approved_at,
        patient_token=plan.patient_token,
        items=[ItemOut.model_validate(i) for i in plan.items],
        reminders=[ReminderOut.model_validate(r) for r in reminders],
    )


@router.get("/plans", response_model=list[PlanOut])
def list_plans(db: Session = Depends(get_db)) -> list[PlanOut]:
    plans = db.scalars(select(CarePlan).order_by(CarePlan.id.desc())).all()
    return [plan_out(db, p) for p in plans]


@router.get("/plans/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: int, db: Session = Depends(get_db)) -> PlanOut:
    return plan_out(db, get_plan_or_404(db, plan_id))
