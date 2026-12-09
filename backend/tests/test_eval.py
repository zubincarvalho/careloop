"""The eval harness itself: matching rule, metrics and exit codes."""

import importlib.util
import json

from app.config import REPO_ROOT
from app.schemas import ExtractedItem
from app.services import llm

spec = importlib.util.spec_from_file_location("run_eval", REPO_ROOT / "evals" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)


def test_match_requires_same_type_and_threshold():
    pred = [
        {"type": "test", "description": "CT scan of the sinuses without contrast"},
        {"type": "medication", "description": "CT sinus without contrast"},
        {"type": "test", "description": "chest x-ray"},
    ]
    exp = [{"type": "test", "description": "CT sinus without contrast"}]
    matches = run_eval.match(pred, exp)
    assert [(i, j) for i, j, _ in matches] == [(0, 0)]


def test_main_scores_misses_and_false_positives(monkeypatch, tmp_path):
    real = llm.extract_items

    def worse(text):
        items = real(text)
        extra = ExtractedItem(
            type="referral", description="dermatology", source_quote=text.split(".")[0] + "."
        )
        bad_quote = ExtractedItem(type="test", description="MRI", source_quote="not in note")
        return items[1:] + [extra, bad_quote]  # miss one, add one FP, one dropped item

    monkeypatch.setattr(llm, "extract_items", worse)
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path / "results.json")
    assert run_eval.main() == 1
    out = json.loads((tmp_path / "results.json").read_text())
    assert out["fn"] == 12 and out["fp"] == 12 and out["dropped_for_quote"] == 12
    assert out["recall"] == round(38 / 50, 4)
    assert out["precision"] == round(38 / 50, 4)


def test_main_passes_in_mock_mode(monkeypatch, tmp_path):
    monkeypatch.setattr(run_eval, "RESULTS", tmp_path / "results.json")
    assert run_eval.main() == 0
