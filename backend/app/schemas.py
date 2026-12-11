"""Pydantic request and response models."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ItemType = Literal[
    "medication", "test", "referral", "follow_up", "warning_sign", "procedure", "instruction"
]
# Things the patient does and marks done. Procedures are scheduled for them, instructions are
# rules to follow, warning signs are for the summary: none of those count as tasks.
TASK_TYPES = ("medication", "test", "referral", "follow_up")


class ExtractedItem(BaseModel):
    """One care plan item as the extraction LLM must return it."""

    model_config = ConfigDict(extra="forbid")

    type: ItemType
    description: str = Field(min_length=1)
    due_in_days: int | None = Field(default=None, ge=0)
    frequency: str | None = None
    source_quote: str = Field(min_length=1)


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    items: list[ExtractedItem]


class SummaryItem(BaseModel):
    """What the summary service sees: approved item fields only, never the note."""

    type: ItemType
    description: str
    due_date: date | None = None
    frequency: str | None = None


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    display_name: str
    phone: str


class NoteIn(BaseModel):
    patient_id: int
    note_text: str = Field(min_length=1)
    title: str | None = None


class NoteOut(BaseModel):
    note_id: int


class ItemOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    plan_id: int
    type: ItemType
    description: str
    due_date: date | None
    frequency: str | None
    source_quote: str | None
    status: str
    completed_at: datetime | None
    edited: bool


class ItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: ItemType | None = None
    description: str | None = Field(default=None, min_length=1)
    due_date: date | None = None
    frequency: str | None = None


class ItemCreate(BaseModel):
    type: ItemType
    description: str = Field(min_length=1)
    due_date: date | None = None
    frequency: str | None = None


class ExtractOut(BaseModel):
    plan_id: int
    items: list[ItemOut]
    dropped: int


class ReminderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    item_id: int
    send_at: datetime
    sent_at: datetime | None
    body: str


class QuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    question: str
    item_description: str | None
    answer: str | None
    answered_by: str | None
    answered_at: datetime | None


class PlanOut(BaseModel):
    id: int
    status: str
    title: str | None
    note_id: int
    note_text: str
    patient: PatientOut
    summary_text: str | None
    summary_grade: float | None
    approved_by: str | None
    approved_at: datetime | None
    patient_token: str | None
    items: list[ItemOut]
    reminders: list[ReminderOut]
    questions: list[QuestionOut] = []
    visit_id: int | None = None


class SummaryOut(BaseModel):
    summary_text: str
    summary_grade: float


class ApproveIn(BaseModel):
    approver_id: str | None = None


class ApproveOut(BaseModel):
    status: str
    patient_token: str
    reminders: list[ReminderOut]
