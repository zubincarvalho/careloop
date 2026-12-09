"""POST /notes and POST /notes/{id}/extract, including the source-quote guard."""

from datetime import date

from app.config import settings
from app.schemas import ExtractedItem
from app.services import extraction, llm

SINUS = (settings.fixtures_dir / "notes" / "001_ent_sinusitis.txt").read_text()


def _note(client, text=SINUS, patient_id=1):
    res = client.post("/notes", json={"patient_id": patient_id, "note_text": text})
    assert res.status_code == 200
    return res.json()["note_id"]


def test_extract_returns_items_with_quotes_and_due_dates(client):
    note_id = _note(client)
    res = client.post(f"/notes/{note_id}/extract", json={"title": "Chronic sinusitis"})
    assert res.status_code == 200
    body = res.json()
    assert body["dropped"] == 0
    items = body["items"]
    assert len(items) == 5
    assert all(extraction.quote_in_note(i["source_quote"], SINUS) for i in items)
    ct = next(i for i in items if i["type"] == "test")
    assert ct["due_date"] == date(2026, 11, 19).isoformat()  # seeded clock Nov 5 + 14 days
    assert all(i["status"] == "pending" for i in items)


def test_items_with_missing_quotes_are_dropped(client, monkeypatch):
    def fake_extract(_text):
        return [
            ExtractedItem(
                type="medication", description="saline rinse", source_quote="Saline rinse daily."
            ),
            ExtractedItem(type="test", description="MRI brain", source_quote="Order MRI brain."),
        ]

    monkeypatch.setattr(llm, "extract_items", fake_extract)
    note_id = _note(client)
    body = client.post(f"/notes/{note_id}/extract").json()
    assert body["dropped"] == 1
    assert [i["description"] for i in body["items"]] == ["saline rinse"]


def test_quote_match_ignores_line_wrapping():
    assert extraction.quote_in_note("Start fluticasone 50 mcg 2 sprays each nostril BID.", SINUS)
    assert not extraction.quote_in_note("Start fluticasone 100 mcg", SINUS)
    assert not extraction.quote_in_note("  ", SINUS)


def test_unknown_patient_and_note(client):
    assert client.post("/notes", json={"patient_id": 99, "note_text": "x"}).status_code == 404
    assert client.post("/notes/999/extract").status_code == 404


def test_llm_failure_is_502(client):
    note_id = _note(client, text="A note that matches no fixture.")
    assert client.post(f"/notes/{note_id}/extract").status_code == 502
