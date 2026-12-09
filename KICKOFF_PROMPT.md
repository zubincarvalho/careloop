Read CLAUDE.md, BACKLOG.md and docs/writeups/spec.pdf, and look at the six screens in docs/design/screenshots/. Then build CareLoop by working through BACKLOG.md in order, starting at CL-01.

For each task:
- make the change
- run the tests
- set the task's status in BACKLOG.md
- log what you did and any numbers you measured in DEVLOG.md
- commit with a message like "CL-05: extraction endpoint"

Rules that matter most:
- Synthetic data only. Never read, request or generate real patient data.
- Nothing reaches a patient without staff approval, and that guard has a test.
- Never write a number you did not get from a run. Use "pending" instead.
- Do not edit fixtures/expected/ to make the eval pass.

Stop after CL-16 when the alpha demo flow in CLAUDE.md passes end to end. Then show me the real screenshots next to the mockups, give me the eval numbers, and list anything left as a placeholder. Wait for me before starting Beta.
