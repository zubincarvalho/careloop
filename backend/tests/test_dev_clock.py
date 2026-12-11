"""Dev clock: run-reminders sends what is due and reports overdue items."""

from tests.test_patient import approved_plan


def run(client, now=None):
    params = {"now": now} if now else {}
    return client.post("/dev/run-reminders", params=params).json()


def test_advancing_two_days_sends_the_ct_reminder(client):
    approved_plan(client)
    assert client.get("/dev/clock").json()["now"] == "2026-11-05T09:00:00"
    body = run(client, "2026-11-07T09:00:00")
    assert body["now"] == "2026-11-07T09:00:00"
    assert body["sent"] == 5  # 2 meds x Nov 6 and 7, plus the CT reminder
    thread = client.get("/dev/outbox", params={"patient_id": 1}).json()
    assert thread[-1]["body"].startswith("Time to schedule your CT sinus")
    assert run(client)["sent"] == 0  # nothing sent twice


def test_overdue_after_due_date(client):
    approved_plan(client)
    assert run(client, "2026-11-19T09:00:00")["overdue"] == []  # due today is not overdue
    overdue = run(client, "2026-11-21T09:00:00")["overdue"]
    assert [o["description"] for o in overdue] == ["CT sinus without contrast"]


def test_done_item_is_not_overdue(client):
    plan, token = approved_plan(client)
    ct = next(i for i in plan["items"] if i["type"] == "test")
    client.post(f"/p/{token}/items/{ct['id']}/done")
    assert run(client, "2026-11-21T09:00:00")["overdue"] == []


def test_reset_reloads_demo_seed(client):
    approved_plan(client)
    assert client.post("/dev/reset").status_code == 200
    plans = client.get("/plans").json()
    assert sorted(p["patient"]["display_name"] for p in plans) == ["James Chen", "Priya Shah"]
    assert all(p["status"] == "approved" for p in plans)
    assert client.get("/dev/clock").json()["now"] == "2026-11-05T09:00:00"
    james = client.get("/dev/outbox", params={"patient_id": 2}).json()
    assert james[-2]["direction"] == "in"  # his question, then the templated acknowledgement
