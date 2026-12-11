# soapnote service API

Copied from `docs/API.md` in the soapnotegenerator repo, which owns the service. CareLoop calls it over HTTP only, through `backend/app/services/soap_client.py`, and never imports its code or torch.

`service/app.py` serves the existing pipeline over HTTP for CareLoop. It reuses the Stage 1 TF-IDF classifier, the routers and FLAN-T5 without changing them. Models load once at startup.

Run it with `make service-deps` once, then `make serve`. It listens on `127.0.0.1:8020`. Set `SOAPNOTE_GENERATOR=0` to skip loading FLAN-T5. Without FLAN-T5, requests with `generate: true` return 503.

## GET /health

```json
{"ok": true, "state": "ready", "generator": true, "detail": ""}
```

`state` is `loading`, `ready` or `error`. `ok` is true only when `state` is `ready`. `generator` says whether FLAN-T5 is loaded. `detail` holds the load error, if any.

## POST /v1/soap

Request:

```json
{
  "utterances": [
    {"speaker": "Doctor", "text": "Start fluticasone, two sprays in each nostril twice a day."},
    {"speaker": "Patient", "text": "Okay, twice a day."}
  ],
  "router": "viterbi",
  "generate": false
}
```

| Field | Type | Notes |
|---|---|---|
| `utterances` | list, 1 to 400 | `speaker` is `Doctor` or `Patient`. `text` is 1 to 2000 characters. |
| `router` | `viterbi`, `vote` or `greedy` | Default `viterbi`. |
| `generate` | bool | Default `false`. When true, FLAN-T5 writes each nonempty section. |

Response, shortened from a real call with CareLoop's 16-line sinusitis transcript, `fixtures/transcripts/001_ent_sinusitis.txt`, with `generate: false`. Only line 6 of `routed` is shown:

```json
{
  "routed": [
    {"index": 6, "speaker": "Doctor",
     "text": "Start fluticasone, two sprays in each nostril twice a day.", "section": "S",
     "probs": {"S": 0.6841, "O": 0.0891, "A": 0.2058, "P": 0.0211}}
  ],
  "sections": {"S": "Hi, what brings you in today? ...", "O": "", "A": "", "P": "..."},
  "router": "viterbi",
  "settings": {"alpha": 0.5, "mu": 2.0},
  "timing_ms": 1.4
}
```

| Field | Meaning |
|---|---|
| `routed[].section` | The section the router assigned to this utterance. |
| `routed[].probs` | Stage 1 classifier probabilities over S, O, A and P, with `none` dropped and the rest renormalized. These come before prior correction, rounded to 4 places. |
| `sections` | With `generate: true`, the FLAN-T5 text for each section. With `generate: false`, the routed utterance texts joined by spaces. A section with no utterances is `""`. |
| `router` | The router used. |
| `settings` | The `CONFIG` values the router used. `viterbi` uses `alpha` and `mu`. `vote` uses `alpha`, and its `mu` is `null`. `greedy` returns `null` for both. |
| `timing_ms` | Server time for the request, in milliseconds. |

Errors:

| Code | When |
|---|---|
| 422 | Invalid request: empty utterances, unknown speaker or router, or empty text. |
| 503 | Models still loading or failed to load, or `generate: true` with FLAN-T5 not loaded. |

The routing settings are the tuned defaults in `src/config.py`: α 0.5, μ 2.0, transitions on. They are the best TF-IDF full Viterbi config by validation macro F1, from `results/routing/sweep_tfidf.json`.
