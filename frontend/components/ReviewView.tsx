"use client";

import { useState } from "react";
import { ItemCard, ItemEditor } from "@/components/ItemCard";
import { QuestionsCard } from "@/components/QuestionsCard";
import { SoapDraftCard } from "@/components/SoapDraftCard";
import { lineForQuote, TranscriptView } from "@/components/TranscriptView";
import { PageHeader } from "@/components/StaffShell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, type Plan, type Visit } from "@/lib/api";
import { quoteRanges } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";

function HighlightedNote({ text, quotes }: { text: string; quotes: string[] }) {
  const parts: React.ReactNode[] = [];
  let at = 0;
  quoteRanges(text, quotes).forEach(([s, e], i) => {
    if (s > at) parts.push(text.slice(at, s));
    parts.push(<mark key={i}>{text.slice(s, e)}</mark>);
    at = e;
  });
  parts.push(text.slice(at));
  return <div className="whitespace-pre-wrap font-mono text-[13.5px] leading-[1.75]">{parts}</div>;
}

export function ReviewView({
  plan,
  reload,
  actions,
}: {
  plan: Plan;
  reload: () => Promise<void>;
  actions?: React.ReactNode;
}) {
  const [adding, setAdding] = useState(false);
  const [activeLine, setActiveLine] = useState<number | null>(null);
  const visit: Visit | null = useLoad(
    () => (plan.visit_id ? api.visit(plan.visit_id) : Promise.resolve(null)),
    plan.visit_id,
  ).data;
  const lineOf = (quote: string | null) => (visit ? lineForQuote(visit.lines, quote) : null);
  const showLine = (line: number) => {
    setActiveLine(line);
    document.getElementById(`line-${line}`)?.scrollIntoView({ behavior: "smooth", block: "center" });
  };
  const quotes = plan.items.map((i) => i.source_quote).filter((q): q is string => !!q);
  const n = plan.items.length;

  return (
    <>
      <PageHeader
        title="Review extracted items"
        sub={`${plan.patient.display_name} · Draft plan · ${n} ${n === 1 ? "item" : "items"} found`}
        right={
          <div className="flex gap-2">
            <Button onClick={() => setAdding(true)}>+ Add item</Button>
            {actions}
          </div>
        }
      />
      <div className="flex gap-4">
        {visit ? (
          <div className="w-[50%] shrink-0 space-y-4 self-start">
            <Card>
              <div className="mb-2 text-[13px] font-semibold text-mute">VISIT TRANSCRIPT</div>
              <TranscriptView
                lines={visit.lines}
                columns={[{ label: "Viterbi", sections: visit.soap?.routed.map((r) => r.section) ?? null }]}
                highlighted={new Set(plan.items.map((i) => lineOf(i.source_quote)).filter((n): n is number => n !== null))}
                active={activeLine}
              />
            </Card>
            {visit.soap && <SoapDraftCard soap={visit.soap} />}
          </div>
        ) : (
          <Card className="w-[46%] shrink-0 self-start">
            <div className="mb-2 text-[13px] font-semibold text-mute">VISIT NOTE</div>
            <HighlightedNote text={plan.note_text} quotes={quotes} />
          </Card>
        )}
        <div className="flex-1">
          <QuestionsCard questions={plan.questions ?? []} editable={plan.status === "draft"} onAnswered={reload} />
          {adding && (
            <div className="mb-[9px] rounded-[9px] border border-line bg-white px-3 py-[11px]">
              <ItemEditor
                initial={{ type: "medication", description: "", due_date: null, frequency: null }}
                saveLabel="Add item"
                onSave={async (f) => {
                  await api.addItem(plan.id, f);
                  setAdding(false);
                  await reload();
                }}
                onCancel={() => setAdding(false)}
              />
            </div>
          )}
          {plan.items.map((item) => (
            <ItemCard
              key={item.id}
              item={item}
              editable={plan.status === "draft"}
              sourceLine={lineOf(item.source_quote)}
              onSourceClick={() => {
                const line = lineOf(item.source_quote);
                if (line !== null) showLine(line);
              }}
              onSave={async (f) => {
                await api.editItem(item.id, f);
                await reload();
              }}
              onDelete={async () => {
                await api.deleteItem(item.id);
                await reload();
              }}
            />
          ))}
          {n === 0 && !adding && (
            <p className="text-sm text-mute">No items found in this note. Add one if something was missed.</p>
          )}
        </div>
      </div>
    </>
  );
}
