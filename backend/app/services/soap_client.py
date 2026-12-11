"""Client for the soapnote service, a separate repo reached over HTTP only.

`real` posts to SOAPNOTE_URL/v1/soap. `mock` returns a saved response from
fixtures/soap_responses/, recorded once from the real service by
scripts/record_soap_responses.py. In real mode, if the service is down and a saved
response exists for the same request, that is returned with source "saved".
Schema: docs/soapnote_api.md.
"""

import hashlib
import json
import logging
from functools import cache
from pathlib import Path

import httpx

from app.config import settings
from app.services.transcript import Line

log = logging.getLogger(__name__)

ROUTERS = ("viterbi", "vote", "greedy")


class SoapError(RuntimeError):
    """The soapnote service failed and no saved response matches."""


def responses_dir() -> Path:
    return settings.fixtures_dir / "soap_responses"


def build_request(lines: list[Line], router: str, generate: bool) -> dict:
    if router not in ROUTERS:
        raise ValueError(f"unknown router {router!r}")
    return {
        "utterances": [{"speaker": line.speaker, "text": line.text} for line in lines],
        "router": router,
        "generate": generate,
    }


def request_key(request: dict) -> str:
    """Stable hash of a request, used to look up saved responses."""
    return hashlib.sha256(json.dumps(request, sort_keys=True).encode()).hexdigest()[:16]


@cache
def _saved_index() -> dict[str, Path]:
    index = {}
    for path in sorted(responses_dir().glob("*.json")):
        index[json.loads(path.read_text())["key"]] = path
    return index


def saved_response(request: dict) -> dict | None:
    path = _saved_index().get(request_key(request))
    return json.loads(path.read_text())["response"] if path else None


def _post(request: dict) -> dict:
    url = f"{settings.soapnote_url.rstrip('/')}/v1/soap"
    res = httpx.post(url, json=request, timeout=settings.soap_timeout_s)
    res.raise_for_status()
    return res.json()


def get_soap(lines: list[Line], router: str = "viterbi", generate: bool = False) -> dict:
    """Routed lines and SOAP sections. Adds "source": live, saved or mock."""
    request = build_request(lines, router, generate)
    if settings.soap_mode.strip().lower() == "mock":
        saved = saved_response(request)
        if saved is None:
            raise SoapError("mock mode only knows the transcripts in fixtures/transcripts/")
        return {**saved, "source": "mock"}
    try:
        return {**_post(request), "source": "live"}
    except (httpx.HTTPError, ValueError) as e:
        saved = saved_response(request)
        if saved is None:
            raise SoapError(f"soapnote service failed: {e}") from e
        log.warning("soapnote service failed (%s); using saved response", e)
        return {**saved, "source": "saved"}


def health() -> dict:
    """The service's /health, or ok False with the error."""
    try:
        res = httpx.get(f"{settings.soapnote_url.rstrip('/')}/health", timeout=3)
        return res.json()
    except (httpx.HTTPError, ValueError) as e:
        return {"ok": False, "detail": str(e)}
