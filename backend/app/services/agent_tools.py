"""The visit agent's tools. Each is a plain function over an AgentContext; none sends anything.

Claude only chooses which tool to call and, for extract_items, proposes the items.
Every check that protects the patient is deterministic code here.
"""

import json
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from pydantic import Field, ValidationError

from app.models import Item
from app.schemas import ExtractedItem, SummaryItem
from app.services import llm, soap_client
from app.services.readability import TARGET_GRADE, fk_grade
from app.services.reminders import preview_schedule
from app.services.transcript import Line, find_quote

MAX_SUMMARY_TRIES = 3
NEEDS_DATE = ("test", "referral", "follow_up", "procedure")
_START = {"start", "take", "begin", "continue", "keep", "use"}
_STOP = {"stop", "skip", "discontinue", "hold", "quit"}
_NOT_DRUGS = {"it", "a", "an", "the", "your", "this", "that", "them", "taking", "one", "two"}
_DRUG_VERB = re.compile(
    r"\b(" + "|".join(sorted(_START | _STOP)) + r")\s+(?:taking\s+)?(?:the\s+|your\s+)?([a-z]+)"
)


class TranscriptItem(ExtractedItem):
    """An extracted item plus the transcript line its quote comes from."""

    source_line: int | None = Field(default=None, ge=0)


@dataclass
class ToolResult:
    content: dict  # what the model sees
    summary: str  # one line for the trace panel
    status: str = "ok"  # ok | warn | error


@dataclass
class AgentContext:
    lines: list[Line]
    visit_day: date
    soap: dict | None = None
    items: list[TranscriptItem] = field(default_factory=list)
    verified: bool = False
    summary_text: str | None = None
    summary_grade: float | None = None
    questions: list[dict] = field(default_factory=list)


def _short(text: str, n: int = 60) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _drug(description: str) -> str | None:
    words = re.findall(r"[a-z]+", description.lower())
    words = [w for w in words if w not in _STOP and w not in _NOT_DRUGS]
    return words[0] if words else None


def _due(ctx: AgentContext, item: TranscriptItem) -> date | None:
    if item.due_in_days is None:
        return None
    return ctx.visit_day + timedelta(days=item.due_in_days)


# ---------- tools ----------


def get_soap_draft(ctx: AgentContext, router: str = "viterbi") -> ToolResult:
    """Route every transcript line to S, O, A or P with the soapnote service."""
    from app.config import settings

    ctx.soap = soap_client.get_soap(ctx.lines, router, generate=settings.soap_generate)
    routed = [
        f"[{r['index']}] ({r['section']}) {r['speaker']}: {r['text']}" for r in ctx.soap["routed"]
    ]
    counts = {k: sum(r["section"] == k for r in ctx.soap["routed"]) for k in "SOAP"}
    status = "ok" if ctx.soap["source"] in ("live", "mock") else "warn"
    shown = " ".join(f"{k} {v}" for k, v in counts.items() if v)
    return ToolResult(
        content={"router": ctx.soap["router"], "source": ctx.soap["source"], "lines": routed,
                 "sections": ctx.soap["sections"]},
        summary=f"{len(routed)} lines routed: {shown} · {ctx.soap['source']}",
        status=status,
    )


def extract_items(ctx: AgentContext, items: list[dict]) -> ToolResult:
    """Record the agent's proposed items. Replaces any earlier list; quotes are unchecked."""
    parsed, errors = [], []
    for i, raw in enumerate(items):
        try:
            parsed.append(TranscriptItem.model_validate(raw))
        except ValidationError as e:
            errors.append(f"item {i}: {e.errors()[0]['msg']}")
    ctx.items, ctx.verified = parsed, False
    content = {"recorded": [f"[{i}] {it.type}: {it.description}" for i, it in enumerate(parsed)]}
    if errors:
        content["invalid"] = errors
    summary = f"{len(parsed)} items proposed"
    if errors:
        summary += f", {len(errors)} invalid"
    return ToolResult(content, summary, "warn" if errors else "ok")


def verify_quotes(ctx: AgentContext) -> ToolResult:
    """Keep only items whose source_quote is an exact substring of a transcript line."""
    kept, dropped = [], []
    for item in ctx.items:
        line = find_quote(item.source_quote, ctx.lines, item.source_line)
        if line is None:
            dropped.append(item.description)
        else:
            kept.append(item.model_copy(update={"source_line": line}))
    ctx.items, ctx.verified = kept, True
    content = {
        "kept": [f"[{i}] line {it.source_line}: {it.description}" for i, it in enumerate(kept)],
        "dropped": dropped,
    }
    summary = f"{len(kept)} of {len(kept) + len(dropped)} quotes found in transcript"
    if dropped:
        summary += f"; dropped {_short(', '.join(dropped), 50)}"
    return ToolResult(content, summary, "warn" if dropped else "ok")


