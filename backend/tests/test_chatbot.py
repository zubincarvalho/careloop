"""SMS chatbot: answers only from the approved plan, and serious texts never reach it."""

from datetime import date, datetime

import pytest

from app.models import Item
from app.services import chatbot, triage
from app.services.reminders import preview_schedule
from tests.test_patient import approved_plan
from tests.test_sms import sms, thread


def _items():
    return [
        Item(id=1, type="test", description="CT sinus without contrast",
             due_date=date(2026, 11, 19)),
        Item(id=2, type="medication", description="fluticasone 2 sprays each nostril",
             frequency="twice daily"),
        Item(id=3, type="warning_sign", description="fever over 102 or vision changes"),
        Item(id=4, type="instruction", description="no swimming for 1 week",
             due_date=date(2026, 11, 12)),
        Item(id=5, type="procedure", description="septoplasty", due_date=date(2026, 12, 3)),
    ]


# ---------- grounding check ----------

def test_grounded_reply_that_restates_the_item_passes():
    items = _items()
    assert chatbot.check_grounded("Use fluticasone 2 sprays each nostril twice daily.",
                                  [items[1]]) is None
    assert chatbot.check_grounded("Your septoplasty is on Dec 3.", [items[4]]) is None


@pytest.mark.parametrize("reply,reason", [
    ("Use fluticasone 4 sprays twice daily.", "number 4"),
    ("You can double the fluticasone if it is bad.", "'double'"),
    ("Take ibuprofen with the fluticasone sprays.", "ibuprofen"),
    ("It is normal to feel stuffy on fluticasone.", "'normal'"),
    ("Your CT is due in January.", "month jan"),
    ("x" * 400, "length"),
])
def test_ungrounded_replies_are_rejected(reply, reason):
    assert reason in chatbot.check_grounded(reply, [_items()[1], _items()[0]])


def test_a_reply_must_cite_an_item():
    assert chatbot.check_grounded("Your CT is due Nov 19.", []) == "reply cites no plan item"


# ---------- rules bot ----------

@pytest.mark.parametrize("text,expected", [
    ("Can I go swimming?", "From your care plan: no swimming for 1 week, until Nov 12."),
    ("When is my septoplasty?", "From your care plan: septoplasty, on Dec 3."),
    ("what should I watch for", "From your care plan, call us or go to the ER for: "
                                "fever over 102 or vision changes."),
    ("thank you!", chatbot.THANKS_REPLY),
])
def test_rules_bot_quotes_the_plan(text, expected):
    reply = chatbot.rules_reply(text, _items())
    assert reply.found and reply.text == expected


def test_rules_bot_does_not_guess():
    for text in ("Can I get the CT somewhere else?", "Can I take Tylenol?", "hello?"):
        assert chatbot.rules_reply(text, _items()).found is False


# ---------- real mode with a fake Claude ----------

def _real(monkeypatch, bot):
    monkeypatch.setattr(chatbot.llm, "mode", lambda: "real")
    monkeypatch.setattr(chatbot, "claude_reply", lambda text, items, history: bot)


def test_real_mode_sends_a_grounded_claude_reply(monkeypatch):
    bot = chatbot.BotReply("Use fluticasone 2 sprays each nostril, twice daily.", True, [2],
                           "claude")
    _real(monkeypatch, bot)
    assert chatbot.answer("how do I use the spray", _items(), []).source == "claude"


def test_real_mode_rejects_ungrounded_claude_reply_and_quotes_the_plan(monkeypatch):
    bot = chatbot.BotReply("Use 4 sprays, it is safe.", True, [2], "claude")
    _real(monkeypatch, bot)
    reply = chatbot.answer("How often do I use the fluticasone?", _items(), [])
    assert reply.source == "rules" and "rejected" in reply.note
    assert reply.text == "From your care plan: fluticasone 2 sprays each nostril, twice daily."


def test_real_mode_not_found_gets_the_template(monkeypatch):
    _real(monkeypatch, chatbot.BotReply("", False, [], "claude"))
    reply = chatbot.answer("Can I fly next week?", _items(), [])
    assert not reply.found and reply.text == chatbot.not_found().text


