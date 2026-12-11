// The visit agent flow: replay a visit, the agent drafts, staff answer and approve,
// a reminder reaches the phone, the patient texts a warning sign, staff see a red alert.
import { test } from "@playwright/test";
import { resetDemo } from "./flow";
import { answerAndApprove, chatbotAndVisitAlert, feverAlert, reminderOnPhone, replayVisit } from "./visit_flow";

test("visit agent flow", async ({ page }) => {
  await page.setViewportSize({ width: 1200, height: 700 });
  await resetDemo(page);
  await test.step("replay the sample visit, the agent finishes", () => replayVisit(page));
  await test.step("staff answer the agent's question and approve", () => answerAndApprove(page));
  await test.step("a reminder reaches the simulated phone", () => reminderOnPhone(page));
  await test.step("chatbot answers from the plan, 'getting worse' raises an amber alert", () =>
    chatbotAndVisitAlert(page),
  );
  await test.step("patient texts 'I have a fever', red alert on the dashboard", () => feverAlert(page));
});
