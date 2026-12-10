"use client";

import { Loader2, ScanSearch } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import { api } from "@/services/api";

import { Notice } from "./notice";
import { QuestionTable } from "./question-table";
import { useVault } from "./vault-context";

type View = "pending" | "duplicates";

export function ReviewQueue() {
  const { stats, changed } = useVault();
  const [view, setView] = useState<View>("pending");
  const [scanning, setScanning] = useState(false);
  const [scan, setScan] = useState<{ tone: "success" | "warning" | "error"; title: string; body?: string } | null>(null);

  async function runScan() {
    setScanning(true);
    setScan(null);
    try {
      const r = await api.scanDuplicates();
      setScan({
        tone: r.newly_flagged ? "warning" : "success",
        title: r.newly_flagged
          ? `${formatNumber(r.newly_flagged)} new possible duplicate${r.newly_flagged === 1 ? "" : "s"} flagged`
          : "No new duplicates found",
        body: `Checked ${formatNumber(r.checked)} questions. ${formatNumber(r.suspected_total)} flagged in total and waiting for review. Nothing was deleted.`,
      });
      changed();
    } catch (err) {
      setScan({ tone: "error", title: "Scan failed", body: err instanceof Error ? err.message : String(err) });
    } finally {
      setScanning(false);
    }
  }

  const views: { id: View; label: string; count?: number }[] = [
    { id: "pending", label: "Pending review", count: stats?.pending },
    { id: "duplicates", label: "Suspected duplicates", count: stats?.duplicates },
  ];

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="inline-flex w-fit rounded-lg bg-card p-1 ring-1 ring-border" role="tablist" aria-label="Review views">
          {views.map((v) => (
            <button key={v.id} type="button" role="tab" aria-selected={view === v.id} onClick={() => setView(v.id)}
              className={cn("inline-flex h-7 items-center gap-2 rounded-md px-3 text-[13px] font-medium transition-colors",
                view === v.id ? "bg-white/[0.07] text-foreground" : "text-muted-foreground hover:text-foreground")}>
              {v.label}
              {v.count !== undefined && <span className="font-mono text-[11px] text-subtle">{formatNumber(v.count)}</span>}
            </button>
          ))}
        </div>
        <Button variant="outline" onClick={() => void runScan()} disabled={scanning}>
          {scanning ? <Loader2 className="animate-spin" /> : <ScanSearch />} Scan whole bank for duplicates
        </Button>
      </div>

      {scan && <Notice tone={scan.tone} title={scan.title}>{scan.body}</Notice>}

      <p className="text-[13px] text-pretty text-muted-foreground">
        {view === "pending"
          ? "Open a question to read it in full, or select several to approve or reject together. Questions flagged as possible duplicates can't be approved until the flag is cleared."
          : "Exact duplicates share the same normalised text. Similar ones have at least 85% matching wording, the same numbers and the same answer. Compare each with its original, then clear the flag or reject it."}
      </p>

      {view === "pending" ? (
        <QuestionTable key="pending" preset={{ status: "pending", sort: "updated_at", order: "asc" }}
          actions={["approve", "reject"]} emptyTitle="Nothing waiting for review"
          emptyDescription="Submitted questions appear here until a reviewer approves or rejects them." />
      ) : (
        <QuestionTable key="duplicates" preset={{ duplicates: true }} actions={["clear_duplicate", "reject"]}
          emptyTitle="No suspected duplicates" emptyDescription="Run a scan to check the whole bank, or keep working — new questions are checked automatically." />
      )}
    </div>
  );
}
