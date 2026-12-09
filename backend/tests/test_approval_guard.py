"""Success metric: zero unapproved messages. Nothing reaches a patient before staff approval.

Do not weaken these tests. See CLAUDE.md hard rule 2.
"""

from datetime import datetime

import pytest
from sqlalchemy import select

from app.models import CarePlan, MessageLog, Reminder
from app.services.reminders import send_due
from app.services.sms import UnapprovedPlanError, send_plan_message
from tests.test_items import make_plan

FAR_FUTURE = datetime(2030, 1, 1, 9, 0)


def _draft_with_token_and_reminder(client, db) -> CarePlan:
    """A draft plan that has every artifact an approved plan would have, except approval."""
    plan_json = make_plan(client)
    client.post(f"/plans/{plan_json['id']}/summary")
    plan = db.get(CarePlan, plan_json["id"])
    plan.patient_token = "draft-token"
    db.add(Reminder(item_id=plan.items[0].id, send_at=datetime(2026, 11, 6, 9), body="x"))
    db.commit()
    return plan


def _outbound(db) -> list[MessageLog]:
    return list(db.scalars(select(MessageLog).where(MessageLog.direction == "out")).all())


def test_direct_send_refuses_draft_plan(client, db):
    plan = _draft_with_token_and_reminder(client, db)
    with pytest.raises(UnapprovedPlanError):
        send_plan_message(db, plan, "hello", FAR_FUTURE)
    assert _outbound(db) == []


def test_reminder_runner_skips_draft_plans(client, db):
    _draft_with_token_and_reminder(client, db)
    assert send_due(db, FAR_FUTURE) == []
    assert _outbound(db) == []
    res = client.post("/dev/run-reminders", params={"now": FAR_FUTURE.isoformat()})
    if res.status_code != 404:  # endpoint lands in CL-11
        assert res.status_code == 200
    assert _outbound(db) == []


def test_patient_view_and_done_hidden_for_draft(client, db):
    plan = _draft_with_token_and_reminder(client, db)
    assert client.get("/p/draft-token").status_code == 404
    item_id = plan.items[0].id
    assert client.post(f"/p/draft-token/items/{item_id}/done").status_code in (404, 405)
    assert client.get("/p/not-a-token").status_code == 404


def test_approved_plan_does_reach_patient(client, db):
    """Control case, so the tests above cannot pass just because nothing ever sends."""
    plan = make_plan(client)
    client.post(f"/plans/{plan['id']}/summary")
    token = client.post(f"/plans/{plan['id']}/approve").json()["patient_token"]
    assert client.get(f"/p/{token}").status_code == 200
    assert len(send_due(db, FAR_FUTURE)) == 17
    assert len(_outbound(db)) == 18  # 17 reminders plus the welcome text with the link


def test_every_outbound_message_belongs_to_an_approved_plan(client, db):
    _draft_with_token_and_reminder(client, db)
    approved = make_plan(client, patient_id=2)
    client.post(f"/plans/{approved['id']}/summary")
    client.post(f"/plans/{approved['id']}/approve")
    send_due(db, FAR_FUTURE)
    approved_patients = {
        p.note.patient_id for p in db.scalars(select(CarePlan)).all() if p.status == "approved"
    }
    assert _outbound(db)
    assert {m.patient_id for m in _outbound(db)} <= approved_patients
