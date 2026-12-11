import type { ItemType } from "./api";

export const TYPE_LABEL: Record<ItemType, string> = {
  medication: "Medication",
  test: "Test",
  referral: "Referral",
  follow_up: "Follow-up",
  warning_sign: "Warning sign",
  procedure: "Procedure",
  instruction: "Do / don't",
};

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];

/** Parse "2026-11-19" or "2026-11-19T09:00:00" as local wall-clock time, never shifting by timezone. */
export function parseLocal(value: string): Date {
  const [d, t = "00:00:00"] = value.split("T");
  const [y, m, day] = d.split("-").map(Number);
  const [hh, mm] = t.split(":").map(Number);
  return new Date(y, m - 1, day, hh, mm);
}

export function shortDate(value: string): string {
  const d = parseLocal(value);
  return `${MONTHS[d.getMonth()]} ${d.getDate()}`;
}

export function clockLabel(value: string): string {
  const d = parseLocal(value);
  return `${DAYS[d.getDay()]} ${MONTHS[d.getMonth()]} ${d.getDate()}, ${timeLabel(value)}`;
}

export function timeLabel(value: string): string {
  const d = parseLocal(value);
  const h = d.getHours() % 12 || 12;
  const ampm = d.getHours() < 12 ? "AM" : "PM";
  return `${h}:${String(d.getMinutes()).padStart(2, "0")} ${ampm}`;
}

export function capitalize(s: string): string {
  return s ? s[0].toUpperCase() + s.slice(1) : s;
}

export function formatPhone(e164: string): string {
  const m = e164.match(/^\+1(\d{3})(\d{3})(\d{4})$/);
  return m ? `+1 ${m[1]}-${m[2]}-${m[3]}` : e164;
}

/** Character ranges of each quote inside the note, ignoring differences in whitespace. */
export function quoteRanges(note: string, quotes: string[]): [number, number][] {
  const ranges: [number, number][] = [];
  for (const q of quotes) {
    const words = q.trim().split(/\s+/).filter(Boolean);
    if (!words.length) continue;
    const pattern = words.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+");
    const m = new RegExp(pattern).exec(note);
    if (m) ranges.push([m.index, m.index + m[0].length]);
  }
  ranges.sort((a, b) => a[0] - b[0]);
  const merged: [number, number][] = [];
  for (const r of ranges) {
    const last = merged[merged.length - 1];
    if (last && r[0] <= last[1]) last[1] = Math.max(last[1], r[1]);
    else merged.push([...r]);
  }
  return merged;
}

/** Local wall-clock ISO string without timezone, as the backend stores it. */
export function toLocalIso(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00`;
}

export function addDays(value: string, days: number): string {
  const d = parseLocal(value);
  d.setDate(d.getDate() + days);
  return toLocalIso(d);
}
