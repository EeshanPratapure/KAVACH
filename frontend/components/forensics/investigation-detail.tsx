"use client";

import {
  ArrowLeft,
  Eye,
  FileDown,
  FileImage,
  FileQuestion,
  FileText,
  History,
  Loader2,
  MessageSquarePlus,
  RefreshCw,
  Save,
  Upload,
} from "lucide-react";
import Link from "next/link";
import { use, useCallback, useEffect, useRef, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { EmptyState } from "@/components/kavach/empty-state";
import { HashDisplay } from "@/components/kavach/hash-display";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { CardSkeleton } from "@/components/portals/shared";
import { SimpleSelect } from "@/components/questions/simple-select";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import { formatDate, formatTime } from "@/lib/format";
import type { EvidenceInfo, ForensicAnalysis, InvestigationInfo, InvestigationStatus } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { AnalysisView } from "./analysis-view";
import { InvestigationStatusBadge, LeadDisclaimer, OutcomeBadge, STATUS, fileSize } from "./shared";

type Notice = { tone: "success" | "danger"; text: string } | null;

function NoticeLine({ notice }: { notice: Notice }) {
  if (!notice) return null;
  return (
    <p role={notice.tone === "danger" ? "alert" : "status"} className={notice.tone === "danger"
      ? "rounded-lg bg-danger/10 px-4 py-3 text-sm text-danger ring-1 ring-danger/30"
      : "rounded-lg bg-success/10 px-4 py-3 text-sm text-success ring-1 ring-success/30"}>
      {notice.text}
    </p>
  );
}

function StatusControl({ inv, onSaved }: { inv: InvestigationInfo; onSaved: (n: Notice) => void }) {
  const [status, setStatus] = useState<InvestigationStatus>(inv.status);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const needsReason = status === "closed" || inv.status === "closed";
  async function save() {
    setBusy(true);
    try {
      await api.setInvestigationStatus(inv.id, status, reason.trim());
      setReason("");
      onSaved({ tone: "success", text: `Status changed to ${STATUS[status].label.toLowerCase()}.` });
    } catch (err) {
      onSaved({ tone: "danger", text: err instanceof Error ? err.message : "Could not change the status." });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-2">
      <SimpleSelect ariaLabel="Investigation status" value={status} onChange={(v) => setStatus(v as InvestigationStatus)}
        options={Object.entries(STATUS).map(([value, m]) => ({ value, label: m.label }))} />
      {status !== inv.status && (
        <>
          <Input value={reason} onChange={(e) => setReason(e.target.value)} maxLength={1000} aria-label="Reason for the status change"
            placeholder={needsReason ? "Reason (required to close or reopen)" : "Reason (optional)"} />
          <Button size="sm" disabled={busy || (needsReason && reason.trim().length < 5)} onClick={() => void save()}>
            {busy ? <Loader2 className="animate-spin" /> : <Save />} Save status
          </Button>
        </>
      )}
    </div>
  );
}

function UploadCard({ inv, onUploaded }: { inv: InvestigationInfo; onUploaded: (ev: EvidenceInfo | null, n: Notice) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const closed = inv.status === "closed";
  async function send(file: File) {
    setBusy(file.name);
    try {
      const ev = await api.uploadEvidence(inv.id, file);
      onUploaded(ev, { tone: "success", text: `${file.name} stored (encrypted, SHA-256 ${ev.sha256.slice(0, 12)}…) and analysed.` });
    } catch (err) {
      onUploaded(null, { tone: "danger", text: err instanceof Error ? err.message : "Upload failed." });
    } finally {
      setBusy(null);
      if (input.current) input.current.value = "";
    }
  }
  return (
    <div className={cn("flex flex-col items-start gap-3 rounded-xl border border-dashed border-border p-5 sm:flex-row sm:items-center",
      closed && "opacity-60")}>
      <Upload className="size-5 shrink-0 text-subtle" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-sm text-foreground">{busy ? `Extracting text from ${busy} and matching it…` : "Upload a suspected leaked copy"}</p>
        <p className="text-xs text-subtle">
          {busy ? "Images and scanned pages go through PaddleOCR; the first run can take a minute while its models load."
            : closed ? "This investigation is closed — reopen it to add evidence."
              : "PDF, PNG or JPG. The original is kept encrypted with its SHA-256; text is extracted for matching."}
        </p>
      </div>
      <input ref={input} type="file" accept=".pdf,.png,.jpg,.jpeg,application/pdf,image/png,image/jpeg" className="sr-only"
        id="evidence-file" disabled={closed || busy !== null} onChange={(e) => { const f = e.target.files?.[0]; if (f) void send(f); }} />
      <Button nativeButton={false} disabled={closed || busy !== null}
        render={<label htmlFor="evidence-file" className={cn(closed || busy ? "pointer-events-none" : "cursor-pointer")} />}>
        {busy ? <Loader2 className="animate-spin" /> : <Upload />} Choose file
      </Button>
    </div>
  );
}

function OriginalFile({ inv, ev }: { inv: InvestigationInfo; ev: EvidenceInfo }) {
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => () => { if (url) URL.revokeObjectURL(url); }, [url]);
  async function open() {
    setBusy(true);
    setError(null);
    try {
      setUrl(URL.createObjectURL(await api.evidenceBlob(inv.id, ev.id)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not open the evidence.");
    } finally {
      setBusy(false);
    }
  }
  const rows: [string, string][] = [
    ["File", ev.filename], ["Type", `${ev.kind.toUpperCase()} · ${ev.content_type}`], ["Size", fileSize(ev.size)],
    ["Pages", String(ev.pages)], ["Text extraction", ev.ocr_method || "—"],
    ["Uploaded", `${formatDate(ev.uploaded_at)} ${formatTime(ev.uploaded_at)} · ${ev.uploaded_by}`],
  ];
  return (
    <div className="flex flex-col gap-4">
      <dl className="grid grid-cols-1 gap-x-6 gap-y-2 text-[13px] sm:grid-cols-2">
        {rows.map(([k, v]) => (
          <div key={k} className="flex flex-col">
            <dt className="text-[11px] text-subtle">{k}</dt>
            <dd className="truncate text-foreground">{v}</dd>
          </div>
        ))}
        <div className="flex flex-col sm:col-span-2">
          <dt className="text-[11px] text-subtle">SHA-256 of the original (re-checked on every download)</dt>
          <dd><HashDisplay value={ev.sha256} head={16} tail={16} /></dd>
        </div>
      </dl>
      {!url ? (
        <div className="flex flex-wrap items-center gap-3">
          <Button variant="outline" disabled={busy} onClick={() => void open()}>{busy ? <Loader2 className="animate-spin" /> : <Eye />} View original</Button>
          <span className="text-xs text-subtle">Opening the original is recorded in the case history and the audit log.</span>
        </div>
      ) : ev.kind === "image" ? (
        // eslint-disable-next-line @next/next/no-img-element -- a local blob: URL, not an optimisable asset
        <img src={url} alt={`Evidence ${ev.filename}`} className="max-h-[70vh] w-full rounded-lg bg-white object-contain ring-1 ring-border" />
      ) : (
        <iframe src={url} title={`Evidence ${ev.filename}`} className="h-[70vh] w-full rounded-lg bg-white ring-1 ring-border" />
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
    </div>
  );
}

function TextReview({ inv, ev, onDone }: { inv: InvestigationInfo; ev: EvidenceInfo; onDone: (n: Notice) => void }) {
  const [text, setText] = useState(ev.reviewed_text ?? ev.ocr_text);
  const [busy, setBusy] = useState<string | null>(null);
  const closed = inv.status === "closed";
  async function run(name: string, fn: () => Promise<EvidenceInfo>, ok: string) {
    setBusy(name);
    try {
      await fn();
      onDone({ tone: "success", text: ok });
    } catch (err) {
      onDone({ tone: "danger", text: err instanceof Error ? err.message : "Analysis failed." });
    } finally {
      setBusy(null);
    }
  }
  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
      <div className="flex min-w-0 flex-col gap-2">
        <p className="text-[13px] font-medium text-foreground">Extracted text <span className="font-normal text-subtle">(unchanged, {ev.ocr_text.length.toLocaleString("en-IN")} characters)</span></p>
        {ev.ocr_warnings.map((w) => <p key={w} className="text-xs text-warning">{w}</p>)}
        <pre className="max-h-[420px] min-h-40 overflow-auto rounded-lg bg-black/30 p-3 font-mono text-[12px] leading-relaxed whitespace-pre-wrap text-muted-foreground ring-1 ring-border">
          {ev.ocr_text || "No text was extracted."}
        </pre>
        <Button size="sm" variant="outline" className="self-start" disabled={closed || busy !== null}
          onClick={() => void run("ocr", () => api.analyseEvidence(inv.id, ev.id, "ocr"), "Re-analysed the extracted text against the current registry.")}>
          {busy === "ocr" ? <Loader2 className="animate-spin" /> : <RefreshCw />} Re-run on extracted text
        </Button>
      </div>
      <div className="flex min-w-0 flex-col gap-2">
        <p className="text-[13px] font-medium text-foreground">Reviewed text
          <span className="font-normal text-subtle">{ev.reviewed_by ? ` — last saved by ${ev.reviewed_by}` : " — correct OCR mistakes here"}</span>
        </p>
        <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={16} aria-label="Reviewed evidence text"
          className="min-h-40 font-mono text-[12px]" disabled={closed} />
        <p className="text-[11px] text-subtle">Fix misread numbers, question numbers and options only as they appear in the evidence. Both texts are kept and each run records which one it used.</p>
        <Button size="sm" className="self-start" disabled={closed || busy !== null || !text.trim()}
          onClick={() => void run("rev", () => api.reviewEvidenceText(inv.id, ev.id, text), "Reviewed text saved and analysed.")}>
          {busy === "rev" ? <Loader2 className="animate-spin" /> : <Save />} Save and analyse reviewed text
        </Button>
      </div>
    </div>
  );
}

function Runs({ inv, ev }: { inv: InvestigationInfo; ev: EvidenceInfo }) {
  const [picked, setPicked] = useState<number>(ev.latest?.id ?? 0);
  const [older, setOlder] = useState<ForensicAnalysis | null>(null);
  const [error, setError] = useState<string | null>(null);
  const shown = picked === ev.latest?.id ? ev.latest : older?.id === picked ? older : null;
  async function pick(id: number) {
    setPicked(id);
    setError(null);
    if (id === ev.latest?.id) return;
    try {
      setOlder(await api.forensicAnalysis(inv.id, id));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load that run.");
    }
  }
  if (!ev.latest) return <EmptyState icon={FileQuestion} title="Not analysed yet" description="Run an analysis from the Text tab." />;
  return (
    <div className="flex flex-col gap-4">
      {ev.analyses.length > 1 && (
        <div className="flex flex-wrap gap-2" role="group" aria-label="Analysis runs">
          {[...ev.analyses].reverse().map((a) => (
            <button key={a.id} type="button" onClick={() => void pick(a.id)}
              className={cn("flex items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs ring-1 transition-colors",
                picked === a.id ? "bg-primary/10 text-foreground ring-primary/40" : "text-muted-foreground ring-border hover:bg-white/[0.03]")}>
              Run {a.run_no} · {a.text_source === "reviewed" ? "reviewed" : "OCR"}
              <OutcomeBadge outcome={a.outcome} />
            </button>
          ))}
        </div>
      )}
      {error && <p role="alert" className="text-sm text-danger">{error}</p>}
      {shown ? <AnalysisView key={shown.id} analysis={shown} /> : <CardSkeleton rows={4} />}
    </div>
  );
}

function EvidencePanel({ inv, ev, onChanged }: { inv: InvestigationInfo; ev: EvidenceInfo; onChanged: (n: Notice) => void }) {
  return (
    <Tabs defaultValue="result">
      <TabsList>
        <TabsTrigger value="result">Result</TabsTrigger>
        <TabsTrigger value="text">Text</TabsTrigger>
        <TabsTrigger value="original">Original</TabsTrigger>
      </TabsList>
      <TabsContent value="result" className="pt-3"><Runs key={ev.latest?.id} inv={inv} ev={ev} /></TabsContent>
      <TabsContent value="text" className="pt-3"><TextReview key={`${ev.id}-${ev.reviewed_at}`} inv={inv} ev={ev} onDone={onChanged} /></TabsContent>
      <TabsContent value="original" className="pt-3"><OriginalFile inv={inv} ev={ev} /></TabsContent>
    </Tabs>
  );
}

const KIND_LABEL: Record<string, string> = {
  created: "Opened", evidence: "Evidence", analysis: "Analysis", review: "Text review", note: "Note", status: "Status",
  viewed: "Viewed", exported: "Report", file: "Original opened",
};

function Sidebar({ inv, onChanged }: { inv: InvestigationInfo; onChanged: (n: Notice) => void }) {
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const closed = inv.status === "closed";
  async function add() {
    setBusy(true);
    try {
      await api.addInvestigationNote(inv.id, note.trim());
      setNote("");
      onChanged({ tone: "success", text: "Note added." });
    } catch (err) {
      onChanged({ tone: "danger", text: err instanceof Error ? err.message : "Could not add the note." });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-col gap-6">
      <SectionCard title="Status">
        <div className="flex flex-col gap-3">
          <InvestigationStatusBadge status={inv.status} />
          <StatusControl key={inv.status} inv={inv} onSaved={onChanged} />
        </div>
      </SectionCard>
      <SectionCard title="Investigator notes">
        <div className="flex flex-col gap-2">
          <Textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={4000} disabled={closed}
            placeholder={closed ? "Closed — reopen to add notes" : "What was checked, who was contacted…"} aria-label="New note" />
          <Button size="sm" className="self-start" disabled={closed || busy || note.trim().length < 2} onClick={() => void add()}>
            {busy ? <Loader2 className="animate-spin" /> : <MessageSquarePlus />} Add note
          </Button>
        </div>
      </SectionCard>
      <SectionCard title="Case history" description="Every upload, analysis, view, download, note and export.">
        <ol className="flex max-h-[520px] flex-col gap-3 overflow-y-auto pr-1">
          {inv.history.map((h) => (
            <li key={h.id} className="flex gap-3 text-xs">
              <History className="mt-0.5 size-3.5 shrink-0 text-subtle" aria-hidden />
              <div className="min-w-0">
                <p className={cn("break-words", h.kind === "note" ? "text-foreground" : "text-muted-foreground")}>
                  <span className="text-subtle">{KIND_LABEL[h.kind] ?? h.kind} · </span>{h.text}
                </p>
                <p className="text-[11px] text-subtle">{formatDate(h.at)} {formatTime(h.at)} · {h.actor}</p>
              </div>
            </li>
          ))}
        </ol>
      </SectionCard>
    </div>
  );
}

function InvestigationDetail({ id }: { id: number }) {
  const fetcher = useCallback(() => api.investigation(id), [id]);
  const { data: inv, error, refresh } = useApi(fetcher);
  const [notice, setNotice] = useState<Notice>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [exporting, setExporting] = useState(false);

  const changed = useCallback((n: Notice) => { setNotice(n); void refresh(); }, [refresh]);

  if (error && !inv) {
    return <ApiErrorState error={error} onRetry={() => void refresh()} />;
  }
  if (!inv) {
    return <div className="rounded-xl bg-card p-5 ring-1 ring-border"><CardSkeleton rows={8} /></div>;
  }
  const files = inv.evidence_files;
  const current = files.find((e) => e.id === selected) ?? files[files.length - 1];

  async function exportReport() {
    setExporting(true);
    try {
      await api.investigationReport(inv!.id, inv!.code);
      changed({ tone: "success", text: `${inv!.code}-report.pdf downloaded. The export is recorded in the case history.` });
    } catch (err) {
      setNotice({ tone: "danger", text: err instanceof Error ? err.message : "Export failed." });
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="flex flex-col gap-6">
      <Link href="/leak-detection" className="flex w-fit items-center gap-1.5 text-xs text-subtle hover:text-foreground">
        <ArrowLeft className="size-3.5" /> All investigations
      </Link>
      <PageHeader
        eyebrow={inv.code}
        title={inv.title}
        icon={FileText}
        description={`${inv.exam ? `Compared with ${inv.exam.code} · ${inv.exam.name}` : "Compared with all registered papers"} · opened ${formatDate(inv.created_at)} by ${inv.created_by}`}
        actions={<Button variant="outline" disabled={exporting} onClick={() => void exportReport()}>
          {exporting ? <Loader2 className="animate-spin" /> : <FileDown />} Export report
        </Button>}
      />
      {inv.description && <p className="-mt-2 max-w-3xl text-[13px] text-muted-foreground">{inv.description}</p>}
      <LeadDisclaimer />
      <NoticeLine notice={notice} />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1fr)_340px]">
        <div className="flex min-w-0 flex-col gap-6">
          <UploadCard inv={inv} onUploaded={(ev, n) => { if (ev) setSelected(ev.id); changed(n); }} />
          {files.length === 0 ? (
            <EmptyState icon={FileImage} title="No evidence yet" description="Upload the suspected leaked copy above. Partial pages, photos and screenshots all work; weak evidence is reported as such, never guessed." />
          ) : (
            <SectionCard title="Evidence" description={`${files.length} file${files.length === 1 ? "" : "s"} — each analysed separately.`}>
              {files.length > 1 && (
                <div className="mb-4 flex flex-wrap gap-2" role="group" aria-label="Evidence files">
                  {files.map((e) => (
                    <button key={e.id} type="button" onClick={() => setSelected(e.id)}
                      className={cn("flex max-w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs ring-1 transition-colors",
                        current?.id === e.id ? "bg-primary/10 text-foreground ring-primary/40" : "text-muted-foreground ring-border hover:bg-white/[0.03]")}>
                      {e.kind === "image" ? <FileImage className="size-3.5" /> : <FileText className="size-3.5" />}
                      <span className="max-w-[12rem] truncate">{e.filename}</span>
                      {e.latest && <OutcomeBadge outcome={e.latest.outcome} />}
                    </button>
                  ))}
                </div>
              )}
              {current && <EvidencePanel key={current.id} inv={inv} ev={current} onChanged={changed} />}
            </SectionCard>
          )}
        </div>
        <Sidebar inv={inv} onChanged={changed} />
      </div>
    </div>
  );
}

export function InvestigationRoute({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  const n = Number(id);
  if (!Number.isInteger(n) || n <= 0) {
    return (
      <EmptyState icon={FileQuestion} title="Investigation not found" description="That link doesn't point to an investigation."
        action={<Button nativeButton={false} render={<Link href="/leak-detection" />}>All investigations</Button>} />
    );
  }
  return <InvestigationDetail key={n} id={n} />;
}
