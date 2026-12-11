"use client";

import type { Section } from "@/lib/api";
import { cn } from "@/lib/utils";

export const SECTION_LABEL: Record<Section, string> = {
  S: "Subjective",
  O: "Objective",
  A: "Assessment",
  P: "Plan",
};

const SECTION_TONE: Record<Section, string> = {
  S: "bg-[#dbeafe] text-[#1e40af]",
  O: "bg-[#fef3c7] text-[#92400e]",
  A: "bg-[#ede9fe] text-[#5b21b6]",
  P: "bg-[#ccfbf1] text-[#115e59]",
};

export function SectionChip({ section, changed }: { section: Section | null; changed?: boolean }) {
  return (
    <span
      title={section ? SECTION_LABEL[section] : "Not routed yet"}
      data-section={section ?? ""}
      className={cn(
        "inline-flex h-[22px] w-[22px] shrink-0 items-center justify-center rounded-md text-[11px] font-bold",
        section ? SECTION_TONE[section] : "bg-line text-mute",
        changed && "ring-2 ring-warn",
      )}
    >
      {section ?? "·"}
    </span>
  );
}

export interface TranscriptLine {
  index: number;
  speaker: string;
  text: string;
}

/** Transcript lines with one or more columns of S/O/A/P chips, e.g. Greedy next to Viterbi. */
export function TranscriptView({
  lines,
  columns,
  highlighted = new Set<number>(),
  active = null,
}: {
  lines: TranscriptLine[];
  columns: { label: string; sections: (Section | null)[] | null }[];
  highlighted?: Set<number>;
  active?: number | null;
}) {
  const compare = columns.length > 1;
  return (
    <div className="text-[13.5px] leading-[1.55]">
      {compare && (
        <div className="mb-1 flex gap-1 text-[10.5px] font-semibold uppercase tracking-wide text-mute">
          {columns.map((c) => (
            <span key={c.label} className="w-[22px] text-center" title={c.label}>
              {c.label.slice(0, 3)}
            </span>
          ))}
        </div>
      )}
      {lines.map((line) => {
        const first = columns[0]?.sections?.[line.index] ?? null;
        return (
          <div
            key={line.index}
            id={`line-${line.index}`}
            data-testid="transcript-line"
            className={cn(
              "flex scroll-mt-24 items-start gap-1 rounded-md px-1 py-[3px] transition-colors",
              highlighted.has(line.index) && "bg-[#fefce8]",
              active === line.index && "bg-[#fef08a] ring-2 ring-[#facc15]",
            )}
          >
            {columns.map((c) => {
              const s = c.sections?.[line.index] ?? null;
              return <SectionChip key={c.label} section={s} changed={compare && s !== first} />;
            })}
            <span className="ml-1.5 w-6 shrink-0 text-right text-[11px] text-mute">{line.index}</span>
            <span className="ml-1">
              <b className={line.speaker === "Doctor" ? "text-brand" : "text-ink"}>{line.speaker}:</b>{" "}
              {line.text}
            </span>
          </div>
        );
      })}
    </div>
  );
}

export function parseLines(text: string): TranscriptLine[] {
  const out: TranscriptLine[] = [];
  for (const raw of text.split("\n")) {
    const m = raw.match(/^\s*(Doctor|Patient|Dr|Pt)\.?\s*:\s*(.+)$/i);
    if (m) {
      const speaker = /^d/i.test(m[1]) ? "Doctor" : "Patient";
      out.push({ index: out.length, speaker, text: m[2].trim() });
    } else if (raw.trim() && out.length) {
      out[out.length - 1].text += ` ${raw.trim()}`;
    }
  }
  return out;
}

/** Index of the first line that contains the quote, ignoring repeated spaces. */
export function lineForQuote(lines: TranscriptLine[], quote: string | null): number | null {
  if (!quote) return null;
  const q = quote.replace(/\s+/g, " ").trim();
  const hit = lines.find((l) => l.text.replace(/\s+/g, " ").includes(q));
  return hit ? hit.index : null;
}
