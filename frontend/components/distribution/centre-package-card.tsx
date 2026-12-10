"use client";

import { CheckCircle2, Circle, Download, Loader2, Lock, Pause, Play, RotateCcw, ShieldCheck, Truck, XCircle } from "lucide-react";
import { useRef, useState } from "react";

import { HashDisplay } from "@/components/kavach/hash-display";
import { Facts } from "@/components/portals/shared";
import { Button } from "@/components/ui/button";
import { formatDate, formatTime } from "@/lib/format";
import type { CentrePackageInfo, PackageCheck } from "@/lib/types";
import { cn } from "@/lib/utils";
import { api, ApiError } from "@/services/api";
import { formatBytes, PackageDownload, sha256Hex, verifyEd25519 } from "@/services/package-download";

import { MEDIUM_LABEL, PackageStatusBadge } from "./shared";

type Phase = "idle" | "downloading" | "paused" | "checking" | "done" | "error";

interface Manifest {
  package: string;
  exam: { id: number; code: string };
  centre: { id: number; code: string };
  ciphertext_sha256: string;
  size: number;
  signing_key_id: string;
}

function CheckRow({ check, pending }: { check?: PackageCheck; pending?: string }) {
  const Icon = !check ? Circle : check.ok ? CheckCircle2 : XCircle;
  return (
    <li className="grid grid-cols-[auto_1fr] gap-2.5 py-1.5">
      <Icon className={cn("mt-0.5 size-4", !check ? "text-subtle" : check.ok ? "text-success" : "text-danger")} aria-hidden />
      <div className="min-w-0">
        <p className={cn("text-[13px]", check ? "text-foreground" : "text-muted-foreground")}>{check?.name ?? pending}</p>
        {check && <p className="text-xs text-muted-foreground">{check.detail}</p>}
      </div>
    </li>
  );
}

