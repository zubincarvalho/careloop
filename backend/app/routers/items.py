"""PATCH /items/{id} for staff edits, plus add and delete on draft plans."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import CarePlan, Item
from app.schemas import ItemCreate, ItemOut, ItemPatch

router = APIRouter(tags=["items"])


def _draft_plan(db: Session, plan_id: int) -> CarePlan:
    plan = db.get(CarePlan, plan_id)
    if plan is None:
        raise HTTPException(404, "plan not found")
    if plan.status != "draft":
        raise HTTPException(409, "plan is approved and locked")
    return plan


def _draft_item(db: Session, item_id: int) -> Item:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(404, "item not found")
    _draft_plan(db, item.plan_id)
    return item


@router.patch("/items/{item_id}", response_model=ItemOut)
def edit_item(item_id: int, body: ItemPatch, db: Session = Depends(get_db)) -> Item:
    item = _draft_item(db, item_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    item.edited = True
    item.plan.summary_text = None  # the summary must be regenerated from the edited items
    item.plan.summary_grade = None
    db.commit()
    return item


@router.delete("/items/{item_id}", status_code=204)
def delete_item(item_id: int, db: Session = Depends(get_db)) -> None:
    item = _draft_item(db, item_id)
    item.plan.summary_text = None
    item.plan.summary_grade = None
    db.delete(item)
    db.commit()


@router.post("/plans/{plan_id}/items", response_model=ItemOut)
def add_item(plan_id: int, body: ItemCreate, db: Session = Depends(get_db)) -> Item:
    plan = _draft_plan(db, plan_id)
    item = Item(**body.model_dump(), edited=True)  # staff-added, so no source quote
    plan.items.append(item)
    plan.summary_text = None
    plan.summary_grade = None
    db.commit()
    return item
