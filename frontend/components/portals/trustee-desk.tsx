"use client";

import { ArrowRight, BellRing, CheckCircle2, CircleDashed, Clock3, Fingerprint, Gavel, Hash, Inbox, UserCheck, XCircle } from "lucide-react";
import Link from "next/link";

import { DecisionBadge, RoundStatusBadge } from "@/components/approvals/shared";
import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { HashDisplay } from "@/components/kavach/hash-display";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime, relativeTime } from "@/lib/format";
import type { ApprovalRoundInfo } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { CardSkeleton } from "./shared";

const STEPS = [
  { icon: BellRing, title: "You are notified", text: "A WhatsApp message (or in-app notice) tells you a paper is waiting. It only points you here — you can never approve by message." },
  { icon: Hash, title: "You review the exact package", text: "Your decision is signed and bound to the package's SHA-256. If the paper changes afterwards, the round is voided." },
  { icon: UserCheck, title: "Three of five release it", text: "The paper is approved only when 3 different trustees approve the same hash. One rejection stops release." },
];

function PendingCard({ round }: { round: ApprovalRoundInfo }) {
  return (
    <li className="flex flex-col gap-3 rounded-lg bg-white/[0.02] p-4 ring-1 ring-border sm:flex-row sm:items-center sm:justify-between">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-mono text-xs text-subtle">{round.paper_code}</span>
          <StatusBadge tone="warning" icon={<Clock3 />}>Your decision needed</StatusBadge>
        </div>
        <p className="mt-1 truncate text-sm font-medium text-foreground">{round.exam_name}</p>
        <p className="mt-0.5 text-xs text-muted-foreground">
          Exam {formatDate(round.exam_date)} · {formatNumber(round.centres)} centres · submitted {relativeTime(round.submitted_at)}
        </p>
        <div className="mt-2"><HashDisplay label="Package" value={round.package_sha256} head={8} tail={6} /></div>
      </div>
      <Button nativeButton={false} render={<Link href={`/trustee/rounds/${round.id}`} />}>
        Review paper <ArrowRight data-icon="inline-end" />
      </Button>
    </li>
  );
}

