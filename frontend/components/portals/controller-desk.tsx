"use client";

import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  Copy,
  FileStack,
  Search,
  ShieldCheck,
  Users,
  Vault,
} from "lucide-react";
import Link from "next/link";
import { useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Meter } from "@/components/dashboard/chart-kit";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/hooks/use-api";
import { formatNumber } from "@/lib/format";
import { hasPermission } from "@/lib/roles";
import type { SetterInfo, TopicReadiness } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { BarRow, CardSkeleton } from "./shared";

const SORTS = [
  { value: "progress", label: "Lowest progress first" },
  { value: "pending", label: "Most pending review" },
  { value: "rejected", label: "Most rejected" },
  { value: "code", label: "Setter code" },
];

function Cell({ have, need }: { have: number; need: number }) {
  const ok = have >= need;
  return (
    <span className={cn("inline-flex items-center gap-1 tabular-nums", ok ? "text-foreground" : "text-warning")}>
      {ok ? <CheckCircle2 className="size-3 text-success" aria-hidden /> : <AlertTriangle className="size-3" aria-hidden />}
      {formatNumber(have)}
      <span className="sr-only">{ok ? "enough" : `need ${need}`}</span>
    </span>
  );
}

function ReadinessRow({ t, need }: { t: TopicReadiness; need: number }) {
  return (
    <TableRow>
      <TableCell className="whitespace-normal">
        <span className="font-mono text-xs text-subtle">{t.code}</span>{" "}
        <span className="text-[13px] text-foreground">{t.name}</span>
        {t.issues.length > 0 && <p className="mt-0.5 text-[11px] text-warning">{t.issues.join(" · ")}</p>}
      </TableCell>
      <TableCell><Cell have={t.easy} need={need} /></TableCell>
      <TableCell><Cell have={t.medium} need={need} /></TableCell>
      <TableCell><Cell have={t.hard} need={need} /></TableCell>
      <TableCell className="text-xs text-muted-foreground tabular-nums">{t.setters}</TableCell>
      <TableCell className="text-right">
        {t.ready ? <StatusBadge tone="success" icon={<CheckCircle2 />}>Ready</StatusBadge>
          : <StatusBadge tone="warning" icon={<AlertTriangle />}>Short</StatusBadge>}
      </TableCell>
    </TableRow>
  );
}

function progress(s: SetterInfo) {
  return s.quota ? s.approved / s.quota : 0;
}

