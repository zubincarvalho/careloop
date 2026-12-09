"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { PageHeader, StaffShell } from "@/components/StaffShell";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export default function NewNotePage() {
  const router = useRouter();
  const patients = useLoad(api.patients).data ?? [];
  const samples = useLoad(api.sampleNotes).data ?? [];
  const [patientId, setPatientId] = useState<number | "">("");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!patientId || !text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      const { note_id } = await api.createNote(Number(patientId), text);
      const { plan_id } = await api.extract(note_id, title.trim() || null);
      router.push(`/plans/${plan_id}`);
    } catch (e) {
      setError(String(e));
      setBusy(false);
    }
  }

  const label = "mb-1.5 block text-xs font-semibold uppercase tracking-wide text-mute";
  const input = "w-full rounded-lg border border-line bg-white px-3 py-2 text-sm";

  return (
    <StaffShell active="new">
      <PageHeader title="New visit note" sub="Paste a synthetic note. Extraction drafts the items for review." />
      <Card className="max-w-3xl space-y-4 p-5">
        <div className="grid grid-cols-2 gap-4">
          <div>
            <label className={label} htmlFor="patient">Patient</label>
            <select
              id="patient"
              className={input}
              value={patientId}
              onChange={(e) => setPatientId(e.target.value ? Number(e.target.value) : "")}
            >
              <option value="">Choose a patient</option>
              {patients.map((p) => (
                <option key={p.id} value={p.id}>{p.display_name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className={label} htmlFor="title">Visit reason</label>
            <input
              id="title"
              className={input}
              placeholder="Chronic sinusitis"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
          </div>
        </div>
        <div>
          <div className="flex items-end justify-between">
            <label className={label} htmlFor="note">Visit note</label>
            {samples.length > 0 && (
              <select
                aria-label="Load sample note"
                className="mb-1.5 rounded-md border border-line bg-white px-2 py-1 text-xs text-mute"
                value=""
                onChange={(e) => {
                  const s = samples.find((x) => x.name === e.target.value);
                  if (s) setText(s.text);
                }}
              >
                <option value="">Load sample note…</option>
                {samples.map((s) => (
                  <option key={s.name} value={s.name}>{s.name}</option>
                ))}
              </select>
            )}
          </div>
          <textarea
            id="note"
            className={`${input} h-56 font-mono text-[13.5px] leading-relaxed`}
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Pt seen for…"
          />
        </div>
        {error && <p className="text-sm text-bad">{error}</p>}
        <div className="flex justify-end">
          <Button variant="primary" disabled={busy || !patientId || !text.trim()} onClick={submit}>
            {busy ? "Extracting…" : "Extract items"}
          </Button>
        </div>
      </Card>
    </StaffShell>
  );
}
