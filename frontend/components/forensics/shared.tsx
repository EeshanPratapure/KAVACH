"use client";

import { CircleDashed, CircleHelp, Flag, Info, Lock, Search, ShieldAlert, ShieldQuestion } from "lucide-react";

import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import type { ForensicOutcome, InvestigationStatus } from "@/lib/types";

export const OUTCOME: Record<ForensicOutcome, { label: string; tone: Tone; icon: typeof Info }> = {
  strong: { label: "Strong lead", tone: "warning", icon: ShieldAlert },
  moderate: { label: "Moderate lead", tone: "info", icon: Search },
  inconclusive: { label: "Inconclusive", tone: "neutral", icon: CircleHelp },
  insufficient: { label: "Insufficient evidence", tone: "neutral", icon: ShieldQuestion },
};

export const STATUS: Record<InvestigationStatus, { label: string; tone: Tone; icon: typeof Info }> = {
  open: { label: "Open", tone: "primary", icon: CircleDashed },
  in_review: { label: "In review", tone: "info", icon: Search },
  escalated: { label: "Escalated", tone: "warning", icon: Flag },
  closed: { label: "Closed", tone: "neutral", icon: Lock },
};

export function OutcomeBadge({ outcome }: { outcome: ForensicOutcome }) {
  const m = OUTCOME[outcome];
  return <StatusBadge tone={m.tone} icon={<m.icon />}>{m.label}</StatusBadge>;
}

export function InvestigationStatusBadge({ status }: { status: InvestigationStatus }) {
  const m = STATUS[status];
  return <StatusBadge tone={m.tone} icon={<m.icon />}>{m.label}</StatusBadge>;
}

/** Shown wherever a match is displayed: results are leads, never proof. */
export function LeadDisclaimer({ className = "" }: { className?: string }) {
  return (
    <p className={`flex items-start gap-2 rounded-lg bg-warning/[0.07] px-4 py-3 text-[13px] text-muted-foreground ring-1 ring-warning/25 ${className}`}>
      <Info className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
      <span>
        <span className="font-medium text-foreground">Investigative leads, not proof.</span> A match shows which registered
        paper copy the evidence most resembles. It does not prove that a leak happened at that centre or that any person is
        responsible. Confirm through independent investigation.
      </span>
    </p>
  );
}

export function bits(n: number): string {
  return `${n > 0 ? "+" : ""}${n.toFixed(1)}`;
}

export function fileSize(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}
