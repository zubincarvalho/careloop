"""Anthropic client wrapper with real and mock modes.

`real` calls Claude. `mock` replays fixtures/expected/ so tests and CI run offline and free.
Callers: the extraction and summary services, the visit agent loop and reply triage.
None of them writes SMS text; outbound messages stay templated.
"""

import hashlib
import json
import logging
import re
from functools import cache
from pathlib import Path

from pydantic import ValidationError
from rapidfuzz import fuzz

from app.config import settings
from app.schemas import ExtractedItem, ExtractionResult, SummaryItem

log = logging.getLogger(__name__)

PROMPTS = Path(__file__).resolve().parents[1] / "prompts"
TOOL_NAME = "record_care_plan_items"


class LLMError(RuntimeError):
    """Extraction or summary could not produce valid output."""


def mode() -> str:
    return settings.llm_mode.strip().lower()


def extract_items(note_text: str) -> list[ExtractedItem]:
    """Return validated items for a note. Quotes are not yet checked against the note."""
    if mode() == "mock":
        return mock_extract(note_text)
    return _real_extract(note_text)


def summarize(items: list[SummaryItem], feedback: str | None = None) -> str:
    """Return a plain-language summary from approved items only."""
    if mode() == "mock":
        return mock_summary(items)
    return _real_summary(items, feedback)


# ---------- real mode ----------


def _client():
    import anthropic

    return anthropic.Anthropic(api_key=settings.anthropic_api_key or None)


def _tool_schema() -> dict:
    item = {
        "type": "object",
        "properties": {
            "type": {
                "type": "string",
                "enum": ["medication", "test", "referral", "follow_up", "warning_sign"],
            },
            "description": {"type": "string"},
            "due_in_days": {"type": ["integer", "null"]},
            "frequency": {"type": ["string", "null"]},
            "source_quote": {"type": "string"},
        },
        "required": ["type", "description", "due_in_days", "frequency", "source_quote"],
        "additionalProperties": False,
    }
    return {
        "name": TOOL_NAME,
        "description": "Record every care plan item found in the visit note.",
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {"items": {"type": "array", "items": item}},
            "required": ["items"],
            "additionalProperties": False,
        },
    }


def _create(**kwargs):
    """One Messages call with server-side refusal fallback enabled."""
    response = _client().beta.messages.create(
        model=settings.careloop_model,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "medium"},
        **kwargs,
    )
    if response.stop_reason == "refusal":
        raise LLMError("model declined the request")
    return response


def create_message(**kwargs):
    """One agent-loop turn: adaptive thinking, tools passed by the caller."""
    return _create(thinking={"type": "adaptive"}, **kwargs)


def _real_extract(note_text: str) -> list[ExtractedItem]:
    system = (PROMPTS / "extraction.md").read_text()
    prompt = f"<note>\n{note_text}\n</note>"
    last_error = "no tool call"
    for attempt in (1, 2):  # validate, retry once, then fail
        content = prompt
        if attempt == 2:
            content += f"\n\nYour previous answer was invalid ({last_error[:300]}). "
            content += f"Call {TOOL_NAME} once with valid items."
        response = _create(
            system=system,
            tools=[_tool_schema()],
            tool_choice={"type": "auto"},
            messages=[{"role": "user", "content": content}],
        )
        call = next((b for b in response.content if b.type == "tool_use"), None)
        if call is not None:
            try:
                return ExtractionResult.model_validate(call.input).items
            except ValidationError as e:
                last_error = str(e)
        log.warning("extraction attempt %d invalid: %s", attempt, last_error[:300])
    raise LLMError(f"extraction failed validation twice: {last_error[:300]}")


def _real_summary(items: list[SummaryItem], feedback: str | None) -> str:
    system = (PROMPTS / "summary.md").read_text()
    payload = json.dumps([i.model_dump(mode="json") for i in items], indent=1)
    content = f"Approved care plan items:\n{payload}"
    if feedback:
        content += f"\n\n{feedback}"
    response = _create(system=system, messages=[{"role": "user", "content": content}])
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    if not text:
        raise LLMError("summary came back empty")
    return text


# ---------- mock mode ----------


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _hash(text: str) -> str:
    return hashlib.sha256(_normalize(text).encode()).hexdigest()


@cache
def _fixture_index() -> dict[str, Path]:
    notes = sorted((settings.fixtures_dir / "notes").glob("*.txt"))
    return {_hash(p.read_text()): p for p in notes}


def fixture_for(note_text: str) -> Path | None:
    """The fixture note whose text matches, ignoring whitespace differences."""
    return _fixture_index().get(_hash(note_text))


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=;)\s+|(?<=\.)\s+(?=[A-Z])", text.strip())
    return [p.strip() for p in parts if p.strip()]


# Note shorthand expanded only for scoring, so "return visit" can find "RTC 4 weeks."
_SHORTHAND = {
    "rtc": "return clinic visit",
    "f/u": "follow up",
    "bid": "twice daily",
    "prn": "as needed",
    "q6h": "every 6 hours",
    "q8h": "every 8 hours",
    "otic": "ear drops",
}
_STOP = {"the", "for", "and", "with", "to", "in", "of", "or", "if", "a", "an", "on"}


def _words(text: str) -> set[str]:
    tokens = re.findall(r"[a-z0-9/]+", text.lower())
    expanded = " ".join(_SHORTHAND.get(t, t) for t in tokens).split()
    return {t for t in expanded if t not in _STOP}


def _best_quote(description: str, sentences: list[str]) -> str:
    """Mock stand-in for the model's quote: the note sentence sharing the most words."""
    want = _words(description)
    return max(
        sentences,
        key=lambda s: (len(want & _words(s)), fuzz.partial_ratio(description.lower(), s.lower())),
    )


def mock_extract(note_text: str) -> list[ExtractedItem]:
    path = fixture_for(note_text)
    if path is None:
        raise LLMError("mock mode only knows the notes in fixtures/notes/")
    expected = json.loads((settings.fixtures_dir / "expected" / f"{path.stem}.json").read_text())
    sentences = _sentences(note_text)
    return [
        ExtractedItem(**row, source_quote=_best_quote(row["description"], sentences))
        for row in expected
    ]


def mock_summary(items: list[SummaryItem]) -> str:
    """Deterministic stand-in for the summary model. Real summaries come from Claude."""
    steps = [i for i in items if i.type not in ("warning_sign", "instruction")]
    rules = [i for i in items if i.type == "instruction"]
    signs = [i for i in items if i.type == "warning_sign"]
    lines = ["Here is your plan from your visit."]
    if steps:
        lines.append("")
        for item in steps:
            when = ""
            if item.due_date and item.type == "procedure":
                when = f" It is on {item.due_date:%b} {item.due_date.day}."
            elif item.due_date and item.type != "medication":
                when = f" Do this by {item.due_date:%b} {item.due_date.day}."
            lines.append(f"• {item.description[0].upper()}{item.description[1:]}.{when}")
    if rules:
        lines.append("")
        lines.append("Do and don't:")
        lines += [f"• {r.description[0].upper()}{r.description[1:]}." for r in rules]
    if signs:
        lines.append("")
        lines.append(
            "Go to the ER or call us if you have: " + "; ".join(s.description for s in signs) + "."
        )
    return "\n".join(lines)
