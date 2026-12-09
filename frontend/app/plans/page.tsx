"use client";

import Link from "next/link";
import { PageHeader, StaffShell } from "@/components/StaffShell";
import { Badge } from "@/components/ui/badge";
import { Card } from "@/components/ui/card";
import { api } from "@/lib/api";
import { shortDate } from "@/lib/format";
import { useLoad } from "@/lib/useLoad";

export default function PlansPage() {
  const { data: plans, error } = useLoad(api.plans);
  const td = "border-b border-line p-3";
  return (
    <StaffShell active="plans">
      <PageHeader title="Care plans" sub="Newest first" />
      {error && <p className="text-sm text-bad">{error}</p>}
      <Card className="p-1">
        <table className="w-full border-collapse text-sm">
          <tbody>
            {plans?.map((p) => (
              <tr key={p.id}>
                <td className={td}>
                  <Link href={`/plans/${p.id}`} className="font-semibold hover:underline">
                    {p.patient.display_name}
                  </Link>
                </td>
                <td className={td}>{p.title ?? "Care plan"}</td>
                <td className={td}>{p.items.length} items</td>
                <td className={td}>
                  {p.status === "approved" && p.approved_at ? (
                    <Badge tone="ok">Approved {shortDate(p.approved_at)}</Badge>
                  ) : (
                    <Badge tone="warn">Draft</Badge>
                  )}
                </td>
              </tr>
            ))}
            {plans?.length === 0 && (
              <tr>
                <td className="p-3 text-mute">No care plans yet.</td>
              </tr>
            )}
          </tbody>
        </table>
      </Card>
    </StaffShell>
  );
}
