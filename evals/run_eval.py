"""Extraction eval: run extraction on every fixture and score it against fixtures/expected/.

A predicted item matches an expected item when the types are equal and
rapidfuzz token_set_ratio on the descriptions is at least 70. Matching is one-to-one,
best scores first. Exits 1 if recall < 0.95 or precision < 0.90, 2 if extraction errors.
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from rapidfuzz import fuzz  # noqa: E402

from app.config import settings  # noqa: E402
from app.services import llm  # noqa: E402
from app.services.extraction import quote_in_note  # noqa: E402

MATCH_THRESHOLD = 70
RECALL_TARGET = 0.95
PRECISION_TARGET = 0.90
TYPES = [
    "medication", "test", "referral", "follow_up", "warning_sign", "procedure", "instruction",
]
RESULTS = ROOT / "evals" / "results.json"


def match(predicted: list[dict], expected: list[dict]) -> list[tuple[int, int, float]]:
    """One-to-one matches as (pred index, expected index, score)."""
    pairs = []
    for i, p in enumerate(predicted):
        for j, e in enumerate(expected):
            if p["type"] == e["type"]:
                score = fuzz.token_set_ratio(p["description"].lower(), e["description"].lower())
                if score >= MATCH_THRESHOLD:
                    pairs.append((score, i, j))
    used_p, used_e, out = set(), set(), []
    for score, i, j in sorted(pairs, reverse=True):
        if i not in used_p and j not in used_e:
            used_p.add(i)
            used_e.add(j)
            out.append((i, j, score))
    return out


def ratio(num: int, den: int) -> float:
    return round(num / den, 4) if den else 1.0


def main() -> int:
    notes = sorted((settings.fixtures_dir / "notes").glob("*.txt"))
    counts = {t: {"tp": 0, "fp": 0, "fn": 0} for t in TYPES}
    fixtures, errors, dropped_total = [], [], 0

    for note in notes:
        text = note.read_text()
        expected = json.loads(
            (settings.fixtures_dir / "expected" / f"{note.stem}.json").read_text()
        )
        try:
            raw = llm.extract_items(text)
        except llm.LLMError as e:
            errors.append({"fixture": note.stem, "error": str(e)})
            predicted, dropped = [], 0
        else:
            kept = [r for r in raw if quote_in_note(r.source_quote, text)]
            dropped = len(raw) - len(kept)
            predicted = [r.model_dump() for r in kept]
        dropped_total += dropped

        matches = match(predicted, expected)
        hit_p = {i for i, _, _ in matches}
        hit_e = {j for _, j, _ in matches}
        for i, p in enumerate(predicted):
            counts[p["type"]]["tp" if i in hit_p else "fp"] += 1
        for j, e in enumerate(expected):
            if j not in hit_e:
                counts[e["type"]]["fn"] += 1
        fixtures.append(
            {
                "fixture": note.stem,
                "expected": len(expected),
                "predicted": len(predicted),
                "matched": len(matches),
                "dropped_for_quote": dropped,
                "false_positives": [p for i, p in enumerate(predicted) if i not in hit_p],
                "missed": [e for j, e in enumerate(expected) if j not in hit_e],
            }
        )

    tp = sum(c["tp"] for c in counts.values())
    fp = sum(c["fp"] for c in counts.values())
    fn = sum(c["fn"] for c in counts.values())
    per_type = {
        t: {
            **c,
            "recall": ratio(c["tp"], c["tp"] + c["fn"]),
            "precision": ratio(c["tp"], c["tp"] + c["fp"]),
        }
        for t, c in counts.items()
    }
    summary = {
        "mode": llm.mode(),
        "model": settings.careloop_model if llm.mode() == "real" else None,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "fixtures": len(notes),
        "recall": ratio(tp, tp + fn),
        "precision": ratio(tp, tp + fp),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "dropped_for_quote": dropped_total,
        "thresholds": {
            "recall": RECALL_TARGET,
            "precision": PRECISION_TARGET,
            "match": MATCH_THRESHOLD,
        },
        "per_type": per_type,
        "errors": errors,
        "per_fixture": fixtures,
    }
    RESULTS.write_text(json.dumps(summary, indent=2) + "\n")

    print(
        f"mode={summary['mode']} fixtures={len(notes)} items expected={tp + fn} predicted={tp + fp}"
    )
    print(f"{'type':<14}{'recall':>8}{'precision':>11}{'tp':>5}{'fp':>5}{'fn':>5}")
    for t, c in per_type.items():
        print(
            f"{t:<14}{c['recall']:>8.2f}{c['precision']:>11.2f}{c['tp']:>5}{c['fp']:>5}{c['fn']:>5}"
        )
    print(
        f"{'overall':<14}{summary['recall']:>8.2f}{summary['precision']:>11.2f}{tp:>5}{fp:>5}{fn:>5}"
    )
    print(f"dropped for missing quote: {dropped_total}; wrote {RESULTS}")

    if errors:
        print(f"FAIL: {len(errors)} fixture(s) errored: {errors[0]['error']}")
        return 2
    if summary["recall"] < RECALL_TARGET or summary["precision"] < PRECISION_TARGET:
        print(f"FAIL: below targets recall {RECALL_TARGET}, precision {PRECISION_TARGET}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
