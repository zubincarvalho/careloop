"""Staff review: edit, add and delete items on a draft plan; approved plans are locked."""

from app.config import settings
from app.models import CarePlan

SINUS = (settings.fixtures_dir / "notes" / "001_ent_sinusitis.txt").read_text()


def make_plan(client, text=SINUS, patient_id=1) -> dict:
    note_id = client.post("/notes", json={"patient_id": patient_id, "note_text": text}).json()[
        "note_id"
    ]
    plan_id = client.post(f"/notes/{note_id}/extract", json={"title": "Chronic sinusitis"}).json()[
        "plan_id"
    ]
    return client.get(f"/plans/{plan_id}").json()


def test_get_plan_includes_note_patient_and_items(client):
    plan = make_plan(client)
    assert plan["status"] == "draft"
    assert plan["title"] == "Chronic sinusitis"
    assert plan["patient"]["display_name"] == "Maria Lopez"
    assert plan["note_text"] == SINUS
    assert len(plan["items"]) == 5


def test_patch_marks_item_edited(client):
    plan = make_plan(client)
    ct = next(i for i in plan["items"] if i["type"] == "test")
    res = client.patch(
        f"/items/{ct['id']}", json={"description": "Schedule CT scan of sinuses, no contrast"}
    )
    assert res.status_code == 200
    assert res.json()["edited"] is True
    assert res.json()["description"] == "Schedule CT scan of sinuses, no contrast"
    assert res.json()["source_quote"] == ct["source_quote"]


def test_add_and_delete_item(client):
    plan = make_plan(client)
    res = client.post(
        f"/plans/{plan['id']}/items", json={"type": "referral", "description": "allergy clinic"}
    )
    assert res.status_code == 200
    assert res.json()["source_quote"] is None
    assert client.delete(f"/items/{plan['items'][0]['id']}").status_code == 204
    assert len(client.get(f"/plans/{plan['id']}").json()["items"]) == 5


def test_approved_plan_is_locked(client, db):
    plan = make_plan(client)
    db.get(CarePlan, plan["id"]).status = "approved"
    db.commit()
    item_id = plan["items"][0]["id"]
    assert client.patch(f"/items/{item_id}", json={"description": "x"}).status_code == 409
    assert client.delete(f"/items/{item_id}").status_code == 409


def test_patients_and_sample_notes(client):
    assert len(client.get("/patients").json()) == 3
    samples = client.get("/dev/sample-notes").json()
    assert samples[0]["name"] == "001_ent_sinusitis"
