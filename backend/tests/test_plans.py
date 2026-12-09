"""Summary from reviewed items only, approval, patient token and the reminder schedule."""

from app.config import settings
from app.services import llm
from tests.test_items import make_plan

STOPPED = (settings.fixtures_dir / "notes" / "010_edge_med_stopped.txt").read_text()


def test_summary_never_sees_the_note(client, monkeypatch):
    seen = {}

    def fake_summarize(items, feedback=None):
        seen["items"] = items
        return "Use your nose spray. Get your CT scan."

    monkeypatch.setattr(llm, "summarize", fake_summarize)
    plan = make_plan(client)
    res = client.post(f"/plans/{plan['id']}/summary")
    assert res.status_code == 200
    assert res.json()["summary_grade"] <= 6
    fields = {k for item in seen["items"] for k in item.model_dump()}
    assert fields == {"type", "description", "due_date", "frequency"}
    sent = " ".join(i.description for i in seen["items"])
    assert "Pt seen for" not in sent and "rhinosinusitis" not in sent


def test_approve_requires_summary(client):
    plan = make_plan(client)
    assert client.post(f"/plans/{plan['id']}/approve").status_code == 409


def test_edit_after_summary_clears_it(client):
    plan = make_plan(client)
    client.post(f"/plans/{plan['id']}/summary")
    client.patch(f"/items/{plan['items'][0]['id']}", json={"description": "nose spray"})
    assert client.get(f"/plans/{plan['id']}").json()["summary_text"] is None


def test_approve_locks_plan_and_schedules_templated_reminders(client):
    plan = make_plan(client)
    client.post(f"/plans/{plan['id']}/summary")
    res = client.post(f"/plans/{plan['id']}/approve", json={"approver_id": "staff-demo"})
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "approved"
    assert len(body["patient_token"]) >= 8
    after = client.get(f"/plans/{plan['id']}").json()
    assert after["approved_by"] == "staff-demo"
    assert after["approved_at"] == "2026-11-05T09:00:00"

    by_item: dict[int, list[str]] = {}
    for r in after["reminders"]:
        by_item.setdefault(r["item_id"], []).append(r["send_at"])
    flut, rinse, ct, fu, warn = after["items"]
    assert len(by_item[flut["id"]]) == 7 and len(by_item[rinse["id"]]) == 7
    assert by_item[flut["id"]][0] == "2026-11-06T09:00:00"
    assert by_item[ct["id"]] == ["2026-11-07T09:00:00", "2026-11-17T09:00:00"]
    assert by_item[fu["id"]] == ["2026-12-10T09:00:00"]
    assert warn["id"] not in by_item
    assert len(after["reminders"]) == 17

    ct_body = next(r["body"] for r in after["reminders"] if r["item_id"] == ct["id"])
    assert (
        ct_body == "Time to schedule your CT sinus without contrast. Reply DONE once it is booked."
    )

    assert client.post(f"/plans/{plan['id']}/approve").status_code == 409
    assert client.post(f"/plans/{plan['id']}/summary").status_code == 409


def test_stopped_medication_gets_no_daily_reminder(client):
    plan = make_plan(client, text=STOPPED)
    client.post(f"/plans/{plan['id']}/summary")
    client.post(f"/plans/{plan['id']}/approve")
    after = client.get(f"/plans/{plan['id']}").json()
    stop = next(i for i in after["items"] if i["description"] == "stop HCTZ")
    assert all(r["item_id"] != stop["id"] for r in after["reminders"])


def test_mock_summaries_and_grades_for_all_fixtures(client):
    """Records the mock-mode grade per fixture; real-mode grades need an API key."""
    grades = {}
    for note in sorted((settings.fixtures_dir / "notes").glob("*.txt")):
        plan = make_plan(client, text=note.read_text())
        grades[note.stem] = client.post(f"/plans/{plan['id']}/summary").json()["summary_grade"]
    assert len(grades) == 12
    print("mock summary grades:", grades)


def test_task_phrase_keeps_templates_grammatical():
    from app.services.reminders import task_phrase

    assert (
        task_phrase("Schedule CT scan of sinuses, no contrast") == "CT scan of sinuses, no contrast"
    )
    assert task_phrase("Get a repeat A1c.") == "repeat A1c"
    assert task_phrase("audiogram") == "audiogram"
    assert task_phrase("Return visit to review CT") == "return visit to review CT"
