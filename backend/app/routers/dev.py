"""Dev-only helpers: sample notes, dev clock, reminder runner and reset."""

from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.seed import reset_db, seed
from app.services.clock import get_now, set_now
from app.services.reminders import overdue_items, send_due

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/sample-notes")
def sample_notes() -> list[dict]:
    """The synthetic fixture notes, so staff can load one instead of typing."""
    notes = sorted((settings.fixtures_dir / "notes").glob("*.txt"))
    return [{"name": p.stem, "text": p.read_text()} for p in notes]


@router.get("/sample-transcripts")
def sample_transcripts() -> list[dict]:
    """The synthetic visit transcripts, for the Visit page's replay button."""
    paths = sorted((settings.fixtures_dir / "transcripts").glob("*.txt"))
    return [{"name": p.stem, "text": p.read_text()} for p in paths]


@router.get("/clock")
def clock(db: Session = Depends(get_db)) -> dict:
    return {"now": get_now(db)}


@router.post("/run-reminders")
def run_reminders(now: datetime | None = None, db: Session = Depends(get_db)) -> dict:
    """Move the dev clock to `now` if given, send due reminders, and report overdue items."""
    current = set_now(db, now.replace(tzinfo=None)) if now else get_now(db)
    sent = send_due(db, current)
    overdue = overdue_items(db, current.date())
    return {
        "now": current,
        "sent": len(sent),
        "overdue": [{"item_id": i.id, "description": i.description} for i in overdue],
    }


@router.post("/reset")
def reset(db: Session = Depends(get_db)) -> dict:
    """Drop all data and load the demo seed. Used by `make seed` and the e2e test."""
    db.close()
    reset_db()
    return seed(db)
