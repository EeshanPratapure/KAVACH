"use client";

import { BellRing, CheckCircle2, CircleDashed, Fingerprint, Gavel, Hash, Inbox, UserCheck } from "lucide-react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { useApi } from "@/hooks/use-api";
import { relativeTime } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { CardSkeleton } from "./shared";

const STEPS = [
  { icon: BellRing, title: "You are notified", text: "A WhatsApp message tells you a paper is waiting. It only points you to the portal — you can never approve by message." },
  { icon: Hash, title: "You check the exact paper", text: "The portal shows the paper's SHA-256 fingerprint. Your approval is bound to that hash, so any later change voids it." },
  { icon: UserCheck, title: "Three of five release it", text: "The paper is released only after at least three different trustees approve the same hash." },
];

export function TrusteeDesk() {
  const user = useUser();
  const { data, error, refresh } = useApi(api.trusteeOverview);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={user.trustee ? `${user.trustee.code} · ${user.trustee.detail}` : "Trustee"}
        title="Trustee Desk"
        icon={Gavel}
        description="Independent approval of the final examination paper. The approval workflow arrives in a later phase; this desk shows your role and the release rule today."
      />

      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <FadeIn className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
          <div className="flex flex-col gap-4">
            <SectionCard
              title="Papers awaiting your approval"
              action={data && <StatusBadge tone={data.papers_awaiting ? "warning" : "neutral"} dot>{data.papers_awaiting} waiting</StatusBadge>}
            >
              {!data ? (
                <CardSkeleton rows={2} />
              ) : (
                <EmptyState icon={Inbox} title="Nothing to approve"
                  description="No paper has been generated and sent for approval yet. Paper generation and trustee approval are built in later phases." />
              )}
            </SectionCard>
            <SectionCard title="How approval will work">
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

          <SectionCard
            title="Trustee panel"
            description={data ? `${data.required_approvals} of ${data.trustees.length} distinct approvals release a paper.` : undefined}
            action={<Fingerprint className="size-4 text-subtle" />}
            bodyClassName="p-0"
          >
            {!data ? (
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
        </FadeIn>
      )}
    </div>
  );
}