function OnlineFlow({ pkg, centreCode, onChanged }: { pkg: CentrePackageInfo; centreCode: string; onChanged: () => void }) {
  const dl = useRef<PackageDownload | null>(null);
  const abort = useRef<AbortController | null>(null);
  const [phase, setPhase] = useState<Phase>("idle");
  const [progress, setProgress] = useState({ received: 0, total: pkg.size_bytes });
  const [error, setError] = useState<string | null>(null);
  const [browserChecks, setBrowserChecks] = useState<PackageCheck[]>([]);
  const [serverChecks, setServerChecks] = useState<PackageCheck[]>([]);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);

  async function start(fresh: boolean) {
    if (fresh || !dl.current) {
      dl.current = new PackageDownload(pkg.id);
      setBrowserChecks([]);
      setServerChecks([]);
      if (blobUrl) URL.revokeObjectURL(blobUrl);
      setBlobUrl(null);
      setProgress({ received: 0, total: pkg.size_bytes });
    }
    setError(null);
    setPhase("downloading");
    abort.current = new AbortController();
    let bytes: Uint8Array<ArrayBuffer>;
    try {
      bytes = await dl.current.run((p) => setProgress({ received: p.received, total: p.total ?? pkg.size_bytes }), abort.current.signal);
    } catch (err) {
      const paused = err instanceof ApiError && err.status === 0 && err.message === "Download paused.";
      setPhase(paused ? "paused" : "error");
      if (!paused) setError(err instanceof Error ? err.message : "Download failed.");
      return;
    }
    await check(bytes);
  }

  async function check(bytes: Uint8Array<ArrayBuffer>) {
    setPhase("checking");
    try {
      const signed = await api.packageManifest(pkg.id);
      const manifest = JSON.parse(signed.manifest_json) as Manifest;
      const digest = await sha256Hex(bytes);
      const sig = await verifyEd25519(signed.public_key, signed.signature, signed.manifest_json);
      const keyId = (await sha256Hex(Uint8Array.from(signed.public_key.match(/../g)!.map((h) => parseInt(h, 16))))).slice(0, 16);
      const bound = manifest.package === pkg.code && manifest.exam.id === pkg.exam_id && manifest.centre.code === centreCode;
      setBrowserChecks([
        { name: "Complete download", ok: bytes.byteLength === manifest.size, detail: `${formatBytes(bytes.byteLength)} of ${formatBytes(manifest.size)}` },
        { name: "SHA-256 matches signed manifest", ok: digest === manifest.ciphertext_sha256, detail: `${digest.slice(0, 16)}…` },
        {
          name: "Ed25519 signature",
          ok: sig !== "invalid" && keyId === manifest.signing_key_id,
          detail: sig === "valid" ? `Valid · key ${keyId}` : sig === "unsupported" ? "This browser can't check Ed25519 — the server check applies" : "Signature does not verify",
        },
        { name: "Exam ID and centre ID", ok: bound, detail: bound ? `${manifest.exam.code} · ${manifest.centre.code}` : "Manifest is for another exam, centre or package" },
      ]);
      // Always report to the server, so a failure is recorded and shown to the Exam Controller.
      const result = await api.verifyPackage(pkg.id, { ciphertext_sha256: digest, size: bytes.byteLength, client_signature: sig });
      setServerChecks(result.checks.slice(2));
      if (result.ok) setBlobUrl(URL.createObjectURL(new Blob([bytes], { type: "application/octet-stream" })));
      setPhase("done");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Verification failed.");
      setPhase("error");
      onChanged();
    }
  }

  const pct = progress.total ? Math.min(100, Math.round((progress.received / progress.total) * 100)) : 0;
  const busy = phase === "downloading" || phase === "checking";
  const verified = pkg.status === "verified";
  const showProgress = phase !== "idle";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        {phase === "idle" && (
          <Button onClick={() => void start(true)}>
            <Download /> {verified ? "Download and verify again" : pkg.downloaded_at ? "Download again and verify" : "Download and verify"}
          </Button>
        )}
        {phase === "downloading" && (
          <Button variant="outline" onClick={() => abort.current?.abort()}>
            <Pause /> Pause
          </Button>
        )}
        {(phase === "paused" || (phase === "error" && progress.received > 0 && progress.received < progress.total)) && (
          <Button onClick={() => void start(false)}>
            <Play /> Resume from {formatBytes(progress.received)}
          </Button>
        )}
        {(phase === "done" || phase === "error") && (
          <Button variant="ghost" onClick={() => void start(true)}>
            <RotateCcw /> Start over
          </Button>
        )}
        {blobUrl && (
          <Button variant="outline" nativeButton={false} render={<a href={blobUrl} download={`${pkg.code}.kvpkg`} />}>
            <Lock /> Save sealed copy
          </Button>
        )}
      </div>

      {showProgress && (
        <div className="flex flex-col gap-1.5" aria-live="polite">
          <div className="flex items-center justify-between text-xs text-muted-foreground">
            <span>
              {phase === "checking" ? "Verifying…" : phase === "paused" ? "Paused" : phase === "downloading" ? "Downloading sealed package…" : "Downloaded"}
            </span>
            <span className="tabular-nums">
              {formatBytes(progress.received)} / {formatBytes(progress.total)} · {pct}%
            </span>
          </div>
          <div className="h-1.5 overflow-hidden rounded-full bg-white/[0.06]" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}
            aria-label="Download progress">
            <div className={cn("h-full rounded-full transition-[width] duration-200", phase === "error" ? "bg-danger" : "bg-primary")} style={{ width: `${pct}%` }} />
          </div>
        </div>
      )}

      {error && <p className="rounded-lg bg-danger/10 px-3 py-2 text-[13px] text-danger ring-1 ring-danger/25">{error}</p>}

      {(browserChecks.length > 0 || busy) && (
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <p className="mb-1 text-xs font-medium tracking-wide text-subtle uppercase">Checked in this browser</p>
            <ul>
              {browserChecks.length
                ? browserChecks.map((c) => <CheckRow key={c.name} check={c} />)
                : ["Complete download", "SHA-256 matches signed manifest", "Ed25519 signature", "Exam ID and centre ID"].map((n) => <CheckRow key={n} pending={n} />)}
            </ul>
          </div>
          <div>
            <p className="mb-1 text-xs font-medium tracking-wide text-subtle uppercase">Confirmed by KAVACH</p>
            <ul>
              {serverChecks.length ? (
                serverChecks.map((c) => <CheckRow key={c.name} check={c} />)
              ) : (
                <li className="flex items-center gap-2 py-1.5 text-[13px] text-muted-foreground">
                  {phase === "checking" ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <Circle className="size-4 text-subtle" aria-hidden />}
                  Server re-checks the file, signature, binding, approval and sealed content
                </li>
              )}
            </ul>
          </div>
        </div>
      )}
    </div>
  );
}

