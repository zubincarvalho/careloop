"""Approve a plan: lock it, create the patient token, schedule reminders, send the link."""

import secrets
from datetime import datetime

from sqlalchemy.orm import Session

from app.config import settings
from app.models import CarePlan, Reminder
from app.services.reminders import WELCOME, build_schedule
from app.services.sms import send_plan_message


class ApprovalError(ValueError):
    pass


def approve_plan(db: Session, plan: CarePlan, approver: str, now: datetime) -> list[Reminder]:
    if plan.status != "draft":
        raise ApprovalError("plan is already approved")
    if not plan.summary_text:
        raise ApprovalError("generate and review the summary before approving")
    plan.status = "approved"
    plan.approved_by = approver
    plan.approved_at = now
    plan.patient_token = secrets.token_urlsafe(9)
    reminders = build_schedule(plan, now)
    db.add_all(reminders)
    url = f"{settings.frontend_url}/p/{plan.patient_token}"
    send_plan_message(db, plan, WELCOME.format(clinic=settings.clinic_name, url=url), now)
    db.commit()
    return reminders
