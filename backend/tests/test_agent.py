"""The visit agent loop and the /visits API, in mock mode with the replayed runs."""

import json
from datetime import date
from types import SimpleNamespace

from sqlalchemy import select

from app.config import settings
from app.models import AgentStep, CarePlan, MessageLog, Reminder, Visit
from app.services import agent
from app.services.agent import Call

TRANSCRIPTS = settings.fixtures_dir / "transcripts"
SINUS = (TRANSCRIPTS / "001_ent_sinusitis.txt").read_text()


def start(client, text=SINUS, patient_id=1, run=True) -> dict:
    """Queue a visit, then open its event stream, which runs the agent to the end."""
    res = client.post("/visits/transcript", json={"patient_id": patient_id, "transcript": text})
    assert res.status_code == 200, res.text
    if run:
        client.get(f"/visits/{res.json()['visit_id']}/events")
    return res.json()


def test_replay_run_builds_draft_plan_with_trace(client, db):
    started = start(client)
    assert started["agent_mode"] == "replay"
    visit = client.get(f"/visits/{started['visit_id']}").json()
    assert visit["status"] == "done"
    assert [s["tool"] for s in visit["steps"]] == [
        "get_soap_draft", "extract_items", "verify_quotes", "check_conflicts", "ask_staff",
        "rewrite_summary", "propose_schedule"]
    assert all(s["status"] in ("ok", "warn") for s in visit["steps"])
    assert visit["soap"]["router"] == "viterbi" and len(visit["lines"]) == 16

    plan = client.get(f"/plans/{started['plan_id']}").json()
    assert plan["status"] == "draft"
    assert plan["visit_id"] == started["visit_id"]
    assert len(plan["items"]) == 5
    for item in plan["items"]:
        assert item["source_quote"] in plan["note_text"]
    assert plan["summary_grade"] <= 6
    assert len(plan["questions"]) == 1 and plan["questions"][0]["answer"] is None


def test_agent_sends_nothing_and_schedules_nothing(client, db):
    start(client)
    assert db.scalars(select(MessageLog).where(MessageLog.direction == "out")).all() == []
    assert db.scalars(select(Reminder)).all() == []


def test_open_question_blocks_approval_until_answered(client, db):
    started = start(client)
    plan = client.get(f"/plans/{started['plan_id']}").json()
    res = client.post(f"/plans/{plan['id']}/approve")
    assert res.status_code == 409 and "question" in res.json()["detail"]

    q = plan["questions"][0]
    answered = client.post(f"/questions/{q['id']}/answer", json={"answer": "6 weeks"}).json()
    assert answered["answered_by"] == "staff-demo"
    res = client.post(f"/plans/{plan['id']}/approve")
    assert res.status_code == 200 and res.json()["status"] == "approved"
    late = client.post(f"/questions/{q['id']}/answer", json={"answer": "8 weeks"})
    assert late.status_code == 409


def test_visit_waits_queued_until_its_stream_opens(client, db):
    started = start(client, run=False)
    assert client.get(f"/visits/{started['visit_id']}").json()["status"] == "queued"
    assert db.get(CarePlan, started["plan_id"]).items == []


def test_only_one_caller_can_claim_a_visit(client, db):
    from app.routers.visits import claim

    started = start(client, run=False)
    assert claim(started["visit_id"]) is True
    assert claim(started["visit_id"]) is False


def test_events_request_runs_the_agent_and_streams_every_step(client, db):
    started = start(client, run=False)
    body = client.get(f"/visits/{started['visit_id']}/events").text
    events = [chunk for chunk in body.strip().split("\n\n") if chunk]
    steps = [json.loads(e.split("data: ", 1)[1]) for e in events if e.startswith("event: step")]
    assert sorted({s["step"] for s in steps}) == list(range(1, 8))
    assert steps[-1]["status"] != "running"
    assert events[-1].startswith("event: done") and '"done"' in events[-1]
    # A second stream on a finished visit replays the steps and does not run again.
    again = client.get(f"/visits/{started['visit_id']}/events").text
    assert again.count("event: done") == 1
    assert len(client.get(f"/visits/{started['visit_id']}").json()["steps"]) == 7


def test_routing_compare_endpoint(client, db):
    started = start(client)
    res = client.get(f"/visits/{started['visit_id']}/routing", params={"router": "greedy"}).json()
    assert res["router"] == "greedy" and len(res["sections"]) == 16
    bad = client.get(f"/visits/{started['visit_id']}/routing", params={"router": "beam"})
    assert bad.status_code == 422


def test_bad_transcript_and_unknown_patient(client, db):
    assert client.post("/visits/transcript",
                       json={"patient_id": 1, "transcript": "hello"}).status_code == 422
    assert client.post("/visits/transcript",
                       json={"patient_id": 999, "transcript": SINUS}).status_code == 404


