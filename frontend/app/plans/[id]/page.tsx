"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { ReviewView } from "@/components/ReviewView";
import { StaffShell } from "@/components/StaffShell";
import { SummaryView } from "@/components/SummaryView";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export default function PlanPage() {
  const { id } = useParams<{ id: string }>();
  const { data: plan, error, reload } = useLoad(() => api.plan(Number(id)), id);
  const [reviewing, setReviewing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  async function generate() {
    setBusy(true);
    setActionError(null);
    try {
      await api.summary(Number(id));
      await reload();
      setReviewing(false);
    } catch (e) {
      setActionError(String(e));
    } finally {
      setBusy(false);
    }
  }

  const showSummary = plan && (plan.status === "approved" || (plan.summary_text && !reviewing));

  return (
    <StaffShell active={plan?.status === "approved" ? "plans" : plan?.visit_id ? "visit" : "new"}>
      {(error || actionError) && <p className="mb-3 text-sm text-bad">{error ?? actionError}</p>}
      {plan && showSummary && <SummaryView plan={plan} reload={reload} onBack={() => setReviewing(true)} />}
      {plan && !showSummary && (
        <ReviewView
          plan={plan}
          reload={reload}
          actions={
            <>
              {plan.summary_text && <Button onClick={() => setReviewing(false)}>View summary</Button>}
              <Button variant="primary" onClick={generate} disabled={busy || plan.items.length === 0}>
                {busy ? "Generating…" : plan.summary_text ? "Regenerate summary" : "Generate summary"}
              </Button>
            </>
          }
        />
      )}
    </StaffShell>
  );
}
