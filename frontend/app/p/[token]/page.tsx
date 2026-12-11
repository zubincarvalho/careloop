"use client";

import { useParams } from "next/navigation";
import { useState } from "react";
import { api, type PatientTask } from "@/lib/api";
import { capitalize, parseLocal, shortDate } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";
import { cn } from "@/lib/utils";

function sameDay(a: string, b: string) {
  return parseLocal(a).toDateString() === parseLocal(b).toDateString();
}

function subLabel(task: PatientTask, now: string): string {
  if (task.status === "done" && task.completed_at) {
    return sameDay(task.completed_at, now) ? "Done today" : `Done ${shortDate(task.completed_at)}`;
  }
  if (task.type === "medication") return task.frequency ? capitalize(task.frequency) : "As directed";
  if (!task.due_date) return "";
  return task.type === "follow_up" ? `Around ${shortDate(task.due_date)}` : `By ${shortDate(task.due_date)}`;
}

export default function PatientPage() {
  const { token } = useParams<{ token: string }>();
  const { data: plan, error, reload } = useLoad(() => api.patientPlan(token), token);
  const [busy, setBusy] = useState<number | null>(null);

  if (error) {
    return (
      <div className="mx-auto max-w-[390px] p-6 text-sm text-mute">
        This link is not active. Please contact your clinic.
      </div>
    );
  }
  if (!plan) return null;

  const [intro, ...rest] = plan.summary_text.split(/\n\s*\n/);

  async function done(task: PatientTask) {
    if (task.status === "done") return;
    setBusy(task.id);
    try {
      await api.markDone(token, task.id);
      await reload();
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="mx-auto min-h-screen max-w-[390px] bg-white sm:border-x sm:border-line">
      <header className="border-b border-line px-[18px] py-3.5">
        <h1 className="text-[19px] font-bold">Your care plan</h1>
        <div className="text-[13px] text-mute">
          From {plan.clinic_name} · {shortDate(plan.approved_at)}
        </div>
      </header>
      <main className="px-[18px] py-4">
        <p className="mb-3.5 text-[14.5px] leading-normal">
          {intro.trim()} Check off each step when you finish it.
        </p>
        {plan.tasks.map((task) => {
          const isDone = task.status === "done";
          return (
            <button
              key={task.id}
              data-testid="task"
              onClick={() => done(task)}
              disabled={isDone || busy === task.id}
              className="mb-2.5 flex w-full items-center gap-3 rounded-[10px] border border-line p-3 text-left text-[14.5px]"
              aria-label={isDone ? `${task.description}, done` : `Mark ${task.description} done`}
            >
              <span
                className={cn(
                  "flex h-[22px] w-[22px] flex-none items-center justify-center rounded-md border-2 border-[#cbd5e1] text-[15px]",
                  isDone && "border-brand bg-brand text-white",
                )}
              >
                {isDone && "✓"}
              </span>
              <span>
                {capitalize(task.description)}
                <small className="block text-xs text-mute">{subLabel(task, plan.now)}</small>
              </span>
            </button>
          );
        })}
        {plan.procedures.length > 0 && (
          <div data-testid="procedures" className="mb-3 mt-4 rounded-[10px] bg-[#e0f2fe] p-3 text-[14px] text-[#075985]">
            <b>Your procedure</b>
            {plan.procedures.map((p) => (
              <div key={p.id}>
                {capitalize(p.description)}
                {p.due_date && ` · ${shortDate(p.due_date)}`}
              </div>
            ))}
          </div>
        )}
        {plan.instructions.length > 0 && (
          <div data-testid="instructions" className="mb-3 rounded-[10px] border border-line p-3 text-[14px]">
            <b>Do and don&apos;t</b>
            <ul className="ml-4 mt-1 list-disc">
              {plan.instructions.map((rule) => (
                <li key={rule}>{capitalize(rule)}</li>
              ))}
            </ul>
          </div>
        )}
        {plan.warning_signs.length > 0 && (
          <div className="rounded-[10px] bg-badbg p-3 text-[13.5px] leading-[1.45] text-[#7f1d1d]">
            <b>Go to the ER if you have:</b>
            <br />
            {plan.warning_signs.join("; ")}.
          </div>
        )}
        {rest.length > 0 && (
          <details className="mt-4 text-[14.5px] leading-normal">
            <summary className="cursor-pointer font-semibold text-brand">Read your full summary</summary>
            <div className="mt-2 whitespace-pre-line">{plan.summary_text}</div>
          </details>
        )}
      </main>
    </div>
  );
}
