"""LLM wrapper in mock mode: fixture lookup, quotes and the deterministic summary."""

import json

import pytest

from app.config import settings
from app.schemas import SummaryItem
from app.services import llm

NOTES = sorted((settings.fixtures_dir / "notes").glob("*.txt"))


@pytest.mark.parametrize("note", NOTES, ids=lambda p: p.stem)
def test_mock_extract_returns_fixture_items_with_exact_quotes(note):
    text = note.read_text()
    items = llm.extract_items(text)
    expected = json.loads((settings.fixtures_dir / "expected" / f"{note.stem}.json").read_text())
    assert [i.description for i in items] == [e["description"] for e in expected]
    for item in items:
        assert item.source_quote in text


def test_mock_lookup_ignores_whitespace():
    text = NOTES[0].read_text()
    assert llm.fixture_for("  " + text.replace("\n", " ") + "\n") == NOTES[0]


def test_mock_extract_unknown_note_errors():
    with pytest.raises(llm.LLMError):
        llm.extract_items("Not a fixture note.")


def test_mock_summary_uses_only_given_items():
    items = [
        SummaryItem(type="medication", description="saline rinse daily", frequency="daily"),
        SummaryItem(type="warning_sign", description="fever over 102"),
    ]
    text = llm.summarize(items)
    assert "Saline rinse daily." in text
    assert "fever over 102" in text


def test_real_mode_schema_is_strict():
    schema = llm._tool_schema()
    assert schema["strict"] is True
    assert schema["input_schema"]["additionalProperties"] is False
