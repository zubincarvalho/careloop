from datetime import date, datetime

from app.config import settings
from app.services import agent_tools as t
from app.services.transcript import parse_transcript

SINUS = (settings.fixtures_dir / "transcripts" / "001_ent_sinusitis.txt").read_text()
CONFLICT = (settings.fixtures_dir / "transcripts" / "005_edge_conflicting_instructions.txt")
NOW = datetime(2026, 11, 5, 9, 0)


def ctx(text=SINUS):
    return t.AgentContext(lines=parse_transcript(text), visit_day=date(2026, 11, 5))


def item(**kw):
    base = {"type": "medication", "description": "fluticasone twice daily", "due_in_days": 0,
            "frequency": "twice daily", "source_quote": "Start fluticasone", "source_line": 6}
    return {**base, **kw}


def test_get_soap_draft_stores_routing():
    c = ctx()
    r = t.get_soap_draft(c)
    assert r.status == "ok"
    assert len(r.content["lines"]) == len(c.lines)
    assert c.soap["source"] == "mock"


def test_extract_items_validates_and_replaces():
    c = ctx()
    r = t.extract_items(c, [item(), {"type": "bogus"}])
    assert len(c.items) == 1 and r.status == "warn" and "invalid" in r.content
    t.extract_items(c, [item(description="saline rinse")])
    assert [i.description for i in c.items] == ["saline rinse"]
    assert c.verified is False


def test_verify_quotes_drops_paraphrases_and_fixes_line_numbers():
    c = ctx()
    t.extract_items(c, [
        item(source_line=0),  # right quote, wrong line
        item(description="made up", source_quote="Take amoxicillin for ten days."),
    ])
    r = t.verify_quotes(c)
    assert [i.description for i in c.items] == ["fluticasone twice daily"]
    assert c.items[0].source_line == 6
    assert r.content["dropped"] == ["made up"] and r.status == "warn" and c.verified


def test_check_conflicts_flags_missing_date_and_frequency():
    c = ctx()
    t.extract_items(c, [
        item(frequency=None),
        item(type="follow_up", description="return visit", due_in_days=None, frequency=None,
             source_quote="Come back after the scan", source_line=11),
    ])
    issues = t.check_conflicts(c).content["issues"]
    assert any("no frequency" in i for i in issues)
    assert any("no due date" in i for i in issues)


def test_check_conflicts_flags_start_then_stop_and_duplicates():
    c = ctx(CONFLICT.read_text())
    t.extract_items(c, [
        item(description="loratadine 10 mg daily", frequency="daily"),
        item(description="loratadine 10 mg at night", frequency="nightly"),
        item(description="stop ibuprofen", frequency=None),
    ])
    issues = t.check_conflicts(c).content["issues"]
    want = "cetirizine is started on line 3 and stopped on line 5"
    assert any(i.startswith(want) for i in issues)
    assert any("both loratadine" in i for i in issues)
    assert not any("ibuprofen" in i for i in issues)  # a stop item is not a missing frequency


def test_check_conflicts_flags_plan_starting_a_stopped_drug():
    c = ctx(CONFLICT.read_text())
    t.extract_items(c, [item(description="ibuprofen as needed", frequency="as needed")])
    assert any("doctor said to stop it" in i for i in t.check_conflicts(c).content["issues"])


def test_score_readability():
    assert t.score_readability(ctx(), "Take one pill a day.").content["ok"] is True
    hard = ("Pharmacological intervention necessitates meticulous adherence to "
            "individualized administration schedules.")
    assert t.score_readability(ctx(), hard).status == "warn"


def test_rewrite_summary_uses_items_only_and_stops_at_three_tries(monkeypatch):
    c = ctx()
    t.extract_items(c, [item()])
    seen = []

    def hard_summary(items, feedback=None):
        seen.append((items, feedback))
        return "Pharmacological intervention necessitates meticulous individualized adherence."

    monkeypatch.setattr(t.llm, "summarize", hard_summary)
    monkeypatch.setattr(t.llm, "mode", lambda: "real")
    r = t.rewrite_summary(c)
    assert len(seen) == t.MAX_SUMMARY_TRIES and r.content["tries"] == 3 and r.status == "warn"
    assert seen[1][1] and "grade" in seen[1][1]
    assert all("source_quote" not in i.model_dump() for i in seen[0][0])


def test_rewrite_summary_in_mock_mode_meets_target():
    c = ctx()
    t.extract_items(c, [item()])
    r = t.rewrite_summary(c)
    assert r.status == "ok" and c.summary_grade <= 6 and c.summary_text


def test_rewrite_summary_needs_items():
    assert t.rewrite_summary(ctx()).status == "error"


def test_propose_schedule_is_templated_preview():
    c = ctx()
    t.extract_items(c, [item(), item(type="test", description="CT sinus", due_in_days=14,
                                     frequency=None, source_quote="CT scan", source_line=9)])
    r = t.propose_schedule(c, NOW)
    assert r.content["reminders"] == 7 + 2
    assert any(f.endswith("Time to schedule your CT sinus. Reply DONE once it is booked.")
               for f in r.content["first"])


def test_ask_staff_records_question():
    c = ctx()
    t.extract_items(c, [item()])
    r = t.ask_staff(c, "When is the follow-up?", item_index=0)
    assert c.questions == [{"question": "When is the follow-up?",
                            "item_description": "fluticasone twice daily"}]
    assert r.status == "ok"
    assert t.ask_staff(c, "  ").status == "error"


def test_run_tool_handles_unknown_and_errors():
    assert t.run_tool(ctx(), "send_sms", {}, NOW).status == "error"
    bad = ctx("Doctor: Not a fixture.")
    assert t.run_tool(bad, "get_soap_draft", {}, NOW).status == "error"


def test_schemas_cover_every_tool():
    assert set(t.TOOL_NAMES) == {
        "get_soap_draft", "extract_items", "verify_quotes", "check_conflicts",
        "score_readability", "rewrite_summary", "propose_schedule", "ask_staff"}
