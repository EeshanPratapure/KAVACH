"use client";

import {
  Ban,
  CircleDashed,
  FileKey2,
  FileOutput,
  Flag,
  HardDriveDownload,
  History,
  KeyRound,
  Loader2,
  PackageCheck,
  Search,
  ShieldCheck,
  Unlock,
  Users,
} from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { useUser } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { StatCard } from "@/components/kavach/stat-card";
import { StatusBadge, type Tone } from "@/components/kavach/status-badge";
import { CardSkeleton } from "@/components/portals/shared";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import { hasPermission } from "@/lib/roles";
import type { AirlockCentreRow, AirlockEventInfo, AirlockReadiness } from "@/lib/types";
import { api } from "@/services/api";

import { EVENT_LABEL } from "./vault-parts";

const PAGE = 25;

const READINESS: Record<AirlockReadiness, { label: string; tone: Tone }> = {
  no_package: { label: "No package yet", tone: "neutral" },
  needs_device: { label: "Vault not registered", tone: "warning" },
  needs_custodians: { label: "Needs 2 custodians", tone: "warning" },
  ready_to_issue: { label: "Ready for capsule", tone: "info" },
  issued: { label: "Capsule issued", tone: "primary" },
  provisioned: { label: "Provisioned (receipt)", tone: "success" },
  released: { label: "Released (A + B)", tone: "success" },
  revoked: { label: "Capsule revoked", tone: "danger" },
  flagged: { label: "Flagged release", tone: "danger" },
};

function Readiness({ value }: { value: AirlockReadiness }) {
  const m = READINESS[value];
  const Icon = value === "released" ? Unlock : value === "revoked" ? Ban : value === "flagged" ? Flag : value === "provisioned" ? ShieldCheck : CircleDashed;
  return <StatusBadge tone={m.tone} icon={<Icon />}>{m.label}</StatusBadge>;
}