def _drug_verbs(lines: list[Line]) -> dict[str, dict[str, list[int]]]:
    """drug -> {"start": [line numbers], "stop": [...]} from the doctor's lines."""
    found: dict[str, dict[str, list[int]]] = {}
    for i, line in enumerate(lines):
        if line.speaker != "Doctor":
            continue
        for verb, word in _DRUG_VERB.findall(line.text.lower()):
            if word in _NOT_DRUGS or word in _START | _STOP:
                continue
            kind = "stop" if verb in _STOP else "start"
            found.setdefault(word, {"start": [], "stop": []})[kind].append(i)
    return found


def check_conflicts(ctx: AgentContext) -> ToolResult:
    """Rule-based checks: start and stop of one drug, duplicates, missing dates or frequency."""
    issues: list[str] = []
    verbs = _drug_verbs(ctx.lines)
    for drug, seen in verbs.items():
        if seen["start"] and seen["stop"]:
            issues.append(
                f"{drug} is started on line {seen['start'][0]} and stopped on line "
                f"{seen['stop'][0]}; confirm the final instruction"
            )
    meds: dict[str, int] = {}
    for i, item in enumerate(ctx.items):
        drug = _drug(item.description) if item.type == "medication" else None
        stopping = item.type == "medication" and bool(_STOP & set(item.description.lower().split()))
        if drug and not stopping:
            if drug in meds:
                issues.append(f"items {meds[drug]} and {i} are both {drug}")
            meds[drug] = i
            if verbs.get(drug, {}).get("stop") and not verbs[drug]["start"]:
                issues.append(f"item {i} starts {drug} but the doctor said to stop it")
            if not item.frequency:
                issues.append(f"item {i} ({_short(item.description, 40)}) has no frequency")
        if item.type in NEEDS_DATE and item.due_in_days is None:
            issues.append(f"item {i} ({_short(item.description, 40)}) has no due date")
    summary = f"{len(issues)} issue{'s' if len(issues) != 1 else ''}"
    if issues:
        summary += f": {_short(issues[0], 70)}"
    return ToolResult({"issues": issues}, summary, "warn" if issues else "ok")


def score_readability(ctx: AgentContext, text: str) -> ToolResult:
    """Flesch-Kincaid grade of any text, against the grade 6 target."""
    grade = fk_grade(text)
    ok = grade <= TARGET_GRADE
    return ToolResult(
        {"grade": grade, "target": TARGET_GRADE, "ok": ok},
        f"grade {grade}, target {TARGET_GRADE:g} or lower",
        "ok" if ok else "warn",
    )


def _summary_items(ctx: AgentContext) -> list[SummaryItem]:
    """Item fields only. The summary model never sees the transcript."""
    return [
        SummaryItem(type=i.type, description=i.description, due_date=_due(ctx, i),
                    frequency=i.frequency)
        for i in ctx.items
    ]


def rewrite_summary(ctx: AgentContext, feedback: str | None = None) -> ToolResult:
    """Write the patient summary from the verified items, retrying until grade 6 or 3 tries."""
    if not ctx.items:
        return ToolResult({"error": "no items to summarize"}, "no items to summarize", "error")
    items = _summary_items(ctx)
    best: tuple[str, float] | None = None
    note = feedback
    tries = 0
    while tries < MAX_SUMMARY_TRIES:
        tries += 1
        text = llm.summarize(items, feedback=note)
        grade = fk_grade(text)
        if best is None or grade < best[1]:
            best = (text, grade)
        if grade <= TARGET_GRADE or llm.mode() == "mock":
            break
        note = (f"Your last draft scored Flesch-Kincaid grade {grade}. Rewrite it at grade 5: "
                "shorter sentences and words with fewer syllables.")
    ctx.summary_text, ctx.summary_grade = best
    ok = best[1] <= TARGET_GRADE
    return ToolResult(
        {"grade": best[1], "tries": tries, "summary": best[0]},
        f"grade {best[1]} after {tries} {'try' if tries == 1 else 'tries'}",
        "ok" if ok else "warn",
    )


def propose_schedule(ctx: AgentContext, now: datetime) -> ToolResult:
    """Preview the templated reminders approval would create. Nothing is saved or sent."""
    preview_items = [
        Item(type=i.type, description=i.description, due_date=_due(ctx, i), frequency=i.frequency)
        for i in ctx.items
    ]
    rows = preview_schedule(preview_items, now)
    shown = [f"{send_at:%b %d %H:%M}: {body}" for send_at, body in rows[:6]]
    return ToolResult(
        {"reminders": len(rows), "first": shown, "note": "sent only after staff approval"},
        f"{len(rows)} templated reminders, first {rows[0][0]:%b} {rows[0][0].day}"
        if rows else "no reminders",
    )


