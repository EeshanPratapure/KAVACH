"use client";

import { ArrowRight, Ban, CheckCircle2, ChevronDown, Clock3, Gavel, KeyRound, XCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { HashDisplay } from "@/components/kavach/hash-display";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { CardSkeleton } from "@/components/portals/shared";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import type { ApprovalRoundInfo } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { ApprovalMeter, DecisionList, RoundStatusBadge, VerifyPanel } from "./shared";

function RoundRow({ round, role }: { round: ApprovalRoundInfo; role: string }) {
  const [open, setOpen] = useState(false);
  const link = role === "TRUSTEE" ? `/trustee/rounds/${round.id}` : role === "EXAM_CONTROLLER" ? `/papers/${round.exam_id}` : null;
  return (
    <li>
      <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open}
        className="grid w-full grid-cols-1 gap-2 px-5 py-4 text-left transition-colors hover:bg-white/[0.02] sm:grid-cols-[1fr_auto] sm:items-center">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-xs text-subtle">{round.code}</span>
            <RoundStatusBadge status={round.status} />
          </div>
          <p className="mt-1 truncate text-sm font-medium text-foreground">{round.exam_name}</p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Exam {formatDate(round.exam_date)} · {formatNumber(round.centres)} centres · submitted {formatDate(round.submitted_at)},{" "}
            {formatTime(round.submitted_at)} by {round.submitted_by}
          </p>
        </div>
        <div className="flex items-center gap-3 text-xs text-muted-foreground">
          {round.approvals !== null && <span className="tabular-nums">{round.approvals}/{round.required} approvals</span>}
          <ChevronDown className={cn("size-4 text-subtle transition-transform", open && "rotate-180")} aria-hidden />
        </div>
      </button>
      {open && (
        <div className="grid grid-cols-1 gap-5 border-t border-border bg-white/[0.01] px-5 py-5 lg:grid-cols-[1fr_1.3fr]">
          <div className="flex min-w-0 flex-col gap-4">
            <ApprovalMeter round={round} />
            <HashDisplay label="Paper SHA-256" value={round.paper_sha256} />
            <HashDisplay label="Package SHA-256" value={round.package_sha256} />
            {round.closed_reason && <p className="text-[13px] text-muted-foreground">{round.closed_reason}</p>}
            {link && (
              <Button size="sm" variant="outline" className="self-start" nativeButton={false} render={<Link href={link} />}>
                {role === "TRUSTEE" ? "Open round" : "Open exam"} <ArrowRight data-icon="inline-end" />
              </Button>
            )}
          </div>
          <div className="flex min-w-0 flex-col gap-4">
            {round.decisions ? (
              <>
                <DecisionList round={round} />
                <VerifyPanel roundId={round.id} />
              </>
            ) : (
              <p className="text-sm text-muted-foreground">
                Decisions are hidden from trustees until the round closes, so each trustee decides independently.
              </p>
            )}
          </div>
        </div>
      )}
    </li>
  );
}

function PublicKeys() {
  const keys = useApi(api.trusteeKeys);
  if (keys.error && !keys.data) return <ApiErrorState error={keys.error} onRetry={() => void keys.refresh()} />;
  if (!keys.data) return <CardSkeleton rows={5} />;
  return (
    <ul className="divide-y divide-border">
      {keys.data.map((k) => (
        <li key={k.trustee.code} className="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <p className="text-[13px] text-foreground"><span className="font-mono text-xs text-subtle">{k.trustee.code}</span> {k.trustee.name}</p>
            <p className="text-[11px] text-subtle">{k.key_id ? `${k.algorithm} · key id ${k.key_id}` : "No key yet — created at this trustee's first decision"}</p>
          </div>
          {k.public_key && <HashDisplay value={k.public_key} head={8} tail={6} />}
        </li>
      ))}
    </ul>
  );
}

export function ApprovalsRegister() {
  const user = useUser();
  const rounds = useApi(api.approvalRounds, { refreshInterval: 30_000 });
  const list = rounds.data ?? [];
  const count = (s: string) => list.filter((r) => r.status === s).length;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Trustee Approval"
        title="Approval register"
        icon={Gavel}
        description="Every approval round: who submitted it, each trustee's signed decision, and an independent re-check of the signatures and package hash. Read-only."
      />

      <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Awaiting trustees" value={rounds.data ? count("open") : undefined} icon={Clock3} loading={!rounds.data} />
        <StatCard label="Approved" value={rounds.data ? count("approved") : undefined} icon={CheckCircle2} loading={!rounds.data}
          hint="3 or more verified approvals" />
        <StatCard label="Rejected" value={rounds.data ? count("rejected") : undefined} icon={XCircle} loading={!rounds.data} />
        <StatCard label="Withdrawn or voided" value={rounds.data ? count("withdrawn") + count("invalidated") : undefined} icon={Ban}
          loading={!rounds.data} />
      </FadeIn>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_24rem]">
        <SectionCard title="Approval rounds" description="Newest first. Open a round to see its decisions." bodyClassName="p-0">
          {rounds.error && !rounds.data ? (
            <div className="p-5"><ApiErrorState error={rounds.error} onRetry={() => void rounds.refresh()} /></div>
          ) : !rounds.data ? (
            <div className="p-5"><CardSkeleton rows={4} /></div>
          ) : list.length === 0 ? (
            <div className="p-5">
              <EmptyState icon={Gavel} title="No approval rounds yet"
                description="A round starts when the Exam Controller submits a finalised paper for trustee approval." />
            </div>
          ) : (
            <ul className="divide-y divide-border">{list.map((r) => <RoundRow key={r.id} round={r} role={user.role.code} />)}</ul>
          )}
        </SectionCard>
        <SectionCard title="Trustee verification keys" description="Ed25519 public keys. The private keys never leave the backend."
          action={<KeyRound className="size-4 text-subtle" aria-hidden />} className="xl:self-start">
          <PublicKeys />
        </SectionCard>
      </div>
    </div>
  );
}
