"use client";

import { CalendarClock, RotateCw } from "lucide-react";

import { HashDisplay } from "@/components/kavach/hash-display";
import { FadeIn } from "@/components/kavach/motion";
import { SourceBadge } from "@/components/kavach/source-badge";
import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDate, formatTime, relativeTime } from "@/lib/format";
import type { ExamSession } from "@/lib/types";

const EXAM_STATUS: Record<ExamSession["status"], { label: string; tone: Tone }> = {
  no_paper: { label: "No paper generated", tone: "neutral" },
  paper_draft: { label: "Paper draft", tone: "neutral" },
  finalised: { label: "Paper finalised", tone: "primary" },
  awaiting_approval: { label: "Awaiting trustee approval", tone: "warning" },
  approved: { label: "Approved for release", tone: "success" },
  rejected: { label: "Rejected by a trustee", tone: "danger" },
  not_released: { label: "Approval withdrawn or voided", tone: "neutral" },
};

/** Uses the data's fetch time (client-side), so the prerendered shell stays deterministic. */
function greeting(iso?: string) {
  if (!iso) return "Welcome back";
  const h = new Date(iso).getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

interface DashboardHeroProps {
  /** undefined while loading; null when no examination exists. */
  exam?: ExamSession | null;
  roleLabel?: string;
  updatedAt?: string;
  refreshing: boolean;
  onRefresh: () => void;
}

export function DashboardHero({ exam, roleLabel, updatedAt, refreshing, onRefresh }: DashboardHeroProps) {
  const status = exam ? EXAM_STATUS[exam.status] : undefined;

  return (
    <FadeIn className="kv-hero flex flex-col gap-6 rounded-3xl bg-card/40 p-6 ring-1 ring-border sm:p-8 xl:flex-row xl:items-end xl:justify-between">
      <div className="min-w-0">
        <div className="mb-2 flex items-center gap-2 text-xs font-medium text-subtle">
          <span className="relative flex size-1.5">
            <span className="absolute inset-0 animate-ping rounded-full bg-success opacity-60" />
            <span className="relative size-1.5 rounded-full bg-success" />
          </span>
          Command Centre
          {updatedAt && <span className="text-subtle/80">· updated {formatTime(updatedAt)}</span>}
        </div>
        <h1 className="text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
          {greeting(updatedAt)}{roleLabel ? `, ${roleLabel}` : ""}
        </h1>
        <p className="mt-1.5 max-w-xl text-sm text-pretty text-muted-foreground">
          Security posture of the national examination network — question bank, approvals, distribution and alerts in
          one place.
        </p>
      </div>

      <div className="kv-glass flex w-full flex-col gap-3 rounded-2xl p-4 ring-1 ring-border sm:flex-row sm:items-center sm:gap-5 xl:w-auto">
        {exam === null ? (
          <div className="flex flex-col gap-1.5">
            <span className="text-[11px] font-medium tracking-wide text-subtle uppercase">Current examination</span>
            <span className="text-sm text-muted-foreground">No examination has been created yet.</span>
          </div>
        ) : !exam || !status ? (
          <div className="flex flex-col gap-2">
            <Skeleton className="h-3.5 w-28 bg-white/[0.05]" />
            <Skeleton className="h-5 w-48 bg-white/[0.06]" />
          </div>
        ) : (
          <>
            <div className="flex min-w-0 flex-col gap-1.5">
              <div className="flex items-center gap-2 text-[11px] font-medium tracking-wide text-subtle uppercase">
                Current examination
                <SourceBadge source={exam.source} compact note="The newest examination in the database." />
              </div>
              <div className="flex flex-wrap items-baseline gap-x-2.5 gap-y-1">
                <span className="font-mono text-[15px] font-medium text-foreground">{exam.id}</span>
                <span className="truncate text-xs text-subtle">{exam.name}</span>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge tone={status.tone} dot pulse>
                  {status.label}
                </StatusBadge>
                <span className="flex items-center gap-1.5 text-xs text-muted-foreground">
                  <CalendarClock className="size-3.5 text-subtle" />
                  {formatDate(exam.examDate)} · {relativeTime(exam.examDate)}
                </span>
              </div>
            </div>
            <div className="hidden h-12 w-px bg-border sm:block" />
            <div className="flex items-center justify-between gap-3 sm:flex-col sm:items-end">
              {exam.paperCode && exam.paperHash
                ? <HashDisplay label={exam.paperCode} value={exam.paperHash} head={6} tail={4} />
                : <span className="text-xs text-subtle">{exam.paperCode ?? "No paper"} · no hash until finalised</span>}
              <Button variant="outline" size="sm" onClick={onRefresh} disabled={refreshing} className="sm:w-full">
                <RotateCw className={refreshing ? "animate-spin" : undefined} />
                Refresh
              </Button>
            </div>
          </>
        )}
      </div>
    </FadeIn>
  );
}
