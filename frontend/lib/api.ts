// Typed client for the CareLoop FastAPI backend.

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type ItemType = "medication" | "test" | "referral" | "follow_up" | "warning_sign";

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
  warning_signs: string[];
}

export interface SmsMessage {
  id: number;
  direction: "in" | "out";
  body: string;
  created_at: string;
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
}

export interface Dashboard {
  now: string;
  totals: {
    active_plans: number;
    open_items: number;
    completed_this_week: number;
    overdue_items: number;
    replies_needing_staff: number;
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
