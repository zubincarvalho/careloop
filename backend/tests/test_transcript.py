import pytest

from app.services.transcript import (
    Line,
    TranscriptError,
    find_quote,
    parse_transcript,
    transcript_text,
)


def test_parses_speakers_and_aliases():
    lines = parse_transcript("Doctor: Hi.\n\nPt: My ear hurts.\nDr.: Let me look.")
    assert lines == [Line("Doctor", "Hi."), Line("Patient", "My ear hurts."),
                     Line("Doctor", "Let me look.")]


def test_unlabeled_line_continues_previous_turn():
    lines = parse_transcript("Doctor: Start fluticasone\ntwice a day.")
    assert lines == [Line("Doctor", "Start fluticasone twice a day.")]


@pytest.mark.parametrize("bad", ["", "   \n", "Hello there"])
def test_rejects_empty_or_unlabeled(bad):
    with pytest.raises(TranscriptError):
        parse_transcript(bad)


def test_round_trip():
    text = "Doctor: Hi.\nPatient: Hello."
    assert transcript_text(parse_transcript(text)) == text


def test_find_quote_exact_and_hint():
    lines = parse_transcript("Doctor: Take it daily.\nDoctor: Take it daily, with food.")
    assert find_quote("Take it daily", lines) == 0
    assert find_quote("Take it daily", lines, hint=1) == 1
    assert find_quote("take it daily", lines) is None  # case matters: quotes must be exact
    assert find_quote("  ", lines) is None