export function CentrePackageCard({ pkg, centreCode, onChanged }: { pkg: CentrePackageInfo; centreCode: string; onChanged: () => void }) {
  const offline = pkg.mode === "offline";
  return (
    <article className="flex flex-col gap-5 rounded-xl bg-card p-5 ring-1 ring-border">
      <header className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="font-mono text-xs text-subtle">{pkg.exam_code} · {pkg.code}</p>
          <h3 className="mt-1 text-base font-semibold text-foreground">{pkg.exam_name}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">Exam {formatDate(pkg.exam_date)}, {formatTime(pkg.exam_date)}</p>
        </div>
        <PackageStatusBadge status={pkg.status} className="self-start" />
      </header>

      <div className="grid grid-cols-1 gap-5 lg:grid-cols-[1fr_1.2fr]">
        <div className="flex min-w-0 flex-col gap-3">
          <Facts
            items={[
              ["Paper ID", <span key="p" className="font-mono">{pkg.variant_code}</span>],
              ["Approval", <span key="r" className="font-mono">{pkg.round_code}</span>],
              ["Size", formatBytes(pkg.size_bytes)],
              ["Attempt", String(pkg.attempt)],
              ["Signing key", <span key="k" className="font-mono">{pkg.signing_key_id}</span>],
            ]}
          />
          <HashDisplay label="Package SHA-256" value={pkg.ciphertext_sha256} />
          <p className="flex items-start gap-2 text-xs text-muted-foreground">
            <Lock className="mt-0.5 size-3.5 shrink-0 text-subtle" aria-hidden />
            Sealed with AES-256-GCM. No decryption key is issued to centres in this phase, and the package never contains the answer key.
          </p>
        </div>

        <div className="flex min-w-0 flex-col gap-3">
          {offline ? (
            <div className="flex flex-col gap-2 rounded-lg bg-white/[0.02] p-4 ring-1 ring-border">
              <p className="flex items-center gap-2 text-sm font-medium text-foreground"><Truck className="size-4 text-subtle" aria-hidden /> Offline delivery</p>
              {pkg.status === "transferred" && pkg.transferred_at ? (
                <p className="text-[13px] text-muted-foreground">
                  Physical transfer recorded {formatDate(pkg.transferred_at)}, {formatTime(pkg.transferred_at)} by {pkg.transferred_by} ·{" "}
                  {MEDIUM_LABEL[pkg.transfer_medium] ?? pkg.transfer_medium} · {pkg.transfer_reference}
                </p>
              ) : (
                <p className="text-[13px] text-muted-foreground">
                  This centre has no network download. The Exam Controller sends the sealed package physically and records the transfer here.
                </p>
              )}
              <p className="text-xs text-subtle">Checking and opening the package at the centre arrives with the Offline Vault.</p>
            </div>
          ) : (
            <>
              {pkg.status === "verified" && pkg.verified_at && (
                <p className="flex items-center gap-2 rounded-lg bg-success/10 px-3 py-2 text-[13px] text-success ring-1 ring-success/20">
                  <ShieldCheck className="size-4" aria-hidden /> Verified {formatDate(pkg.verified_at)}, {formatTime(pkg.verified_at)} by {pkg.verified_by}
                </p>
              )}
              {pkg.status === "failed" && (
                <p className="rounded-lg bg-danger/10 px-3 py-2 text-[13px] text-danger ring-1 ring-danger/25">
                  Last verification failed: {pkg.failure_reason || "unknown"}. Download again; if it keeps failing, the Exam Controller will reissue the package.
                </p>
              )}
              <OnlineFlow pkg={pkg} centreCode={centreCode} onChanged={onChanged} />
            </>
          )}
        </div>
      </div>
    </article>
  );
}
