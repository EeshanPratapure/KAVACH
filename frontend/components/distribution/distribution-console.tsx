"use client";

import {
  ArrowDownToLine,
  Building2,
  FileOutput,
  Loader2,
  PackageCheck,
  PackageX,
  RefreshCcw,
  Search,
  Send,
  ShieldAlert,
  ShieldCheck,
  Truck,
  Wifi,
  WifiOff,
} from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { CardSkeleton } from "@/components/portals/shared";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import { hasPermission } from "@/lib/roles";
import type { CentrePackageInfo, DistributionCentreRow, DistributionOverviewInfo, PackageStatus, TransferMedium } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { EventList, MEDIUM_LABEL, PackageStatusBadge } from "./shared";

const PAGE = 25;

type StatusFilter = "assigned" | "all" | "not_built" | PackageStatus;

const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: "assigned", label: "All centres in this exam" },
  { value: "all", label: "All 500 centres" },
  { value: "not_built", label: "Assigned, no package yet" },
  { value: "published", label: "Awaiting download" },
  { value: "downloading", label: "Downloading" },
  { value: "downloaded", label: "Downloaded, not verified" },
  { value: "verified", label: "Verified · READY" },
  { value: "failed", label: "Verification failed" },
  { value: "awaiting_transfer", label: "Awaiting offline transfer" },
  { value: "transferred", label: "Offline transfer recorded" },
];

function lastActivity(p: CentrePackageInfo): string {
  return [p.transferred_at, p.verified_at, p.failed_at, p.downloaded_at, p.first_download_at, p.created_at].find(Boolean) as string;
}

type Action = { kind: "distribute"; ids: number[]; label: string } | { kind: "retry"; pkg: CentrePackageInfo } | { kind: "transfer"; pkg: CentrePackageInfo };

