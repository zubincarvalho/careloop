"""POST /webhooks/sms for inbound replies, GET /dev/outbox for the phone simulator."""

from xml.sax.saxutils import escape

from fastapi import APIRouter, Depends, Form, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CarePlan, Item, MessageLog, Note, Patient, Reminder
from app.services.clock import get_now
from app.services.reminders import task_phrase
from app.services.sms import send_plan_message

router = APIRouter(tags=["sms"])

DONE_REPLY = "Thanks, we marked {description} as done."
NOTHING_OPEN = "Thanks. Nothing on your plan is waiting right now."


def _approved_items(db: Session, patient: Patient) -> list[Item]:
    return list(
        db.scalars(
            select(Item)
            .join(CarePlan)
            .join(Note)
            .where(Note.patient_id == patient.id, CarePlan.status == "approved")
        ).all()
    )


def _item_for_done(db: Session, patient: Patient) -> Item | None:
    """Latest reminder was a medication: that medication. Else the oldest pending task."""
    items = _approved_items(db, patient)
    ids = [i.id for i in items]
    last = db.scalars(
        select(Reminder)
        .where(Reminder.item_id.in_(ids), Reminder.sent_at.is_not(None))
        .order_by(Reminder.send_at.desc(), Reminder.id.desc())
    ).first()
    if last is not None and last.item.type == "medication":
        return last.item
    tasks = ("test", "referral", "follow_up")
    pending = [i for i in items if i.status == "pending" and i.type in tasks]
    pending.sort(key=lambda i: (i.due_date is None, i.due_date, i.id))
    return pending[0] if pending else None


def _twiml(text: str | None) -> Response:
    inner = f"<Message>{escape(text)}</Message>" if text else ""
    return Response(f"<?xml version='1.0'?><Response>{inner}</Response>", media_type="text/xml")


@router.post("/webhooks/sms")
def inbound_sms(
    From: str = Form(...),  # noqa: N803  Twilio field names
    Body: str = Form(""),  # noqa: N803
    db: Session = Depends(get_db),
) -> Response:
    patient = db.scalars(select(Patient).where(Patient.phone == From.strip())).first()
    if patient is None:
        return _twiml(None)
    now = get_now(db)
    text = Body.strip()
    inbound = MessageLog(patient_id=patient.id, direction="in", body=text, created_at=now)
    db.add(inbound)

    if text.upper().rstrip(".!") != "DONE":
        inbound.needs_staff_reply = True
        db.commit()
        return _twiml(None)

    item = _item_for_done(db, patient)
    if item is None:
        plans = [i.plan for i in _approved_items(db, patient)]
        reply = NOTHING_OPEN if plans else None
        if plans:
            send_plan_message(db, plans[0], reply, now)
        else:
            inbound.needs_staff_reply = True
        db.commit()
        return _twiml(reply)

    item.status, item.completed_at = "done", now
    reply = DONE_REPLY.format(description=task_phrase(item.description))
    send_plan_message(db, item.plan, reply, now)
    db.commit()
    return _twiml(reply)


@router.get("/dev/outbox")
def outbox(patient_id: int, db: Session = Depends(get_db)) -> list[dict]:
    """Full SMS thread for one patient, oldest first, as the simulated phone shows it."""
    rows = db.scalars(
        select(MessageLog)
        .where(MessageLog.patient_id == patient_id)
        .order_by(MessageLog.created_at, MessageLog.id)
    ).all()
    return [
        {"id": m.id, "direction": m.direction, "body": m.body, "created_at": m.created_at}
        for m in rows
    ]


@router.post("/messages/{message_id}/resolve")
def resolve_message(message_id: int, db: Session = Depends(get_db)) -> dict:
    """Staff mark an inbound reply as handled, which clears its dashboard flag."""
    message = db.get(MessageLog, message_id)
    if message is None or message.direction != "in":
        raise HTTPException(404, "inbound message not found")
    message.needs_staff_reply = False
    db.commit()
    return {"id": message.id, "needs_staff_reply": False}
