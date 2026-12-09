"use client";

import { DevClock } from "@/components/DevClock";
import { PageHeader, StaffShell } from "@/components/StaffShell";
import { api } from "@/lib/api";
import { useLoad } from "@/lib/useLoad";

export default function DashboardPage() {
  const clock = useLoad(api.clock);
  return (
    <StaffShell active="dashboard">
      <PageHeader
        title="Clinic dashboard"
        sub="Sample ENT clinic · synthetic data"
        right={clock.data && <DevClock now={clock.data.now} onAdvanced={clock.reload} />}
      />
    </StaffShell>
  );
}
