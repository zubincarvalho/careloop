"""Reply triage: warning signs always alert staff, answers come only from the approved plan."""

from datetime import date

import pytest

from app.models import Item
from app.services import chatbot, triage
from tests.test_patient import approved_plan
from tests.test_sms import sms, thread


@pytest.mark.parametrize("text", [
    "I have a fever", "My vision is blurry", "worst headache ever", "There is bleeding",
    "I feel dizzy", "I can't drink anything",
])
def test_warning_words_win_before_any_model(text, monkeypatch):
    monkeypatch.setattr(triage.llm, "mode", lambda: "real")
    monkeypatch.setattr(triage, "_claude_category", lambda t: pytest.fail("model was called"))
    result = triage.classify(text)
    assert result.category == "warning_sign" and result.source == "rules" and result.matched


@pytest.mark.parametrize("text,category", [
    ("When is my CT due?", "question"),
    ("I need to reschedule my visit", "reschedule"),
    ("I booked the scan", "done"),
    ("ok thanks", "other"),
])
def test_rule_categories(text, category):
    assert triage.classify(text).category == category


def test_real_mode_uses_claude_and_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(triage.llm, "mode", lambda: "real")
    monkeypatch.setattr(triage, "_claude_category", lambda t: "reschedule")
    assert triage.classify("can we talk").category == "reschedule"

    def boom(t):
        raise RuntimeError("down")

    monkeypatch.setattr(triage, "_claude_category", boom)
    result = triage.classify("When is my CT due?")
    assert result.category == "question" and result.source == "rules"


def _items():
    return [
        Item(id=1, type="test", description="CT sinus without contrast",
             due_date=date(2026, 11, 19)),
        Item(id=2, type="medication", description="fluticasone 2 sprays", frequency="twice daily"),
        Item(id=3, type="warning_sign", description="fever over 102"),
    ]


def test_matches_questions_to_a_plan_item_only_when_sure():
    items = _items()
    assert chatbot.match_item("When is my CT due?", items).id == 1
    assert chatbot.match_item("How often do I use the fluticasone?", items).id == 2
    assert chatbot.match_item("Can I get the CT somewhere else?", items) is None
    assert chatbot.match_item("When should I worry about fever?", items) is None
    assert chatbot.match_item("When is my MRI?", items) is None


def test_plan_text_uses_only_plan_fields():
    items = _items()
    assert triage.plan_text(items[0]) == "CT sinus without contrast, due Nov 19"
    assert triage.plan_text(items[1]) == "fluticasone 2 sprays, twice daily"


def test_fever_text_raises_red_alert_with_no_advice(client, db):
    approved_plan(client)
    sms(client, "I have a fever")
    msgs = thread(client)
    assert msgs[-2]["body"] == "I have a fever"
    assert msgs[-1]["body"] == triage.WARNING_REPLY.format(clinic="Sample ENT Clinic")
    row = next(r for r in client.get("/dashboard").json()["rows"] if r["patient"]["id"] == 1)
    assert row["needs_reply"] is True
    assert row["alerts"][0]["message"] == "I have a fever"
    assert "fever" in row["alerts"][0]["detail"]
    alert_id = row["alerts"][0]["id"]
    assert client.post(f"/alerts/{alert_id}/resolve").json()["resolved"] is True
    assert client.get("/dashboard").json()["totals"]["alerts"] == 0


def test_answerable_question_gets_plan_text_and_no_flag(client, db):
    approved_plan(client)
    sms(client, "When is my CT due?")
    reply = thread(client)[-1]["body"]
    assert reply.startswith("From your care plan: CT") and "due Nov" in reply
    assert thread(client)[-1]["author"] == "bot_rules"
    assert client.get("/dashboard").json()["totals"]["replies_needing_staff"] == 0


def test_reschedule_is_flagged_with_template(client, db):
    approved_plan(client)
    sms(client, "I need to reschedule my visit")
    assert thread(client)[-1]["body"] == triage.RESCHEDULE_REPLY
    assert client.get("/dashboard").json()["totals"]["replies_needing_staff"] == 1


def test_no_reply_without_an_approved_plan(client, db):
    sms(client, "I have a fever")  # Maria has no approved plan yet
    assert [m["direction"] for m in thread(client)] == ["in"]
    assert client.get("/dashboard").json()["totals"]["alerts"] == 1
