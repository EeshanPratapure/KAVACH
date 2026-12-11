"use client";

import {
  CheckCircle2,
  ChevronRight,
  Database,
  FileSearch,
  Fingerprint,
  FolderOpen,
  Loader2,
  Plus,
  Search,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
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
import { Label } from "@/components/ui/label";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import type { ExamRef, ForensicsOverviewInfo, RegistryEntry, RegistryRecord, RegistryVerifyReport } from "@/lib/types";
import { api } from "@/services/api";

import { InvestigationStatusBadge, LeadDisclaimer, OutcomeBadge, STATUS } from "./shared";

function CreateDialog({ open, exams, onClose }: { open: boolean; exams: ExamRef[]; onClose: () => void }) {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [exam, setExam] = useState("all");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function create() {
    setBusy(true);
    setError(null);
    try {
      const inv = await api.createInvestigation({ title: title.trim(), description: description.trim(), exam_id: exam === "all" ? null : Number(exam) });
      router.push(`/leak-detection/${inv.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open the investigation.");
      setBusy(false);
    }
  }
  return (
    <Dialog open={open} onOpenChange={(o) => !o && onClose()}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>New investigation</DialogTitle>
          <DialogDescription>Open a case, then upload the suspected leaked copy (PDF, PNG or JPG) on its page.</DialogDescription>
        </DialogHeader>
        <div className="flex flex-col gap-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="inv-title">Title</Label>
            <Input id="inv-title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="e.g. Paper photo shared on a messaging group"
              maxLength={200} aria-describedby="inv-title-hint" />
            <p id="inv-title-hint" className={title.trim().length > 0 && title.trim().length < 3 ? "text-xs text-warning" : "text-xs text-subtle"}>
              At least 3 characters.
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="inv-desc">What was reported (optional)</Label>
            <Textarea id="inv-desc" value={description} onChange={(e) => setDescription(e.target.value)} rows={3} maxLength={4000}
              placeholder="Where the copy was found, when, by whom." />
          </div>
          <div className="flex flex-col gap-1.5">
            <Label>Compare against</Label>
            <SimpleSelect ariaLabel="Exam scope" value={exam} onChange={setExam}
              options={[{ value: "all", label: "All registered papers" }, ...exams.map((e) => ({ value: String(e.id), label: `${e.code} · ${e.name}` }))]} />
          </div>
          {error && <p role="alert" className="text-sm text-danger">{error}</p>}
        </div>
        <DialogFooter>
          <Button variant="outline" onClick={onClose}>Cancel</Button>
          <Button disabled={busy || title.trim().length < 3} onClick={() => void create()}>
            {busy ? <Loader2 className="animate-spin" /> : <Plus />} Open investigation
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

function InvestigationList({ data, onCreate }: { data: ForensicsOverviewInfo; onCreate: () => void }) {
  const [query, setQuery] = useState("");
  const [status, setStatus] = useState("all");
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return data.investigations.filter((i) => (status === "all" || i.status === status)
      && (!q || `${i.code} ${i.title} ${i.exam?.code ?? ""} ${i.latest_lead}`.toLowerCase().includes(q)));
  }, [data.investigations, query, status]);

  if (data.investigations.length === 0) {
    return (
      <EmptyState icon={FileSearch} title="No investigations yet"
        description="When a suspected leaked copy turns up, open an investigation and upload it. KAVACH compares it with every registered paper variant."
        action={<Button onClick={onCreate}><Plus /> New investigation</Button>} />
    );
  }
  return (
    <section className="rounded-xl bg-card ring-1 ring-border">
      <div className="flex flex-col gap-3 border-b border-border p-4 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search investigations" className="pl-9" aria-label="Search investigations" />
        </div>
        <SimpleSelect ariaLabel="Filter by status" value={status} onChange={setStatus} className="sm:w-48"
          options={[{ value: "all", label: "All statuses" }, ...Object.entries(STATUS).map(([value, m]) => ({ value, label: m.label }))]} />
      </div>
      {rows.length === 0 ? (
        <EmptyState icon={Search} title="No investigations match" description="Change the search or status filter." />
      ) : (
        <ul className="divide-y divide-border">
          {rows.map((i) => (
            <li key={i.id}>
              <Link href={`/leak-detection/${i.id}`}
                className="grid grid-cols-1 gap-2 p-4 transition-colors hover:bg-white/[0.02] lg:grid-cols-[1.6fr_1fr_1.2fr_auto] lg:items-center">
                <div className="min-w-0">
                  <p className="font-mono text-xs text-subtle">{i.code}</p>
                  <p className="truncate text-sm text-foreground">{i.title}</p>
                  <p className="text-xs text-subtle">{i.exam ? `${i.exam.code} · ${i.exam.name}` : "All registered papers"} · {i.evidence} evidence file{i.evidence === 1 ? "" : "s"}</p>
                </div>
                <div><InvestigationStatusBadge status={i.status} /></div>
                <div className="flex min-w-0 flex-col items-start gap-1">
                  {i.latest_outcome ? <OutcomeBadge outcome={i.latest_outcome} /> : <span className="text-xs text-subtle">No analysis yet</span>}
                  {i.latest_lead && <span className="truncate font-mono text-xs text-muted-foreground">{i.latest_lead}</span>}
                </div>
                <div className="flex items-center gap-2 text-xs text-subtle lg:justify-end">
                  Updated {formatDate(i.updated_at)} {formatTime(i.updated_at)}
                  <ChevronRight className="size-4" />
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function VerifyResult({ report }: { report: RegistryVerifyReport }) {
  return (
    <div className="mt-3 flex flex-col gap-2 rounded-lg bg-white/[0.02] p-3 ring-1 ring-border">
      <ul className="grid grid-cols-1 gap-1.5 sm:grid-cols-2">
        {report.checks.map((c) => (
          <li key={c.name} className="flex items-start gap-2 text-xs">
            {c.ok ? <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-success" aria-label="passed" /> : <XCircle className="mt-0.5 size-3.5 shrink-0 text-danger" aria-label="failed" />}
            <span><span className="text-foreground">{c.name}</span> <span className="text-subtle">— {c.detail}</span></span>
          </li>
        ))}
      </ul>
      {report.failures.slice(0, 10).map((f) => (
        <p key={f.variant} className="text-xs text-danger">{f.variant} ({f.centre}): {f.problems.join("; ")}</p>
      ))}
    </div>
  );
}

function RegistryVariants({ record }: { record: RegistryRecord }) {
  const [q, setQ] = useState("");
  const [page, setPage] = useState(1);
  const fetcher = useCallback(() => api.registryVariants(record.id, q, page), [record.id, q, page]);
  const { data, error } = useApi(fetcher);
  return (
    <div className="mt-3 flex flex-col gap-2">
      <Input value={q} onChange={(e) => { setQ(e.target.value); setPage(1); }} placeholder="Filter by variant, centre, city or fingerprint" aria-label="Filter variants" className="h-8 text-xs" />
      {error ? <p className="text-xs text-danger">{error.message}</p> : !data ? <CardSkeleton rows={3} /> : (
        <>
          <ul className="divide-y divide-border rounded-lg ring-1 ring-border">
            {data.items.map((e) => <EntryRow key={e.id} e={e} />)}
            {data.items.length === 0 && <li className="p-3 text-xs text-subtle">No variants match.</li>}
          </ul>
          {data.total > data.page_size && (
            <div className="flex items-center justify-between text-xs text-subtle">
              <span>{(page - 1) * data.page_size + 1}–{Math.min(data.total, page * data.page_size)} of {formatNumber(data.total)}</span>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage((p) => p - 1)}>Previous</Button>
                <Button size="sm" variant="outline" disabled={page * data.page_size >= data.total} onClick={() => setPage((p) => p + 1)}>Next</Button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function EntryRow({ e }: { e: RegistryEntry }) {
  return (
    <li className="grid grid-cols-1 gap-1 px-3 py-2 text-xs sm:grid-cols-[1.1fr_1.4fr_1.3fr_auto] sm:items-center">
      <span className="font-mono text-foreground">{e.variant_code}</span>
      <span className="truncate text-muted-foreground"><span className="font-mono">{e.centre_code}</span> · {e.centre_name}{e.centre_city ? `, ${e.centre_city}` : ""}</span>
      <span className="truncate font-mono text-subtle" title={e.fingerprint}>{e.fingerprint.slice(0, 20)}…</span>
      <span>{e.status === "active" ? <StatusBadge tone="success">Active</StatusBadge> : <StatusBadge tone="neutral">Discarded</StatusBadge>}</span>
    </li>
  );
}

function Registry({ data }: { data: ForensicsOverviewInfo }) {
  const [lookup, setLookup] = useState("");
  const [found, setFound] = useState<RegistryEntry[] | null>(null);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [reports, setReports] = useState<Record<number, RegistryVerifyReport>>({});
  const [open, setOpen] = useState<number | null>(null);

  async function find() {
    setBusy("lookup");
    setLookupError(null);
    try {
      setFound(await api.registryLookup(lookup.trim()));
    } catch (err) {
      setLookupError(err instanceof Error ? err.message : "Lookup failed.");
    } finally {
      setBusy(null);
    }
  }
  async function verify(id: number) {
    setBusy(`v${id}`);
    try {
      const r = await api.verifyRegistry(id);
      setReports((prev) => ({ ...prev, [id]: r }));
    } catch (err) {
      setLookupError(err instanceof Error ? err.message : "Integrity check failed to run.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionCard title="Fingerprint lookup" description="Find a registered variant by its fingerprint (at least 8 hex characters), variant code or centre code. Mappings are never shown.">
        <form className="flex flex-col gap-2 sm:flex-row" onSubmit={(e) => { e.preventDefault(); void find(); }}>
          <Input value={lookup} onChange={(e) => setLookup(e.target.value)} placeholder="e.g. 3fa9c2d1… or KVP-2026-001-V007 or KV-DEL-001" aria-label="Fingerprint, variant or centre code" className="font-mono" />
          <Button type="submit" disabled={lookup.trim().length < 4 || busy !== null}>{busy === "lookup" ? <Loader2 className="animate-spin" /> : <Fingerprint />} Look up</Button>
        </form>
        {lookupError && <p role="alert" className="mt-2 text-sm text-danger">{lookupError}</p>}
        {found && (
          found.length === 0
            ? <p className="mt-3 text-sm text-muted-foreground">Nothing in the registry matches.</p>
            : <ul className="mt-3 divide-y divide-border rounded-lg ring-1 ring-border">{found.map((e) => <EntryRow key={e.id} e={e} />)}</ul>
        )}
      </SectionCard>

      <SectionCard title="Registered papers" description="Every finalised paper version and its centre variants, append-only. Reopened versions stay here as “discarded” so old copies remain traceable.">
        {data.registry.length === 0 ? (
          <EmptyState icon={Database} title="Registry is empty" description="Papers are registered automatically when the Exam Controller finalises them." />
        ) : (
          <ul className="flex flex-col gap-3">
            {data.registry.map((r) => (
              <li key={r.id} className="rounded-lg p-4 ring-1 ring-border">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                  <div className="min-w-0">
                    <p className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-sm text-foreground">{r.paper_code} v{r.paper_version}</span>
                      {r.status === "active" ? <StatusBadge tone="success">Active</StatusBadge> : <StatusBadge tone="neutral">Discarded</StatusBadge>}
                    </p>
                    <p className="truncate text-xs text-subtle">{r.exam_code} · {r.exam_name}{r.exam_date ? ` · ${formatDate(r.exam_date)}` : ""}</p>
                    <p className="text-xs text-muted-foreground">{formatNumber(r.variants)} variants ({formatNumber(r.active_variants)} active) · {r.questions} questions · registered {formatDate(r.registered_at)}</p>
                    <p className="font-mono text-[11px] text-subtle">SHA-256 {r.paper_sha256.slice(0, 24)}…</p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => void verify(r.id)}>
                      {busy === `v${r.id}` ? <Loader2 className="animate-spin" /> : <ShieldCheck />} Verify integrity
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setOpen((o) => (o === r.id ? null : r.id))}>
                      <FolderOpen /> {open === r.id ? "Hide" : "Variants"}
                    </Button>
                  </div>
                </div>
                {reports[r.id] && <VerifyResult report={reports[r.id]} />}
                {open === r.id && <RegistryVariants record={r} />}
              </li>
            ))}
          </ul>
        )}
      </SectionCard>
    </div>
  );
}

export function InvestigationsConsole() {
  const { data, error, refresh } = useApi(api.forensicsOverview);
  const [creating, setCreating] = useState(false);
  const variants = data?.registry.reduce((n, r) => n + r.active_variants, 0) ?? 0;

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Audit · Paper DNA"
        title="Leak Investigation"
        icon={Fingerprint}
        description="Compare a suspected leaked copy with every registered centre variant. Question sequence and option order point to the copy it most resembles."
        actions={<Button onClick={() => setCreating(true)} disabled={!data}><Plus /> New investigation</Button>}
      />
      <LeadDisclaimer />
      {error && !data ? (
        <ApiErrorState error={error} onRetry={() => void refresh()} />
      ) : !data ? (
        <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={6} /></div>
      ) : (
        <>
          <FadeIn className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatCard label="Open" value={data.counts.open} icon={FileSearch} hint="New cases" />
            <StatCard label="In review · escalated" display={`${data.counts.in_review} · ${data.counts.escalated}`} icon={Search} hint="Under investigation" />
            <StatCard label="Closed" value={data.counts.closed} icon={CheckCircle2} hint="History is kept" />
            <StatCard label="Registered variants" value={variants} icon={Database} hint={`${data.registry.length} paper version${data.registry.length === 1 ? "" : "s"}`} />
          </FadeIn>
          <Tabs defaultValue="cases">
            <TabsList>
              <TabsTrigger value="cases">Investigations</TabsTrigger>
              <TabsTrigger value="registry">Paper DNA registry</TabsTrigger>
            </TabsList>
            <TabsContent value="cases" className="pt-3"><InvestigationList data={data} onCreate={() => setCreating(true)} /></TabsContent>
            <TabsContent value="registry" className="pt-3"><Registry data={data} /></TabsContent>
          </Tabs>
          <p className="text-xs text-subtle">
            Evidence limits: {data.limits.types.join(", ")} up to {data.limits.max_mb} MB ({data.limits.max_pdf_pages} PDF pages). {data.limits.ocr}
          </p>
          <CreateDialog key={String(creating)} open={creating} exams={data.exams} onClose={() => setCreating(false)} />
        </>
      )}
    </div>
  );
}
