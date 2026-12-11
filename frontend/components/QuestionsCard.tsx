"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { api, type Question } from "@/lib/api";

function QuestionRow({ q, editable, onAnswered }: { q: Question; editable: boolean; onAnswered: () => Promise<void> }) {
  const [answer, setAnswer] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <li data-testid="staff-question" className="border-b border-[#fde68a] py-2 last:border-0">
      <div className="text-[13.5px] font-semibold">{q.question}</div>
      {q.item_description && <div className="text-xs text-mute">About: {q.item_description}</div>}
      {q.answer ? (
        <div className="mt-1 text-[13px] text-ok">
          ✓ {q.answer} <span className="text-mute">· {q.answered_by}</span>
        </div>
      ) : editable ? (
        <form
          className="mt-1.5 flex gap-2"
          onSubmit={async (e) => {
            e.preventDefault();
            if (!answer.trim()) return;
            setBusy(true);
            setError(null);
            try {
              await api.answerQuestion(q.id, answer.trim());
              await onAnswered();
            } catch (err) {
              setError(String(err));
            } finally {
              setBusy(false);
            }
          }}
        >
          <input
            aria-label="Answer"
            className="flex-1 rounded-lg border border-line bg-white px-2.5 py-1.5 text-sm"
            placeholder="Your answer for the record"
            value={answer}
            onChange={(e) => setAnswer(e.target.value)}
          />
          <Button size="sm" variant="primary" disabled={busy || !answer.trim()}>
            Save answer
          </Button>
        </form>
      ) : null}
      {error && <div className="text-xs text-bad">{error}</div>}
    </li>
  );
}

/** Questions the visit agent asked instead of guessing. Approval waits until all are answered. */
export function QuestionsCard({
  questions,
  editable,
  onAnswered,
}: {
  questions: Question[];
  editable: boolean;
  onAnswered: () => Promise<void>;
}) {
  if (questions.length === 0) return null;
  const open = questions.filter((q) => !q.answer).length;
  return (
    <div className="mb-3 rounded-[10px] border border-[#fcd34d] bg-warnbg/60 px-3.5 py-2.5">
      <div className="text-[13px] font-semibold text-warn">
        Agent questions for staff · {open ? `${open} open, approval waits for answers` : "all answered"}
      </div>
      <ul>
        {questions.map((q) => (
          <QuestionRow key={q.id} q={q} editable={editable} onAnswered={onAnswered} />
        ))}
      </ul>
      {open > 0 && editable && (
        <div className="mt-1 text-xs text-mute">
          An answer is saved for the record. If it changes an item, edit the item too.
        </div>
      )}
    </div>
  );
}
