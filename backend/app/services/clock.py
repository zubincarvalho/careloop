"""Dev clock: every time-dependent code path reads 'now' from here, not the wall clock."""

from datetime import datetime

from sqlalchemy.orm import Session

from app.models import DevClock

# Seed start time. Thu Nov 5 2026 9:00 AM lines up with the dates in the design mockups.
DEMO_START = datetime(2026, 11, 5, 9, 0)


def get_now(db: Session) -> datetime:
    row = db.get(DevClock, 1)
    if row is None:
        row = DevClock(id=1, now=DEMO_START)
        db.add(row)
        db.commit()
    return row.now


def set_now(db: Session, now: datetime) -> datetime:
    row = db.get(DevClock, 1)
    if row is None:
        row = DevClock(id=1, now=now)
        db.add(row)
    else:
        row.now = now
    db.commit()
    return now
