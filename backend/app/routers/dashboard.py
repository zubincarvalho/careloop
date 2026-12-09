"""GET /dashboard and GET /patients."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import Patient
from app.schemas import PatientOut

router = APIRouter(tags=["dashboard"])


@router.get("/patients", response_model=list[PatientOut])
def list_patients(db: Session = Depends(get_db)) -> list[Patient]:
    return list(db.scalars(select(Patient).order_by(Patient.id)).all())
