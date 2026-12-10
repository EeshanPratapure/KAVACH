"use client";

import { CheckCircle2, Clock3, FilePen, ListChecks, MessageSquareWarning, PenLine, Plus, Target, XCircle } from "lucide-react";
import Link from "next/link";
import { useCallback, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { Meter } from "@/components/dashboard/chart-kit";
import { QuestionSheet } from "@/components/questions/question-sheet";
import { useVault, VaultProvider } from "@/components/questions/vault-context";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { formatNumber, relativeTime } from "@/lib/format";
import type { Question } from "@/lib/types";
import { api } from "@/services/api";

import { BarRow, CardSkeleton } from "./shared";

const DIFF_COLOR: Record<string, string> = {
  easy: "var(--viz-easy)",
  medium: "var(--viz-medium)",
  hard: "var(--viz-hard)",
};

export function SetterDashboard() {
  return (
    <VaultProvider>
      <SetterDashboardBody />
    </VaultProvider>
  );
}

function SetterDashboardBody() {
  const user = useUser();
  const { version, changed } = useVault();
  // Reload the overview whenever a question changes in the sheet.
  // eslint-disable-next-line react-hooks/exhaustive-deps -- `version` is the reload trigger
  const fetcher = useCallback(() => api.setterOverview(), [version]);
  const { data, error, refresh } = useApi(fetcher);
  const [creating, setCreating] = useState(false);
  const [open, setOpen] = useState<Question | null>(null);
  const [opening, setOpening] = useState<number | null>(null);

  async function openQuestion(id: number) {
    setOpening(id);
    try {
      setOpen(await api.question(id));
    } finally {
      setOpening(null);
    }
  }

  const firstName = user.full_name.replace(/^(Dr|Prof|Mr|Ms|Mrs)\.?\s+/i, "").split(" ")[0];
  const quota = data?.quota ?? 75;
  const approvedPct = data ? Math.min(100, (data.approved / quota) * 100) : 0;
  const writtenPct = data ? Math.min(100, (data.total / quota) * 100) : 0;
  const remaining = data ? Math.max(0, quota - data.approved) : 0;
  const maxTopic = Math.max(1, ...(data?.by_topic.map((t) => t.count) ?? [1]));

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow={user.setter ? `${user.setter.code} · ${user.setter.detail}` : "Question Setter"}
        title={`Welcome back, ${firstName}`}
        description="Write questions, submit them to the Exam Controller and track every review decision. You can only see your own questions."
        icon={PenLine}
        actions={
          <>
            <Button variant="outline" nativeButton={false} render={<Link href="/setter/questions" />}>
              <ListChecks /> My questions
            </Button>
            <Button onClick={() => setCreating(true)}>
              <Plus /> New question
            </Button>
          </>
        }
      />

      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <>
          <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Drafts" value={data?.draft} icon={FilePen} loading={!data} hint="Not yet submitted" />
            <StatCard label="Submitted" value={data?.pending} icon={Clock3} loading={!data} hint="Waiting for review" />
            <StatCard label="Approved" value={data?.approved} icon={CheckCircle2} loading={!data} hint="Ready for papers" />
            <StatCard label="Rejected" value={data?.rejected} icon={XCircle} loading={!data}
              hint={data?.rejected ? "Fix and resubmit" : "Nothing to fix"} />
          </FadeIn>

          <FadeIn delay={0.05} className="grid grid-cols-1 gap-4 lg:grid-cols-[1.1fr_1fr]">
            <SectionCard title="Contribution target" description={`Each setter contributes ${quota} approved questions to the bank.`}
              action={<Target className="size-4 text-subtle" />}>
              {!data ? (
                <CardSkeleton rows={3} />
              ) : (
                <div className="flex flex-col gap-6">
                  <div className="flex items-end justify-between gap-4">
                    <div>
                      <p className="text-4xl font-semibold tracking-tight text-foreground tabular-nums">
                        {formatNumber(data.approved)}
                        <span className="text-lg font-normal text-subtle"> / {quota}</span>
                      </p>
                      <p className="mt-1 text-sm text-muted-foreground">approved questions</p>
                    </div>
                    <p className="text-right text-sm text-muted-foreground">
                      {remaining === 0 ? "Target reached" : `${formatNumber(remaining)} to go`}
                    </p>
                  </div>
                  <div className="flex flex-col gap-4">
                    <div className="flex flex-col gap-1.5">
                      <div className="flex justify-between text-xs text-subtle">
                        <span>Approved</span>
                        <span className="tabular-nums">{approvedPct.toFixed(0)}%</span>
                      </div>
                      <Meter percent={approvedPct} color="var(--success)" />
                    </div>
                    <div className="flex flex-col gap-1.5">
                      <div className="flex justify-between text-xs text-subtle">
                        <span>Written (all statuses)</span>
                        <span className="tabular-nums">
                          {formatNumber(data.total)} · {writtenPct.toFixed(0)}%
                        </span>
                      </div>
                      <Meter percent={writtenPct} />
                    </div>
                  </div>
                  {data.duplicates > 0 && (
                    <p className="text-xs text-warning">
                      {data.duplicates} of your questions look like existing ones and are waiting for the controller to compare them.
                    </p>
                  )}
                </div>
              )}
            </SectionCard>

            <SectionCard title="Returned for changes" description="Comments from the Exam Controller on rejected questions."
              action={<MessageSquareWarning className="size-4 text-subtle" />} bodyClassName="p-0">
              {!data ? (
                <div className="p-5"><CardSkeleton rows={3} /></div>
              ) : data.rejections.length === 0 ? (
                <EmptyState icon={CheckCircle2} title="Nothing to fix" description="Rejected questions and the reviewer's comments will appear here."
                  className="m-5" />
              ) : (
                <ul className="divide-y divide-border">
                  {data.rejections.map((r) => (
                    <li key={r.id} className="flex flex-col gap-2 px-5 py-4">
                      <div className="flex items-center justify-between gap-3">
                        <span className="font-mono text-xs text-muted-foreground">{r.code}</span>
                        {r.reviewed_at && <span className="text-xs text-subtle">{relativeTime(r.reviewed_at)}</span>}
                      </div>
                      <p className="line-clamp-2 text-[13px] text-foreground">{r.text}</p>
                      <p className="rounded-md bg-danger/[0.06] px-2.5 py-1.5 text-xs text-danger ring-1 ring-danger/15">
                        {r.note || "No comment given."}
                      </p>
                      <div>
                        <Button size="xs" variant="outline" onClick={() => void openQuestion(r.id)} disabled={opening === r.id}>
                          <PenLine /> Fix &amp; resubmit
                        </Button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </SectionCard>
          </FadeIn>

          <FadeIn delay={0.1} className="grid grid-cols-1 gap-4 lg:grid-cols-[1.4fr_1fr]">
            <SectionCard title="Your questions by topic" description="All statuses, including drafts.">
              {!data ? (
                <CardSkeleton rows={6} />
              ) : (
                <div className="grid grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-2">
                  {data.by_topic.map((t) => (
                    <BarRow key={t.key} label={<><span className="font-mono text-xs text-subtle">{t.key}</span> {t.label}</>}
                      value={t.count} max={maxTopic} />
                  ))}
                </div>
              )}
            </SectionCard>
            <SectionCard title="Difficulty mix" description="Papers need easy, medium and hard questions in balance.">
              {!data ? (
                <CardSkeleton rows={3} />
              ) : (
                <div className="flex flex-col gap-5">
                  {data.by_difficulty.map((d) => (
                    <BarRow key={d.key} label={d.label} value={d.count} max={Math.max(1, data.total)}
                      hint={data.total ? `${((d.count / data.total) * 100).toFixed(0)}%` : undefined} color={DIFF_COLOR[d.key]} />
                  ))}
                </div>
              )}
            </SectionCard>
          </FadeIn>
        </>
      )}

      <QuestionSheet open={creating} onOpenChange={setCreating} />
      <QuestionSheet open={!!open} onOpenChange={(o) => { if (!o) { setOpen(null); changed(); } }} question={open} />
    </div>
  );
}
