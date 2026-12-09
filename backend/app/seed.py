"""Reset the database and load the demo patients. Used by `make seed` and POST /dev/reset."""

from sqlalchemy.orm import Session

from app.db import Base, engine
from app.models import Patient
from app.services.clock import DEMO_START, set_now

# Invented patients. Phone numbers stay in the +1555010xxxx test range.
DEMO_PATIENTS = [
    ("Maria Lopez", "+15550100142"),
    ("James Chen", "+15550100187"),
    ("Priya Shah", "+15550100119"),
]


def reset_db() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def seed(db: Session) -> dict:
    set_now(db, DEMO_START)
    patients = [Patient(display_name=n, phone=p) for n, p in DEMO_PATIENTS]
    db.add_all(patients)
    db.commit()
    return {"patients": len(patients)}
