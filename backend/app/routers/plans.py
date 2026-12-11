"""GET /plans/{id}, POST /plans/{id}/summary, POST /plans/{id}/approve."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import CarePlan, Reminder, StaffQuestion, Visit
from app.schemas import (
    ApproveIn,
    ApproveOut,
    ItemOut,
    PatientOut,
    PlanOut,
    QuestionOut,
    ReminderOut,
    SummaryOut,
)
from app.services.approval import ApprovalError, approve_plan
from app.services.clock import get_now
from app.services.llm import LLMError
from app.services.summary import generate_summary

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
    questions = db.scalars(
        select(StaffQuestion).where(StaffQuestion.plan_id == plan.id).order_by(StaffQuestion.id)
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
        questions=[QuestionOut.model_validate(q) for q in questions],
        visit_id=db.scalar(select(Visit.id).where(Visit.plan_id == plan.id)),
    )


@router.get("/plans", response_model=list[PlanOut])
def list_plans(db: Session = Depends(get_db)) -> list[PlanOut]:
    plans = db.scalars(select(CarePlan).order_by(CarePlan.id.desc())).all()
    return [plan_out(db, p) for p in plans]


@router.get("/plans/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: int, db: Session = Depends(get_db)) -> PlanOut:
    return plan_out(db, get_plan_or_404(db, plan_id))


@router.post("/plans/{plan_id}/summary", response_model=SummaryOut)
def make_summary(plan_id: int, db: Session = Depends(get_db)) -> SummaryOut:
    plan = get_plan_or_404(db, plan_id)
    if plan.status != "draft":
        raise HTTPException(409, "plan is approved and locked")
    if not plan.items:
        raise HTTPException(400, "plan has no items")
    try:
        text, grade = generate_summary(plan)
    except LLMError as e:
        raise HTTPException(502, f"summary failed: {e}") from e
    plan.summary_text, plan.summary_grade = text, grade
    db.commit()
    return SummaryOut(summary_text=text, summary_grade=grade)


@router.post("/plans/{plan_id}/approve", response_model=ApproveOut)
def approve(
    plan_id: int, body: ApproveIn | None = None, db: Session = Depends(get_db)
) -> ApproveOut:
    """Lock the plan and schedule reminders. Staff approve items and summary together."""
    plan = get_plan_or_404(db, plan_id)
    approver = (body.approver_id if body else None) or settings.staff_user
    try:
        reminders = approve_plan(db, plan, approver, get_now(db))
    except ApprovalError as e:
        raise HTTPException(409, str(e)) from e
    return ApproveOut(
        status=plan.status,
        patient_token=plan.patient_token,
        reminders=[ReminderOut.model_validate(r) for r in reminders],
    )
