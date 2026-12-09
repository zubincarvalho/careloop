from datetime import date

from sqlalchemy import select

from app.models import CarePlan, Item, Note, Patient
from app.services.clock import DEMO_START, get_now


def test_seed_loads_three_demo_patients(db):
    patients = db.scalars(select(Patient)).all()
    assert [p.display_name for p in patients] == ["Maria Lopez", "James Chen", "Priya Shah"]
    assert all(p.phone.startswith("+1555010") for p in patients)
    assert get_now(db) == DEMO_START


def test_plan_items_relationship(db):
    patient = db.scalars(select(Patient)).first()
    note = Note(patient_id=patient.id, text="Saline rinse daily.", created_at=DEMO_START)
    plan = CarePlan(note=note)
    plan.items.append(
        Item(type="medication", description="saline rinse", due_date=date(2026, 11, 5))
    )
    db.add(plan)
    db.commit()
    assert plan.status == "draft"
    assert plan.patient.display_name == "Maria Lopez"
    assert plan.items[0].status == "pending"
