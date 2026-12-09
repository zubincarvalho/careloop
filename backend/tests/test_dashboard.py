"""Dashboard totals, rows and flags over the full demo seed."""

import pytest

from app.seed import reset_db, seed


@pytest.fixture()
def demo(client, db):
    db.close()
    reset_db()
    seed(db)
    return client


def test_dashboard_on_demo_seed(demo):
    body = demo.get("/dashboard").json()
    assert body["now"] == "2026-11-05T09:00:00"
    rows = {r["patient"]["display_name"]: r for r in body["rows"]}
    assert rows["Maria Lopez"]["plan_id"] is None
    james, priya = rows["James Chen"], rows["Priya Shah"]
    assert james["plan_title"] == "Hearing loss workup"
    assert james["needs_reply"] is True and priya["needs_reply"] is False
    assert james["next_due"]["description"] == "audiogram"
    assert priya["done"] == 1  # Priya replied DONE to her last medication reminder
    t = body["totals"]
    assert t["active_plans"] == 2
    assert t["replies_needing_staff"] == 1
    assert t["overdue_items"] == 0
    assert t["open_items"] == james["total"] + priya["total"] - 1


def test_overdue_flag_after_clock_passes_due_date(demo):
    demo.post("/dev/run-reminders", params={"now": "2026-11-11T09:00:00"})
    body = demo.get("/dashboard").json()
    james = next(r for r in body["rows"] if r["patient"]["display_name"] == "James Chen")
    assert [o["description"] for o in james["overdue"]] == ["audiogram"]
    assert body["totals"]["overdue_items"] == 1
    only = demo.get("/dashboard", params={"flag": "overdue"}).json()["rows"]
    assert [r["patient"]["display_name"] for r in only] == ["James Chen"]
