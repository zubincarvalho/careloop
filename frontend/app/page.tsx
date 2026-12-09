import { PageHeader, StaffShell } from "@/components/StaffShell";

export default function DashboardPage() {
  return (
    <StaffShell active="dashboard">
      <PageHeader title="Clinic dashboard" sub="Sample ENT clinic · synthetic data" />
    </StaffShell>
  );
}
