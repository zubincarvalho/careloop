"""Reply triage: sort a patient's text into done, question, reschedule, warning_sign or other.

Warning signs are found by a fixed word list first, before any model sees the text, and
always raise a staff alert with no medical advice. In real mode Claude sorts the rest; in
mock mode, or if the call fails, simple rules do. Replies are fixed templates filled only
with text from the approved plan.
"""

import logging
import re
from dataclasses import dataclass

from rapidfuzz import fuzz

from app.models import Item
from app.services import llm

log = logging.getLogger(__name__)

CATEGORIES = ("done", "question", "reschedule", "warning_sign", "other")

# Matched as whole words or phrases, case-insensitive.
WARNING_TERMS = (
    "fever", "vision", "headache", "bleeding", "chest pain", "short of breath",
    "can't breathe", "cannot breathe", "trouble breathing", "faint", "fainted", "passed out",
    "dizzy", "dizziness", "can't drink", "cannot drink", "unable to drink", "drainage",
    "hearing loss", "swelling", "severe", "emergency",
)
_DONE = re.compile(r"\b(done|finished|booked|completed|did it|took it|scheduled it)\b", re.I)
_RESCHEDULE = re.compile(
    r"\b(reschedule|cancel|can't make it|cannot make it|move my|change my|another time)\b", re.I
)
_QUESTION_START = re.compile(
    r"^(how|when|what|where|why|which|can|could|should|do|does|is|are|will)\b", re.I
)
# Only questions about timing or amount can be answered from the plan text.
_ANSWERABLE = re.compile(
    r"\b(when|how often|how many|how much|how long|what time|what day|due)\b", re.I
)
_STOP = {
    "when", "how", "often", "many", "much", "long", "what", "time", "day", "due", "is", "my",
    "the", "i", "do", "should", "take", "a", "an", "to", "for", "of", "and", "it", "me", "get",
    "need", "supposed", "be", "am", "you",
}

WARNING_REPLY = (
    "Thanks for telling us. Someone from {clinic} will call you soon. "
    "If this is an emergency, call 911."
)
FORWARD_REPLY = (
    "Thanks for your question. We passed it to your care team, and someone will call you."
)
RESCHEDULE_REPLY = (
    "Thanks. We passed your request to reschedule to the front desk, and they will call you."
)
ANSWER_REPLY = "From your care plan: {plan_text}. For anything else, call {clinic_phone}."


@dataclass
class Triage:
    category: str
    source: str  # rules | claude
    matched: list[str]  # warning terms found, if any


def warning_terms(text: str) -> list[str]:
    low = text.lower().replace("’", "'")
    return [t for t in WARNING_TERMS if re.search(rf"\b{re.escape(t)}\b", low)]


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
            "means they want to move or cancel an appointment; warning_sign means a symptom "
            "that could be serious; other is anything else. Never answer the message."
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
        parts.append(f"due {item.due_date:%b} {item.due_date.day}")
    return ", ".join(parts)


def answer_item(text: str, items: list[Item]) -> Item | None:
    """The approved item a timing question is about, or None when unsure."""
    if not _ANSWERABLE.search(text):
        return None
    asked = _words(text)
    best, best_key = None, (0, 0.0)
    for item in items:
        if item.type == "warning_sign":
            continue
        overlap = len(asked & _words(item.description))
        key = (overlap, fuzz.token_set_ratio(text.lower(), item.description.lower()))
        if overlap and key > best_key:
            best, best_key = item, key
    return best
