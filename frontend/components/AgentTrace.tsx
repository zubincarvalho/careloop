import type { AgentStep } from "@/lib/api";
import { cn } from "@/lib/utils";

const STATUS: Record<AgentStep["status"], string> = {
  running: "bg-line text-mute",
  ok: "bg-okbg text-ok",
  warn: "bg-warnbg text-warn",
  error: "bg-badbg text-bad",
};

export function AgentTrace({ steps, running }: { steps: AgentStep[]; running: boolean }) {
  return (
    <ol className="space-y-2">
      {steps.map((s) => (
        <li
          key={s.id}
          data-testid="agent-step"
          data-tool={s.tool}
          data-status={s.status}
          className="rounded-[9px] border border-line bg-white px-3 py-2"
        >
          <div className="flex min-w-0 items-center gap-2">
            <span className="w-5 text-right text-xs text-mute">{s.step}</span>
            <code className="font-mono text-[13px] font-semibold">{s.tool}</code>
            {s.input_summary && (
              <span className="min-w-0 truncate text-xs text-mute" title={s.input_summary}>
                {s.input_summary}
              </span>
            )}
            <span className="ml-auto flex shrink-0 items-center gap-2">
              {s.status !== "running" && <span className="text-xs text-mute">{s.duration_ms} ms</span>}
              <span className={cn("rounded-full px-2 py-[2px] text-[11px] font-semibold", STATUS[s.status])}>
                {s.status === "running" ? <span className="animate-pulse">running…</span> : s.status}
              </span>
            </span>
          </div>
          {s.output_summary && <div className="ml-7 mt-1 text-[13px]">{s.output_summary}</div>}
        </li>
      ))}
      {running && steps.length === 0 && (
        <li className="animate-pulse text-sm text-mute">Starting the agent…</li>
      )}
    </ol>
  );
}
