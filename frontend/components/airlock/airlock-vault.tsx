"use client";

import {
  AlertTriangle,
  ArrowLeft,
  CloudOff,
  Download,
  FileInput,
  FileKey2,
  Fingerprint,
  HardDrive,
  KeyRound,
  Loader2,
  LockKeyhole,
  LogIn,
  LogOut,
  PackageCheck,
  RefreshCcw,
  ShieldAlert,
  ShieldCheck,
  Unlock,
  UserPlus,
  Users,
  Wifi,
} from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";

import { useAuth } from "@/components/kavach/auth";
import { EmptyState } from "@/components/kavach/empty-state";
import { HashDisplay } from "@/components/kavach/hash-display";
import { KavachMark } from "@/components/kavach/logo";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { cn } from "@/lib/utils";
import { ApiError } from "@/services/api";
import { formatBytes } from "@/services/package-download";
import * as vault from "@/services/airlock/vault";
import type { Check, Confirmation, ReleasedPaper, ServerState, VaultSnapshot } from "@/services/airlock/vault";

import { CheckList, CustodianPanel, EventLog, PaperView } from "./vault-parts";

type Server = { status: "checking" } | { status: "online"; state: ServerState } | { status: "signed-out" } | { status: "offline"; reason: string };
type Notice = { tone: "success" | "danger" | "info"; text: string } | null;

function errText(err: unknown): string {
  return err instanceof Error ? err.message : "Something went wrong.";
}

