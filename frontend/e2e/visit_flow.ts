// The visit agent demo flow, shared by visit_flow.spec.ts and the visit screenshots.
import { expect, type Page } from "@playwright/test";

type Shot = (name: string, page: Page) => Promise<void>;
const noShot: Shot = async () => {};

export const CT_REMINDER = "Time to schedule your CT sinus without contrast. Reply DONE once it is booked.";

/** Replay the sinusitis visit for Maria and wait for the agent to finish. Returns the plan id. */
export async function replayVisit(page: Page, shot: Shot = noShot): Promise<number> {
  await page.goto("/visits/new");
  await page.getByLabel("Patient").selectOption({ label: "Maria Lopez" });
  await page.getByLabel("Sample visit").selectOption("001_ent_sinusitis");
  await page.getByRole("button", { name: "▶ Replay sample visit" }).click();
  await expect(page.getByText("● RECORDING")).toBeVisible();
  await expect(page.getByTestId("transcript-line")).toHaveCount(16, { timeout: 15_000 });
  await expect(page.getByText("ROUTED TRANSCRIPT")).toBeVisible({ timeout: 15_000 });

  // The trace fills in live, one tool call at a time.
  const steps = page.getByTestId("agent-step");
  await expect(steps.first()).toBeVisible();
  await expect(page.getByTestId("review-draft")).toBeVisible({ timeout: 30_000 });
  await expect(steps).toHaveCount(7);
  await expect(page.locator('[data-tool="verify_quotes"]')).toContainText("5 of 5 quotes found in transcript");
  await expect(page.locator('[data-tool="check_conflicts"]')).toHaveAttribute("data-status", "warn");
  await expect(page.getByText("Replay of a scripted run, mock mode")).toBeVisible();
  // Every line is routed: Viterbi puts the opening in S and the instructions in P.
  await expect(page.locator('#line-0 [data-section="S"]')).toBeVisible();
  await expect(page.locator('#line-9 [data-section="P"]')).toBeVisible();
  await shot("visit_trace", page);

  await page.getByTestId("compare-toggle").click();
  await expect(page.getByText(/\d+ of 16 lines differ/)).toBeVisible();
  await shot("visit_compare", page);

  await page.getByTestId("review-draft").click();
  await page.waitForURL(/\/plans\/\d+$/);
  return Number(page.url().split("/").pop());
}

/** Review: the SOAP draft, a source-line link, the agent's question; answer it and approve. */
export async function answerAndApprove(page: Page, shot: Shot = noShot) {
  await page.getByRole("button", { name: "Back to items" }).click();
  await expect(page.getByTestId("soap-draft")).toBeVisible();
  const ct = page.getByTestId("item-card").filter({ hasText: "CT sinus without contrast" });
  await ct.getByTestId("source-link").click();
  await expect(page.locator("#line-9")).toHaveClass(/ring-2/);
  const question = page.getByTestId("staff-question");
  await expect(question).toContainText("When should the return visit be?");
  await shot("visit_review", page);

  await page.getByRole("button", { name: "View summary" }).click();
  const approve = page.getByRole("button", { name: "Approve and send" });
  await expect(approve).toBeDisabled();
  await question.getByLabel("Answer").fill("Six weeks after the visit, around Dec 17");
  await question.getByRole("button", { name: "Save answer" }).click();
  await expect(question).toContainText("✓ Six weeks after the visit");
  await expect(approve).toBeEnabled();
  await approve.click();
  await expect(page.getByText(/Approved by staff-demo on Nov 5 at 9:00 AM · \d+ reminders scheduled/)).toBeVisible();
}

/** Advance 2 days: the CT reminder reaches Maria's simulated phone. */
export async function reminderOnPhone(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Advance 2 days ▸" }).click();
  await expect(page.getByTestId("dev-clock")).toHaveText("Dev clock: Sat Nov 7, 9:00 AM");
  await page.goto("/dev/phone?patient=1");
  await expect(page.getByTestId("sms-in").filter({ hasText: CT_REMINDER })).toBeVisible();
}

async function text(page: Page, body: string) {
  await expect(page.getByTestId("sms-in").first()).toBeVisible(); // thread loaded
  const before = await page.getByTestId("sms-in").count();
  await page.getByLabel("Reply").fill(body);
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("sms-in")).toHaveCount(before + 1);
}

/** Routine question: the chatbot quotes the plan. Worse symptoms: a fixed "call to schedule". */
export async function chatbotAndVisitAlert(page: Page, shot: Shot = noShot) {
  await page.setViewportSize({ width: 390, height: 560 });
  await text(page, "When is my CT due?");
  await expect(page.getByTestId("sms-in").last()).toHaveText(/^From your care plan: CT .*due Nov \d+\.$/);
  await expect(page.getByTestId("bot-label").last()).toHaveText("Care plan assistant · quoted from your plan");
  await text(page, "My nose is getting worse");
  await expect(page.getByTestId("sms-in").last()).toHaveText(
    "Thanks for telling us. This sounds like something your care team should check. " +
      "Please call Sample ENT Clinic at (555) 010-0100 to schedule an appointment. " +
      "You can also keep texting us here with questions.",
  );
  await shot("visit_phone_chat", page);
  await page.setViewportSize({ width: 1200, height: 700 });
  await page.goto("/");
  await expect(page.getByTestId("visit-alert")).toContainText("Maria Lopez may need a visit");
  await expect(page.getByTestId("visit-alert")).toContainText("“My nose is getting worse”");
  await page.goto("/dev/phone?patient=1");
}

/** The patient texts a warning sign: a fixed reply, and a red alert on the dashboard. */
export async function feverAlert(page: Page, shot: Shot = noShot) {
  await page.setViewportSize({ width: 390, height: 560 });
  await text(page, "I have a fever");
  await expect(page.getByTestId("sms-in").last()).toHaveText(
    "If this is an emergency, call 911 or go to the nearest emergency room. " +
      "Someone from Sample ENT Clinic will also call you soon.",
  );
  await shot("visit_phone_fever", page);
  await page.setViewportSize({ width: 1200, height: 700 });

  await page.goto("/");
  const alert = page.getByTestId("staff-alert");
  await expect(alert).toHaveCount(1);
  await expect(alert).toContainText("Maria Lopez texted a possible warning sign");
  await expect(alert).toContainText("“I have a fever”");
  const maria = page.getByTestId("patient-row").filter({ hasText: "Maria Lopez" });
  await expect(maria.getByText("⚠ Warning sign · call")).toBeVisible();
  await shot("visit_alert", page);
}