export function TrusteeDesk() {
  const user = useUser();
  const overview = useApi(api.trusteeOverview);
  const rounds = useApi(api.approvalRounds, { refreshInterval: 30_000 });
  const all = rounds.data ?? [];
  const pending = all.filter((r) => r.can_decide);
  const waiting = all.filter((r) => r.status === "open" && r.my_decision);
  const closed = all.filter((r) => r.status !== "open");
  const data = overview.data;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={user.trustee ? `${user.trustee.code} · ${user.trustee.detail}` : "Trustee"}
        title="Trustee Desk"
        icon={Gavel}
        description="Independently review each submitted examination paper and approve or reject its exact package hash. Your decisions are signed and audited."
      />

      <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Awaiting your decision" value={rounds.data ? pending.length : undefined} icon={Inbox} loading={!rounds.data} />
        <StatCard label="Approved papers" value={rounds.data ? closed.filter((r) => r.status === "approved").length : undefined}
          icon={CheckCircle2} loading={!rounds.data} />
        <StatCard label="Rejected papers" value={rounds.data ? closed.filter((r) => r.status === "rejected").length : undefined}
          icon={XCircle} loading={!rounds.data} />
        <StatCard label="Your decisions" value={rounds.data ? all.filter((r) => r.my_decision).length : undefined}
          icon={Fingerprint} loading={!rounds.data} hint="Each signed with your Ed25519 key" />
      </FadeIn>

      {rounds.error && !rounds.data ? (
        <ApiErrorState error={rounds.error} onRetry={() => void rounds.refresh()} />
      ) : (
        <FadeIn className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
          <div className="flex min-w-0 flex-col gap-4">
            <SectionCard title="Papers awaiting your approval"
              action={rounds.data && <StatusBadge tone={pending.length ? "warning" : "neutral"} dot>{pending.length} waiting</StatusBadge>}>
              {!rounds.data ? (
                <CardSkeleton rows={2} />
              ) : pending.length === 0 ? (
                <EmptyState icon={Inbox} title="Nothing to approve"
                  description="When the Exam Controller submits a paper, it appears here and you are notified." />
              ) : (
                <ul className="flex flex-col gap-3">{pending.map((r) => <PendingCard key={r.id} round={r} />)}</ul>
              )}
              {waiting.length > 0 && (
                <p className="mt-4 text-xs text-muted-foreground">
                  You have decided on {waiting.length} open round{waiting.length > 1 ? "s" : ""} still waiting for other trustees.
                </p>
              )}
            </SectionCard>

            <SectionCard title="Approval history" description="Every approval round, newest first." bodyClassName="p-0">
              {!rounds.data ? (
                <div className="p-5"><CardSkeleton rows={3} /></div>
              ) : all.length === 0 ? (
                <div className="p-5"><EmptyState icon={CircleDashed} title="No approval rounds yet" description="Rounds appear here once a paper is submitted." /></div>
              ) : (
                <ul className="divide-y divide-border">
                  {all.map((r) => (
                    <li key={r.id}>
                      <Link href={`/trustee/rounds/${r.id}`}
                        className="grid grid-cols-1 gap-2 px-5 py-3.5 transition-colors hover:bg-white/[0.02] sm:grid-cols-[1fr_auto] sm:items-center">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-mono text-xs text-subtle">{r.code}</span>
                            <RoundStatusBadge status={r.status} />
                          </div>
                          <p className="mt-1 truncate text-[13px] text-foreground">{r.exam_name}</p>
                          <p className="text-[11px] text-subtle">
                            Submitted {formatDate(r.submitted_at)}, {formatTime(r.submitted_at)}
                            {r.approvals !== null ? ` · ${r.approvals}/${r.required} approvals` : ""}
                          </p>
                        </div>
                        <div className="flex items-center gap-2 text-xs">
                          <span className="text-subtle">You:</span> <DecisionBadge decision={r.my_decision} />
                        </div>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
          </div>

          <div className="flex min-w-0 flex-col gap-4">
            <SectionCard
              title="Trustee panel"
              description={data ? `${data.required_approvals} of ${data.trustees.length} distinct approvals release a paper.` : undefined}
              action={<Fingerprint className="size-4 text-subtle" />}
              bodyClassName="p-0"
            >
              {overview.error && !data ? (
                <div className="p-5"><ApiErrorState error={overview.error} onRetry={() => void overview.refresh()} /></div>
              ) : !data ? (
                <div className="p-5"><CardSkeleton rows={5} /></div>
              ) : (
                <ul className="divide-y divide-border">
                  {data.trustees.map((t) => {
                    const me = t.code === data.me.code;
                    return (
                      <li key={t.code} className={cn("flex items-center gap-3 px-5 py-3.5", me && "bg-primary/[0.05]")}>
                        <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-surface-raised font-mono text-[11px] text-muted-foreground ring-1 ring-border">
                          {t.code}
                        </span>
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-[13px] text-foreground">
                            {t.name}
                            {me && <span className="ml-1.5 text-xs text-primary">(you)</span>}
                          </p>
                          <p className="truncate text-[11px] text-subtle">{t.designation}</p>
                        </div>
                        <span className="flex shrink-0 items-center gap-1.5 text-[11px] text-subtle">
                          {t.last_login_at ? <CheckCircle2 className="size-3 text-success" /> : <CircleDashed className="size-3" />}
                          {t.last_login_at ? relativeTime(t.last_login_at) : "Not signed in yet"}
                        </span>
                      </li>
                    );
                  })}
                </ul>
              )}
            </SectionCard>
            <SectionCard title="How approval works">
              <ol className="flex flex-col gap-5">
                {STEPS.map(({ icon: Icon, title, text }, i) => (
                  <li key={title} className="flex gap-3.5">
                    <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-white/[0.04] text-primary ring-1 ring-border">
                      <Icon className="size-4" />
                    </span>
                    <div>
                      <p className="text-sm font-medium text-foreground"><span className="text-subtle">{i + 1}.</span> {title}</p>
                      <p className="mt-0.5 text-sm text-muted-foreground">{text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </SectionCard>
          </div>
        </FadeIn>
      )}
    </div>
  );
}
