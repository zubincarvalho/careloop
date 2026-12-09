"""GET /p/{token} and POST /p/{token}/items/{id}/done. Only approved plans are ever visible."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CarePlan

router = APIRouter(tags=["patient"])


def approved_plan_for_token(db: Session, token: str) -> CarePlan:
    """404 for unknown tokens and for any plan not approved by staff."""
    plan = db.scalars(select(CarePlan).where(CarePlan.patient_token == token)).first()
    if plan is None or plan.status != "approved":
        raise HTTPException(404, "plan not found")
    return plan


@router.get("/p/{token}")
def patient_view(token: str, db: Session = Depends(get_db)) -> dict:
    plan = approved_plan_for_token(db, token)
    return {"plan_id": plan.id}
