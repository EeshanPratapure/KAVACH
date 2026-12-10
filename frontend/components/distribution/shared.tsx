"use client";

import {
  AlertTriangle,
  ArrowDownToLine,
  Ban,
  CheckCircle2,
  CircleDashed,
  Clock3,
  FileOutput,
  Hammer,
  Loader2,
  RefreshCcw,
  ShieldAlert,
  ShieldCheck,
  Truck,
  type LucideIcon,
} from "lucide-react";

import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { formatDate, formatTime } from "@/lib/format";
import type { PackageEventInfo, PackageStatus } from "@/lib/types";
import { cn } from "@/lib/utils";
import { formatBytes } from "@/services/package-download";

export const STATUS_META: Record<PackageStatus, { label: string; tone: Tone; icon: LucideIcon }> = {
  published: { label: "Awaiting download", tone: "primary", icon: Clock3 },
  downloading: { label: "Downloading", tone: "info", icon: Loader2 },
  downloaded: { label: "Downloaded · not verified", tone: "info", icon: ArrowDownToLine },
  verified: { label: "Verified · READY", tone: "success", icon: ShieldCheck },
  failed: { label: "Verification failed", tone: "danger", icon: ShieldAlert },
  awaiting_transfer: { label: "Awaiting offline transfer", tone: "warning", icon: Truck },
  transferred: { label: "Transfer recorded", tone: "info", icon: Truck },
  superseded: { label: "Replaced", tone: "neutral", icon: Ban },
};

export function PackageStatusBadge({ status, className }: { status: PackageStatus; className?: string }) {
  const m = STATUS_META[status];
  const Icon = m.icon;
  return (
    <StatusBadge tone={m.tone} className={className} icon={<Icon className={cn(status === "downloading" && "animate-spin")} />}>
      {m.label}
    </StatusBadge>
  );
}

export const MEDIUM_LABEL: Record<string, string> = {
  courier: "Courier",
  "secure-usb": "Sealed USB drive",
  "hand-delivery": "Hand delivery",
  other: "Other",
};

const KIND: Record<PackageEventInfo["kind"], { label: string; icon: LucideIcon }> = {
  built: { label: "Package built", icon: Hammer },
  download: { label: "Download", icon: ArrowDownToLine },
  verify: { label: "Verification", icon: ShieldCheck },
  denied: { label: "Access refused", icon: AlertTriangle },
  transfer: { label: "Offline transfer recorded", icon: Truck },
  retry: { label: "Reissued", icon: RefreshCcw },
  export: { label: "Exported for transfer", icon: FileOutput },
};

function describe(e: PackageEventInfo): string {
  const d = e.detail ?? {};
  switch (e.kind) {
    case "download":
      if (e.outcome === "failed") return String(d.error ?? "Failed");
      return `${e.outcome === "partial" ? "Part" : "Last part"} · bytes ${e.range_start}–${e.range_end}${d.resumed ? " (resumed)" : ""}`;
    case "verify": {
      const failed = Array.isArray(d.failed) ? (d.failed as string[]) : [];
      return e.outcome === "ok" ? "All checks passed" : `Failed: ${failed.join(", ")}`;
    }
    case "denied":
      return `Operator of ${String(d.operator_centre ?? "another centre")} tried to ${String(d.action ?? "open")} this package`;
    case "transfer":
      return `${MEDIUM_LABEL[String(d.medium)] ?? d.medium} · ${String(d.reference ?? "")}`;
    case "retry":
      return String(d.reason ?? "");
    case "built":
      return typeof d.size === "number" ? `Attempt ${d.attempt} · ${formatBytes(d.size)} sealed` : "";
    default:
      return "";
  }
}

const OUTCOME_TONE: Record<PackageEventInfo["outcome"], string> = {
  ok: "text-success",
  partial: "text-info",
  failed: "text-danger",
  refused: "text-danger",
};

export function EventList({ events, showCentre = false, empty = "No activity yet." }: {
  events: PackageEventInfo[];
  showCentre?: boolean;
  empty?: string;
}) {
  if (!events.length) {
    return (
      <p className="flex items-center gap-2 text-sm text-muted-foreground">
        <CircleDashed className="size-4 text-subtle" aria-hidden /> {empty}
      </p>
    );
  }
  return (
    <ol className="flex flex-col divide-y divide-border">
      {events.map((e) => {
        const k = KIND[e.kind] ?? { label: e.kind, icon: CircleDashed };
        const Icon = e.outcome === "ok" && e.kind === "verify" ? CheckCircle2 : k.icon;
        return (
          <li key={e.id} className="grid grid-cols-[auto_1fr] gap-3 py-2.5 first:pt-0 last:pb-0">
            <Icon className={cn("mt-0.5 size-4", OUTCOME_TONE[e.outcome])} aria-hidden />
            <div className="min-w-0">
              <p className="text-[13px] text-foreground">
                {k.label}
                <span className={cn("ml-2 text-[11px] uppercase tracking-wide", OUTCOME_TONE[e.outcome])}>{e.outcome}</span>
              </p>
              <p className="truncate text-xs text-muted-foreground">{describe(e)}</p>
              <p className="mt-0.5 text-[11px] text-subtle">
                {showCentre && <span className="font-mono">{e.centre_code} · </span>}
                <span className="font-mono">{e.package_code}</span> · {e.actor || "system"} · {formatDate(e.created_at)},{" "}
                {formatTime(e.created_at)}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
