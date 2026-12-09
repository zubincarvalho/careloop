"""POST /notes and POST /notes/{id}/extract."""

from fastapi import APIRouter, Body, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Note, Patient
from app.schemas import ExtractOut, ItemOut, NoteIn, NoteOut
from app.services.clock import get_now
from app.services.extraction import extract_plan
from app.services.llm import LLMError

router = APIRouter(tags=["notes"])


@router.post("/notes", response_model=NoteOut)
def create_note(body: NoteIn, db: Session = Depends(get_db)) -> NoteOut:
    if db.get(Patient, body.patient_id) is None:
        raise HTTPException(404, "patient not found")
    note = Note(patient_id=body.patient_id, text=body.note_text, created_at=get_now(db))
    db.add(note)
    db.commit()
    return NoteOut(note_id=note.id)


@router.post("/notes/{note_id}/extract", response_model=ExtractOut)
def extract(
    note_id: int,
    title: str | None = Body(default=None, embed=True),
    db: Session = Depends(get_db),
) -> ExtractOut:
    note = db.get(Note, note_id)
    if note is None:
        raise HTTPException(404, "note not found")
    try:
        plan, dropped = extract_plan(db, note, title)
    except LLMError as e:
        raise HTTPException(502, f"extraction failed: {e}") from e
    return ExtractOut(
        plan_id=plan.id, items=[ItemOut.model_validate(i) for i in plan.items], dropped=dropped
    )
