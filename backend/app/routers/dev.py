"""Dev-only helpers: sample notes, dev clock, reset. Not part of the patient-facing surface."""

from fastapi import APIRouter

from app.config import settings

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/sample-notes")
def sample_notes() -> list[dict]:
    """The synthetic fixture notes, so staff can load one instead of typing."""
    notes = sorted((settings.fixtures_dir / "notes").glob("*.txt"))
    return [{"name": p.stem, "text": p.read_text()} for p in notes]