def ask_staff(ctx: AgentContext, question: str, item_index: int | None = None) -> ToolResult:
    """Leave a question for staff instead of guessing. Approval waits for an answer."""
    question = question.strip()
    if not question:
        return ToolResult({"error": "empty question"}, "empty question", "error")
    item = None
    if item_index is not None and 0 <= item_index < len(ctx.items):
        item = ctx.items[item_index].description
    ctx.questions.append({"question": question, "item_description": item})
    about = f" about {_short(item, 40)}" if item else ""
    return ToolResult({"question_number": len(ctx.questions)},
                      f"question {len(ctx.questions)} saved for staff{about}")


# ---------- schemas for Claude ----------

_ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {"type": "string",
                 "enum": ["medication", "test", "referral", "follow_up", "warning_sign"]},
        "description": {"type": "string"},
        "due_in_days": {"type": ["integer", "null"]},
        "frequency": {"type": ["string", "null"]},
        "source_quote": {"type": "string"},
        "source_line": {"type": ["integer", "null"]},
    },
    "required": ["type", "description", "due_in_days", "frequency", "source_quote", "source_line"],
    "additionalProperties": False,
}


def _tool(name: str, description: str, properties: dict, required: list[str]) -> dict:
    return {
        "name": name,
        "description": description,
        "input_schema": {"type": "object", "properties": properties, "required": required,
                         "additionalProperties": False},
    }


TOOL_SCHEMAS = [
    _tool("get_soap_draft", "Route each transcript line to a SOAP section and get the SOAP "
          "draft from the soapnote service. Call this first.",
          {"router": {"type": "string", "enum": list(soap_client.ROUTERS)}}, []),
    _tool("extract_items", "Record every care plan item stated in the conversation. Each "
          "source_quote must be copied exactly from one transcript line, and source_line is that "
          "line's number. Calling again replaces the earlier list.",
          {"items": {"type": "array", "items": _ITEM_SCHEMA}}, ["items"]),
    _tool("verify_quotes", "Check every item's quote against the transcript and drop items "
          "whose quote is not found exactly.", {}, []),
    _tool("check_conflicts", "Rule-based checks for a drug both started and stopped, duplicate "
          "drugs, and missing due dates or frequencies.", {}, []),
    _tool("score_readability", "Flesch-Kincaid grade of a text. Target is 6 or lower.",
          {"text": {"type": "string"}}, ["text"]),
    _tool("rewrite_summary", "Write the plain-language patient summary from the verified items, "
          "retrying up to 3 times until grade 6 or lower.",
          {"feedback": {"type": ["string", "null"]}}, []),
    _tool("propose_schedule", "Preview the templated reminders that approval would create.",
          {}, []),
    _tool("ask_staff", "Ask clinic staff a question instead of guessing, for example a missing "
          "date or conflicting instructions. Staff must answer before they can approve.",
          {"question": {"type": "string"}, "item_index": {"type": ["integer", "null"]}},
          ["question"]),
]
TOOL_NAMES = tuple(t["name"] for t in TOOL_SCHEMAS)


def run_tool(ctx: AgentContext, name: str, args: dict, now: datetime) -> ToolResult:
    """Dispatch one tool call. Unknown tools and bad arguments come back as error results."""
    try:
        if name == "get_soap_draft":
            return get_soap_draft(ctx, args.get("router") or "viterbi")
        if name == "extract_items":
            return extract_items(ctx, list(args.get("items") or []))
        if name == "verify_quotes":
            return verify_quotes(ctx)
        if name == "check_conflicts":
            return check_conflicts(ctx)
        if name == "score_readability":
            return score_readability(ctx, str(args.get("text", "")))
        if name == "rewrite_summary":
            return rewrite_summary(ctx, args.get("feedback"))
        if name == "propose_schedule":
            return propose_schedule(ctx, now)
        if name == "ask_staff":
            return ask_staff(ctx, str(args.get("question", "")), args.get("item_index"))
    except (soap_client.SoapError, llm.LLMError, ValueError) as e:
        return ToolResult({"error": str(e)}, _short(str(e), 80), "error")
    return ToolResult({"error": f"unknown tool {name}"}, f"unknown tool {name}", "error")


def input_summary(name: str, args: dict) -> str:
    """One line describing a tool call's input, for the trace panel."""
    if name == "extract_items":
        return f"{len(args.get('items') or [])} items"
    if name == "ask_staff":
        return _short(str(args.get("question", "")), 60)
    if name == "score_readability":
        return f"{len(str(args.get('text', '')).split())} words"
    if not args:
        return ""
    return _short(json.dumps(args), 60)
