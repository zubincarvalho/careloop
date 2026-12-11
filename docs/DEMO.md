# CareLoop visit agent demo, about 3.5 minutes

The pipeline: a synthetic visit conversation goes to the soapnote service, which routes each line to a SOAP section. The visit agent turns it into a draft care plan with a visible trace. Staff approve, and only then do templated reminders go out. Every patient, phone number and conversation in the demo is invented.

## Before you start

1. `make dev` from the CareLoop repo. Wait for the `health:` lines: soapnote ok, api ok, app ok. FLAN-T5 takes about a minute to load.
2. `make seed` to reset the demo data. The dev clock starts at Thu Nov 5, 9:00 AM.
3. Open two browser tabs:
   - `http://localhost:3010/visits/new`
   - `http://localhost:3010/dev/phone?patient=1`, Maria's simulated phone, narrowed to phone width
4. Check the mode:
   - With `ANTHROPIC_API_KEY` set and `LLM_MODE=real` in `.env`, the trace panel says "Claude, live".
   - Otherwise it says "Replay of a scripted run, mock mode". The tools still run for real, but the order of tool calls comes from `fixtures/agent_runs/`. Say this out loud if it shows.

## Script

**0:00 · The problem.** Open the Dashboard.

> "Patients forget half of what they hear at a visit. CareLoop turns the visit into a plan staff approve, then texts reminders. Today I'll show it starting from the conversation itself, not a finished note."

**0:20 · Replay the visit.** Click **New visit**. Pick **Maria Lopez** and the sample **001_ent_sinusitis**, then click **▶ Replay sample visit**.

> "This is a synthetic ENT visit, played back like a live recording."

**0:40 · Routing.** When the recording ends, each line gets an S, O, A or P chip.

> "Each line goes to my CS221 model over HTTP. A classifier scores each line, and a Viterbi router assigns sections. The opening history lands in S and the instructions in P."

Click **Compare Greedy vs Viterbi**.

> "Greedy decides each line alone. Viterbi uses section transitions and a prior correction. Ringed chips show where they disagree, 6 of 16 lines here."

**1:05 · The agent trace.** Point at the right panel as the steps fill in.

> "Now the agent works. Each row is one tool call, saved and streamed live. It extracts items, and verify_quotes keeps only items whose quote appears word for word in the transcript. check_conflicts is plain code. Here it caught that the doctor never gave a date for the follow-up, so the agent asks staff instead of guessing. The summary gets rewritten until it reads at grade 6 or lower, and reminders are previewed from fixed templates. The agent is capped at 10 tool calls."

Point at "Nothing has been sent".

> "The agent only drafts. Nothing has gone to the patient."

**1:35 · Review.** Click **Review draft plan →**, then **Back to items**.

> "Every item links to its source line." Click **Line 9 ↗** on the CT item. The transcript line lights up.

> "The SOAP draft from FLAN-T5 is here for reference. It can make things up. In this one it invented the patient's age, which is why items come only from transcript quotes."

**2:00 · Answer and approve.** Click **View summary**. "Approve and send" is disabled.

> "The agent left a question, and approval waits for an answer."

Type `Six weeks, around Dec 17`, click **Save answer**, then click **Approve and send**.

**2:15 · Reminder.** Go to the Dashboard and click **Advance 2 days ▸**. Switch to the phone tab and reload.

> "Two days later the CT reminder goes out. It's a fixed template, never written by the model."

**2:30 · Chatbot.** On the phone, send `When is my CT due?`.

> "Routine questions go to a chatbot that can only answer from the plan staff approved. Here it quotes the plan. With a live key, Claude words the answer, and code checks every number, date and drug name against the plan before it's sent."

Send `My nose is getting worse`.

> "Texts get one of three levels. This one is level two, needs a visit. Code catches words like 'worse', and the patient gets a fixed message to call and schedule. They can keep texting the chatbot afterwards."

**2:55 · Warning sign.** Send `I have a fever`.

> "Level one, an emergency. Warning-sign words are matched by code before any model sees them. The patient gets a fixed 'call 911 or go to the ER' reply and no medical advice."

Switch to the Dashboard and reload. A red alert sits on top, with the amber one below.

> "Staff see both alerts with the patient's words and number, and they call."

**3:20 · Close.**

> "Every step is visible, every item is quoted, and nothing reaches the patient without staff approval."

## Optional: a surgery visit

If there is time, replay **006_ent_septoplasty_preop** for another patient. The agent drafts the surgery as a procedure, the "nothing to eat after midnight" and "no heavy lifting" lines as do and don't items, and the saline spray with reminders that start on surgery day. After approval, the patient page shows "Your procedure" and a "Do and don't" list. On the phone, `Can I lift my kid?` gets the lifting rule quoted back.

## Fallbacks

| Problem | What you see | What to do |
|---|---|---|
| No API key, or the key fails | Trace says "Replay of a scripted run, mock mode". A real-mode failure ends the run with "Agent stopped: …". | Set `LLM_MODE=mock` in `.env` and restart `make dev`. The replay runs the same tools on the same transcripts. Say it is a scripted replay. |
| soapnote service down or slow | `make dev` prints `health: soapnote NOT responding`. The first trace step turns amber with "· saved". | Nothing to fix for the five samples: the API falls back to responses recorded from the real service, and the trace says "saved". A pasted transcript needs the live service. For a forced offline run, start with `SOAP_MODE=mock make dev`. |
| FLAN-T5 too slow on stage | get_soap_draft takes several seconds. It took 4740 ms in one run on this laptop. | Start with `SOAP_GENERATE=false make dev`. Routing stays live; the SOAP draft then shows the routed lines instead of generated text. |
| Port in use | `make dev` fails to bind. | `make dev BACKEND_PORT=8011 FRONTEND_PORT=3011 SOAP_PORT=8021`. |
| Demo state is messy | Old visits or alerts on the dashboard. | `make seed`. |
| Nothing runs | | Show the screenshots below. |

## Screenshots

Real screenshots from the Playwright run, in `docs/screenshots/`:

- `visit_trace.png`: the routed transcript and the finished agent trace
- `visit_compare.png`: Greedy next to Viterbi
- `visit_review.png`: the review page with the agent question, source-line link and SOAP draft
- `visit_phone_chat.png`: the chatbot quotes the plan, and "getting worse" gets the fixed "call to schedule" reply
- `visit_phone_fever.png`: the patient texts "I have a fever" and gets the fixed reply
- `visit_alert.png`: the red and amber alerts on the dashboard

Regenerate them with `make screenshots`.
