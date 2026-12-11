"""Inbound SMS: DONE handling, staff flags, templated replies and the outbox."""

from datetime import datetime

from app.services import chatbot
from app.services.clock import set_now
from app.services.reminders import send_due
from tests.test_patient import approved_plan

MARIA = "+15550100142"


def thread(client, patient_id=1):
    return client.get("/dev/outbox", params={"patient_id": patient_id}).json()


def sms(client, body, phone=MARIA):
    return client.post("/webhooks/sms", data={"From": phone, "Body": body})


def test_approval_sends_templated_link(client):
    _, token = approved_plan(client)
    msgs = thread(client)
    assert len(msgs) == 1
    assert msgs[0]["direction"] == "out"
    assert msgs[0]["body"].startswith("Sample ENT Clinic: your care plan is ready.")
    assert f"/p/{token}" in msgs[0]["body"]


def test_done_after_test_reminder_marks_oldest_task(client, db):
    plan, token = approved_plan(client)
    set_now(db, datetime(2026, 11, 7, 9, 0))
    send_due(db, datetime(2026, 11, 7, 9, 0))  # meds Nov 6 and 7, then the CT reminder
    res = sms(client, "done")
    assert res.status_code == 200
    assert "we marked CT sinus without contrast as done" in res.text
    view = client.get(f"/p/{token}").json()
    ct = next(t for t in view["tasks"] if t["type"] == "test")
    assert ct["status"] == "done"
    assert thread(client)[-1]["body"] == "Thanks, we marked CT sinus without contrast as done."


def test_done_after_medication_reminder_marks_that_medication(client, db):
    plan, token = approved_plan(client)
    set_now(db, datetime(2026, 11, 6, 9, 0))
    send_due(db, datetime(2026, 11, 6, 9, 0))  # only medication reminders so far
    sms(client, "DONE")
    view = client.get(f"/p/{token}").json()
    done = [t["description"] for t in view["tasks"] if t["status"] == "done"]
    assert done == ["saline nasal rinse daily"]


def test_other_text_is_flagged_for_staff(client, db):
    """A question the plan can't answer is flagged; the patient gets only a fixed template."""
    approved_plan(client)
    before = len(thread(client))
    sms(client, "Can I get the CT at another clinic?")
    msgs = thread(client)
    assert len(msgs) == before + 2
    assert msgs[-2]["direction"] == "in"
    assert msgs[-2]["body"] == "Can I get the CT at another clinic?"
    assert msgs[-1]["body"] == chatbot.not_found().text
    assert msgs[-1]["author"] == "template"
    assert client.get("/dashboard").json()["totals"]["replies_needing_staff"] == 1


def test_unknown_number_and_no_plan(client):
    assert sms(client, "DONE", phone="+15550109999").status_code == 200
    sms(client, "DONE")  # Maria has no approved plan: no reply may be sent
    assert [m["direction"] for m in thread(client)] == ["in"]
