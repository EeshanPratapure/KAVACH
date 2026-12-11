"use client";

import { Activity, AlertTriangle, CheckCircle2, Fingerprint, Link2, Link2Off, ScanEye, ShieldAlert, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/hooks/use-api";
import { formatNumber, relativeTime } from "@/lib/format";
import { hasPermission } from "@/lib/roles";
import type { AuditEvent } from "@/lib/types";
import { api } from "@/services/api";

import { BarRow, CardSkeleton } from "./shared";

const SEVERITY: Record<string, Tone> = { info: "neutral", warning: "warning", critical: "danger" };

function EventRow({ e }: { e: AuditEvent }) {
  return (
    <TableRow>
      <TableCell className="text-xs whitespace-nowrap text-subtle">{relativeTime(e.timestamp)}</TableCell>
      <TableCell className="whitespace-normal">
        <span className="text-[13px] text-foreground">{e.action}</span>
        {e.target && <span className="text-xs text-subtle"> · {e.target}</span>}
      </TableCell>
      <TableCell className="max-w-[220px] truncate text-xs text-muted-foreground">{e.actor}</TableCell>
      <TableCell>
        <StatusBadge tone={SEVERITY[e.severity] ?? "neutral"} dot>{e.category}</StatusBadge>
      </TableCell>
      <TableCell className="text-right font-mono text-[11px] text-subtle">{e.entry_hash.slice(0, 10)}…</TableCell>
    </TableRow>
  );
}

export function AuditOverviewPage() {
  const { data, error, refresh } = useApi(api.auditOverview, { refreshInterval: 30_000 });
  const canInvestigate = hasPermission(useUser(), "forensics.investigate");
  const categories = Object.entries(data?.by_category ?? {}).sort((a, b) => b[1] - a[1]);
  const maxCat = Math.max(1, ...categories.map(([, n]) => n));

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Audit Officer"
        title="Audit Overview"
        icon={ScanEye}
        description="Read-only oversight. Every sensitive action is written to a hash-chained log; editing a stored entry breaks the chain and shows up here."
        actions={canInvestigate && (
          <Button variant="outline" nativeButton={false} render={<Link href="/leak-detection" />}>
            <Fingerprint /> Leak investigation
          </Button>
        )}
      />

      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : (
        <>
          <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard
              label="Hash chain"
              icon={data?.chain_intact === false ? Link2Off : Link2}
              loading={!data}
              display={
                data &&
                (data.chain_intact ? (
                  <span className="inline-flex items-center gap-2 text-success"><ShieldCheck className="size-6" /> Intact</span>
                ) : (
                  <span className="inline-flex items-center gap-2 text-danger"><AlertTriangle className="size-6" /> Broken</span>
                ))
              }
              hint={data && (data.chain_intact ? `${formatNumber(data.checked)} entries verified` : `First broken entry #${data.broken_at_id}`)}
            />
            <StatCard label="Audit entries" value={data?.total} icon={Activity} loading={!data} hint="Since the system was set up" />
            <StatCard label="Last 24 hours" value={data?.last_24h} icon={CheckCircle2} loading={!data}
              hint={data ? `${formatNumber(data.warnings_24h)} warnings` : undefined} />
            <StatCard label="Failed sign-ins" value={data?.failed_logins_24h} icon={ShieldAlert} loading={!data} hint="Last 24 hours" />
          </FadeIn>

          <FadeIn delay={0.05} className="grid grid-cols-1 gap-4 xl:grid-cols-[1.7fr_1fr]">
            <SectionCard title="Recent activity" description="The 25 most recent entries. Refreshes every 30 seconds." bodyClassName="p-0">
              {!data ? (
                <div className="p-5"><CardSkeleton rows={8} /></div>
              ) : (
                <div className="overflow-x-auto">
                  <Table>
                    <TableHeader>
                      <TableRow className="hover:bg-transparent">
                        <TableHead className="text-xs">When</TableHead>
                        <TableHead className="text-xs">Action</TableHead>
                        <TableHead className="text-xs">Actor</TableHead>
                        <TableHead className="text-xs">Category</TableHead>
                        <TableHead className="text-right text-xs">Entry hash</TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>{data.recent.map((e) => <EventRow key={e.id} e={e} />)}</TableBody>
                  </Table>
                </div>
              )}
            </SectionCard>
            <div className="flex flex-col gap-4">
              <SectionCard title="Security events" description="Sign-ins, sign-outs and password changes." bodyClassName="p-0">
                {!data ? (
                  <div className="p-5"><CardSkeleton rows={5} /></div>
                ) : data.security.length === 0 ? (
                  <p className="px-5 py-6 text-sm text-muted-foreground">No security events yet.</p>
                ) : (
                  <ul className="divide-y divide-border">
                    {data.security.map((e) => (
                      <li key={e.id} className="flex items-start justify-between gap-3 px-5 py-3">
                        <div className="min-w-0">
                          <p className="flex items-center gap-1.5 text-[13px] text-foreground">
                            {e.severity !== "info" && <AlertTriangle className="size-3.5 text-warning" aria-label="Warning" />}
                            {e.action}
                          </p>
                          <p className="truncate text-[11px] text-subtle">{e.actor}</p>
                        </div>
                        <span className="shrink-0 text-[11px] text-subtle">{relativeTime(e.timestamp)}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </SectionCard>
              <SectionCard title="Entries by category">
                {!data ? (
                  <CardSkeleton rows={4} />
                ) : (
                  <div className="flex flex-col gap-3">
                    {categories.map(([cat, n]) => <BarRow key={cat} label={cat} value={n} max={maxCat} />)}
                  </div>
                )}
              </SectionCard>
            </div>
          </FadeIn>
        </>
      )}
    </div>
  );
}
