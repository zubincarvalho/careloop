"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { AgentTrace } from "@/components/AgentTrace";
import { PageHeader, StaffShell } from "@/components/StaffShell";
import { parseLines, TranscriptView, type TranscriptLine } from "@/components/TranscriptView";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { api, type AgentStep, type Section, type Visit } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

type Phase = "idle" | "recording" | "running" | "done" | "error";
const LINE_MS = 380;

export default function NewVisitPage() {
  const patients = useLoad(api.patients).data ?? [];
  const samples = useLoad(api.sampleTranscripts).data ?? [];
  const [patientId, setPatientId] = useState<number | "">("");
  const [sample, setSample] = useState("");
  const [text, setText] = useState("");
  const [phase, setPhase] = useState<Phase>("idle");
  const [shown, setShown] = useState<TranscriptLine[]>([]);
  const [visit, setVisit] = useState<Visit | null>(null);
  const [steps, setSteps] = useState<AgentStep[]>([]);
  const [compare, setCompare] = useState(false);
  const [greedy, setGreedy] = useState<Section[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);
  const source = useRef<EventSource | null>(null);

  useEffect(() => () => {
    if (timer.current) clearInterval(timer.current);
    source.current?.close();
  }, []);

  const chosen = sample || samples[0]?.name || "";

  async function startAgent(transcript: string) {
    setPhase("running");
    setError(null);
    try {
      const started = await api.startVisit(Number(patientId), transcript, null);
      setVisit(await api.visit(started.visit_id));
      const es = new EventSource(api.visitEventsUrl(started.visit_id));
      source.current = es;
      es.addEventListener("step", async (e) => {
        const step: AgentStep = JSON.parse((e as MessageEvent).data);
        setSteps((cur) => [...cur.filter((s) => s.id !== step.id), step].sort((a, b) => a.step - b.step));
        if (step.tool === "get_soap_draft" && step.status !== "running") {
          setVisit(await api.visit(started.visit_id));
        }
      });
      es.addEventListener("done", async () => {
        es.close();
        const final = await api.visit(started.visit_id);
        setVisit(final);
        setSteps(final.steps);
        setPhase(final.status === "done" ? "done" : "error");
      });
      es.onerror = () => {
        es.close();
        api.visit(started.visit_id).then((v) => {
          setVisit(v);
          setSteps(v.steps);
          setPhase(v.status === "done" ? "done" : "error");
          if (v.status === "running" || v.status === "queued") {
            setError("Lost the live stream, which also runs the agent. Start the visit again.");
          }
        });
      };
    } catch (e) {
      setError(String(e));
      setPhase("error");
    }
  }

  function replay() {
    const s = samples.find((x) => x.name === chosen);
    if (!s || !patientId) return;
    const lines = parseLines(s.text);
    setText(s.text);
    setShown([]);
    setSteps([]);
    setVisit(null);
    setGreedy(null);
    setPhase("recording");
    let n = 0;
    timer.current = setInterval(() => {
      n += 1;
      setShown(lines.slice(0, n));
      if (n >= lines.length) {
        clearInterval(timer.current!);
        startAgent(s.text);
      }
    }, LINE_MS);
  }

  function runPasted() {
    const lines = parseLines(text);
    if (!lines.length || !patientId) return;
    setShown(lines);
    setSteps([]);
    setVisit(null);
    setGreedy(null);
    startAgent(text);
  }

  async function toggleCompare() {
    const next = !compare;
    setCompare(next);
    if (next && visit && !greedy) {
      try {
        setGreedy((await api.routing(visit.id, "greedy")).sections);
      } catch (e) {
        setError(String(e));
      }
    }
  }

  const routed: Section[] | null = visit?.soap ? visit.soap.routed.map((r) => r.section) : null;
  const lines = visit ? visit.lines : shown;
  const busy = phase === "recording" || phase === "running";
  const label = "mb-1.5 block text-xs font-semibold uppercase tracking-wide text-mute";
  const input = "w-full rounded-lg border border-line bg-white px-3 py-2 text-sm";
  const columns = compare
    ? [{ label: "Greedy", sections: greedy }, { label: "Viterbi", sections: routed }]
    : [{ label: visit?.soap?.router ?? "Viterbi", sections: routed }];

  return (
    <StaffShell active="visit">
      <PageHeader
        title="New visit"
        sub="Replay or paste a synthetic visit conversation. The agent drafts a care plan for staff to review."
      />
      <Card className="mb-4 flex flex-wrap items-end gap-3 p-4">
        <div className="w-56">
          <label className={label} htmlFor="patient">Patient</label>
          <select
            id="patient"
            className={input}
            value={patientId}
            disabled={busy}
            onChange={(e) => setPatientId(e.target.value ? Number(e.target.value) : "")}
          >
            <option value="">Choose a patient</option>
            {patients.map((p) => (
              <option key={p.id} value={p.id}>{p.display_name}</option>
            ))}
          </select>
        </div>
        <div className="w-72">
          <label className={label} htmlFor="sample">Sample visit</label>
          <select id="sample" className={input} value={chosen} disabled={busy} onChange={(e) => setSample(e.target.value)}>
            {samples.map((s) => (
              <option key={s.name} value={s.name}>{s.name}</option>
            ))}
          </select>
        </div>
        <Button variant="primary" disabled={busy || !patientId || !chosen} onClick={replay}>
          ▶ Replay sample visit
        </Button>
        {phase === "idle" && (
          <span className="text-xs text-mute">or paste a transcript below with Doctor: and Patient: lines</span>
        )}
      </Card>

      {phase === "idle" && (
        <Card className="mb-4 space-y-3 p-4">
          <textarea
            aria-label="Transcript"
            className={`${input} h-48 font-mono text-[13px] leading-relaxed`}
            placeholder={"Doctor: What brings you in today?\nPatient: …"}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <div className="flex justify-end">
            <Button variant="primary" disabled={!patientId || !parseLines(text).length} onClick={runPasted}>
              Run agent
            </Button>
          </div>
        </Card>
      )}

      {error && <p className="mb-3 text-sm text-bad">{error}</p>}

      {phase !== "idle" && (
        <div className="flex gap-4">
          <Card className="w-[55%] shrink-0 self-start">
            <div className="mb-2 flex items-center justify-between">
              <div className="text-[13px] font-semibold text-mute">
                {phase === "recording" ? (
                  <span className="text-bad">● RECORDING</span>
                ) : (
                  "ROUTED TRANSCRIPT"
                )}
              </div>
              <div className="flex items-center gap-2">
                {visit?.soap && (
                  <span className="text-xs text-mute">soapnote · {visit.soap.source}</span>
                )}
                <Button size="sm" disabled={!routed} onClick={toggleCompare} data-testid="compare-toggle">
                  {compare ? "Hide compare" : "Compare Greedy vs Viterbi"}
                </Button>
              </div>
            </div>
            <TranscriptView lines={lines} columns={columns} />
            {compare && greedy && routed && (
              <p className="mt-2 text-xs text-mute">
                {greedy.filter((s, i) => s !== routed[i]).length} of {routed.length} lines differ. Ringed chips
                show where Viterbi disagrees with greedy.
              </p>
            )}
          </Card>
          <Card className="min-w-0 flex-1 self-start" data-testid="agent-trace">
            <div className="mb-2 flex items-center justify-between text-[13px] font-semibold text-mute">
              <span>AGENT TRACE</span>
              {visit && (
                <span className="text-xs font-normal">
                  {visit.agent_mode === "real"
                    ? "Claude, live"
                    : `Replay of a ${visit.replay_source ?? "saved"} run, mock mode`}
                </span>
              )}
            </div>
            {phase === "recording" ? (
              <p className="text-sm text-mute">The agent starts when the recording ends.</p>
            ) : (
              <AgentTrace steps={steps} running={phase === "running"} />
            )}
            {visit && phase === "done" && (
              <div className="mt-3 rounded-[9px] bg-brand-2 px-3 py-2.5 text-sm">
                <div className="mb-2">{visit.final_message}</div>
                <div className="mb-2 text-xs text-mute">
                  Nothing has been sent. The plan is a draft until staff approve it.
                </div>
                <Link href={`/plans/${visit.plan_id}`}>
                  <Button variant="primary" data-testid="review-draft">Review draft plan →</Button>
                </Link>
              </div>
            )}
            {visit && phase === "error" && (
              <div className="mt-3 rounded-[9px] bg-badbg px-3 py-2.5 text-sm text-bad">{visit.final_message}</div>
            )}
          </Card>
        </div>
      )}
    </StaffShell>
  );
}
