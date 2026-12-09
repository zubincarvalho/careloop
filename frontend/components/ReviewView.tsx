"use client";

import { useState } from "react";
import { ItemCard, ItemEditor } from "@/components/ItemCard";
import { PageHeader } from "@/components/StaffShell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, type Plan } from "@/lib/api";
import { quoteRanges } from "@/lib/format";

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
        <Card className="w-[46%] shrink-0 self-start">
          <div className="mb-2 text-[13px] font-semibold text-mute">VISIT NOTE</div>
          <HighlightedNote text={plan.note_text} quotes={quotes} />
        </Card>
        <div className="flex-1">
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
