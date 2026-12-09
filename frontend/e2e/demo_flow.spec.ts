// The alpha demo flow from CLAUDE.md, end to end. Keep this passing.
import { test } from "@playwright/test";
import {
  advanceAndSeeReminder,
  advanceUntilOverdue,
  checkSummaryGrade,
  editAndApprove,
  openPatientView,
  pasteAndExtract,
  replyDone,
  resetDemo,
} from "./flow";

test("alpha demo flow", async ({ page }) => {
  await page.setViewportSize({ width: 1200, height: 700 });
  await resetDemo(page);
  await test.step("1-2. paste the sinusitis note, extract items with source quotes", () => pasteAndExtract(page));
  await test.step("3. edit one item and approve", () => editAndApprove(page));
  await test.step("4. summary shows with its reading grade", () => checkSummaryGrade(page));
  await test.step("5. patient view loads from the token link", () => openPatientView(page));
  await test.step("6. clock advances 2 days, CT reminder on the phone", () => advanceAndSeeReminder(page));
  await test.step("7. patient replies DONE, dashboard updates", () => replyDone(page));
  await test.step("8. clock passes a due date, overdue flag appears", () => advanceUntilOverdue(page));
});
