// Typed client for the CareLoop FastAPI backend.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type ItemType =
  | "medication"
  | "test"
  | "referral"
  | "follow_up"
  | "warning_sign"
  | "procedure"
  | "instruction";

export interface Patient {
  id: number;
  display_name: string;
  phone: string;
}

export interface Item {
  id: number;
  plan_id: number;
  type: ItemType;
  description: string;
  due_date: string | null;
  frequency: string | null;
  source_quote: string | null;
  status: "pending" | "done";
  completed_at: string | null;
  edited: boolean;
}

export interface Reminder {
  id: number;
  item_id: number;
  send_at: string;
  sent_at: string | null;
  body: string;
}

export interface Plan {
  id: number;
  status: "draft" | "approved";
  title: string | null;
  note_id: number;
  note_text: string;
  patient: Patient;
  summary_text: string | null;
  summary_grade: number | null;
  approved_by: string | null;
  approved_at: string | null;
  patient_token: string | null;
  items: Item[];
  reminders: Reminder[];
  questions: Question[];
  visit_id: number | null;
}

export interface Question {
  id: number;
  question: string;
  item_description: string | null;
  answer: string | null;
  answered_by: string | null;
  answered_at: string | null;
}

export type Section = "S" | "O" | "A" | "P";
export type Router = "viterbi" | "greedy" | "vote";

export interface AgentStep {
  id: number;
  step: number;
  tool: string;
  input_summary: string;
  output_summary: string;
  duration_ms: number;
  status: "running" | "ok" | "warn" | "error";
}

export interface SoapResult {
  routed: { index: number; speaker: string; text: string; section: Section; probs: Record<Section, number> }[];
  sections: Record<Section, string>;
  router: Router;
  settings: { alpha: number | null; mu: number | null };
  timing_ms: number;
  source: "live" | "saved" | "mock";
}

export interface Visit {
  id: number;
  patient_id: number;
  plan_id: number | null;
  status: "queued" | "running" | "done" | "error";
  agent_mode: "real" | "replay";
  replay_source: "scripted" | "recorded" | null;
  final_message: string | null;
  lines: { index: number; speaker: "Doctor" | "Patient"; text: string }[];
  soap: SoapResult | null;
  steps: AgentStep[];
}

export interface ItemFields {
  type: ItemType;
  description: string;
  due_date: string | null;
  frequency: string | null;
}

export interface PatientTask {
  id: number;
  type: ItemType;
  description: string;
  due_date: string | null;
  frequency: string | null;
  status: "pending" | "done";
  completed_at: string | null;
}

export interface PatientPlan {
  clinic_name: string;
  approved_at: string;
  now: string;
  summary_text: string;
  tasks: PatientTask[];
  procedures: PatientTask[];
  instructions: string[];
  warning_signs: string[];
}

export interface SmsMessage {
  id: number;
  direction: "in" | "out";
  body: string;
  created_at: string;
  /** Outbound only: fixed template, plan text quoted by code, or Claude checked against the plan. */
  author: "template" | "bot_rules" | "bot_claude" | null;
}

export interface DashboardRow {
  patient: Patient;
  plan_id: number | null;
  plan_title: string | null;
  plan_status: "draft" | "approved" | null;
  done: number;
  total: number;
  next_due: { description: string; due_date: string } | null;
  overdue: { item_id: number; description: string; due_date: string }[];
  needs_reply: boolean;
  replies: { id: number; body: string; created_at: string }[];
  alerts: {
    id: number;
    kind: "warning_sign" | "needs_visit";
    detail: string;
    message: string | null;
    created_at: string;
  }[];
}

export interface Dashboard {
  now: string;
  totals: {
    active_plans: number;
    open_items: number;
    completed_this_week: number;
    overdue_items: number;
    replies_needing_staff: number;
    alerts: number;
  };
  rows: DashboardRow[];
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {}
    throw new Error(`${res.status}: ${detail}`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

const post = <T>(path: string, body?: unknown) =>
  call<T>(path, { method: "POST", body: body === undefined ? undefined : JSON.stringify(body) });

export const api = {
  patients: () => call<Patient[]>("/patients"),
  sampleNotes: () => call<{ name: string; text: string }[]>("/dev/sample-notes"),
  createNote: (patient_id: number, note_text: string) =>
    post<{ note_id: number }>("/notes", { patient_id, note_text }),
  extract: (noteId: number, title: string | null) =>
    post<{ plan_id: number; items: Item[]; dropped: number }>(`/notes/${noteId}/extract`, { title }),
  plans: () => call<Plan[]>("/plans"),
  plan: (id: number) => call<Plan>(`/plans/${id}`),
  editItem: (id: number, fields: Partial<ItemFields>) =>
    call<Item>(`/items/${id}`, { method: "PATCH", body: JSON.stringify(fields) }),
  deleteItem: (id: number) => call<void>(`/items/${id}`, { method: "DELETE" }),
  addItem: (planId: number, fields: ItemFields) => post<Item>(`/plans/${planId}/items`, fields),
  patientPlan: (token: string) => call<PatientPlan>(`/p/${token}`),
  markDone: (token: string, itemId: number) => post<PatientTask>(`/p/${token}/items/${itemId}/done`),
  outbox: (patientId: number) => call<SmsMessage[]>(`/dev/outbox?patient_id=${patientId}`),
  sendSms: async (from: string, body: string) => {
    const res = await fetch(`${API_URL}/webhooks/sms`, {
      method: "POST",
      body: new URLSearchParams({ From: from, Body: body }),
    });
    if (!res.ok) throw new Error(`${res.status}: ${res.statusText}`);
  },
  dashboard: () => call<Dashboard>("/dashboard"),
  resolveAlert: (id: number) => post<{ id: number }>(`/alerts/${id}/resolve`),
  sampleTranscripts: () => call<{ name: string; text: string }[]>("/dev/sample-transcripts"),
  startVisit: (patient_id: number, transcript: string, title: string | null) =>
    post<{ visit_id: number; plan_id: number; agent_mode: string }>("/visits/transcript", {
      patient_id,
      transcript,
      title,
    }),
  visit: (id: number) => call<Visit>(`/visits/${id}`),
  visitEventsUrl: (id: number) => `${API_URL}/visits/${id}/events`,
  routing: (visitId: number, router: Router) =>
    call<{ router: Router; source: string; sections: Section[] }>(`/visits/${visitId}/routing?router=${router}`),
  answerQuestion: (id: number, answer: string) => post<Question>(`/questions/${id}/answer`, { answer }),
  resolveMessage: (id: number) => post<{ id: number }>(`/messages/${id}/resolve`),
  clock: () => call<{ now: string }>("/dev/clock"),
  runReminders: (now?: string) =>
    post<{ now: string; sent: number; overdue: { item_id: number; description: string }[] }>(
      `/dev/run-reminders${now ? `?now=${encodeURIComponent(now)}` : ""}`,
    ),
  reset: () => post<{ patients: number }>("/dev/reset"),
  summary: (planId: number) =>
    post<{ summary_text: string; summary_grade: number }>(`/plans/${planId}/summary`),
  approve: (planId: number, approver_id = "staff-demo") =>
    post<{ status: string; patient_token: string; reminders: Reminder[] }>(`/plans/${planId}/approve`, {
      approver_id,
    }),
};
