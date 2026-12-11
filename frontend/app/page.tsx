"use client";

import Link from "next/link";
import { Fragment, useState } from "react";
import { DevClock } from "@/components/DevClock";
import { PageHeader, StaffShell } from "@/components/StaffShell";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, type DashboardRow } from "@/lib/api";
import { capitalize, formatPhone, shortDate, timeLabel } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";
import { cn } from "@/lib/utils";

function Stat({ value, label, tone }: { value: number; label: string; tone?: string }) {
  return (
    <Card className="flex-1" data-testid="stat">
      <b className={cn("block text-[28px]", tone)}>{value}</b>
      <span className="text-[13px] text-mute">{label}</span>
    </Card>
  );
}

function ReplyBadge({ onClick }: { onClick: () => void }) {
  return (
    <button type="button" onClick={onClick} title="Show the reply">
      <Badge tone="warn" className="ml-1 cursor-pointer hover:underline">Needs reply</Badge>
    </button>
  );
}

function Flag({ row, onReply }: { row: DashboardRow; onReply: () => void }) {
  if (row.alerts.some((a) => a.kind === "warning_sign")) return <Badge tone="bad">⚠ Warning sign · call</Badge>;
  if (row.alerts.length) return <Badge tone="warn">May need a visit · call</Badge>;
  if (!row.plan_status) return <Badge>No plan</Badge>;
  if (row.plan_status === "draft") return <Badge tone="warn">Draft · needs approval</Badge>;
  if (row.overdue.length) return <Badge tone="bad">{row.overdue.length} overdue · call</Badge>;
  if (row.needs_reply) return <ReplyBadge onClick={onReply} />;
  return <Badge tone="ok">On track</Badge>;
}

