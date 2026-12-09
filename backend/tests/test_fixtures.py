"""Fixture integrity: every note has a label file and every label is well formed."""

import json

from app.config import settings
from app.models import ITEM_TYPES

NOTES = sorted((settings.fixtures_dir / "notes").glob("*.txt"))


def test_alpha_fixture_count():
    assert len(NOTES) >= 12


def test_every_note_has_valid_expected_items():
    for note in NOTES:
        expected = settings.fixtures_dir / "expected" / f"{note.stem}.json"
        assert expected.exists(), note.name
        items = json.loads(expected.read_text())
        for item in items:
            assert set(item) == {"type", "description", "due_in_days", "frequency"}, note.name
            assert item["type"] in ITEM_TYPES, note.name
            assert item["description"].strip()