def test_real_mode_model_failure_falls_back_to_rules(monkeypatch):
    monkeypatch.setattr(chatbot.llm, "mode", lambda: "real")

    def boom(*a):
        raise RuntimeError("no credits")

    monkeypatch.setattr(chatbot, "claude_reply", boom)
    assert chatbot.answer("When is my CT due?", _items(), []).source == "rules"


# ---------- severity levels ----------

@pytest.mark.parametrize("text", [
    "my ear is getting worse", "I think it's infected", "there's a rash now", "I keep vomiting",
])
def test_needs_visit_words_are_matched_by_code(text, monkeypatch):
    monkeypatch.setattr(triage.llm, "mode", lambda: "real")
    monkeypatch.setattr(triage, "_claude_category", lambda t: "question")  # cannot lower it
    assert triage.classify(text).category == "needs_visit"


def test_warning_words_outrank_needs_visit():
    assert triage.classify("fever and it is getting worse").category == "warning_sign"


def test_needs_visit_text_gets_call_to_schedule_and_amber_alert(client, db):
    approved_plan(client)
    sms(client, "My nose is getting worse")
    reply = thread(client)[-1]
    assert reply["body"].startswith("Thanks for telling us.") and "(555) 010-0100" in reply["body"]
    assert reply["author"] == "template"
    row = next(r for r in client.get("/dashboard").json()["rows"] if r["patient"]["id"] == 1)
    assert row["alerts"][0]["kind"] == "needs_visit"
    assert row["alerts"][0]["message"] == "My nose is getting worse"


def test_patient_can_keep_texting_the_bot_after_an_escalation(client, db):
    approved_plan(client)
    sms(client, "My nose is getting worse")
    sms(client, "When is my CT due?")
    assert thread(client)[-1]["body"].startswith("From your care plan: CT")


def test_bot_never_replies_without_an_approved_plan(client, db):
    sms(client, "When is my CT due?")  # Maria has no approved plan yet
    assert [m["direction"] for m in thread(client)] == ["in"]


# ---------- new item types ----------

def test_procedure_and_instruction_reminders_are_fixed_templates():
    approved = datetime(2026, 11, 5, 10, 0)
    rows = preview_schedule([_items()[3], _items()[4]], approved)
    assert [(r[0].date().isoformat(), r[1]) for r in rows] == [
        ("2026-11-06", "Reminder from your care team: no swimming for 1 week. "
                       "Text us here if you have questions."),
        ("2026-11-11", "Reminder from your care team: no swimming for 1 week. "
                       "Text us here if you have questions."),
        ("2026-11-26", "Reminder from your care team: your septoplasty is on Dec 3. "
                       "Text us here if you have questions."),
        ("2026-12-02", "Reminder from your care team: your septoplasty is on Dec 3. "
                       "Text us here if you have questions."),
    ]


def test_patient_view_lists_procedures_and_instructions_but_they_are_not_tasks(client, db):
    plan, _ = approved_plan(client)
    from app.models import CarePlan

    row = db.get(CarePlan, plan["id"])
    row.items.append(Item(type="instruction", description="no swimming for 1 week"))
    row.items.append(Item(type="procedure", description="septoplasty", due_date=date(2026, 12, 3)))
    db.commit()
    body = client.get(f"/p/{row.patient_token}").json()
    assert body["instructions"] == ["no swimming for 1 week"]
    assert [p["description"] for p in body["procedures"]] == ["septoplasty"]
    assert all(t["type"] not in ("instruction", "procedure") for t in body["tasks"])
    rule = next(i for i in row.items if i.type == "instruction")
    assert client.post(f"/p/{row.patient_token}/items/{rule.id}/done").status_code == 404


def test_medicine_that_starts_after_surgery_is_reminded_from_that_day():
    approved = datetime(2026, 11, 5, 10, 0)
    later = Item(id=6, type="medication", description="saline spray four times a day",
                 frequency="four times a day", due_date=date(2026, 11, 26))
    stop = Item(id=7, type="medication", description="stop aspirin 7 days before surgery",
                due_date=date(2026, 11, 19))
    days = [r[0].date().isoformat() for r in preview_schedule([later], approved)]
    assert days[0] == "2026-11-26" and len(days) == 7
    assert preview_schedule([stop], approved) == [(
        datetime(2026, 11, 19, 9, 0),
        "Reminder from your care team: stop aspirin 7 days before surgery. "
        "Text us here if you have questions.",
    )]