export default function DashboardPage() {
  const { data, error, reload } = useLoad(api.dashboard);
  const [openReplies, setOpenReplies] = useState<number | null>(null);
  const toggle = (id: number) => setOpenReplies((cur) => (cur === id ? null : id));
  const resolve = async (messageId: number) => {
    await api.resolveMessage(messageId);
    reload();
  };
  const anyOverdue = (data?.totals.overdue_items ?? 0) > 0;
  const th = "border-b border-line px-3 py-2.5 text-left text-xs font-semibold uppercase tracking-[.04em] text-mute";
  const td = "border-b border-line p-3";

  return (
    <StaffShell active="dashboard">
      <PageHeader
        title="Clinic dashboard"
        sub="Sample ENT clinic · synthetic data"
        right={data && <DevClock now={data.now} onAdvanced={reload} />}
      />
      {error && <p className="text-sm text-bad">{error}</p>}
      {data && (
        <>
          {data.rows
            .flatMap((r) => r.alerts.map((a) => ({ ...a, patient: r.patient })))
            .sort((a, b) => Number(b.kind === "warning_sign") - Number(a.kind === "warning_sign"))
            .map((a) => {
            const urgent = a.kind === "warning_sign";
            return (
              <div
                key={a.id}
                data-testid={urgent ? "staff-alert" : "visit-alert"}
                className={cn(
                  "mb-3 flex items-start justify-between rounded-[10px] border px-4 py-3 text-sm",
                  urgent ? "border-bad bg-badbg text-bad" : "border-warn bg-warnbg text-warn",
                )}
              >
                <div>
                  <b>
                    {urgent
                      ? `⚠ ${a.patient.display_name} texted a possible warning sign`
                      : `${a.patient.display_name} may need a visit`}
                  </b>
                  <span className="ml-2 text-xs">{timeLabel(a.created_at)}</span>
                  {a.message && <div className="mt-1 text-ink">“{a.message}”</div>}
                  <div className="mt-1 text-xs">
                    {a.detail}. Call {formatPhone(a.patient.phone)}.{" "}
                    {urgent
                      ? "The patient got a fixed reply to call 911 or go to the ER if it is an emergency, and that the clinic will call."
                      : "The patient got a fixed reply asking them to call to schedule an appointment."}{" "}
                    No advice was sent.
                  </div>
                </div>
                <Button
                  size="sm"
                  variant={urgent ? "danger" : "default"}
                  onClick={async () => { await api.resolveAlert(a.id); reload(); }}
                >
                  {urgent ? "Mark called" : "Mark handled"}
                </Button>
              </div>
            );
          })}
          <div className="mb-[18px] flex gap-4">
            <Stat value={data.totals.active_plans} label="Active care plans" />
            <Stat value={data.totals.open_items} label="Open items" />
            {anyOverdue ? (
              <Stat value={data.totals.overdue_items} label="Overdue items" tone="text-bad" />
            ) : (
              <Stat value={data.totals.completed_this_week} label="Completed this week" tone="text-ok" />
            )}
            <Stat value={data.totals.replies_needing_staff} label="Replies needing staff" tone="text-warn" />
          </div>
          <Card className="p-1">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr>
                  <th className={th}>Patient</th>
                  <th className={th}>Plan</th>
                  <th className={th}>Progress</th>
                  <th className={th}>{anyOverdue ? "Overdue" : "Next due"}</th>
                  <th className={th}>Flags</th>
                </tr>
              </thead>
              <tbody>
                {data.rows.map((row) => (
                  <Fragment key={row.patient.id}>
                  <tr
                    data-testid="patient-row"
                    className={cn(row.overdue.length > 0 && "bg-[#fff7f7]", "last:[&>td]:border-0")}
                  >
                    <td className={td}>
                      <b>{row.patient.display_name}</b>
                      {!anyOverdue && (
                        <>
                          <br />
                          <span className="text-xs text-mute">{formatPhone(row.patient.phone)}</span>
                        </>
                      )}
                    </td>
                    <td className={td}>
                      {row.plan_id ? (
                        <Link href={`/plans/${row.plan_id}`} className="hover:underline">
                          {row.plan_title ?? "Care plan"}
                        </Link>
                      ) : (
                        <Link href="/notes/new" className="text-brand hover:underline">
                          Add visit note
                        </Link>
                      )}
                    </td>
                    <td className={td}>
                      {row.total > 0 && (
                        <>
                          <span className="inline-block h-2 w-[120px] overflow-hidden rounded bg-line align-middle">
                            <i className="block h-full bg-brand" style={{ width: `${(100 * row.done) / row.total}%` }} />
                          </span>{" "}
                          {row.done} of {row.total}
                        </>
                      )}
                    </td>
                    <td className={td}>
                      {anyOverdue ? (
                        row.overdue.length ? (
                          row.overdue.map((o) => (
                            <div key={o.item_id}>
                              {capitalize(o.description)} · due {shortDate(o.due_date)}
                            </div>
                          ))
                        ) : (
                          <span className="text-mute">None</span>
                        )
                      ) : row.next_due ? (
                        `${capitalize(row.next_due.description)} · ${shortDate(row.next_due.due_date)}`
                      ) : (
                        <span className="text-mute">None</span>
                      )}
                    </td>
                    <td className={td}>
                      <Flag row={row} onReply={() => toggle(row.patient.id)} />
                      {row.needs_reply && (row.overdue.length > 0 || row.plan_status !== "approved") && (
                        <ReplyBadge onClick={() => toggle(row.patient.id)} />
                      )}
                    </td>
                  </tr>
                  {openReplies === row.patient.id &&
                    row.replies.map((m) => (
                      <tr key={m.id} data-testid="staff-reply">
                        <td className={td} />
                        <td className={td} colSpan={3}>
                          <span className="text-xs text-mute">
                            Patient texted at {timeLabel(m.created_at)}, {shortDate(m.created_at)}:
                          </span>
                          <br />“{m.body}”
                          <br />
                          <span className="text-xs text-mute">
                            Call {formatPhone(row.patient.phone)} from the clinic line, then mark it handled.
                          </span>
                        </td>
                        <td className={td}>
                          <Button size="sm" onClick={() => resolve(m.id)}>
                            Mark handled
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </Fragment>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
    </StaffShell>
  );
}