export function AirlockVault() {
  const { signOut } = useAuth();
  const [snap, setSnap] = useState<VaultSnapshot | null>(null);
  const [server, setServer] = useState<Server>({ status: "checking" });
  const [checks, setChecks] = useState<Check[] | null>(null);
  const [stagedChecks, setStagedChecks] = useState<Check[] | null>(null);
  const [chain, setChain] = useState<{ ok: boolean; detail: string } | null>(null);
  const [confirmations, setConfirmations] = useState<Partial<Record<"A" | "B", Confirmation>>>({});
  const [paper, setPaper] = useState<ReleasedPaper | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice>(null);
  const [passphrase, setPassphrase] = useState({ a: "", b: "" });
  const packageInput = useRef<HTMLInputElement>(null);
  const capsuleInput = useRef<HTMLInputElement>(null);

  const reload = useCallback(async () => {
    const s = await vault.loadVault();
    setSnap(s);
    setChain(await vault.verifyChain(s));
    if (s.provisioned) setChecks((await vault.checkCapsule(s.provisioned.doc, { packageInfo: s.packageInfo, forRelease: true })).checks);
    else setChecks(null);
    if (s.stagedCapsule) {
      setStagedChecks((await vault.checkCapsule(s.stagedCapsule.value, { packageInfo: s.stagedPackage?.value })).checks);
    } else setStagedChecks(null);
    return s;
  }, []);

  const connect = useCallback(async () => {
    setServer({ status: "checking" });
    try {
      const state = await vault.fetchState();
      setServer({ status: "online", state });
      try {
        await vault.syncFromState(state);
      } catch (err) {
        setNotice({ tone: "danger", text: errText(err) });
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) setServer({ status: "signed-out" });
      else if (err instanceof ApiError && (err.status === 403 || err.status === 409)) setServer({ status: "offline", reason: err.message });
      else setServer({ status: "offline", reason: "KAVACH server unreachable — the vault is working from local data." });
    }
    await reload();
  }, [reload]);

  useEffect(() => {
    let active = true;
    vault.loadVault().then(() => {
      if (active) void connect();
    });
    if ("serviceWorker" in navigator) {
      navigator.serviceWorker.register("/airlock-sw.js", { scope: "/airlock" }).catch(() => undefined);
    }
    return () => {
      active = false;
    };
  }, [connect]);

  async function act(name: string, fn: () => Promise<string | void>) {
    setBusy(name);
    setNotice(null);
    try {
      const msg = await fn();
      if (msg) setNotice({ tone: "success", text: msg });
    } catch (err) {
      setNotice({ tone: "danger", text: errText(err) });
    } finally {
      setBusy(null);
      await reload();
    }
  }

  const online = server.status === "online" ? server.state : null;
  const identity = snap?.identity;
  const capsule = snap?.capsule;
  const released = snap?.release && capsule && snap.release.capsule === capsule.capsule ? snap.release : undefined;
  const allChecksOk = !!checks && checks.every((c) => c.ok);
  const pending = snap?.events.filter((e) => !e.synced).length ?? 0;
  const wrongCentre = online && identity && identity.centreId !== online.centre_id;

  if (snap && !snap.supported) {
    return (
      <Shell server={server}>
        <EmptyState tone="danger" icon={ShieldAlert} title="This browser can't run the AIRLOCK vault"
          description="The vault needs IndexedDB and Web Crypto Ed25519 (a current Chrome, Edge or Firefox). Nothing was stored." className="bg-card" />
      </Shell>
    );
  }
  if (!snap) {
    return (
      <Shell server={server}>
        <div className="flex items-center gap-2 text-sm text-subtle"><Loader2 className="size-4 animate-spin" /> Opening the local vault…</div>
      </Shell>
    );
  }

  return (
    <Shell server={server} identity={identity} pending={pending}
      onSync={online && identity && !wrongCentre ? () => act("sync", async () => {
        const r = await vault.syncAudit();
        if (r.rejected.length) throw new Error(`The server rejected ${r.rejected.length} event(s): ${r.rejected[0].reason}`);
        return `Synchronised: ${r.accepted} new, ${r.duplicates} already on the server${r.revocations ? `, ${r.revocations} revocation(s) applied` : ""}.`;
      }) : undefined}
      syncing={busy === "sync"} onRetry={connect}
      onSignOut={online ? async () => { await signOut(); await connect(); } : undefined}>
      {notice && (
        <div role={notice.tone === "danger" ? "alert" : "status"} className={cn("rounded-lg px-4 py-3 text-sm ring-1",
          notice.tone === "danger" ? "bg-danger/10 text-danger ring-danger/30" : notice.tone === "success" ? "bg-success/10 text-success ring-success/30" : "bg-card ring-border")}>
          {notice.text}
        </div>
      )}
      {wrongCentre && (
        <EmptyState tone="danger" icon={ShieldAlert} title="This vault belongs to another centre"
          description={`This browser's vault is bound to ${identity!.centreCode}; you are signed in for ${online!.centre_code}. Nothing will be shared between them.`} className="bg-card" />
      )}

      {!identity ? (
        <SectionCard title="Register this computer as the centre's AIRLOCK vault" description="Done once, online, ahead of exam day.">
          {online ? (
            <div className="space-y-4 text-sm text-muted-foreground">
              <p>
                KAVACH creates a <strong className="text-foreground">non-extractable Ed25519 device key</strong> in this browser and registers only its
                public half for <strong className="text-foreground">{online.centre_code} · {online.centre_name}</strong>. The vault pins the KAVACH
                signing key now, so later it can verify capsules with no internet.
              </p>
              {online.device && (
                <p className="flex items-start gap-2 rounded-lg bg-warning/10 p-3 text-warning ring-1 ring-warning/30">
                  <AlertTriangle className="mt-0.5 size-4 shrink-0" />
                  Another vault ({online.device.key_id}) is registered for this centre. Registering here replaces it: its custodian enrolments and any
                  active capsule are revoked.
                </p>
              )}
              <Button onClick={() => act("register", async () => { await vault.registerVault(online); return "Vault registered. Now enrol custodian A and custodian B."; })}
                disabled={busy !== null}>
                {busy === "register" ? <Loader2 className="animate-spin" /> : <HardDrive />} Register vault for {online.centre_code}
              </Button>
            </div>
          ) : (
            <SignInHint server={server} />
          )}
        </SectionCard>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
            <Tile icon={PackageCheck} label="Encrypted package" ok={!!snap.packageInfo}
              value={snap.packageInfo ? `Sealed · ${formatBytes(snap.packageInfo.size)}` : snap.stagedPackage ? "Received, not accepted" : "Not provisioned"} />
            <Tile icon={FileKey2} label="Authorization capsule" ok={allChecksOk || (!!capsule && !!checks?.find((c) => c.key === "signature")?.ok)}
              value={capsule ? capsule.capsule : snap.stagedCapsule ? "Received, not accepted" : "Not provisioned"} />
            <Tile icon={Users} label="Custodians" ok={!!snap.custodians.A && !!snap.custodians.B}
              value={`${Number(!!snap.custodians.A) + Number(!!snap.custodians.B)} of 2 enrolled`} />
            <Tile icon={released ? Unlock : LockKeyhole} label="Release" ok={!!released}
              value={released ? `Released ${new Date(released.at).toLocaleTimeString()}` : allChecksOk ? "Ready — needs A + B" : "Locked"} />
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <SectionCard title="Provisioning — two separate channels"
              description="The sealed package and the authorization capsule arrive separately; neither opens the paper alone.">
              <div className="space-y-4">
                <Channel n={1} title="Encrypted package (.kvpkg)"
                  status={snap.packageInfo ? `Accepted · ${snap.packageInfo.channel === "file" ? "file transfer" : "advance download"}` : snap.stagedPackage ? `Received by ${snap.stagedPackage.channel === "file" ? "file" : "download"} · awaiting capsule` : "Not received"}
                  hash={snap.packageInfo?.sha256 ?? snap.stagedPackage?.value.sha256}>
                  <Button size="sm" variant="outline" disabled={!online?.package || busy !== null || !!wrongCentre}
                    onClick={() => act("pkg", async () => { await vault.downloadPackage(online!.package!.id); return "Package downloaded (still encrypted). It is accepted only when it matches a valid capsule."; })}>
                    {busy === "pkg" ? <Loader2 className="animate-spin" /> : <Download />} Download now
                  </Button>
                  <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => packageInput.current?.click()}>
                    <FileInput /> Import file
                  </Button>
                  <input ref={packageInput} type="file" accept=".kvpkg,application/octet-stream" className="hidden" onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) void act("pkg", async () => { await vault.stagePackage(new Uint8Array(await f.arrayBuffer()) as Uint8Array<ArrayBuffer>, "file"); return `Imported ${f.name} (still encrypted).`; });
                  }} />
                </Channel>
                <Channel n={2} title="Authorization capsule (.kvtac)"
                  status={capsule ? `Accepted · ${snap.provisioned!.channel === "file" ? "file transfer" : "advance download"}` : snap.stagedCapsule ? `Received by ${snap.stagedCapsule.channel} · signature valid` : online?.capsule_summary?.status === "active" ? "Issued — not yet received" : "Not issued yet"}>
                  <Button size="sm" variant="outline" disabled={!online?.capsule || busy !== null || !!wrongCentre}
                    onClick={() => act("cap", async () => { await vault.downloadCapsule(); return "Capsule received and its signature verified."; })}>
                    {busy === "cap" ? <Loader2 className="animate-spin" /> : <Download />} Download now
                  </Button>
                  <Button size="sm" variant="outline" disabled={busy !== null} onClick={() => capsuleInput.current?.click()}>
                    <FileInput /> Import file
                  </Button>
                  <input ref={capsuleInput} type="file" accept=".kvtac,.json,application/json" className="hidden" onChange={(e) => {
                    const f = e.target.files?.[0];
                    e.target.value = "";
                    if (f) void act("cap", async () => {
                      const kind = await vault.importAuthorizationFile(await f.text());
                      return kind === "capsule" ? `Imported capsule ${f.name}; signature valid.` : "Revocation notices imported.";
                    });
                  }} />
                </Channel>
                {snap.stagedCapsule && stagedChecks && (
                  <div className="rounded-lg bg-background/40 p-4 ring-1 ring-border">
                    <p className="mb-3 text-xs font-medium uppercase tracking-wide text-subtle">Checks before accepting</p>
                    <CheckList checks={stagedChecks} empty="" />
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2">
                  <Button disabled={!snap.stagedCapsule || !snap.stagedPackage || busy !== null}
                    onClick={() => act("provision", async () => { const r = await vault.provision(); return `Provisioned. Signed receipt #${r.seq} (${r.hash.slice(0, 12)}…) — it reaches KAVACH at the next sync.`; })}>
                    {busy === "provision" ? <Loader2 className="animate-spin" /> : <ShieldCheck />} Verify and accept
                  </Button>
                  {snap.provisioned && (
                    <Button variant="outline" onClick={() => act("receipt", async () => saveText(await vault.receiptFile(), `receipt-${identity.centreCode}.json`))}>
                      <Download /> Provisioning receipt
                    </Button>
                  )}
                </div>
                {snap.provisioned && (
                  <p className="text-xs text-subtle">
                    Receipt #{snap.provisioned.receiptSeq} · <HashDisplay value={snap.provisioned.receiptHash} head={10} tail={6} /> · accepted {new Date(snap.provisioned.at).toLocaleString()}
                  </p>
                )}
              </div>
            </SectionCard>

            <SectionCard title="Custodians" description="Two different operators of this centre, each enrolled while signed in as themselves.">
              <div className="space-y-3">
                {(["A", "B"] as const).map((slot) => {
                  const k = snap.custodians[slot];
                  return (
                    <div key={slot} className="flex items-center justify-between gap-3 rounded-lg bg-background/40 p-3 ring-1 ring-border">
                      <div className="min-w-0">
                        <p className="text-xs font-medium uppercase tracking-wide text-subtle">Custodian {slot}</p>
                        <p className="truncate text-sm text-foreground">{k ? `${k.name} (${k.user})` : "Not enrolled on this vault"}</p>
                        {k && <p className="font-mono text-xs text-subtle">P-256 key {k.keyId} · wrapped under passphrase</p>}
                      </div>
                      {k ? <StatusBadge tone="success" icon={<KeyRound />}>Enrolled</StatusBadge> : <StatusBadge tone="warning">Missing</StatusBadge>}
                    </div>
                  );
                })}
                {online && !wrongCentre && !capsule && (
                  <form className="space-y-3 rounded-lg p-3 ring-1 ring-border" onSubmit={(e) => {
                    e.preventDefault();
                    if (passphrase.a !== passphrase.b) return setNotice({ tone: "danger", text: "The passphrases don't match." });
                    void act("enrol", async () => {
                      const slot = await vault.enrolCustodian(online, passphrase.a);
                      setPassphrase({ a: "", b: "" });
                      await connect();
                      return `${online.me} enrolled as custodian ${slot}. ${slot === "A" ? "Sign out and let the second operator sign in to enrol as B." : "Both custodians are enrolled — the controller can now issue the capsule."}`;
                    });
                  }}>
                    <p className="text-sm text-foreground">
                      Signed in as <span className="font-mono">{online.me}</span>{online.my_slot ? ` (currently custodian ${online.my_slot} — enrolling again replaces your key)` : ""}
                    </p>
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <Input type="password" autoComplete="new-password" placeholder="New passphrase (10+ characters)" value={passphrase.a}
                        onChange={(e) => setPassphrase((p) => ({ ...p, a: e.target.value }))} aria-label="New custodian passphrase" />
                      <Input type="password" autoComplete="new-password" placeholder="Repeat passphrase" value={passphrase.b}
                        onChange={(e) => setPassphrase((p) => ({ ...p, b: e.target.value }))} aria-label="Repeat custodian passphrase" />
                    </div>
                    <p className="text-xs text-subtle">The private key is made here and stored only encrypted under this passphrase. KAVACH never receives it or the passphrase; a forgotten passphrase can&apos;t be recovered — enrol again before the capsule is issued.</p>
                    <Button type="submit" size="sm" disabled={busy !== null || passphrase.a.length < 10}>
                      {busy === "enrol" ? <Loader2 className="animate-spin" /> : <UserPlus />} Enrol {online.me} as custodian
                    </Button>
                  </form>
                )}
                {!online && !capsule && <SignInHint server={server} compact />}
              </div>
            </SectionCard>
          </div>

          {capsule && (
            <div className="grid grid-cols-1 gap-6 xl:grid-cols-5">
              <SectionCard className="xl:col-span-3" title="Authorization checks (offline)"
                description="Re-run from local data on every open — no internet needed."
                action={<Button size="sm" variant="ghost" onClick={() => act("recheck", async () => "Checks re-run.")}><RefreshCcw /> Re-check</Button>}>
                <CheckList checks={checks} empty="" />
              </SectionCard>
              <SectionCard className="xl:col-span-2" title="Bound to" description={`Capsule ${capsule.capsule}`}>
                <dl className="space-y-2.5 text-sm">
                  <Row label="Exam">{capsule.exam.code} · {capsule.exam.name}</Row>
                  <Row label="Exam start">{new Date(capsule.exam.date).toLocaleString()}</Row>
                  <Row label="Centre">{capsule.centre.code} · {capsule.centre.name}</Row>
                  <Row label="Paper">{capsule.paper.code} · variant {capsule.paper.variant}</Row>
                  <Row label="Paper hash"><HashDisplay value={capsule.paper.sha256} /></Row>
                  <Row label="Package hash"><HashDisplay value={capsule.package.ciphertext_sha256} /></Row>
                  <Row label="Approval round">{capsule.approval.round} · <HashDisplay value={capsule.approval.package_sha256} head={8} tail={6} /></Row>
                  <Row label="Trustees">{capsule.approval.evidence.map((e) => e.trustee).join(", ")}</Row>
                  <Row label="Release window">{new Date(capsule.policy.not_before).toLocaleString()} – {new Date(capsule.policy.not_after).toLocaleTimeString()}</Row>
                  <Row label="Policy">One release · dual custody · signed-time clock check</Row>
                </dl>
              </SectionCard>
            </div>
          )}

          {capsule && (
            <SectionCard title={released ? "Released under dual custody" : "Dual-custody release"}
              description={released
                ? `Released ${new Date(released.at).toLocaleString()} by ${released.custodianA} (A) and ${released.custodianB} (B). It can't be released again; re-opening needs both custodians and is logged.`
                : "Neither custodian alone can open the paper: each passphrase unlocks only one half of the package key."}>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {(["A", "B"] as const).map((slot) => (
                  <CustodianPanel key={slot} slot={slot} custodian={snap.custodians[slot]} confirmed={confirmations[slot]}
                    disabled={busy !== null || !!paper}
                    onConfirm={async (pw, attested) => {
                      try {
                        const conf = await vault.confirmCustodian(slot, pw, attested);
                        setConfirmations((c) => ({ ...c, [slot]: conf }));
                      } finally {
                        await reload();
                      }
                    }} />
                ))}
              </div>
              <div className="mt-4 flex flex-wrap items-center gap-3">
                <Button disabled={!confirmations.A || !confirmations.B || busy !== null || !!paper}
                  onClick={() => act("release", async () => {
                    const r = await vault.releasePaper(confirmations.A, confirmations.B);
                    setConfirmations({});
                    setPaper(r.paper);
                    return r.reopened ? "Paper re-opened under dual custody (logged)." : "Paper released under dual custody. Recorded once; it can't be released again.";
                  })}>
                  {busy === "release" ? <Loader2 className="animate-spin" /> : <Unlock />} {released ? "Re-open paper (A + B)" : "Release paper"}
                </Button>
                {(confirmations.A || confirmations.B) && !paper && (
                  <Button variant="ghost" onClick={() => { confirmations.A?.share.fill(0); confirmations.B?.share.fill(0); setConfirmations({}); }}>
                    Cancel confirmations
                  </Button>
                )}
                <p className="text-xs text-subtle">There is no override code: if any check fails, the paper stays sealed.</p>
              </div>
            </SectionCard>
          )}

          {paper && <PaperView paper={paper} onClose={() => setPaper(null)} />}

          <SectionCard title="Local audit chain"
            description="Each event is signed by this vault's device key and linked to the previous one; synchronised once, after reconnection."
            action={chain && <StatusBadge tone={chain.ok ? "success" : "danger"} icon={chain.ok ? <Fingerprint /> : <ShieldAlert />}>{chain.ok ? "Chain intact" : "Chain broken"}</StatusBadge>}>
            <p className="mb-3 text-xs text-subtle">
              {chain?.detail} · {pending} waiting to sync{snap.lastSync ? ` · last sync ${new Date(snap.lastSync.at).toLocaleString()} (server has #${snap.lastSync.serverSeq})` : " · never synchronised"}
            </p>
            <EventLog events={snap.events} />
          </SectionCard>
        </>
      )}

      <SectionCard title="Limits of this prototype" description="Read before relying on it.">
        <ul className="list-disc space-y-1.5 pl-5 text-xs text-muted-foreground">
          <li>Everything here lives in this browser profile. Someone with the computer and the profile can copy the sealed package and the passphrase-wrapped custodian keys and try to guess the passphrases offline; clearing site data erases the vault and the one-time release record. Production should keep keys and the release counter in hardware (TPM, HSM or smart cards for each custodian).</li>
          <li>The vault trusts the KAVACH signing key it pinned at registration (trust on first use). The backend that built the package can also open it.</li>
          <li>Time: the vault refuses a clock behind the last signed KAVACH time or wound back, and each custodian confirms the start on an independent clock — but a disconnected browser can&apos;t prove the true time. Releases outside the window are flagged when the audit syncs.</li>
          <li>Emergency revocation can&apos;t reach a disconnected centre: it applies only at the next synchronisation or when a signed revocation file is carried in.</li>
        </ul>
      </SectionCard>
    </Shell>
  );
}

