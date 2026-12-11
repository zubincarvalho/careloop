"use client";

import { useState } from "react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import type { Item, ItemFields, ItemType } from "@/lib/api";
import { TYPE_LABEL, capitalize, shortDate } from "@/lib/format";
import { cn } from "@/lib/utils";

function meta(item: Item): string {
  let text: string;
  if (item.type === "warning_sign") text = "No reminder";
  else if (item.type === "medication") text = item.frequency ? capitalize(item.frequency) : "As directed";
  else if (item.type === "procedure") text = item.due_date ? `On ${shortDate(item.due_date)}` : "No date";
  else if (item.type === "instruction")
    text = item.due_date ? `Until ${shortDate(item.due_date)}` : "No end date";
  else text = item.due_date ? `Due ${shortDate(item.due_date)}` : "No due date";
  return item.edited ? `${text} · edited` : text;
}

export function ItemEditor({
  initial,
  onSave,
  onCancel,
  onDelete,
  saveLabel = "Save",
}: {
  initial: ItemFields;
  onSave: (fields: ItemFields) => Promise<void>;
  onCancel: () => void;
  onDelete?: () => Promise<void>;
  saveLabel?: string;
}) {
  const [f, setF] = useState<ItemFields>({
    type: initial.type,
    description: initial.description,
    due_date: initial.due_date,
    frequency: initial.frequency,
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const input = "rounded-md border border-line px-2 py-1.5 text-sm";
  const run = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <div className="flex gap-2">
        <select
          aria-label="Type"
          className={input}
          value={f.type}
          onChange={(e) => setF({ ...f, type: e.target.value as ItemType })}
        >
          {(Object.keys(TYPE_LABEL) as ItemType[]).map((t) => (
            <option key={t} value={t}>{TYPE_LABEL[t]}</option>
          ))}
        </select>
        <input
          aria-label="Due date"
          type="date"
          className={input}
          value={f.due_date ?? ""}
          onChange={(e) => setF({ ...f, due_date: e.target.value || null })}
        />
        <input
          aria-label="Frequency"
          className={cn(input, "flex-1")}
          placeholder="Frequency"
          value={f.frequency ?? ""}
          onChange={(e) => setF({ ...f, frequency: e.target.value || null })}
        />
      </div>
      <input
        aria-label="Description"
        className={cn(input, "w-full font-semibold")}
        value={f.description}
        onChange={(e) => setF({ ...f, description: e.target.value })}
      />
      {error && <p className="text-xs text-bad">{error}</p>}
      <div className="flex gap-2">
        <Button size="sm" variant="primary" disabled={busy || !f.description.trim()} onClick={() => run(() => onSave(f))}>
          {saveLabel}
        </Button>
        <Button size="sm" disabled={busy} onClick={onCancel}>Cancel</Button>
        {onDelete && (
          <Button size="sm" variant="danger" className="ml-auto" disabled={busy} onClick={() => run(onDelete)}>
            Delete
          </Button>
        )}
      </div>
    </div>
  );
}

export function ItemCard({
  item,
  editable,
  onSave,
  onDelete,
  sourceLine,
  onSourceClick,
}: {
  item: Item;
  editable: boolean;
  onSave: (fields: ItemFields) => Promise<void>;
  onDelete: () => Promise<void>;
  sourceLine?: number | null;
  onSourceClick?: () => void;
}) {
  const [editing, setEditing] = useState(false);
  return (
    <div
      data-testid="item-card"
      className={cn(
        "mb-[9px] rounded-[9px] border border-line bg-white px-3 py-[11px]",
        item.edited && "outline-2 outline-accent",
      )}
    >
      {editing ? (
        <ItemEditor
          initial={item}
          onSave={async (f) => {
            await onSave(f);
            setEditing(false);
          }}
          onCancel={() => setEditing(false)}
          onDelete={onDelete}
        />
      ) : (
        <div
          className={cn(editable && "cursor-pointer")}
          onClick={() => editable && setEditing(true)}
          title={editable ? "Click to edit" : undefined}
        >
          <div className="flex items-start justify-between">
            <Badge tone={item.type}>{TYPE_LABEL[item.type]}</Badge>
            <span className="text-[12.5px] text-mute">{meta(item)}</span>
          </div>
          <div className="mb-[3px] mt-[5px] text-[14.5px] font-semibold">{capitalize(item.description)}</div>
          <div className="text-[12.5px] italic text-mute">
            {item.source_quote ? `“${item.source_quote.replace(/\s+/g, " ")}”` : "Added by staff, no source quote"}
            {sourceLine != null && onSourceClick && (
              <button
                type="button"
                data-testid="source-link"
                className="ml-2 not-italic font-semibold text-brand hover:underline"
                onClick={(e) => {
                  e.stopPropagation();
                  onSourceClick();
                }}
              >
                Line {sourceLine} ↗
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
