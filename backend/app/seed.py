"""Reset the database and load the demo data. Used by `make seed` and POST /dev/reset.

The seed never calls the real LLM: it uses the fixture-backed mock extraction and summary.
"""

from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, engine
from app.models import CarePlan, Item, Note, Patient
from app.routers.sms import inbound_sms
from app.services import llm
from app.services.approval import approve_plan
from app.services.clock import DEMO_START, set_now
from app.services.readability import fk_grade
from app.services.reminders import send_due
from app.services.summary import summary_items

# Invented patients. Phone numbers stay in the +1555010xxxx test range.
DEMO_PATIENTS = [
    ("Maria Lopez", "+15550100142"),
    ("James Chen", "+15550100187"),
    ("Priya Shah", "+15550100119"),
]
# Plans that already exist when the demo starts. Maria's plan is created live in the demo.
SEEDED_PLANS = [
    ("James Chen", "002_ent_hearing_loss", "Hearing loss workup"),
    ("Priya Shah", "003_ent_tonsillectomy_postop", "Post-op tonsillectomy"),
]
SEEDED_VISIT = datetime(2026, 11, 2, 9, 0)


def reset_db() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def _seed_plan(db: Session, patient: Patient, fixture: str, title: str) -> CarePlan:
    text = (settings.fixtures_dir / "notes" / f"{fixture}.txt").read_text()
    note = Note(patient_id=patient.id, text=text, created_at=SEEDED_VISIT)
    plan = CarePlan(note=note, title=title)
    for row in llm.mock_extract(text):
        due = None
        if row.due_in_days is not None:
            due = SEEDED_VISIT.date() + timedelta(days=row.due_in_days)
        plan.items.append(
            Item(
                type=row.type,
                description=row.description,
                due_date=due,
                frequency=row.frequency,
                source_quote=row.source_quote,
            )
        )
    plan.summary_text = llm.mock_summary(summary_items(plan))
    plan.summary_grade = fk_grade(plan.summary_text)
    db.add(plan)
    db.commit()
    approve_plan(db, plan, settings.staff_user, SEEDED_VISIT)
    return plan


def seed(db: Session, with_demo_plans: bool = True) -> dict:
    patients = {n: Patient(display_name=n, phone=p) for n, p in DEMO_PATIENTS}
    db.add_all(patients.values())
    db.commit()
    if not with_demo_plans:
        set_now(db, DEMO_START)
        return {"patients": len(patients), "plans": 0}

    set_now(db, SEEDED_VISIT)
    for name, fixture, title in SEEDED_PLANS:
        _seed_plan(db, patients[name], fixture, title)

    # Fast-forward to the demo start: earlier reminders go out, two patients reply.
    set_now(db, DEMO_START)
    send_due(db, DEMO_START)
    inbound_sms(From=patients["Priya Shah"].phone, Body="DONE", db=db)
    inbound_sms(
        From=patients["James Chen"].phone,
        Body="Can I do the hearing test at the clinic near my work?",
        db=db,
    )
    return {"patients": len(patients), "plans": len(SEEDED_PLANS)}
