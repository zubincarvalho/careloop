"""SMS chatbot for routine patient texts. It answers only from the patient's approved plan.

In real mode Claude words the reply, then code checks it against the plan items it cites
before anything is sent: numbers, months and drug-like words must come from those items,
and words that change treatment are refused unless the plan says them. A reply that fails
the check falls back to the rules bot, which quotes the plan text directly. A question the
plan does not answer gets a fixed template and is flagged for staff. Mock mode uses only the
rules bot. Serious messages never reach this module: triage sends them a fixed template.
"""

import logging
import re
from dataclasses import dataclass, field

from rapidfuzz import fuzz

from app.config import settings
from app.models import Item, MessageLog
from app.services import llm, triage

log = logging.getLogger(__name__)

MAX_CHARS = 320
HISTORY = 6  # earlier messages Claude sees for context

THANKS_REPLY = "You're welcome. Text us here anytime with questions about your care plan."
PLAN_REPLY = "From your care plan: {plan_text}."
SIGNS_REPLY = "From your care plan, call us or go to the ER for: {signs}."
NOT_IN_PLAN_REPLY = (
    "I don't see that in your care plan, so I passed your question to your care team. "
    "For a faster answer, call {clinic} at {phone}."
)

_THANKS = re.compile(
    r"^\s*(thanks|thank you|thx|ok|okay|got it|great|sounds good|perfect)\b[\s.!a-z]{0,12}$", re.I
)
_SIGNS = re.compile(
    r"\b(watch for|warning signs?|when should i (call|worry)|what symptoms)\b", re.I
)
# Questions the rules bot may answer with a plan item: timing, amount, how-to, may-I.
_ASKS = re.compile(
    r"\b(when|how often|how many|how much|how long|what time|what day|due|how do i|what do i|"
    r"what should i|remind me|can i|am i allowed|is it ok(ay)?|should i)\b",
    re.I,
)
_MAY_I = re.compile(r"\b(can i|am i allowed|is it ok(ay)?|should i)\b", re.I)
# Words that change treatment. A reply may use one only if a cited item already does.
ADVICE_WORDS = (
    "increase", "decrease", "double", "extra", "instead", "skip", "stop", "start", "switch",
    "more", "less", "safe", "fine", "normal", "diagnos",
)
_DRUG_LIKE = re.compile(
    r"\b[a-z]+(?:fen|phen|cillin|mycin|azole|statin|pril|sartan|olol|pine|done|zone|ide|"
    r"ine|in|ol|one)\b"
)
_MONTHS = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b", re.I)
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass
class BotReply:
    text: str
    found: bool  # answered from the plan
    item_ids: list[int] = field(default_factory=list)
    source: str = "rules"  # claude | rules
    note: str = ""  # why a Claude reply was not used, for logs and tests


def not_found() -> BotReply:
    text = NOT_IN_PLAN_REPLY.format(clinic=settings.clinic_name,
                                    phone=_phone(settings.clinic_phone))
    return BotReply(text, found=False)


def _phone(e164: str) -> str:
    d = e164[-10:]
    return f"({d[:3]}) {d[3:6]}-{d[6:]}"


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


# Time words say nothing about which item a question is about.
_TIME_WORDS = {
    "week", "day", "month", "year", "hour", "minute", "next", "last", "today", "tomorrow",
    "tonight", "night", "morning", "now", "soon", "later", "1", "2", "3",
}


def _words(text: str) -> set[str]:
    return {_stem(w) for w in triage._words(text)} - _TIME_WORDS


def match_item(text: str, items: list[Item]) -> Item | None:
    """The approved item a question is about, by shared words, or None when unsure."""
    if not _ASKS.search(text):
        return None
    asked = _words(text)
    may_i = bool(_MAY_I.search(text))
    best, best_key = None, (0, 0.0)
    for item in items:
        if item.type == "warning_sign":
            continue
        # "Can I swim?" is about a rule, not about when a test is due.
        if may_i and item.type != "instruction":
            continue
        overlap = len(asked & _words(item.description))
        key = (overlap, fuzz.token_set_ratio(text.lower(), item.description.lower()))
        if overlap and key > best_key:
            best, best_key = item, key
    return best


def rules_reply(text: str, items: list[Item]) -> BotReply:
    """No model: thanks, warning signs, or one plan item quoted as the plan states it."""
    if _THANKS.match(text):
        return BotReply(THANKS_REPLY, found=True)
    signs = [i for i in items if i.type == "warning_sign"]
    if signs and _SIGNS.search(text):
        joined = "; ".join(s.description for s in signs)
        return BotReply(SIGNS_REPLY.format(signs=joined), True, [s.id for s in signs])
    item = match_item(text, items)
    if item is None:
        return not_found()
    return BotReply(PLAN_REPLY.format(plan_text=triage.plan_text(item)), True, [item.id])