def test_unknown_transcript_in_mock_mode_ends_in_error(client, db):
    started = start(client, text="Doctor: Take aspirin daily.\nPatient: Okay.")
    visit = client.get(f"/visits/{started['visit_id']}").json()
    assert visit["status"] == "error" and "mock mode" in visit["final_message"]
    assert db.get(CarePlan, started["plan_id"]).status == "draft"


def test_every_fixture_replays_to_its_expected_items(client, db):
    for path in sorted(TRANSCRIPTS.glob("*.txt")):
        expected = json.loads(path.with_suffix("").with_suffix(".expected.json").read_text())
        started = start(client, text=path.read_text())
        plan = client.get(f"/plans/{started['plan_id']}").json()
        assert sorted(i["description"] for i in plan["items"]) == sorted(
            e["description"] for e in expected), path.name


class ScriptedPlanner:
    """Stands in for Claude: returns the given batches of calls, then stops."""

    def __init__(self, batches, final="done"):
        self.batches, self.final_text, self.results = list(batches), final, []

    def next_calls(self):
        return self.batches.pop(0) if self.batches else None

    def give_results(self, results):
        self.results.append(results)


def _visit(client, db) -> Visit:
    started = start(client)
    visit = db.get(Visit, started["visit_id"])
    # Clear the replayed run so each test drives the loop itself on a fresh plan.
    for s in list(visit.steps):
        db.delete(s)
    plan = db.get(CarePlan, visit.plan_id)
    plan.items.clear()
    plan.summary_text = None
    db.commit()
    return visit


ITEM = {"type": "test", "description": "CT sinus", "due_in_days": 14, "frequency": None,
        "source_quote": "CT scan of your sinuses without contrast", "source_line": 9}


def test_loop_stops_at_step_cap(client, db, monkeypatch):
    monkeypatch.setattr(settings, "agent_max_steps", 3)
    visit = _visit(client, db)
    planner = ScriptedPlanner([[Call(str(i), "check_conflicts", {})] for i in range(10)])
    visit = agent.run_agent(db, visit, planner)
    assert visit.status == "done" and visit.final_message.startswith("Stopped at the 3-step cap")
    assert len(db.scalars(select(AgentStep).where(AgentStep.visit_id == visit.id)).all()) == 3


def test_quotes_are_verified_even_if_agent_skips_it(client, db):
    visit = _visit(client, db)
    fake = {**ITEM, "description": "invented", "source_quote": "Take amoxicillin."}
    planner = ScriptedPlanner([[Call("1", "extract_items", {"items": [ITEM, fake]})]])
    agent.run_agent(db, visit, planner)
    steps = db.scalars(select(AgentStep).where(AgentStep.visit_id == visit.id)).all()
    assert [s.tool for s in steps] == ["extract_items", "verify_quotes"]
    assert steps[-1].input_summary == "enforced before saving the draft"
    plan = db.get(CarePlan, visit.plan_id)
    assert [i.description for i in plan.items] == ["CT sinus"] and plan.status == "draft"


def test_parallel_calls_each_get_a_result(client, db):
    visit = _visit(client, db)
    planner = ScriptedPlanner([[Call("a", "extract_items", {"items": [ITEM]}),
                                Call("b", "verify_quotes", {})]])
    agent.run_agent(db, visit, planner)
    assert [c.id for c, _ in planner.results[0]] == ["a", "b"]


def _block(**kw):
    return SimpleNamespace(**kw)


def test_claude_planner_round_trip(client, db):
    """The real-mode planner with a fake Messages API: tool calls, results, then final text."""
    visit = _visit(client, db)
    requests = []
    replies = [
        [_block(type="thinking", thinking="..."),
         _block(type="tool_use", id="t1", name="extract_items", input={"items": [ITEM]})],
        [_block(type="tool_use", id="t2", name="verify_quotes", input={})],
        [_block(type="text", text="Drafted 1 item.")],
    ]

    def fake_create(**kwargs):
        requests.append(json.loads(json.dumps(kwargs["messages"], default=vars)))
        return SimpleNamespace(content=replies.pop(0), stop_reason="tool_use")

    ctx = agent.AgentContext(lines=agent.parse_transcript(visit.transcript),
                             visit_day=date(2026, 11, 5))
    planner = agent.ClaudePlanner(ctx, client_create=fake_create)
    visit = agent.run_agent(db, visit, planner)
    assert visit.status == "done" and visit.final_message == "Drafted 1 item."
    assert "[9] Doctor: I am ordering a CT scan" in requests[0][0]["content"]
    tool_result = requests[1][-1]["content"][0]
    assert tool_result["tool_use_id"] == "t1" and tool_result["is_error"] is False
    assert len(db.get(CarePlan, visit.plan_id).items) == 1