function RevokeDialog({ row, onClose, onDone }: { row: AirlockCentreRow | null; onClose: () => void; onDone: (m: string) => void }) {
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cap = row?.capsule;
  async function confirm() {
    if (!cap) return;
    setBusy(true);
    setError(null);
    try {
      await api.revokeCapsule(cap.id, reason.trim());
      setReason("");
      onDone(`${cap.code} revoked. ${row!.centre_code} learns of it at its next sync, or carry the signed revocation file to the centre.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Revocation failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog open={row !== null} onOpenChange={(o) => { if (!o && !busy) onClose(); }}>
      <DialogContent className="sm:max-w-md">
        <DialogHeader>
          <DialogTitle>Revoke {cap?.code}?</DialogTitle>
          <DialogDescription render={<div />}>
            <p>
              KAVACH signs a revocation notice for {row?.centre_code}. A vault that is <strong>offline</strong> cannot hear about it until it reconnects
              or a signed revocation file is carried in — until then, a provisioned centre could still release within its window.
            </p>
          </DialogDescription>
        </DialogHeader>
        <label className="flex flex-col gap-1.5 text-[13px] text-muted-foreground">
          Reason
          <Textarea value={reason} onChange={(e) => setReason(e.target.value)} placeholder="e.g. Suspected compromise of the centre's vault" rows={3} />
        </label>
        {error && <p className="text-[13px] text-danger" role="alert">{error}</p>}
        <DialogFooter>
          <Button variant="outline" onClick={onClose} disabled={busy}>Cancel</Button>
          <Button variant="destructive" onClick={confirm} disabled={busy || reason.trim().length < 5}>
            {busy ? <Loader2 className="animate-spin" /> : <Ban />} Revoke capsule
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function EventsBody({ centreId }: { centreId: number }) {
  const fetcher = useCallback(() => api.airlockEvents(centreId), [centreId]);
  const { data, error } = useApi(fetcher);
  if (error && !data) return <p className="text-sm text-danger">{error.message}</p>;
  if (!data) return <CardSkeleton rows={4} />;
  if (data.length === 0) return <p className="text-sm text-subtle">Nothing synchronised yet.</p>;
  return (
    <ol className="max-h-[60vh] divide-y divide-border overflow-y-auto">
      {data.map((e: AirlockEventInfo) => (
        <li key={e.event_id} className="flex items-start gap-3 py-2.5 text-sm">
          <span className="w-8 shrink-0 font-mono text-xs text-subtle">#{e.seq}</span>
          <div className="min-w-0">
            <p className="text-foreground">{EVENT_LABEL[e.kind] ?? e.kind}
              {typeof e.data.custodian === "string" && <span className="text-subtle"> · {e.data.custodian}</span>}
              {typeof e.data.custodian_a === "string" && <span className="text-subtle"> · {String(e.data.custodian_a)} + {String(e.data.custodian_b)}</span>}
            </p>
            <p className="text-xs text-subtle">
              device {e.device_time ? `${formatDate(e.device_time)} ${formatTime(e.device_time)}` : "—"} · received {formatDate(e.received_at)} {formatTime(e.received_at)}
            </p>
          </div>
        </li>
      ))}
    </ol>
  );
}

function EventsDialog({ row, onClose }: { row: AirlockCentreRow | null; onClose: () => void }) {
  return (
    <Dialog open={row !== null} onOpenChange={(o) => { if (!o) onClose(); }}>
      <DialogContent className="sm:max-w-xl">
        <DialogHeader>
          <DialogTitle>{row?.centre_code} · synchronised vault events</DialogTitle>
          <DialogDescription>Signed by the vault&apos;s device key and verified in order when received. Device times are as reported by the centre.</DialogDescription>
        </DialogHeader>
        {row && <EventsBody key={row.centre_id} centreId={row.centre_id} />}
      </DialogContent>
    </Dialog>
  );
}

function ExamAirlock({ examId, canManage }: { examId: number | null; canManage: boolean }) {
  const fetcher = useCallback(() => api.airlockOverview(examId), [examId]);
  const { data, error, refresh } = useApi(fetcher, { refreshInterval: 20_000 });
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState<string>("all");
  const [page, setPage] = useState(0);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [revoking, setRevoking] = useState<AirlockCentreRow | null>(null);
  const [viewing, setViewing] = useState<AirlockCentreRow | null>(null);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.centres ?? []).filter((r) => (filter === "all" || r.readiness === filter) &&
      (!q || r.centre_code.toLowerCase().includes(q) || r.centre_name.toLowerCase().includes(q) || r.city.toLowerCase().includes(q)));
  }, [data, query, filter]);

  if (error && !data) return <ApiErrorState error={error} onRetry={() => void refresh()} />;
  if (!data) return <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={6} /></div>;
  if (!data.exam) {
    return (
      <div className="rounded-xl bg-card ring-1 ring-border">
        <EmptyState icon={FileKey2} title="No examination has reached trustee approval" description="Capsules can be issued once a paper has 3 trustee approvals and packages are distributed." />
      </div>
    );
  }
  const c = data.counts;
  const ready = data.centres.filter((r) => r.readiness === "ready_to_issue").length;
  const shown = rows.slice(page * PAGE, page * PAGE + PAGE);

  async function run(name: string, fn: () => Promise<string>) {
    setBusy(name);
    setNotice(null);
    try {
      setNotice({ tone: "success", text: await fn() });
      await refresh();
    } catch (err) {
      setNotice({ tone: "danger", text: err instanceof Error ? err.message : "Something went wrong." });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center gap-3 text-[13px] text-muted-foreground">
        <StatusBadge tone={data.exam.released ? "success" : "warning"} icon={data.exam.released ? <ShieldCheck /> : <CircleDashed />}>
          {data.exam.released ? "3-of-5 approval verified" : "Not released — no capsules"}
        </StatusBadge>
        {data.not_before && data.not_after && (
          <span>Release window {formatDate(data.not_before)} {formatTime(data.not_before)} – {formatTime(data.not_after)} (from the exam start and duration)</span>
        )}
      </div>

      <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <StatCard label="Offline centres in exam" value={c.centres} icon={HardDriveDownload} hint={`${formatNumber(c.with_package)} with a sealed package`} />
        <StatCard label="Vaults · custodians" display={`${c.devices} · ${c.custodians_complete}`} icon={Users} hint="Registered vaults · centres with A and B enrolled" />
        <StatCard label="Capsules active" value={c.capsules_active} icon={FileKey2} hint={`${formatNumber(c.provisioned)} provisioned (signed receipt synced)`} />
        <StatCard label="Released · flagged" display={`${c.released} · ${c.flagged}`} icon={Unlock} hint={`${formatNumber(c.revoked)} revoked`} />
      </FadeIn>

      {notice && (
        <p role={notice.tone === "danger" ? "alert" : "status"} className={notice.tone === "danger"
          ? "rounded-lg bg-danger/10 px-4 py-3 text-sm text-danger ring-1 ring-danger/30" : "rounded-lg bg-success/10 px-4 py-3 text-sm text-success ring-1 ring-success/30"}>
          {notice.text}
        </p>
      )}

      {canManage && (
        <SectionCard title="Issue Trustee Authorization Capsules"
          description="Each capsule is signed (Ed25519), bound to one centre's package and carries the trustees' signed approvals and the release policy. The package key inside is split between the centre's two custodians.">
          <div className="flex flex-wrap items-center gap-3">
            <Button disabled={!data.exam.released || ready === 0 || busy !== null}
              onClick={() => run("issue", async () => {
                const r = await api.issueCapsules(data.exam!.id, null);
                return `Issued ${r.issued.length} capsule(s).${r.skipped.length ? ` ${r.skipped.length} centre(s) skipped (not ready or already issued).` : ""}`;
              })}>
              {busy === "issue" ? <Loader2 className="animate-spin" /> : <KeyRound />} Issue to {ready} ready centre{ready === 1 ? "" : "s"}
            </Button>
            <p className="text-[13px] text-subtle">A centre is ready once it has a sealed package, a registered vault and two enrolled custodians.</p>
          </div>
        </SectionCard>
      )}

      <section className="rounded-xl bg-card ring-1 ring-border">
        <div className="flex flex-col gap-3 border-b border-border p-5 sm:flex-row sm:items-center">
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
            <Input value={query} onChange={(e) => { setQuery(e.target.value); setPage(0); }} placeholder="Search offline centres" className="pl-9" aria-label="Search offline centres" />
          </div>
          <SimpleSelect ariaLabel="Filter by readiness" value={filter} onChange={(v) => { setFilter(v); setPage(0); }} className="sm:w-60"
            options={[{ value: "all", label: "All offline centres" }, ...Object.entries(READINESS).map(([value, m]) => ({ value, label: m.label }))]} />
        </div>
        {shown.length === 0 ? (
          <EmptyState icon={HardDriveDownload} title="No centres match" description="Change the search or filter." />
        ) : (
          <ul className="divide-y divide-border">
            {shown.map((r) => (
              <li key={r.centre_id} className="grid grid-cols-1 gap-3 p-4 lg:grid-cols-[1.3fr_1.4fr_1.2fr_auto] lg:items-center">
                <div className="min-w-0">
                  <p className="font-mono text-sm text-foreground">{r.centre_code}</p>
                  <p className="truncate text-xs text-subtle">{r.centre_name} · {r.city} · {r.operators} operator{r.operators === 1 ? "" : "s"}</p>
                </div>
                <div className="min-w-0 text-xs text-muted-foreground">
                  <p className="flex items-center gap-1.5"><PackageCheck className="size-3.5 text-subtle" />{r.package_code ?? "No package"}{r.package_status ? ` · ${r.package_status.replace("_", " ")}` : ""}</p>
                  <p className="truncate">Vault {r.device_key_id ?? "—"} · {r.custodians.length ? r.custodians.join(", ") : "no custodians"}</p>
                  {r.capsule && <p className="truncate font-mono">{r.capsule.code}{r.capsule.release_flag ? ` · ${r.capsule.release_flag}` : ""}</p>}
                </div>
                <div className="flex flex-col items-start gap-1">
                  <Readiness value={r.readiness} />
                  <span className="text-xs text-subtle">
                    {r.capsule?.released_at ? `Released ${formatDate(r.capsule.released_at)} ${formatTime(r.capsule.released_at)} · ${r.capsule.released_by}`
                      : r.last_sync_at ? `Last sync ${formatDate(r.last_sync_at)} ${formatTime(r.last_sync_at)} · ${r.synced_events} events` : "Never synchronised"}
                  </span>
                </div>
                <div className="flex flex-wrap gap-2 lg:justify-end">
                  {r.synced_events > 0 && <Button size="sm" variant="ghost" onClick={() => setViewing(r)}><History /> Events</Button>}
                  {canManage && r.capsule?.status === "active" && (
                    <>
                      <Button size="sm" variant="outline" disabled={busy !== null}
                        onClick={() => run(`x${r.centre_id}`, async () => { await api.exportCapsule(r.capsule!.id, r.capsule!.code); return `Exported ${r.capsule!.code}.kvtac for authorised transfer (no usable key inside).`; })}>
                        <FileOutput /> Capsule file
                      </Button>
                      <Button size="sm" variant="ghost" className="text-danger" onClick={() => setRevoking(r)}><Ban /> Revoke</Button>
                    </>
                  )}
                  {canManage && r.capsule?.status === "revoked" && (
                    <Button size="sm" variant="ghost" disabled={busy !== null}
                      onClick={() => run(`r${r.centre_id}`, async () => { await api.exportRevocations(r.centre_id, r.centre_code); return "Signed revocation file saved — carry it to the centre."; })}>
                      <FileOutput /> Revocation file
                    </Button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
        {rows.length > PAGE && (
          <div className="flex items-center justify-between border-t border-border px-5 py-3 text-xs text-subtle">
            <span>{page * PAGE + 1}–{Math.min(rows.length, (page + 1) * PAGE)} of {rows.length}</span>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>Previous</Button>
              <Button size="sm" variant="outline" disabled={(page + 1) * PAGE >= rows.length} onClick={() => setPage((p) => p + 1)}>Next</Button>
            </div>
          </div>
        )}
      </section>

      <SectionCard title="How AIRLOCK release works" description="And what it does not protect against.">
        <ul className="list-disc space-y-1.5 pl-5 text-[13px] text-muted-foreground">
          <li>Two channels: the sealed package (Centre Distribution) and the capsule arrive separately, by advance download or authorised file transfer. The vault accepts them only together and only if every check passes; it records a signed provisioning receipt.</li>
          <li>On exam day the vault checks everything offline: capsule signature, centre, package hash, 3-of-5 trustee signatures on the same paper version, revocations it knows of, the window and its clock against the last signed KAVACH time.</li>
          <li>Release needs custodian A and custodian B, two different operators, each unlocking their own key half with their passphrase. It is recorded once; re-opening needs both again and is logged.</li>
          <li>Revocation reaches an offline vault only at its next sync or by a carried revocation file. Releases reported outside the window are flagged here when the audit syncs. There is no manual override code.</li>
        </ul>
      </SectionCard>

      <RevokeDialog row={revoking} onClose={() => setRevoking(null)} onDone={(m) => { setRevoking(null); setNotice({ tone: "success", text: m }); void refresh(); }} />
      <EventsDialog row={viewing} onClose={() => setViewing(null)} />
    </div>
  );
}

export function AirlockConsole() {
  const user = useUser();
  const canManage = hasPermission(user, "distribution.manage");
  const [picked, setPicked] = useState<string>("");
  const first = useApi(useCallback(() => api.airlockOverview(null), []));
  const exams = first.data?.exams ?? [];
  const examId = Number(picked) || first.data?.exam?.id || null;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Offline centres"
        title="AIRLOCK Control"
        icon={HardDriveDownload}
        description="Pre-authorised, dual-custody release for the 100 offline centres: signed authorization capsules, revocation and the synchronised audit of every vault."
        actions={exams.length > 1 && (
          <SimpleSelect ariaLabel="Examination" value={String(examId)} onChange={setPicked} className="w-72"
            options={exams.map((e) => ({ value: String(e.id), label: `${e.code} · ${e.name}${e.released ? "" : " (not released)"}` }))} />
        )}
      />
      {!canManage && (
        <p className="text-[13px] text-muted-foreground">Read-only view. Only the Exam Controller issues and revokes capsules; release happens only in each centre&apos;s vault.</p>
      )}
      {first.error && !first.data ? (
        <ApiErrorState error={first.error} onRetry={() => void first.refresh()} />
      ) : !first.data ? (
        <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={6} /></div>
      ) : (
        <ExamAirlock key={examId ?? 0} examId={examId} canManage={canManage} />
      )}
    </div>
  );
}
