"""SMS sending. Every patient message goes through send_plan_message, which enforces approval."""

import logging
from datetime import datetime
from typing import Protocol

from sqlalchemy.orm import Session

from app.models import CarePlan, MessageLog, Patient

log = logging.getLogger(__name__)


class UnapprovedPlanError(RuntimeError):
    """Raised when anything tries to message a patient about a plan staff have not approved."""


class SmsSender(Protocol):
    def send(self, db: Session, patient: Patient, body: str, at: datetime) -> MessageLog: ...


class FakeSmsSender:
    """Alpha sender: writes the message to MessageLog so the /dev/phone page can show it."""

    def send(self, db: Session, patient: Patient, body: str, at: datetime) -> MessageLog:
        row = MessageLog(patient_id=patient.id, direction="out", body=body, created_at=at)
        db.add(row)
        db.flush()
        return row


class TwilioSmsSender:
    """Stub for Beta (CL-22). Same interface; not wired up in the alpha."""

    def send(self, db: Session, patient: Patient, body: str, at: datetime) -> MessageLog:
        raise NotImplementedError("Twilio is a stub in the alpha; use FakeSmsSender")


sender: SmsSender = FakeSmsSender()


def require_approved(plan: CarePlan | None) -> CarePlan:
    if plan is None or plan.status != "approved":
        raise UnapprovedPlanError("plan is not approved by staff")
    return plan


def send_plan_message(db: Session, plan: CarePlan, body: str, at: datetime) -> MessageLog:
    """The only way to text a patient. Refuses unless staff approved the plan."""
    require_approved(plan)
    return sender.send(db, plan.patient, body, at)
