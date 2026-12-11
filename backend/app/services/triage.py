"""Reply triage: how serious a patient's text is, and what kind of text it is.

Three levels of seriousness, checked in this order:
1. Emergency: a fixed list of warning-sign words, matched by code before any model sees the
   text. Fixed "call 911 or go to the ER" reply and a red staff alert.
2. Needs a visit: a fixed list of words like "worse" or "infected", matched by code, or
   Claude's call in real mode. Fixed "call the office to schedule" reply and an amber alert.
3. Routine: done, reschedule, or a question or other text for the chatbot.
Claude can raise a text to needs_visit but can never lower what the word lists found.
"""

import logging
import re
from dataclasses import dataclass

from app.models import Item
from app.services import llm

log = logging.getLogger(__name__)

CATEGORIES = ("done", "question", "reschedule", "needs_visit", "warning_sign", "other")

# Matched as whole words or phrases, case-insensitive.
WARNING_TERMS = (
    "fever", "vision", "headache", "bleeding", "chest pain", "short of breath",
    "can't breathe", "cannot breathe", "trouble breathing", "faint", "fainted", "passed out",
    "dizzy", "dizziness", "can't drink", "cannot drink", "unable to drink", "drainage",
    "hearing loss", "swelling", "severe", "emergency",
)
# Not an emergency, but a clinician should see the patient. Whole words, case-insensitive.
NEEDS_VISIT_TERMS = (
    "worse", "getting worse", "not better", "not getting better", "not improving",
    "infection", "infected", "pus", "rash", "redness", "hurts more", "more pain",
    "throwing up", "vomit", "vomiting", "new symptom", "came back",
)
_DONE = re.compile(r"\b(done|finished|booked|completed|did it|took it|scheduled it)\b", re.I)
_RESCHEDULE = re.compile(
    r"\b(reschedule|cancel|can't make it|cannot make it|move my|change my|another time)\b", re.I
)
_QUESTION_START = re.compile(
    r"^(how|when|what|where|why|which|can|could|should|do|does|is|are|will)\b", re.I
)
_STOP = {
    "when", "how", "often", "many", "much", "long", "what", "time", "day", "due", "is", "my",
    "the", "i", "do", "should", "take", "a", "an", "to", "for", "of", "and", "it", "me", "get",
    "need", "supposed", "be", "am", "you", "can", "allowed", "ok", "okay", "still", "have",
    "will", "are", "this", "that", "with", "so", "if", "there", "any", "in", "on", "go",
}

WARNING_REPLY = (
    "If this is an emergency, call 911 or go to the nearest emergency room. "
    "Someone from {clinic} will also call you soon."
)
NEEDS_VISIT_REPLY = (
    "Thanks for telling us. This sounds like something your care team should check. "
    "Please call {clinic} at {phone} to schedule an appointment. "
    "You can also keep texting us here with questions."
)
RESCHEDULE_REPLY = (
    "Thanks. We passed your request to reschedule to the front desk, and they will call you."
)


@dataclass
class Triage:
    category: str
    source: str  # rules | claude
    matched: list[str]  # warning terms found, if any


def warning_terms(text: str) -> list[str]:
    low = text.lower().replace("’", "'")
    return [t for t in WARNING_TERMS if re.search(rf"\b{re.escape(t)}\b", low)]


def needs_visit_terms(text: str) -> list[str]:
    low = text.lower().replace("’", "'")
    found = [t for t in NEEDS_VISIT_TERMS if re.search(rf"\b{re.escape(t)}\b", low)]
    # "getting worse" already says "worse"; keep only the longest phrase.
    return [t for t in found if not any(t != o and t in o for o in found)]


def rule_category(text: str) -> str:
    if _RESCHEDULE.search(text):
        return "reschedule"
    if text.strip().endswith("?") or _QUESTION_START.search(text.strip()):
        return "question"
    if _DONE.search(text):
        return "done"
    return "other"


def _claude_category(text: str) -> str:
    tool = {
        "name": "record_triage",
        "description": "Record the category of the patient's text message.",
        "input_schema": {
            "type": "object",
            "properties": {"category": {"type": "string", "enum": list(CATEGORIES)}},
            "required": ["category"],
            "additionalProperties": False,
        },
    }
    response = llm.create_message(
        system=(
            "You sort text messages from patients to their clinic. Categories: done means "
            "they finished or booked a task; question means they ask something; reschedule "
            "means they want to move or cancel an appointment; needs_visit means a symptom "
            "or problem a clinician should look at soon but that is not an emergency; "
            "warning_sign means a symptom that could be an emergency; other is anything "
            "else. When unsure between question and needs_visit, pick needs_visit. "
            "Never answer the message."
        ),
        tools=[tool],
        messages=[{"role": "user", "content": f"<message>{text}</message>"}],
    )
    call = next((b for b in response.content if b.type == "tool_use"), None)
    category = call.input.get("category") if call else None
    if category not in CATEGORIES:
        raise llm.LLMError(f"triage returned {category!r}")
    return category


def classify(text: str) -> Triage:
    """Warning-sign words always win and are checked first, without a model."""
    matched = warning_terms(text)
    if matched:
        return Triage("warning_sign", "rules", matched)
    visit = needs_visit_terms(text)
    if visit and not _RESCHEDULE.search(text):
        return Triage("needs_visit", "rules", visit)
    if llm.mode() == "real":
        try:
            return Triage(_claude_category(text), "claude", [])
        except Exception as e:  # noqa: BLE001 - fall back to rules, never drop a message
            log.warning("triage model failed, using rules: %s", e)
    return Triage(rule_category(text), "rules", [])


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP and len(w) > 1}


def plan_text(item: Item) -> str:
    """The item as the approved plan states it: description, frequency, due date."""
    parts = [item.description]
    if item.frequency and item.frequency.lower() not in item.description.lower():
        parts.append(item.frequency)
    if item.due_date and item.type != "medication":
        word = {"procedure": "on", "instruction": "until"}.get(item.type, "due")
        parts.append(f"{word} {item.due_date:%b} {item.due_date.day}")
    return ", ".join(parts)
