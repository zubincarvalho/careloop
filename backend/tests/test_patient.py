"""Patient view by token: summary, checklist, warning signs and mark done."""

from datetime import datetime

from app.models import Item
from app.services.clock import set_now
from app.services.reminders import send_due
from tests.test_items import make_plan


def approved_plan(client) -> tuple[dict, str]:
    plan = make_plan(client)
    client.post(f"/plans/{plan['id']}/summary")
    token = client.post(f"/plans/{plan['id']}/approve").json()["patient_token"]
    return client.get(f"/plans/{plan['id']}").json(), token


def test_patient_view_shows_only_patient_data(client):
    _, token = approved_plan(client)
    body = client.get(f"/p/{token}").json()
    assert body["clinic_name"] == "Sample ENT Clinic"
    assert body["summary_text"]
    assert len(body["tasks"]) == 4
    assert body["warning_signs"] == ["fever over 102, vision changes, or severe headache"]
    flat = str(body)
    assert "+1555" not in flat and "Pt seen for" not in flat and "source_quote" not in flat


def test_mark_done(client):
    plan, token = approved_plan(client)
    ct = next(i for i in plan["items"] if i["type"] == "test")
    res = client.post(f"/p/{token}/items/{ct['id']}/done")
    assert res.status_code == 200
    assert res.json()["status"] == "done"
    assert res.json()["completed_at"] == "2026-11-05T09:00:00"


def test_cannot_mark_other_plans_items_or_warning_signs(client):
    plan, token = approved_plan(client)
    other = make_plan(client, patient_id=2)
    assert client.post(f"/p/{token}/items/{other['items'][0]['id']}/done").status_code == 404
    warn = next(i for i in plan["items"] if i["type"] == "warning_sign")
    assert client.post(f"/p/{token}/items/{warn['id']}/done").status_code == 404


def test_medication_done_resets_with_next_days_reminder(client, db):
    plan, token = approved_plan(client)
    med = plan["items"][0]
    set_now(db, datetime(2026, 11, 6, 10, 0))
    send_due(db, datetime(2026, 11, 6, 10, 0))
    client.post(f"/p/{token}/items/{med['id']}/done")
    send_due(db, datetime(2026, 11, 7, 10, 0))
    db.expire_all()
    assert db.get(Item, med["id"]).status == "pending"
