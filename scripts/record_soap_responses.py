"""Call the real soapnote service once per transcript fixture and save the responses.

The saved files are what soap_client returns in mock mode, so tests and CI never need
the service. Run with the service up: `make soap-record`.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.config import settings  # noqa: E402
from app.services import soap_client  # noqa: E402
from app.services.transcript import parse_transcript  # noqa: E402

# Viterbi with generation is the agent's SOAP draft; routing-only calls feed the compare view.
CALLS = [("viterbi", True), ("viterbi", False), ("greedy", False), ("vote", False)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--only", help="one transcript stem, e.g. 006_ent_septoplasty_preop")
    args = parser.parse_args()
    settings.soap_mode = "real"
    out_dir = soap_client.responses_dir()
    out_dir.mkdir(exist_ok=True)
    for path in sorted((settings.fixtures_dir / "transcripts").glob("*.txt")):
        if args.only and path.stem != args.only:
            continue
        lines = parse_transcript(path.read_text())
        for router, generate in CALLS:
            request = soap_client.build_request(lines, router, generate)
            response = soap_client._post(request)
            name = f"{path.stem}.{router}{'.gen' if generate else ''}.json"
            record = {"key": soap_client.request_key(request), "request": request,
                      "response": response}
            (out_dir / name).write_text(json.dumps(record, indent=1) + "\n")
            sections = "".join(r["section"] for r in response["routed"])
            print(f"{name}: {sections} in {response['timing_ms']} ms")


if __name__ == "__main__":
    main()