function saveText(text: string, name: string): string {
  const url = URL.createObjectURL(new Blob([text], { type: "application/json" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
  return `Saved ${name}.`;
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid grid-cols-[7.5rem_1fr] gap-2">
      <dt className="text-xs text-subtle">{label}</dt>
      <dd className="min-w-0 break-words text-foreground">{children}</dd>
    </div>
  );
}

function Tile({ icon: Icon, label, value, ok }: { icon: typeof PackageCheck; label: string; value: string; ok: boolean }) {
  return (
    <div className="rounded-xl bg-card p-4 ring-1 ring-border">
      <div className="flex items-center justify-between">
        <span className="text-xs text-subtle">{label}</span>
        <Icon className={cn("size-4", ok ? "text-success" : "text-subtle")} aria-hidden />
      </div>
      <p className="mt-2 truncate text-sm font-medium text-foreground">{value}</p>
    </div>
  );
}

function Channel({ n, title, status, hash, children }: { n: number; title: string; status: string; hash?: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg bg-background/40 p-4 ring-1 ring-border">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wide text-subtle">Channel {n}</p>
          <p className="text-sm font-medium text-foreground">{title}</p>
          <p className="text-xs text-subtle">{status}</p>
          {hash && <div className="mt-1 text-xs"><HashDisplay value={hash} label="SHA-256" /></div>}
        </div>
        <div className="flex flex-wrap gap-2">{children}</div>
      </div>
    </div>
  );
}

function SignInHint({ server, compact }: { server: Server; compact?: boolean }) {
  if (server.status === "checking") return <p className="text-sm text-subtle">Checking the connection…</p>;
  if (server.status === "signed-out") {
    return (
      <div className={cn("flex flex-wrap items-center gap-3", !compact && "text-sm text-muted-foreground")}>
        {!compact && <p>Sign in as an operator of this offline centre to register the vault or enrol as a custodian.</p>}
        <Button size="sm" nativeButton={false} render={<Link href="/login?next=/airlock" />}><LogIn /> Sign in</Button>
      </div>
    );
  }
  return (
    <p className="flex items-start gap-2 text-sm text-muted-foreground">
      <CloudOff className="mt-0.5 size-4 shrink-0" />
      {server.status === "offline" ? server.reason : ""} Setup steps need the server; everything after provisioning works offline.
    </p>
  );
}

function Shell({ children, server, identity, pending, onSync, syncing, onRetry, onSignOut }: {
  children: React.ReactNode;
  server: Server;
  identity?: VaultSnapshot["identity"];
  pending?: number;
  onSync?: () => void;
  syncing?: boolean;
  onRetry?: () => void;
  onSignOut?: () => void;
}) {
  return (
    <div className="kv-canvas min-h-dvh">
      <header className="sticky top-0 z-10 border-b border-border bg-background/85 backdrop-blur">
        <div className="mx-auto flex w-full max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3 md:px-8">
          <div className="flex min-w-0 items-center gap-3">
            <KavachMark className="size-7 shrink-0" />
            <div className="min-w-0">
              <p className="text-sm font-semibold tracking-tight text-foreground">KAVACH AIRLOCK</p>
              <p className="truncate text-xs text-subtle">
                {identity ? `${identity.centreCode} · ${identity.centreName}, ${identity.centreCity} · vault ${identity.deviceKeyId}` : "Offline examination vault"}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {server.status === "online" ? (
              <StatusBadge tone="success" icon={<Wifi />}>Online · {server.state.me}</StatusBadge>
            ) : server.status === "checking" ? (
              <StatusBadge tone="neutral" icon={<Loader2 className="animate-spin" />}>Checking</StatusBadge>
            ) : server.status === "signed-out" ? (
              <StatusBadge tone="warning" icon={<LogIn />}>Server reachable · signed out</StatusBadge>
            ) : (
              <StatusBadge tone="info" icon={<CloudOff />}>Offline · local vault</StatusBadge>
            )}
            {onSync && (
              <Button size="sm" variant="outline" onClick={onSync} disabled={syncing}>
                {syncing ? <Loader2 className="animate-spin" /> : <RefreshCcw />} Sync audit{pending ? ` (${pending})` : ""}
              </Button>
            )}
            {server.status !== "online" && onRetry && (
              <Button size="sm" variant="ghost" onClick={onRetry}><RefreshCcw /> Reconnect</Button>
            )}
            {server.status === "online" && (
              <Button size="sm" variant="ghost" nativeButton={false} render={<Link href="/centre" />}><ArrowLeft /> Centre Desk</Button>
            )}
            {onSignOut && <Button size="sm" variant="ghost" onClick={onSignOut}><LogOut /> Sign out</Button>}
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-7xl space-y-6 px-4 py-8 md:px-8">{children}</main>
    </div>
  );
}
