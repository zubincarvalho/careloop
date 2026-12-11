"""ORM tables. Matches the data model in CLAUDE.md plus a few display fields noted in DEVLOG."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base

ITEM_TYPES = ("medication", "test", "referral", "follow_up", "warning_sign")


class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    display_name: Mapped[str] = mapped_column(String(120))
    phone: Mapped[str] = mapped_column(String(20), unique=True)

    notes: Mapped[list["Note"]] = relationship(back_populates="patient")


class Note(Base):
    __tablename__ = "notes"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    text: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)

    patient: Mapped[Patient] = relationship(back_populates="notes")
    plans: Mapped[list["CarePlan"]] = relationship(back_populates="note")


class CarePlan(Base):
    __tablename__ = "care_plans"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("notes.id"))
    title: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="draft")  # draft | approved
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_grade: Mapped[float | None] = mapped_column(Float, nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    patient_token: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)

    note: Mapped[Note] = relationship(back_populates="plans")
    items: Mapped[list["Item"]] = relationship(
        back_populates="plan", cascade="all, delete-orphan", order_by="Item.id"
    )

    @property
    def patient(self) -> Patient:
        return self.note.patient


class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("care_plans.id"))
    type: Mapped[str] = mapped_column(String(20))
    description: Mapped[str] = mapped_column(Text)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    frequency: Mapped[str | None] = mapped_column(Text, nullable=True)  # free text from model
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")  # pending | done
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)

    plan: Mapped[CarePlan] = relationship(back_populates="items")
    reminders: Mapped[list["Reminder"]] = relationship(
        back_populates="item", cascade="all, delete-orphan", order_by="Reminder.send_at"
    )


class Reminder(Base):
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"))
    send_at: Mapped[datetime] = mapped_column(DateTime)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    body: Mapped[str] = mapped_column(Text)

    item: Mapped[Item] = relationship(back_populates="reminders")


class MessageLog(Base):
    __tablename__ = "message_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    direction: Mapped[str] = mapped_column(String(3))  # out | in
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    needs_staff_reply: Mapped[bool] = mapped_column(Boolean, default=False)
    triage: Mapped[str | None] = mapped_column(String(16), nullable=True)  # inbound only
    # Outbound only: template (fixed text), bot_rules (plan text quoted by code) or
    # bot_claude (worded by Claude and checked against the plan). Null means template.
    author: Mapped[str | None] = mapped_column(String(16), nullable=True)


class DevClock(Base):
    """Single row holding the simulated current time, so the demo can fast-forward."""

    __tablename__ = "dev_clock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    now: Mapped[datetime] = mapped_column(DateTime)


class Visit(Base):
    """A recorded visit conversation that the visit agent turns into a draft plan."""

    __tablename__ = "visits"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    plan_id: Mapped[int | None] = mapped_column(ForeignKey("care_plans.id"), nullable=True)
    transcript: Mapped[str] = mapped_column(Text)  # "Doctor: ..." lines, also the plan's note
    status: Mapped[str] = mapped_column(String(16), default="queued")  # queued|running|done|error
    agent_mode: Mapped[str] = mapped_column(String(16))  # real | replay
    soap_json: Mapped[str | None] = mapped_column(Text, nullable=True)  # soapnote response
    final_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime)

    steps: Mapped[list["AgentStep"]] = relationship(
        back_populates="visit", cascade="all, delete-orphan", order_by="AgentStep.step"
    )


class AgentStep(Base):
    """One tool call of the visit agent, saved as it runs so the UI can stream it."""

    __tablename__ = "agent_steps"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    visit_id: Mapped[int] = mapped_column(ForeignKey("visits.id"))
    step: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(Text)  # whatever name the model sent
    input_summary: Mapped[str] = mapped_column(Text, default="")
    output_summary: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="running")  # running|ok|warn|error

    visit: Mapped[Visit] = relationship(back_populates="steps")


class StaffQuestion(Base):
    """A question the agent asked instead of guessing. Open questions block approval."""

    __tablename__ = "staff_questions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    plan_id: Mapped[int] = mapped_column(ForeignKey("care_plans.id"))
    question: Mapped[str] = mapped_column(Text)
    item_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    answered_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    answered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class StaffAlert(Base):
    """A red dashboard alert, for example a patient text that mentions a warning sign."""

    __tablename__ = "staff_alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    patient_id: Mapped[int] = mapped_column(ForeignKey("patients.id"))
    message_id: Mapped[int | None] = mapped_column(ForeignKey("message_log.id"), nullable=True)
    kind: Mapped[str] = mapped_column(String(24))  # warning_sign | needs_visit
    detail: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
