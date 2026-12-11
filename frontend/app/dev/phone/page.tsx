"use client";

import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import { formatPhone, parseLocal, timeLabel } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";
import { cn } from "@/lib/utils";

const CLINIC_PHONE = "+15550100100";
const DAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

function stamp(value: string) {
  const d = parseLocal(value);
  return `${DAYS[d.getDay()]}, ${MONTHS[d.getMonth()]} ${d.getDate()} · ${timeLabel(value)}`;
}

function Phone() {
  const params = useSearchParams();
  const patients = useLoad(api.patients).data ?? [];
  const [chosen, setChosen] = useState<number | null>(null);
  const patientId = chosen ?? (Number(params.get("patient")) || patients[0]?.id || null);
  const patient = patients.find((p) => p.id === patientId);
  const thread = useLoad(() => (patientId ? api.outbox(patientId) : Promise.resolve([])), patientId);
  const [text, setText] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  const reloadThread = thread.reload;

  useEffect(() => {
    const t = setInterval(reloadThread, 3000);
    return () => clearInterval(t);
  }, [reloadThread]);

  const count = thread.data?.length ?? 0;
  useEffect(() => {
    bottom.current?.scrollIntoView({ block: "end" });
  }, [count]);

  async function send() {
    if (!patient || !text.trim()) return;
    await api.sendSms(patient.phone, text.trim());
    setText("");
    await reloadThread();
  }

  let lastStamp = "";
  return (
    <div className="mx-auto flex h-screen max-w-[390px] flex-col bg-white sm:border-x sm:border-line">
      <div className="flex justify-between px-[18px] pt-2 text-xs font-semibold">
        <span>9:41</span>
        <span>●●● 5G</span>
      </div>
      <header className="border-b border-line px-[18px] py-3 text-center">
        <div className="font-bold">Sample ENT Clinic</div>
        <div className="text-xs text-mute">{formatPhone(CLINIC_PHONE)} · simulated</div>
        <select
          aria-label="Patient phone"
          className="mt-1 rounded border border-line bg-white px-1.5 py-0.5 text-[11px] text-mute"
          value={patientId ?? ""}
          onChange={(e) => setChosen(Number(e.target.value))}
        >
          {patients.map((p) => (
            <option key={p.id} value={p.id}>
              {p.display_name} · {formatPhone(p.phone)}
            </option>
          ))}
        </select>
      </header>
      <main className="flex-1 overflow-y-auto px-[18px] py-4" data-testid="thread">
        {thread.data?.length === 0 && (
          <p className="mt-8 text-center text-sm text-mute">No messages yet. Texts appear here once a plan is approved.</p>
        )}
        {thread.data?.map((m) => {
          const s = stamp(m.created_at);
          const showStamp = m.direction === "out" && s !== lastStamp;
          if (showStamp) lastStamp = s;
          return (
            <div key={m.id}>
              {showStamp && <div className="my-2 text-center text-[11.5px] text-mute">{s}</div>}
              <div
                data-testid={m.direction === "out" ? "sms-in" : "sms-out"}
                className={cn(
                  "mb-[9px] w-fit max-w-[78%] break-words rounded-[17px] px-[13px] py-2.5 text-[14.5px] leading-[1.4]",
                  m.direction === "out"
                    ? "rounded-bl-[5px] bg-line"
                    : "ml-auto rounded-br-[5px] bg-[#0b84ff] text-white",
                )}
              >
                {m.body}
              </div>
              {m.author?.startsWith("bot_") && (
                <div data-testid="bot-label" className="-mt-1 mb-2 ml-1 text-[11px] text-mute">
                  Care plan assistant · {m.author === "bot_claude" ? "checked against your plan" : "quoted from your plan"}
                </div>
              )}
            </div>
          );
        })}
        <div ref={bottom} />
      </main>
      <form
        className="flex gap-2 border-t border-line px-3 py-2.5"
        onSubmit={(e) => {
          e.preventDefault();
          send();
        }}
      >
        <input
          aria-label="Reply"
          className="flex-1 rounded-full border border-line px-3.5 py-2 text-sm"
          placeholder="Text message"
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="rounded-full bg-[#0b84ff] px-4 text-sm font-semibold text-white disabled:opacity-50" disabled={!text.trim()}>
          Send
        </button>
      </form>
    </div>
  );
}

export default function PhonePage() {
  return (
    <Suspense>
      <Phone />
    </Suspense>
  );
}
