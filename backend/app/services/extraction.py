"""Note text to draft care plan items, each grounded in an exact quote from the note."""

import logging
import re
from datetime import timedelta

from sqlalchemy.orm import Session

from app.models import CarePlan, Item, Note
from app.services import llm

log = logging.getLogger(__name__)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def quote_in_note(quote: str, note_text: str) -> bool:
    """Exact substring check that ignores line wrapping and repeated spaces."""
    return bool(quote.strip()) and _squash(quote) in _squash(note_text)


def extract_plan(db: Session, note: Note, title: str | None = None) -> tuple[CarePlan, int]:
    """Run extraction and save a draft plan. Returns the plan and how many items were dropped."""
    extracted = llm.extract_items(note.text)
    visit_day = note.created_at.date()
    plan = CarePlan(note=note, title=title, status="draft")
    dropped = 0
    for row in extracted:
        if not quote_in_note(row.source_quote, note.text):
            dropped += 1
            log.warning("dropped item %r: quote not found in note %s", row.description, note.id)
            continue
        due = visit_day + timedelta(days=row.due_in_days) if row.due_in_days is not None else None
        plan.items.append(
            Item(
                type=row.type,
                description=row.description,
                due_date=due,
                frequency=row.frequency,
                source_quote=row.source_quote,
            )
        )
    db.add(plan)
    db.commit()
    return plan, dropped
