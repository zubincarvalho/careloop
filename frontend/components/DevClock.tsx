"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { addDays, clockLabel } from "@/lib/format";

/** Dev clock readout and fast-forward button. Sends due reminders and refreshes the caller. */
export function DevClock({ now, onAdvanced }: { now: string; onAdvanced: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  async function advance() {
    setBusy(true);
    try {
      await api.runReminders(addDays(now, 2));
      await onAdvanced();
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="text-right text-[13px] text-mute">
      <span data-testid="dev-clock">Dev clock: {clockLabel(now)}</span>
      <br />
      <Button className="mt-1.5 text-mute" onClick={advance} disabled={busy}>
        {busy ? "Advancing…" : "Advance 2 days ▸"}
      </Button>
    </div>
  );
}
