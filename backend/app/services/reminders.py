"""Reminder schedule from fixed templates. Reminder text is never LLM-generated."""

import re
from datetime import date, datetime, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CarePlan, Item, Reminder
from app.services.sms import send_plan_message

SEND_TIME = time(9, 0)
MEDICATION_DAYS = 7

MEDICATION = "Reminder from your care team: {description}. Reply DONE when finished for today."
SCHEDULE = "Time to schedule your {description}. Reply DONE once it is booked."
WELCOME = "{clinic}: your care plan is ready. View it here: {url}"
FOLLOW_UP = (
    "Reminder from your care team: {description}, around {due}. Reply DONE once it is booked."
)
PROCEDURE = (
    "Reminder from your care team: your {description} is on {due}. "
    "Text us here if you have questions."
)
INSTRUCTION = "Reminder from your care team: {description}. Text us here if you have questions."
PROCEDURE_DAYS_BEFORE = (7, 1)
INSTRUCTION_DAYS_AFTER = (1, 3)  # used when the instruction has no end date


def _at_nine(day: date) -> datetime:
    return datetime.combine(day, SEND_TIME)


def lower_first(text: str) -> str:
    """'Schedule CT' -> 'schedule CT', but leave acronyms like 'CT sinus' alone."""
    if len(text) > 1 and text[1].isupper():
        return text
    return text[:1].lower() + text[1:]


def task_phrase(description: str) -> str:
    """'Schedule CT scan of sinuses.' -> 'CT scan of sinuses', so templates read naturally."""
    text = re.sub(r"(?i)^(schedule|book|get|have|do)\s+(an?\s+|the\s+)?", "", description.strip())
    return lower_first(text.rstrip("."))


def _item_reminders(item: Item, approved_at: datetime) -> list[Reminder]:
    desc = task_phrase(item.description)
    start = approved_at.date()
    times: list[tuple[datetime, str]] = []
    if item.type == "medication" and item.frequency:
        # A medicine that starts later, such as after surgery, is reminded from that day.
        begin = max(start, item.due_date) if item.due_date else start
        first = begin if _at_nine(begin) > approved_at else begin + timedelta(days=1)
        body = MEDICATION.format(description=desc)
        times = [(_at_nine(first + timedelta(days=d)), body) for d in range(MEDICATION_DAYS)]
    elif item.type == "medication" and item.due_date:
        # No frequency, such as "stop aspirin 7 days before surgery": one reminder that day.
        body = INSTRUCTION.format(description=lower_first(item.description.rstrip(".")))
        times = [(_at_nine(item.due_date), body)]
    elif item.type in ("test", "referral"):
        body = SCHEDULE.format(description=desc)
        times = [(_at_nine(start + timedelta(days=2)), body)]
        if item.due_date:
            times.append((_at_nine(item.due_date - timedelta(days=2)), body))
    elif item.type == "follow_up" and item.due_date:
        due = f"{item.due_date:%b} {item.due_date.day}"
        body = FOLLOW_UP.format(description=desc, due=due)
        times = [(_at_nine(item.due_date - timedelta(days=7)), body)]
    elif item.type == "procedure" and item.due_date:
        due = f"{item.due_date:%b} {item.due_date.day}"
        body = PROCEDURE.format(description=desc, due=due)
        times = [(_at_nine(item.due_date - timedelta(days=d)), body) for d in PROCEDURE_DAYS_BEFORE]
    elif item.type == "instruction":
        # The day after approval, then the day before it ends or applies, for example the
        # last day of "no lifting for 2 weeks" or the day before surgery.
        body = INSTRUCTION.format(description=lower_first(item.description.rstrip(".")))
        times = [(_at_nine(start + timedelta(days=1)), body)]
        if item.due_date:
            times.append((_at_nine(item.due_date - timedelta(days=1)), body))
        else:
            times.append((_at_nine(start + timedelta(days=INSTRUCTION_DAYS_AFTER[1])), body))
    # warning_sign: summary only, no reminder

    seen: set[datetime] = set()
    out = []
    for send_at, body in sorted(times, key=lambda t: t[0]):
        if send_at > approved_at and send_at not in seen:
            seen.add(send_at)
            out.append(Reminder(item_id=item.id, send_at=send_at, body=body))
    return out


def preview_schedule(items: list[Item], approved_at: datetime) -> list[tuple[datetime, str]]:
    """What build_schedule would create for these items, as (send_at, body). Saves nothing."""
    rows = [(r.send_at, r.body) for item in items for r in _item_reminders(item, approved_at)]
    return sorted(rows, key=lambda row: row[0])


def build_schedule(plan: CarePlan, approved_at: datetime) -> list[Reminder]:
    """Reminders for an approved plan. Caller must have approved the plan first."""
    if plan.status != "approved":
        raise ValueError("reminders are only scheduled for approved plans")
    reminders: list[Reminder] = []
    for item in plan.items:
        reminders.extend(_item_reminders(item, approved_at))
    return reminders


def send_due(db: Session, now: datetime) -> list[Reminder]:
    """Send every unsent reminder with send_at <= now, for approved plans only."""
    due = db.scalars(
        select(Reminder)
        .join(Item)
        .join(CarePlan)
        .where(Reminder.sent_at.is_(None), Reminder.send_at <= now, CarePlan.status == "approved")
        .order_by(Reminder.send_at, Reminder.id)
    ).all()
    for reminder in due:
        item = reminder.item
        send_plan_message(db, item.plan, reminder.body, reminder.send_at)
        reminder.sent_at = now
        # A new day's medication reminder reopens yesterday's "done for today".
        if item.type == "medication" and item.status == "done" and item.completed_at:
            if item.completed_at.date() < reminder.send_at.date():
                item.status, item.completed_at = "pending", None
    db.commit()
    return list(due)


OVERDUE_TYPES = ("test", "referral", "follow_up")


def is_overdue(item: Item, today: date) -> bool:
    """Pending task past its due date. Medications and warning signs are never overdue."""
    return (
        item.type in OVERDUE_TYPES
        and item.status == "pending"
        and item.due_date is not None
        and item.due_date < today
    )


def overdue_items(db: Session, today: date) -> list[Item]:
    items = db.scalars(
        select(Item).join(CarePlan).where(CarePlan.status == "approved").order_by(Item.due_date)
    ).all()
    return [i for i in items if is_overdue(i, today)]
