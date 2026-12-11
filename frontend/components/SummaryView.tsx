"use client";

import { useState } from "react";
import { QuestionsCard } from "@/components/QuestionsCard";
import { PageHeader } from "@/components/StaffShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, type Item, type Plan } from "@/lib/api";
import { capitalize, shortDate, timeLabel } from "@/lib/format";

const TARGET_GRADE = 6;

function plannedTiming(item: Item): string {
  switch (item.type) {
    case "medication":
      if (item.frequency) return "Daily 9:00 AM · 7 days from its start";
      return item.due_date ? "One reminder on its date" : "No reminder, no frequency";
    case "test":
    case "referral":
      return item.due_date ? "2 days after approval, 2 days before due" : "2 days after approval";
    case "follow_up":
      return item.due_date ? "7 days before due" : "No reminder, no due date";
    case "procedure":
      return item.due_date ? "7 days and 1 day before" : "No reminder, no date";
    case "instruction":
      return item.due_date ? "Day after approval, day before it ends" : "Day after approval and 3 days after";
    default:
      return "Summary only";
  }
}

function sentTiming(item: Item, plan: Plan): string {
  if (item.type === "warning_sign") return "Summary only";
  const rs = plan.reminders.filter((r) => r.item_id === item.id);
  if (!rs.length) return "No reminder";
  if (item.type === "medication") return `Daily 9:00 AM · ${rs.length} days`;
  return rs.map((r) => shortDate(r.send_at)).join(", ");
}

export function SummaryView({
  plan,
  reload,
  onBack,
}: {
  plan: Plan;
  reload: () => Promise<void>;
  onBack?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const approved = plan.status === "approved";
  const openQuestions = (plan.questions ?? []).filter((q) => !q.answer).length;
  const grade = plan.summary_grade ?? 0;
  const link = plan.patient_token ? `/p/${plan.patient_token}` : null;

  async function approve() {
    setBusy(true);
    setError(null);
    try {
      await api.approve(plan.id);
      await reload();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function copyLink() {
    if (!link) return;
    await navigator.clipboard?.writeText(`${window.location.origin}${link}`).catch(() => {});
    setCopied(true);
  }

  const header = approved ? (
    <div className="flex items-center gap-3">
      {link && (
        <a href={link} target="_blank" className="text-sm font-semibold text-brand hover:underline">
          Open patient view
        </a>
      )}
      <Button onClick={copyLink}>{copied ? "Link copied" : "Copy patient link"}</Button>
    </div>
  ) : (
    <div className="flex gap-2">
      <Button onClick={onBack} disabled={busy}>
        Back to items
      </Button>
      <Button
        variant="primary"
        onClick={approve}
        disabled={busy || openQuestions > 0}
        title={openQuestions ? "Answer the agent's questions first" : undefined}
      >
        {busy ? "Approving…" : "Approve and send"}
      </Button>
    </div>
  );

  return (
    <>
      <PageHeader
        title={`Care plan · ${plan.patient.display_name}`}
        sub={`${plan.title ?? "Visit"} · ${plan.items.length} items`}
        right={header}
      />
      {approved && plan.approved_at ? (
        <div className="mb-3.5 rounded-lg bg-okbg px-3.5 py-2.5 text-sm font-semibold text-ok">
          ✓ Approved by {plan.approved_by} on {shortDate(plan.approved_at)} at {timeLabel(plan.approved_at)} ·{" "}
          {plan.reminders.length} reminders scheduled
        </div>
      ) : (
        <div className="mb-3.5 rounded-lg bg-warnbg px-3.5 py-2.5 text-sm font-semibold text-warn">
          Draft · nothing reaches the patient until you approve the items and this summary
        </div>
      )}
      {error && <p className="mb-3 text-sm text-bad">{error}</p>}
      <QuestionsCard questions={plan.questions ?? []} editable={!approved} onAnswered={reload} />
      <div className="flex gap-4">
        <Card className="flex-[1.35] self-start">
          <div className="mb-2.5 flex justify-between">
            <b>Patient summary</b>
            <Badge tone={grade <= TARGET_GRADE ? "ok" : "warn"} data-testid="grade">
              Reading grade {grade.toFixed(1)}
              {grade > TARGET_GRADE && " · above target 6"}
            </Badge>
          </div>
          <div className="whitespace-pre-line text-base leading-[1.6]">{plan.summary_text}</div>
        </Card>
        <Card className="flex-1 self-start">
          <b>Reminder schedule</b>
          <table className="mt-2 w-full border-collapse text-[13px]">
            <tbody>
              {plan.items.map((item) => (
                <tr key={item.id} className="border-b border-line last:border-0">
                  <td className="py-3 pr-3">{capitalize(item.description)}</td>
                  <td className={`whitespace-nowrap py-3 ${item.type === "warning_sign" ? "text-mute" : ""}`}>
                    {approved ? sentTiming(item, plan) : plannedTiming(item)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      </div>
    </>
  );
}
