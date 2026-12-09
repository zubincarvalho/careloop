// The 8-step alpha demo flow from CLAUDE.md, shared by demo_flow.spec.ts and screenshots.spec.ts.
import { expect, type Page } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";
import { API } from "../playwright.config";

export const SINUS_NOTE = fs.readFileSync(
  path.resolve(__dirname, "../../fixtures/notes/001_ent_sinusitis.txt"),
  "utf8",
);
export const EDITED_CT = "Schedule CT scan of sinuses, no contrast";

type Shot = (name: string, page: Page) => Promise<void>;
const noShot: Shot = async () => {};

export async function resetDemo(page: Page) {
  const res = await page.request.post(`${API}/dev/reset`);
  expect(res.ok()).toBeTruthy();
}

/** Steps 1 and 2: paste the sinusitis note and get items with source quotes. Returns plan id. */
export async function pasteAndExtract(page: Page): Promise<number> {
  await page.goto("/notes/new");
  await page.getByLabel("Patient").selectOption({ label: "Maria Lopez" });
  await page.getByLabel("Visit reason").fill("Chronic sinusitis");
  await page.getByLabel("Visit note").fill(SINUS_NOTE);
  await page.getByRole("button", { name: "Extract items" }).click();
  await page.waitForURL(/\/plans\/\d+$/);
  const cards = page.getByTestId("item-card");
  await expect(cards).toHaveCount(5);
  await expect(page.getByText("Maria Lopez · Draft plan · 5 items found")).toBeVisible();
  for (const quote of [
    "“Saline rinse daily.”",
    "“Order CT sinus without contrast, to be completed within 2 weeks.”",
    "“RTC 6 weeks to review CT.”",
  ]) {
    await expect(page.getByText(quote)).toBeVisible();
  }
  expect(await page.locator("mark").count()).toBeGreaterThanOrEqual(4);
  return Number(page.url().split("/").pop());
}

/** Step 3: edit the CT item, generate the summary, approve. */
export async function editAndApprove(page: Page, shot: Shot = noShot) {
  // Pin the card by position: once it switches to edit mode its text lives in input values.
  const ct = page.getByTestId("item-card").nth(2);
  await expect(ct).toContainText("CT sinus without contrast");
  await ct.getByText("CT sinus without contrast", { exact: true }).click();
  await ct.getByLabel("Description").fill(EDITED_CT);
  await ct.getByRole("button", { name: "Save" }).click();
  const edited = page.getByTestId("item-card").filter({ hasText: EDITED_CT });
  await expect(edited.getByText("Due Nov 19 · edited")).toBeVisible();
  await shot("review", page);

  await page.getByRole("button", { name: "Generate summary" }).click();
  await expect(page.getByText("Patient summary")).toBeVisible();
  await expect(page.getByText(/Draft · nothing reaches the patient/)).toBeVisible();
  await page.getByRole("button", { name: "Approve and send" }).click();
  await expect(page.getByText(/Approved by staff-demo on Nov 5 at 9:00 AM · \d+ reminders scheduled/)).toBeVisible();
}

/** Step 4: the summary shows with its reading grade, at or below 6. Returns the grade. */
export async function checkSummaryGrade(page: Page, shot: Shot = noShot): Promise<number> {
  const chip = page.getByTestId("grade");
  await expect(chip).toHaveText(/Reading grade \d+\.\d/);
  const grade = Number((await chip.textContent())!.match(/(\d+\.\d)/)![1]);
  expect(grade).toBeLessThanOrEqual(6);
  await expect(page.getByText(EDITED_CT).first()).toBeVisible();
  await shot("summary", page);
  return grade;
}

/** Step 5: the patient view loads from the token link. Returns the link path. */
export async function openPatientView(page: Page, shot: Shot = noShot, tapMeds = false): Promise<string> {
  const href = await page.getByRole("link", { name: "Open patient view" }).getAttribute("href");
  expect(href).toMatch(/^\/p\/[\w-]+$/);
  await page.setViewportSize({ width: 390, height: 560 });
  await page.goto(href!);
  await expect(page.getByRole("heading", { name: "Your care plan" })).toBeVisible();
  await expect(page.getByTestId("task")).toHaveCount(4);
  await expect(page.getByText("Go to the ER if you have:")).toBeVisible();
  if (tapMeds) {
    for (const name of ["fluticasone", "saline"]) {
      await page.getByRole("button", { name: new RegExp(`Mark ${name}`, "i") }).click();
    }
    await expect(page.getByText("Done today")).toHaveCount(2);
  }
  await shot("patient", page);
  await page.setViewportSize({ width: 1200, height: 700 });
  return href!;
}

async function advance(page: Page) {
  const before = await page.getByTestId("dev-clock").textContent();
  await page.getByRole("button", { name: "Advance 2 days ▸" }).click();
  await expect(page.getByTestId("dev-clock")).not.toHaveText(before!);
}

/** Step 6: advance the dev clock 2 days; the CT reminder appears on the simulated phone. */
export async function advanceAndSeeReminder(page: Page) {
  await page.goto("/");
  await expect(page.getByTestId("dev-clock")).toHaveText("Dev clock: Thu Nov 5, 9:00 AM");
  await advance(page);
  await expect(page.getByTestId("dev-clock")).toHaveText("Dev clock: Sat Nov 7, 9:00 AM");
  await page.goto("/dev/phone?patient=1");
  await expect(
    page.getByTestId("sms-in").filter({ hasText: "Time to schedule your CT scan of sinuses, no contrast. Reply DONE once it is booked." }),
  ).toBeVisible();
}

/** Step 7: the patient replies DONE and the dashboard updates. */
export async function replyDone(page: Page, shot: Shot = noShot) {
  await page.setViewportSize({ width: 390, height: 560 });
  await page.getByLabel("Reply").fill("DONE");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByTestId("sms-in").last()).toHaveText(
    "Thanks, we marked CT scan of sinuses, no contrast as done.",
  );
  await shot("phone", page);
  await page.setViewportSize({ width: 1200, height: 700 });

  await page.goto("/");
  const maria = page.getByTestId("patient-row").filter({ hasText: "Maria Lopez" });
  await expect(maria.getByText(/\d of 4/)).toBeVisible();
  await expect(maria.getByText("Return visit to review CT · Dec 17")).toBeVisible();
  await expect(maria.getByText("On track")).toBeVisible();
  await shot("dashboard", page);
}

/** Step 8: advance past a due date until an overdue flag appears. */
export async function advanceUntilOverdue(page: Page, shot: Shot = noShot) {
  const flag = page.getByTestId("patient-row").getByText(/\d+ overdue · call/);
  for (let i = 0; i < 6 && !(await flag.count()); i++) await advance(page);
  await expect(flag.first()).toBeVisible();
  await expect(page.getByText("Overdue items")).toBeVisible();
  const james = page.getByTestId("patient-row").filter({ hasText: "James Chen" });
  await expect(james.getByText(/Audiogram · due Nov 9/)).toBeVisible();
  await shot("overdue", page);
}
