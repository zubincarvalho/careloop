import Link from "next/link";
import { cn } from "@/lib/utils";

type NavKey = "dashboard" | "visit" | "new" | "plans" | "messages";

const NAV: { key: NavKey | "settings"; label: string; href?: string }[] = [
  { key: "dashboard", label: "Dashboard", href: "/" },
  { key: "visit", label: "New visit", href: "/visits/new" },
  { key: "new", label: "New note", href: "/notes/new" },
  { key: "plans", label: "Care plans", href: "/plans" },
  { key: "messages", label: "Messages", href: "/dev/phone" },
  { key: "settings", label: "Settings" },
];

export function StaffShell({ active, children }: { active: NavKey; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen bg-canvas">
      <aside className="w-[190px] shrink-0 bg-side px-4 py-[22px] text-sm text-side-text">
        <div className="mb-7 text-xl font-bold text-white">
          Care<span className="text-accent">Loop</span>
        </div>
        <nav>
          {NAV.map((n) =>
            n.href ? (
              <Link
                key={n.key}
                href={n.href}
                className={cn(
                  "mb-1 block rounded-[7px] px-2.5 py-[9px] hover:text-white",
                  active === n.key && "bg-side-on text-white",
                )}
              >
                {n.label}
              </Link>
            ) : (
              <div key={n.key} className="mb-1 px-2.5 py-[9px] opacity-60" title="Not part of the alpha">
                {n.label}
              </div>
            ),
          )}
        </nav>
      </aside>
      <main className="flex-1 px-8 py-[26px]">{children}</main>
    </div>
  );
}

export function PageHeader({
  title,
  sub,
  right,
}: {
  title: string;
  sub?: React.ReactNode;
  right?: React.ReactNode;
}) {
  return (
    <div className="mb-[18px] flex items-start justify-between">
      <div>
        <h1 className="mb-1 text-[23px] font-bold">{title}</h1>
        {sub && <div className="text-sm text-mute">{sub}</div>}
      </div>
      {right}
    </div>
  );
}