export function ControllerDesk() {
  const canGenerate = hasPermission(useUser(), "papers.generate");
  const stats = useApi(api.questionStats);
  const readiness = useApi(api.readiness);
  const setters = useApi(api.setters);
  const topics = useApi(api.topics);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("progress");

  const rows = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = (setters.data ?? []).filter(
      (s) => !q || s.name.toLowerCase().includes(q) || s.code.toLowerCase().includes(q) || s.institution.toLowerCase().includes(q),
    );
    const by: Record<string, (a: SetterInfo, b: SetterInfo) => number> = {
      progress: (a, b) => progress(a) - progress(b) || a.code.localeCompare(b.code),
      pending: (a, b) => b.pending - a.pending || a.code.localeCompare(b.code),
      rejected: (a, b) => b.rejected - a.rejected || a.code.localeCompare(b.code),
      code: (a, b) => a.code.localeCompare(b.code),
    };
    return [...list].sort(by[sort]);
  }, [setters.data, search, sort]);

  const onTarget = setters.data?.filter((s) => s.approved >= s.quota).length;
  const r = readiness.data;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Exam Controller"
        title="Controller Desk"
        icon={ClipboardCheck}
        description="Monitor all 40 setters, clear the review queue and keep the question bank ready for paper generation."
        actions={
          <>
            <Button variant="outline" nativeButton={false} render={<Link href="/questions" />}>
              <Vault /> Question Vault
            </Button>
            <Button nativeButton={false} render={<Link href="/questions/review" />}>
              Review queue <ArrowRight data-icon="inline-end" />
            </Button>
          </>
        }
      />

      <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Waiting for review" value={stats.data?.pending} icon={Clock3} loading={!stats.data}
          hint="Submitted by setters" />
        <StatCard label="Suspected duplicates" value={stats.data?.duplicates} icon={Copy} loading={!stats.data}
          hint="Blocked until a reviewer decides" />
        <StatCard label="Eligible for papers" value={stats.data?.eligible_for_paper} icon={ShieldCheck} loading={!stats.data}
          hint="Approved and not flagged" />
        <StatCard label="Setters on target" display={onTarget === undefined ? undefined : `${onTarget} / ${setters.data?.length ?? 40}`}
          icon={Users} loading={!setters.data} hint="75 approved questions each" />
      </FadeIn>

      <FadeIn delay={0.05} className="grid grid-cols-1 gap-4 xl:grid-cols-[1.6fr_1fr]">
        <SectionCard
          title="Question-bank readiness"
          description={r ? `A paper needs ${r.per_topic} questions per topic (${r.per_difficulty} easy, ${r.per_difficulty} medium, ${r.per_difficulty} hard) and at most ${r.max_per_setter} from any setter.` : "Checking the bank against the paper rules…"}
          action={r && (r.ready ? <StatusBadge tone="success" icon={<CheckCircle2 />}>Ready</StatusBadge>
            : <StatusBadge tone="warning" icon={<AlertTriangle />}>{r.issues.length} issue{r.issues.length === 1 ? "" : "s"}</StatusBadge>)}
          bodyClassName="p-0"
        >
          {readiness.error && !r ? (
            <div className="p-5"><ApiErrorState error={readiness.error} onRetry={() => void readiness.refresh()} /></div>
          ) : !r ? (
            <div className="p-5"><CardSkeleton rows={6} /></div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="text-xs">Topic</TableHead>
                    <TableHead className="text-xs">Easy</TableHead>
                    <TableHead className="text-xs">Medium</TableHead>
                    <TableHead className="text-xs">Hard</TableHead>
                    <TableHead className="text-xs">Setters</TableHead>
                    <TableHead className="text-right text-xs">Status</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {r.topics.map((t) => <ReadinessRow key={t.id} t={t} need={r.per_difficulty} />)}
                </TableBody>
              </Table>
              <p className="border-t border-border px-5 py-3 text-xs text-subtle">
                Counts are approved questions not flagged as duplicates. Setter capacity under the {r.max_per_setter}-per-setter cap:{" "}
                <span className="text-muted-foreground tabular-nums">{formatNumber(r.setter_capacity)}</span> (needs {r.paper_size}).
              </p>
            </div>
          )}
        </SectionCard>

        <div className="flex flex-col gap-4">
          <SectionCard title="Paper generation" description="Configure exams, generate papers and centre variants.">
            <div className="flex flex-col gap-4">
              <div className="flex items-start gap-3">
                <span className="inline-flex size-9 shrink-0 items-center justify-center rounded-lg bg-white/[0.04] text-primary ring-1 ring-border">
                  <FileStack className="size-4" />
                </span>
                <div className="text-sm">
                  <p className="font-medium text-foreground">Intelligent Paper Generator</p>
                  <p className="mt-0.5 text-muted-foreground">
                    {r?.ready
                      ? "The bank can supply a valid 90-question paper: 9 per topic, balanced difficulty, at most 6 per setter."
                      : "Resolve the readiness issues first — the generator refuses to build a paper that breaks a rule."}
                  </p>
                </div>
              </div>
              {canGenerate ? (
                <Button variant="outline" nativeButton={false} render={<Link href="/papers" />}>
                  Open Paper Generator <ArrowRight data-icon="inline-end" />
                </Button>
              ) : (
                <p className="text-xs text-subtle">Only the Exam Controller can generate papers (separation of duties).</p>
              )}
            </div>
          </SectionCard>
          <SectionCard title="Approved by topic" description="Toward 300 per topic.">
            {!topics.data ? (
              <CardSkeleton rows={5} />
            ) : (
              <div className="flex flex-col gap-3">
                {topics.data.map((t) => (
                  <BarRow key={t.id} label={<><span className="font-mono text-xs text-subtle">{t.code}</span> {t.name}</>}
                    value={t.approved} max={t.target} hint={`/ ${t.target}`} color="var(--success)" />
                ))}
              </div>
            )}
          </SectionCard>
        </div>
      </FadeIn>

      <FadeIn delay={0.1}>
        <SectionCard title="Setter monitor" description="Live contribution of every setter. Drafts are private to the setter until submitted."
          bodyClassName="p-0">
          <div className="flex flex-col gap-3 border-b border-border p-3 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-subtle" aria-hidden />
              <Input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search setter, code or institution…"
                aria-label="Search setters" className="pl-8" />
            </div>
            <div className="sm:w-56">
              <SimpleSelect ariaLabel="Sort setters" value={sort} onChange={setSort} options={SORTS} />
            </div>
          </div>
          {setters.error && !setters.data ? (
            <div className="p-5"><ApiErrorState error={setters.error} onRetry={() => void setters.refresh()} /></div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="text-xs">Setter</TableHead>
                    <TableHead className="text-xs">Main topic</TableHead>
                    <TableHead className="text-right text-xs">Pending</TableHead>
                    <TableHead className="text-right text-xs">Rejected</TableHead>
                    <TableHead className="min-w-[180px] text-xs">Approved toward 75</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {!setters.data
                    ? Array.from({ length: 6 }, (_, i) => (
                        <TableRow key={i}><TableCell colSpan={5}><CardSkeleton rows={1} /></TableCell></TableRow>
                      ))
                    : rows.map((s) => (
                        <TableRow key={s.id}>
                          <TableCell>
                            <div className="flex flex-col">
                              <span className="text-[13px] text-foreground">{s.name}</span>
                              <span className="text-[11px] text-subtle"><span className="font-mono">{s.code}</span> · {s.institution}</span>
                            </div>
                          </TableCell>
                          <TableCell className="text-xs text-muted-foreground">{s.primary_topic?.name ?? "—"}</TableCell>
                          <TableCell className="text-right text-xs tabular-nums">
                            {s.pending ? <Link href={`/questions/review`} className="text-warning hover:underline">{s.pending}</Link> : <span className="text-subtle">0</span>}
                          </TableCell>
                          <TableCell className="text-right text-xs tabular-nums text-muted-foreground">{s.rejected}</TableCell>
                          <TableCell>
                            <div className="flex items-center gap-3">
                              <Meter percent={progress(s) * 100} color={s.approved >= s.quota ? "var(--success)" : undefined} className="flex-1" />
                              <span className="w-14 text-right text-xs tabular-nums text-muted-foreground">{s.approved}/{s.quota}</span>
                            </div>
                          </TableCell>
                        </TableRow>
                      ))}
                </TableBody>
              </Table>
              {setters.data && rows.length === 0 && (
                <p className="border-t border-border px-5 py-6 text-center text-sm text-muted-foreground">No setter matches “{search}”.</p>
              )}
            </div>
          )}
        </SectionCard>
      </FadeIn>
    </div>
  );
}
