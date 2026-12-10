"use client";

import { AlertTriangle, ChevronRight, FileWarning, PackageX, Radio, ShieldAlert, ShieldCheck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import Link from "next/link";

import { SectionCard } from "@/components/kavach/section-card";
import { SourceBadge } from "@/components/kavach/source-badge";
import type { AlertSeverity, SecurityAlert } from "@/lib/types";
import { cn } from "@/lib/utils";

const ICONS: Record<SecurityAlert["id"], LucideIcon> = {
  pending_approvals: ShieldAlert,
  unverified_packages: PackageX,
  suspicious_uploads: FileWarning,
  centre_connectivity: Radio,
};

// Status colours always ship with an icon and a text label, never colour alone.
const SEVERITY: Record<AlertSeverity, { label: string; chip: string; icon: LucideIcon }> = {
  ok: { label: "OK", chip: "bg-success/10 text-success ring-success/20", icon: ShieldCheck },
  warning: { label: "Warning", chip: "bg-warning/10 text-warning ring-warning/20", icon: AlertTriangle },
  critical: { label: "Critical", chip: "bg-danger/10 text-danger ring-danger/25", icon: ShieldAlert },
};

export function SecurityAlerts({ alerts }: { alerts: SecurityAlert[] }) {
  const open = alerts.filter((a) => a.severity !== "ok").length;
  return (
    <SectionCard
      title="Security monitoring"
      description={`${open} item${open === 1 ? "" : "s"} need attention`}
      bodyClassName="p-2"
      action={<SourceBadge source="demo" compact note="Sample alerts until the Vault, Approval and Offline modules report real events." />}
    >
      <ul className="flex flex-col">
        {alerts.map((a) => {
          const Icon = ICONS[a.id];
          const sev = SEVERITY[a.severity];
          const SevIcon = sev.icon;
          return (
            <li key={a.id}>
              <Link
                href={a.href}
                className="group flex items-center gap-3 rounded-lg px-3 py-3 outline-none transition-colors hover:bg-white/[0.03] focus-visible:ring-2 focus-visible:ring-ring"
              >
                <span className={cn("inline-flex size-9 shrink-0 items-center justify-center rounded-lg ring-1 ring-inset", sev.chip)}>
                  <Icon className="size-4" strokeWidth={1.9} />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate text-[13px] font-medium text-foreground">{a.label}</span>
                    <span className="shrink-0 font-mono text-[13px] text-foreground tabular-nums">{a.value}</span>
                  </span>
                  <span className="mt-0.5 flex items-center justify-between gap-2">
                    <span className="truncate text-xs text-subtle">{a.detail}</span>
                    <span className={cn("inline-flex shrink-0 items-center gap-1 text-[11px] font-medium", sev.chip.split(" ")[1])}>
                      <SevIcon className="size-3" />
                      {sev.label}
                    </span>
                  </span>
                </span>
                <ChevronRight className="size-4 shrink-0 text-subtle/50 transition-transform group-hover:translate-x-0.5 group-hover:text-subtle" />
              </Link>
            </li>
          );
        })}
      </ul>
    </SectionCard>
  );
}
