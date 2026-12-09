"use client";

import { useParams } from "next/navigation";
import { ReviewView } from "@/components/ReviewView";
import { StaffShell } from "@/components/StaffShell";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export default function PlanPage() {
  const { id } = useParams<{ id: string }>();
  const { data: plan, error, reload } = useLoad(() => api.plan(Number(id)), id);

  return (
    <StaffShell active={plan?.status === "approved" ? "plans" : "new"}>
      {error && <p className="text-sm text-bad">{error}</p>}
      {plan && <ReviewView plan={plan} reload={reload} />}
    </StaffShell>
  );
}