function ActionDialog({ action, onClose, onDone, examId }: {
  action: Action | null;
  onClose: () => void;
  onDone: (message: string) => void;
  examId: number;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [medium, setMedium] = useState<TransferMedium>("courier");
  const [reference, setReference] = useState("");

  const close = () => {
    if (busy) return;
    setError(null);
    setReason("");
    setReference("");
    onClose();
  };

  async function confirm() {
    if (!action) return;
    setBusy(true);
    setError(null);
    try {
      let msg: string;
      if (action.kind === "distribute") msg = (await api.distribute(examId, action.ids)).message;
      else if (action.kind === "retry") msg = `Reissued as ${(await api.retryPackage(action.pkg.id, reason.trim())).code}. The centre must download and verify it again.`;
      else msg = `Transfer recorded for ${(await api.recordTransfer(action.pkg.id, medium, reference.trim())).centre_code}.`;
      setBusy(false);
      setReason("");
      setReference("");
      onDone(msg);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
      setBusy(false);
    }
  }

  const valid = !action || action.kind === "distribute" || (action.kind === "retry" ? reason.trim().length >= 5 : reference.trim().length >= 3);

  return (
    <Dialog open={action !== null} onOpenChange={(o) => { if (!o) close(); }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>
            {action?.kind === "distribute" ? `Distribute to ${action.label}?` : action?.kind === "retry" ? "Reissue this package?" : "Record offline transfer"}
          </DialogTitle>
          <DialogDescription render={<div />}>
            {action?.kind === "distribute" && (
              <p>
                KAVACH re-verifies the 3 trustee signatures, then seals each centre&apos;s own Paper DNA variant with AES-256-GCM and signs its
                manifest. Online centres can download at once; offline centres wait for a recorded physical transfer. Centres that already have
                a package are skipped.
              </p>
            )}
            {action?.kind === "retry" && (
              <p>
                <span className="font-mono">{action.pkg.code}</span> will be replaced by a freshly sealed package (new data key). The old file stops
                being served and {action.pkg.centre_code} must download and verify again.
              </p>
            )}
            {action?.kind === "transfer" && (
              <p>
                Record how the sealed package for <span className="font-mono">{action.pkg.centre_code}</span> was physically handed over. Only a
                recorded transfer counts as delivered.
              </p>
            )}
          </DialogDescription>
        </DialogHeader>
        {action?.kind === "retry" && (
          <label className="flex flex-col gap-1.5 text-[13px] text-muted-foreground">
            Reason (recorded in the audit log)
            <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Centre reported a failed verification" rows={3} />
          </label>
        )}
        {action?.kind === "transfer" && (
          <div className="flex flex-col gap-3">
            <label className="flex flex-col gap-1.5 text-[13px] text-muted-foreground">
              Medium
              <SimpleSelect ariaLabel="Transfer medium" value={medium} onChange={(v) => setMedium(v as TransferMedium)}
                options={Object.entries(MEDIUM_LABEL).map(([value, label]) => ({ value, label }))} />
            </label>
            <label className="flex flex-col gap-1.5 text-[13px] text-muted-foreground">
              Reference
              <Input value={reference} onChange={(e) => setReference(e.target.value)} placeholder="Seal number, docket or receiving officer" />
            </label>
          </div>
        )}
        {error && <p className="rounded-lg bg-danger/10 px-3 py-2 text-[13px] text-danger ring-1 ring-danger/25">{error}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={close} disabled={busy}>Cancel</Button>
          <Button onClick={() => void confirm()} disabled={busy || !valid}>
            {busy && <Loader2 className="animate-spin" />}
            {action?.kind === "distribute" ? "Seal and distribute" : action?.kind === "retry" ? "Reissue" : "Record transfer"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function CentreTable({ data, canManage, onAction }: {
  data: DistributionOverviewInfo;
  canManage: boolean;
  onAction: (a: Action) => void;
}) {
  const [status, setStatus] = useState<StatusFilter>("assigned");
  const [mode, setMode] = useState("all");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  const [exportError, setExportError] = useState<string | null>(null);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return data.centres.filter((c) => {
      if (mode !== "all" && c.mode !== mode) return false;
      if (q && !`${c.code} ${c.name} ${c.city} ${c.state}`.toLowerCase().includes(q)) return false;
      if (status === "all") return true;
      if (!c.assigned) return false;
      if (status === "assigned") return true;
      if (status === "not_built") return !c.package;
      return c.package?.status === status;
    });
  }, [data.centres, status, mode, query]);
  const pages = Math.max(1, Math.ceil(rows.length / PAGE));
  const current = Math.min(page, pages - 1);
  const shown = rows.slice(current * PAGE, current * PAGE + PAGE);

  async function exportFile(p: CentrePackageInfo) {
    setExportError(null);
    try {
      await api.exportOfflinePackage(p.id, p.code);
    } catch (err) {
      setExportError(err instanceof Error ? err.message : "Export failed.");
    }
  }

  return (
    <SectionCard title="Centres" description={`${formatNumber(rows.length)} shown · online and offline centres are tracked separately`} bodyClassName="p-0">
      <div className="flex flex-col gap-2 border-b border-border px-5 pb-4 sm:flex-row sm:items-center">
        <div className="relative sm:max-w-xs sm:flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} placeholder="Search centre ID, name or city" className="pl-8"
            aria-label="Search centres" />
        </div>
        <SimpleSelect ariaLabel="Filter by status" value={status} onChange={(v) => { setStatus(v as StatusFilter); setPage(0); }} options={STATUS_OPTIONS}
          className="sm:w-60" />
        <SimpleSelect ariaLabel="Filter by mode" value={mode} onChange={(v) => { setMode(v); setPage(0); }} className="sm:w-40"
          options={[{ value: "all", label: "Online and offline" }, { value: "online", label: "Online only" }, { value: "offline", label: "Offline only" }]} />
      </div>
      {exportError && <p className="mx-5 mt-3 rounded-lg bg-danger/10 px-3 py-2 text-[13px] text-danger ring-1 ring-danger/25">{exportError}</p>}
      {shown.length === 0 ? (
        <EmptyState icon={Building2} title="No centres match" description="Change the filters to see more centres." />
      ) : (
        <ul className="divide-y divide-border">
          {shown.map((c: DistributionCentreRow) => {
            const p = c.package;
            return (
              <li key={c.id} className="grid grid-cols-1 gap-2 px-5 py-3 md:grid-cols-[minmax(0,1.6fr)_auto_minmax(0,1.2fr)_auto] md:items-center md:gap-4">
                <div className="min-w-0">
                  <p className="truncate text-[13px] text-foreground">
                    <span className="font-mono text-xs text-subtle">{c.code}</span> {c.name}
                  </p>
                  <p className="text-xs text-muted-foreground">
                    {c.city}, {c.state} ·{" "}
                    {c.operators ? `${c.operators} operator account${c.operators > 1 ? "s" : ""}` : <span className="text-warning">no operator account</span>}
                  </p>
                </div>
                <StatusBadge tone={c.mode === "offline" ? "info" : "primary"} icon={c.mode === "offline" ? <WifiOff /> : <Wifi />} className="justify-self-start">
                  {c.mode === "offline" ? "Offline" : "Online"}
                </StatusBadge>
                <div className="min-w-0">
                  {!c.assigned ? (
                    <span className="text-xs text-subtle">Not sitting this exam</span>
                  ) : !p ? (
                    <StatusBadge tone="neutral" dot>No package yet</StatusBadge>
                  ) : (
                    <div className="flex flex-col gap-0.5">
                      <PackageStatusBadge status={p.status} className="self-start" />
                      <span className="truncate text-[11px] text-subtle">
                        <span className="font-mono">{p.code}</span> · {formatDate(lastActivity(p))}, {formatTime(lastActivity(p))}
                        {p.status === "failed" && p.failure_reason && <span className="text-danger"> · {p.failure_reason}</span>}
                        {p.status === "transferred" && <> · {MEDIUM_LABEL[p.transfer_medium] ?? p.transfer_medium} · {p.transfer_reference}</>}
                      </span>
                    </div>
                  )}
                </div>
                <div className="flex flex-wrap gap-1.5 md:justify-end">
                  {canManage && c.assigned && !p && data.eligible && (
                    <Button size="sm" variant="outline" onClick={() => onAction({ kind: "distribute", ids: [c.id], label: c.code })}>
                      <Send /> Distribute
                    </Button>
                  )}
                  {canManage && p && p.mode === "offline" && p.status === "awaiting_transfer" && (
                    <>
                      <Button size="sm" variant="ghost" onClick={() => void exportFile(p)}><FileOutput /> Sealed file</Button>
                      <Button size="sm" variant="outline" onClick={() => onAction({ kind: "transfer", pkg: p })}><Truck /> Record transfer</Button>
                    </>
                  )}
                  {canManage && p && p.status !== "verified" && p.status !== "transferred" && (
                    <Button size="sm" variant={p.status === "failed" ? "outline" : "ghost"} onClick={() => onAction({ kind: "retry", pkg: p })}>
                      <RefreshCcw /> Reissue
                    </Button>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {pages > 1 && (
        <div className="flex items-center justify-between border-t border-border px-5 py-3 text-xs text-muted-foreground">
          <span className="tabular-nums">Page {current + 1} of {pages}</span>
          <div className="flex gap-2">
            <Button size="sm" variant="ghost" disabled={current === 0} onClick={() => setPage(current - 1)}>Previous</Button>
            <Button size="sm" variant="ghost" disabled={current >= pages - 1} onClick={() => setPage(current + 1)}>Next</Button>
          </div>
        </div>
      )}
    </SectionCard>
  );
}

function ExamDistribution({ examId, canManage }: { examId: number; canManage: boolean }) {
  const fetcher = useCallback(() => api.distributionOverview(examId), [examId]);
  const { data, error, refresh } = useApi(fetcher, { refreshInterval: 20_000 });
  const [action, setAction] = useState<Action | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  if (error && !data) return <ApiErrorState error={error} onRetry={() => void refresh()} />;
  if (!data) return <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={6} /></div>;

  const c = data.counts;
  const unbuilt = (m?: "online" | "offline") => data.centres.filter((r) => r.assigned && !r.package && (!m || r.mode === m)).map((r) => r.id);
  const scopes = [
    { ids: unbuilt(), label: "all remaining centres" },
    { ids: unbuilt("online"), label: "remaining online centres" },
    { ids: unbuilt("offline"), label: "remaining offline centres" },
  ];

  return (
    <div className="flex flex-col gap-6">
      {data.eligible ? (
        <p className="flex items-start gap-2 rounded-xl bg-success/10 px-4 py-3 text-[13px] text-success ring-1 ring-success/20">
          <ShieldCheck className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>
            Paper <span className="font-mono">{data.paper_code}</span> is released: round <span className="font-mono">{data.round_code}</span> holds 3 or
            more valid Ed25519-signed trustee approvals of the current package hash (re-checked now and again before every package is built).
          </span>
        </p>
      ) : (
        <p className="flex items-start gap-2 rounded-xl bg-warning/10 px-4 py-3 text-[13px] text-warning ring-1 ring-warning/20">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>Not released — this paper is {data.paper_status?.replace("_", " ")}. Distribution opens only after 3 distinct, valid trustee approvals.</span>
        </p>
      )}
      {notice && <p className="rounded-xl bg-primary/10 px-4 py-3 text-[13px] text-primary ring-1 ring-primary/25" role="status">{notice}</p>}

      <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Centres sitting the exam" value={c.assigned} icon={Building2}
          hint={`${formatNumber(c.online)} online · ${formatNumber(c.offline)} offline of ${formatNumber(data.total_centres)}`} />
        <StatCard label="Verified · READY" value={c.verified} icon={ShieldCheck} hint={`of ${formatNumber(c.online)} online centres`} />
        <StatCard label="Downloaded" value={c.downloaded} icon={ArrowDownToLine} hint={`${formatNumber(c.pending)} pending download`} />
        <StatCard label="Failed" value={c.failed} icon={PackageX} hint={c.failed ? "Reissue or ask the centre to retry" : "No delivery failures"} />
        <StatCard label="Packages sealed" value={c.packaged} icon={PackageCheck} hint={`${formatNumber(c.not_built)} not built yet`} />
        <StatCard label="Offline awaiting transfer" value={c.awaiting_transfer} icon={Truck} hint="Not counted as delivered" />
        <StatCard label="Offline transfer recorded" value={c.transferred} icon={Truck} hint="Opened later in the Offline Vault" />
        <StatCard label="Signing key" display={<span className="font-mono text-base">{data.signing_key_id}</span>} icon={ShieldCheck}
          hint="Ed25519 · manifests" />
      </FadeIn>

      {canManage && data.eligible && (
        <SectionCard title="Distribute" description="Seal and publish packages for centres that don't have one yet.">
          <div className="flex flex-wrap gap-2">
            {scopes.map((s, i) => (
              <Button key={s.label} variant={i === 0 ? "default" : "outline"} disabled={!s.ids.length}
                onClick={() => setAction({ kind: "distribute", ids: s.ids, label: `${formatNumber(s.ids.length)} ${s.label}` })}>
                <Send /> {i === 0 ? "All remaining" : i === 1 ? "Online only" : "Offline only"} ({formatNumber(s.ids.length)})
              </Button>
            ))}
          </div>
        </SectionCard>
      )}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.7fr_1fr]">
        <CentreTable data={data} canManage={canManage} onAction={setAction} />
        <SectionCard title="Delivery activity" description="Downloads, verifications, refusals, transfers and reissues.">
          <EventList events={data.events} showCentre empty="Nothing distributed yet." />
        </SectionCard>
      </div>

      <ActionDialog action={action} examId={examId} onClose={() => setAction(null)}
        onDone={(m) => { setAction(null); setNotice(m); void refresh(); }} />
    </div>
  );
}

export function DistributionConsole() {
  const user = useUser();
  const canManage = hasPermission(user, "distribution.manage");
  const exams = useApi(api.distributionExams);
  const [picked, setPicked] = useState<string>("");
  const list = exams.data ?? [];
  const examId = Number(picked) || list[0]?.exam_id;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Distribution"
        title="Centre Distribution"
        icon={Send}
        description="Seal each centre's own variant of an approved paper, publish it to online centres, record physical transfers to offline centres and watch every centre's verification."
        actions={
          list.length > 1 && (
            <SimpleSelect ariaLabel="Examination" value={String(examId)} onChange={setPicked} className="w-72"
              options={list.map((e) => ({ value: String(e.exam_id), label: `${e.exam_code} · ${e.exam_name}${e.eligible ? "" : " (not released)"}` }))} />
          )
        }
      />
      {!canManage && (
        <p className="text-[13px] text-muted-foreground">Read-only view. Only the Exam Controller distributes packages; only each centre&apos;s operator downloads them.</p>
      )}
      {exams.error && !exams.data ? (
        <ApiErrorState error={exams.error} onRetry={() => void exams.refresh()} />
      ) : !exams.data ? (
        <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={6} /></div>
      ) : !examId ? (
        <div className={cn("rounded-xl bg-card ring-1 ring-border")}>
          <EmptyState icon={PackageX} title="No paper submitted for approval yet"
            description="Approved papers appear here. Generate and finalise a paper, then get 3 trustee approvals." />
        </div>
      ) : (
        <ExamDistribution key={examId} examId={examId} canManage={canManage} />
      )}
    </div>
  );
}
