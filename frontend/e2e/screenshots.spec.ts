// Runs the demo flow and saves the six alpha screens to docs/screenshots/, named like docs/design/screenshots/.
import { test, type Page } from "@playwright/test";
import path from "node:path";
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

const OUT = path.resolve(__dirname, "../../docs/screenshots");

test.use({ deviceScaleFactor: 2, viewport: { width: 1200, height: 700 } });

test("capture alpha screenshots", async ({ page }) => {
  const shot = async (name: string, p: Page) => {
    await p.waitForLoadState("networkidle");
    await p.screenshot({ path: path.join(OUT, `${name}.png`), animations: "disabled" });
  };
  await resetDemo(page);
  await pasteAndExtract(page);
  await editAndApprove(page, shot);
  await checkSummaryGrade(page, shot);
  await openPatientView(page, shot, true);
  await advanceAndSeeReminder(page);
  await replyDone(page, shot);
  await advanceUntilOverdue(page, shot);
});
