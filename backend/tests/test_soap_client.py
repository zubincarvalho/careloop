import httpx
import pytest

from app.config import settings
from app.services import soap_client
from app.services.transcript import parse_transcript

SINUS = (settings.fixtures_dir / "transcripts" / "001_ent_sinusitis.txt").read_text()


def test_every_saved_response_matches_its_request_key():
    for path in sorted(soap_client.responses_dir().glob("*.json")):
        import json

        record = json.loads(path.read_text())
        assert soap_client.request_key(record["request"]) == record["key"], path.name
        assert len(record["response"]["routed"]) == len(record["request"]["utterances"])


def test_mock_returns_saved_response():
    soap = soap_client.get_soap(parse_transcript(SINUS), "viterbi", generate=True)
    assert soap["source"] == "mock"
    assert soap["router"] == "viterbi"
    assert {r["section"] for r in soap["routed"]} <= set("SOAP")


def test_mock_unknown_transcript_raises():
    with pytest.raises(soap_client.SoapError):
        soap_client.get_soap(parse_transcript("Doctor: Not a fixture."), "viterbi")


def test_unknown_router_rejected():
    with pytest.raises(ValueError):
        soap_client.build_request(parse_transcript(SINUS), "beam", False)


def test_real_mode_posts_and_marks_live(monkeypatch):
    monkeypatch.setattr(settings, "soap_mode", "real")
    seen = {}

    def fake_post(request):
        seen.update(request)
        return {"routed": [], "sections": {}, "router": request["router"], "settings": {},
                "timing_ms": 1.0}

    monkeypatch.setattr(soap_client, "_post", fake_post)
    soap = soap_client.get_soap(parse_transcript(SINUS), "greedy")
    assert soap["source"] == "live"
    assert seen["router"] == "greedy" and seen["utterances"][0]["speaker"] == "Doctor"


def test_real_mode_falls_back_to_saved_when_service_down(monkeypatch):
    monkeypatch.setattr(settings, "soap_mode", "real")

    def down(request):
        raise httpx.ConnectError("refused")

    monkeypatch.setattr(soap_client, "_post", down)
    assert soap_client.get_soap(parse_transcript(SINUS), "greedy")["source"] == "saved"
    with pytest.raises(soap_client.SoapError):
        soap_client.get_soap(parse_transcript("Doctor: Not a fixture."), "greedy")
