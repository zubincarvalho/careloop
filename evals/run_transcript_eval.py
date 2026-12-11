"""Transcript eval: run the visit agent on every fixtures/transcripts/ file and score its items.

Same matching rule and targets as run_eval.py. LLM_MODE picks a real Claude run or the
saved replay; SOAP_MODE picks the live soapnote service or saved responses. Uses a
throwaway SQLite file and writes evals/transcript_results.json. Exits 1 below target,
2 if any agent run errored.
"""

import json
import os
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["DATABASE_URL"] = f"sqlite:///{tempfile.mkstemp(suffix='.db')[1]}"
os.environ.setdefault("AGENT_REPLAY_DELAY", "0")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "evals"))

from run_eval import (  # noqa: E402
    MATCH_THRESHOLD,
    PRECISION_TARGET,
    RECALL_TARGET,
    TYPES,
    match,
    ratio,
)

from app.config import settings  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import CarePlan, Note, Patient, StaffQuestion, Visit  # noqa: E402
from app.seed import reset_db  # noqa: E402
from app.services import agent  # noqa: E402
from app.services.clock import get_now  # noqa: E402

RESULTS = ROOT / "evals" / "transcript_results.json"


def run_one(text: str) -> tuple[list[dict], dict]:
    """Run the agent on one transcript. Returns its items and a run summary."""
    with SessionLocal() as db:
        patient = Patient(display_name="Eval Patient", phone="+15550100998")
        now = get_now(db)
        plan = CarePlan(note=Note(patient=patient, text=text, created_at=now), status="draft")
        db.add(plan)
        db.flush()
        visit = Visit(patient_id=patient.id, plan_id=plan.id, transcript=text,
                      agent_mode=agent.agent_mode(), created_at=now)
        db.add(visit)
        db.commit()
        visit = agent.run_agent(db, visit)
        plan = db.get(CarePlan, plan.id)
        items = [{"type": i.type, "description": i.description} for i in plan.items]
        questions = db.query(StaffQuestion).filter_by(plan_id=plan.id).count()
        run = {
            "status": visit.status,
            "steps": [f"{s.tool}:{s.status}" for s in visit.steps],
            "questions": questions,
            "summary_grade": plan.summary_grade,
            "plan_status": plan.status,
            "final_message": visit.final_message,
        }
        return items, run


def main() -> int:
    reset_db()
    paths = sorted((settings.fixtures_dir / "transcripts").glob("*.txt"))
    counts = {t: {"tp": 0, "fp": 0, "fn": 0} for t in TYPES}
    fixtures, errors = [], []
    for path in paths:
        expected = json.loads(path.with_name(f"{path.stem}.expected.json").read_text())
        predicted, run = run_one(path.read_text())
        if run["status"] != "done":
            errors.append({"fixture": path.stem, "error": run["final_message"]})
        matches = match(predicted, expected)
        hit_p = {i for i, _, _ in matches}
        hit_e = {j for _, j, _ in matches}
        for i, p in enumerate(predicted):
            counts[p["type"]]["tp" if i in hit_p else "fp"] += 1
        for j, e in enumerate(expected):
            if j not in hit_e:
                counts[e["type"]]["fn"] += 1
        fixtures.append({
            "fixture": path.stem, "expected": len(expected), "predicted": len(predicted),
            "matched": len(matches), **run,
            "false_positives": [p for i, p in enumerate(predicted) if i not in hit_p],
            "missed": [e for j, e in enumerate(expected) if j not in hit_e],
        })
        reset_db()

    tp = sum(c["tp"] for c in counts.values())
    fp = sum(c["fp"] for c in counts.values())
    fn = sum(c["fn"] for c in counts.values())
    summary = {
        "agent_mode": agent.agent_mode(),
        "soap_mode": settings.soap_mode,
        "model": settings.careloop_model if agent.agent_mode() == "real" else None,
        "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "transcripts": len(paths),
        "recall": ratio(tp, tp + fn),
        "precision": ratio(tp, tp + fp),
        "tp": tp, "fp": fp, "fn": fn,
        "thresholds": {"recall": RECALL_TARGET, "precision": PRECISION_TARGET,
                       "match": MATCH_THRESHOLD},
        "per_type": {t: {**c, "recall": ratio(c["tp"], c["tp"] + c["fn"]),
                         "precision": ratio(c["tp"], c["tp"] + c["fp"])}
                     for t, c in counts.items()},
        "errors": errors,
        "per_fixture": fixtures,
    }
    RESULTS.write_text(json.dumps(summary, indent=2) + "\n")

    print(f"agent={summary['agent_mode']} soap={summary['soap_mode']} "
          f"transcripts={len(paths)} expected={tp + fn} predicted={tp + fp}")
    for f in fixtures:
        print(f"  {f['fixture']:<36} {f['matched']}/{f['expected']} matched, "
              f"{len(f['false_positives'])} extra, {f['questions']} questions, "
              f"{len(f['steps'])} steps, {f['status']}")
    print(f"overall recall {summary['recall']:.2f} precision {summary['precision']:.2f}; "
          f"wrote {RESULTS.name}")
    if errors:
        print(f"FAIL: {len(errors)} run(s) errored: {errors[0]['error']}")
        return 2
    if summary["recall"] < RECALL_TARGET or summary["precision"] < PRECISION_TARGET:
        print(f"FAIL: below targets recall {RECALL_TARGET}, precision {PRECISION_TARGET}")
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
