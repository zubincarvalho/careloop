"""Parse a visit conversation into speaker-labeled lines, and find quotes in it."""

import re
from dataclasses import dataclass

_SPEAKERS = {
    "doctor": "Doctor",
    "dr": "Doctor",
    "physician": "Doctor",
    "patient": "Patient",
    "pt": "Patient",
}
_LINE = re.compile(r"^\s*([A-Za-z]+)\.?\s*:\s*(.+?)\s*$")


class TranscriptError(ValueError):
    pass


@dataclass(frozen=True)
class Line:
    speaker: str  # Doctor | Patient
    text: str


def parse_transcript(text: str) -> list[Line]:
    """'Doctor: ...' and 'Patient: ...' lines. Unlabeled lines continue the previous turn."""
    lines: list[Line] = []
    for raw in text.splitlines():
        if not raw.strip():
            continue
        m = _LINE.match(raw)
        speaker = _SPEAKERS.get(m.group(1).lower()) if m else None
        if speaker:
            lines.append(Line(speaker, m.group(2)))
        elif lines:
            prev = lines[-1]
            lines[-1] = Line(prev.speaker, f"{prev.text} {raw.strip()}")
        else:
            raise TranscriptError("each line must start with 'Doctor:' or 'Patient:'")
    if not lines:
        raise TranscriptError("transcript is empty")
    return lines


def transcript_text(lines: list[Line]) -> str:
    return "\n".join(f"{line.speaker}: {line.text}" for line in lines)


def squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def find_quote(quote: str, lines: list[Line], hint: int | None = None) -> int | None:
    """Index of the line containing the exact quote, preferring the hinted line. None if absent."""
    q = squash(quote)
    if not q:
        return None
    if hint is not None and 0 <= hint < len(lines) and q in squash(lines[hint].text):
        return hint
    for i, line in enumerate(lines):
        if q in squash(line.text):
            return i
    return None
