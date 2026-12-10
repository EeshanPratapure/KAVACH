"use client";

import { Download, KeyRound, Loader2, Search } from "lucide-react";
import { useCallback, useMemo, useState } from "react";

import { ApiErrorState } from "@/components/kavach/api-error";
import { HashDisplay } from "@/components/kavach/hash-display";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { useApi } from "@/hooks/use-api";
import { formatNumber } from "@/lib/format";
import type { PaperVariantInfo } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api, downloadFile } from "@/services/api";

import { CardSkeleton } from "../portals/shared";

function DownloadButton({ path, filename, label, icon, onError }: {
  path: string; filename: string; label: string; icon: React.ReactNode; onError: (m: string) => void;
}) {
  const [busy, setBusy] = useState(false);
  return (
    <Button size="sm" variant="ghost" disabled={busy} aria-label={label} title={label}
      onClick={async () => {
        setBusy(true);
        try {
          await downloadFile(path, filename);
        } catch (e) {
          onError(e instanceof Error ? e.message : String(e));
        } finally {
          setBusy(false);
        }
      }}>
      {busy ? <Loader2 className="animate-spin" /> : icon}
    </Button>
  );
}

/** One row per centre: its variant Paper ID, DNA fingerprint and PDF downloads. The mapping itself is never sent. */
export function PaperVariants({ examId }: { examId: number }) {
  const fetcher = useCallback(() => api.paperVariants(examId), [examId]);
  const variants = useApi(fetcher);
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(25);
  const [error, setError] = useState("");

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (variants.data ?? []).filter((v: PaperVariantInfo) => !q || v.code.toLowerCase().includes(q) ||
      v.centre.code.toLowerCase().includes(q) || v.centre.name.toLowerCase().includes(q) || v.centre.city.toLowerCase().includes(q));
  }, [variants.data, query]);

  if (variants.error && !variants.data) return <div className="p-5"><ApiErrorState error={variants.error} onRetry={() => void variants.refresh()} /></div>;
  if (!variants.data) return <div className="p-5"><CardSkeleton rows={5} /></div>;

  const base = `/api/exams/${examId}/paper/variants`;
  return (
    <div className="flex flex-col">
      <div className="flex flex-col gap-2 px-5 pb-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="relative sm:w-72">
          <Search className="pointer-events-none absolute top-1/2 left-2.5 size-3.5 -translate-y-1/2 text-subtle" aria-hidden />
          <Input value={query} onChange={(e) => { setQuery(e.target.value); setLimit(25); }} placeholder="Search centre or Paper ID…"
            aria-label="Search variants" className="pl-8" />
        </div>
        <p className="text-xs text-subtle">{formatNumber(rows.length)} of {formatNumber(variants.data.length)} variants</p>
      </div>
      {error && <p role="alert" className="mx-5 mb-3 rounded-lg bg-danger/10 px-3 py-2 text-sm text-danger ring-1 ring-danger/25">{error}</p>}
      <div className="overflow-x-auto">
        <Table>
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="text-xs">Centre</TableHead>
              <TableHead className="text-xs">Paper ID</TableHead>
              <TableHead className="hidden text-xs md:table-cell">DNA fingerprint</TableHead>
              <TableHead className="text-right text-xs">Downloads</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.slice(0, limit).map((v) => (
              <TableRow key={v.code}>
                <TableCell className="whitespace-normal">
                  <span className="font-mono text-xs text-subtle">{v.centre.code}</span>{" "}
                  <span className="text-[13px] text-foreground">{v.centre.name}</span>
                  <span className={cn("ml-2 text-[11px]", v.centre.mode === "online" ? "text-[var(--viz-online)]" : "text-[var(--viz-offline)]")}>{v.centre.mode}</span>
                </TableCell>
                <TableCell className="font-mono text-xs text-foreground">{v.code}</TableCell>
                <TableCell className="hidden md:table-cell"><HashDisplay value={v.fingerprint} head={8} tail={6} /></TableCell>
                <TableCell className="text-right">
                  <DownloadButton path={`${base}/${v.code}/pdf`} filename={`${v.code}.pdf`} label={`Download question paper ${v.code}`}
                    icon={<Download />} onError={setError} />
                  <DownloadButton path={`${base}/${v.code}/answer-key.pdf`} filename={`${v.code}-answer-key.pdf`}
                    label={`Download answer key ${v.code} (restricted)`} icon={<KeyRound />} onError={setError} />
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {rows.length > limit && (
        <div className="border-t border-border px-5 py-3">
          <Button variant="outline" size="sm" onClick={() => setLimit((l) => l + 100)}>Show more ({formatNumber(rows.length - limit)} hidden)</Button>
        </div>
      )}
    </div>
  );
}

export { DownloadButton };