def check_grounded(reply: str, cited: list[Item]) -> str | None:
    """None if the reply only restates the cited items, else the reason it does not."""
    if not reply.strip() or len(reply) > MAX_CHARS:
        return f"reply length {len(reply)} outside 1 to {MAX_CHARS}"
    if not cited:
        return "reply cites no plan item"
    source = " ".join(triage.plan_text(i) for i in cited).lower()
    low = reply.lower()
    for number in _NUMBER.findall(low):
        if number not in source:
            return f"number {number} is not in the cited items"
    for month in _MONTHS.findall(low):
        if month not in source:
            return f"month {month} is not in the cited items"
    for word in ADVICE_WORDS:
        if re.search(rf"\b{word}", low) and not re.search(rf"\b{word}", source):
            return f"'{word}' is not in the cited items"
    for word in _DRUG_LIKE.findall(low):
        if len(word) >= 7 and word not in source and word not in _COMMON:
            return f"'{word}' looks like a drug name that is not in the cited items"
    if fuzz.token_set_ratio(low, source) < 50:
        return "reply does not restate the cited items"
    return None


# Everyday words the drug-name pattern would otherwise catch.
_COMMON = {
    "routine", "medicine", "medicines", "machine", "morning", "evening", "nothing", "everything",
    "anything", "something", "between", "within", "remember", "question", "questions", "office",
    "someone", "continue", "outside", "include", "decide", "provide", "before", "online",
    "message", "telephone", "everyone", "anyone", "headline", "deadline", "guideline", "upcoming",
    "planned", "regimen", "bedtime", "mealtime", "doctor", "protein", "contain", "explain",
}


def _history(messages: list[MessageLog]) -> str:
    rows = messages[-HISTORY:]
    return "\n".join(
        f"{'patient' if m.direction == 'in' else 'clinic'}: {m.body}" for m in rows
    )


def claude_reply(text: str, items: list[Item], history: list[MessageLog]) -> BotReply:
    """Claude words a reply from the numbered plan. The caller still checks it."""
    plan = "\n".join(f"[{i.id}] {i.type}: {triage.plan_text(i)}" for i in items)
    tool = {
        "name": "send_reply",
        "description": "Send one short text message back to the patient.",
        "input_schema": {
            "type": "object",
            "properties": {
                "found": {"type": "boolean",
                          "description": "True only if the plan items answer the message."},
                "item_ids": {"type": "array", "items": {"type": "integer"},
                             "description": "Ids of the plan items the reply restates."},
                "reply": {"type": "string", "description": f"At most {MAX_CHARS} characters."},
            },
            "required": ["found", "item_ids", "reply"],
            "additionalProperties": False,
        },
    }
    response = llm.create_message(
        system=(llm.PROMPTS / "chatbot.md").read_text(),
        tools=[tool],
        messages=[{
            "role": "user",
            "content": (f"<plan>\n{plan}\n</plan>\n<earlier_messages>\n{_history(history)}\n"
                        f"</earlier_messages>\n<message>{text}</message>"),
        }],
    )
    call = next((b for b in response.content if b.type == "tool_use"), None)
    if call is None:
        raise llm.LLMError("chatbot returned no reply")
    known = {i.id for i in items}
    ids = [i for i in call.input.get("item_ids", []) if i in known]
    return BotReply(str(call.input.get("reply", "")).strip(), bool(call.input.get("found")),
                    ids, "claude")


def answer(text: str, items: list[Item], history: list[MessageLog]) -> BotReply:
    """Reply to a routine text. Never raises; anything unsure gets the not-in-plan template."""
    fallback = rules_reply(text, items)
    if llm.mode() != "real" or _THANKS.match(text):
        return fallback
    try:
        bot = claude_reply(text, items, history)
    except Exception as e:  # noqa: BLE001 - a patient text must always get an answer
        log.warning("chatbot model failed, using rules: %s", e)
        fallback.note = f"model failed: {e}"
        return fallback
    if not bot.found:
        return fallback if fallback.found else not_found()
    cited = [i for i in items if i.id in bot.item_ids]
    problem = check_grounded(bot.text, cited)
    if problem:
        log.warning("chatbot reply rejected: %s", problem)
        fallback.note = f"model reply rejected: {problem}"
        return fallback
    return bot
