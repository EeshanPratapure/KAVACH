/**
 * KAVACH AIRLOCK vault — the offline side of Phase 8.
 *
 * Every check here runs without the network, using only what the vault already holds: the trust anchors
 * pinned at registration, the signed capsule, the sealed package and the custodians' passphrases.
 * The server is used only ahead of time (registration, enrolment, the two downloads) and afterwards
 * (audit synchronisation, revocations, signed time). The same rules are modelled in
 * backend/tests/airlock_vault.py and covered by backend/tests/test_airlock.py.
 */

import { apiFetch, API_BASE_URL, ApiError } from "@/services/api";

import * as c from "./crypto";
import { events, kv, wipeVault, type StoredEvent } from "./store";

// ---------- server shapes ----------

export interface SignedTime { time_json: string; signature: string }
export interface TrusteeAnchor { code: string; name: string; public_key: string; key_id: string }
export interface TrustBundle {
  distribution_public_key: string;
  signing_key_id: string;
  trustees: TrusteeAnchor[];
  trustees_json: string;
  trustees_signature: string;
  time: SignedTime;
}
export interface CapsuleDoc { capsule_id: number; code: string; manifest_json: string; signature: string; signing_key_id: string }
export interface RevocationDoc { notice_json: string; signature: string }
export interface CustodianInfo { slot: "A" | "B"; username: string; name: string; key_id: string; public_key: string; device_key_id: string; created_at: string }
export interface ServerState {
  centre_id: number;
  centre_code: string;
  centre_name: string;
  centre_city: string;
  me: string;
  my_slot: "A" | "B" | null;
  device: { key_id: string; public_key: string; registered_by: string; registered_at: string; last_seq: number; last_hash: string; last_sync_at: string | null } | null;
  custodians: CustodianInfo[];
  package: { id: number; code: string; exam_code: string; exam_name: string; status: string; size_bytes: number; ciphertext_sha256: string } | null;
  capsule: CapsuleDoc | null;
  capsule_summary: { code: string; status: string; revoke_reason: string; released_at: string | null } | null;
  revocations: RevocationDoc[];
  trust: TrustBundle;
}
interface SyncResult {
  accepted: string[];
  duplicates: string[];
  rejected: { id: string; reason: string }[];
  server_seq: number;
  server_hash: string;
  revocations: RevocationDoc[];
  time: SignedTime;
}

// ---------- capsule manifest ----------

export interface Evidence { trustee: string; name: string; public_key: string; key_id: string; payload: string; signature: string }
export interface CapsuleCustodian extends c.WrappedShare { user: string; name: string; public_key: string }
export interface Capsule {
  type: string;
  capsule: string;
  issued_at: string;
  exam: { id: number; code: string; name: string; date: string; duration_minutes: number };
  centre: { id: number; code: string; name: string; mode: string };
  paper: { code: string; sha256: string; variant: string };
  package: { id: number; code: string; ciphertext_sha256: string; content_sha256: string; size: number; binding: string; layout: string; cipher: string };
  approval: { round: string; round_id: number; package_sha256: string; required: number; total_trustees: number; evidence: Evidence[] };
  policy: { not_before: string; not_after: string; max_releases: number; dual_custody: boolean; clock: string; revocation: string };
  custody: { scheme: string; custodians: CapsuleCustodian[] };
  signing_key_id: string;
}

// ---------- local records ----------

export interface Identity { centreId: number; centreCode: string; centreName: string; centreCity: string; deviceKeyId: string; devicePublicKey: string; registeredAt: string }
export interface Trust { distributionPublicKey: string; signingKeyId: string; trustees: TrusteeAnchor[]; pinnedAt: string; refreshedAt: string }
export interface Clock { floor: string | null; highWater: string | null }
export interface LocalCustodian extends c.WrappedCustodianKey { slot: "A" | "B"; user: string; name: string; enrolledAt: string }
export interface Staged<T> { value: T; channel: "download" | "file"; at: string }
export interface Provisioned { doc: CapsuleDoc; channel: "download" | "file"; packageChannel: "download" | "file"; at: string; receiptHash: string; receiptSeq: number }
export interface ReleaseRecord { capsule: string; at: string; custodianA: string; custodianB: string; contentSha256: string; opened: number }
export interface Revoked { capsule: string; reason: string; revokedAt: string; appliedAt: string }

export interface VaultSnapshot {
  supported: boolean;
  identity?: Identity;
  trust?: Trust;
  clock: Clock;
  custodians: Partial<Record<"A" | "B", LocalCustodian>>;
  stagedCapsule?: Staged<CapsuleDoc>;
  stagedPackage?: Staged<{ size: number; sha256: string }>;
  provisioned?: Provisioned;
  capsule?: Capsule;
  packageInfo?: { size: number; sha256: string; channel: string };
  revoked: Revoked[];
  release?: ReleaseRecord;
  events: StoredEvent[];
  lastSync?: { at: string; serverSeq: number };
}

export interface Check { key: string; label: string; ok: boolean; detail: string }

const GENESIS = "0".repeat(64);
const CLOCK_TOLERANCE_MS = 2 * 60_000;

export class Refused extends Error {}

function nowIso(): string {
  return new Date().toISOString();
}

// ---------- reading the vault ----------

export async function loadVault(): Promise<VaultSnapshot> {
  const supported = typeof indexedDB !== "undefined" && (await c.ed25519Supported());
  if (!supported) return { supported, clock: { floor: null, highWater: null }, custodians: {}, revoked: [], events: [] };
  const [identity, trust, clock, custodians, stagedCapsule, stagedPackage, provisioned, packageInfo, revoked, release, lastSync, all] = await Promise.all([
    kv.get<Identity>("identity"), kv.get<Trust>("trust"), kv.get<Clock>("clock"), kv.get<VaultSnapshot["custodians"]>("custodians"),
    kv.get<Staged<CapsuleDoc>>("stagedCapsule"), kv.get<Staged<{ size: number; sha256: string }>>("stagedPackageInfo"),
    kv.get<Provisioned>("provisioned"), kv.get<{ size: number; sha256: string; channel: string }>("packageInfo"),
    kv.get<Revoked[]>("revoked"), kv.get<ReleaseRecord>("release"), kv.get<{ at: string; serverSeq: number }>("lastSync"), events.all(),
  ]);
  return {
    supported, identity, trust, clock: clock ?? { floor: null, highWater: null }, custodians: custodians ?? {},
    stagedCapsule, stagedPackage, provisioned, capsule: provisioned ? (JSON.parse(provisioned.doc.manifest_json) as Capsule) : undefined,
    packageInfo, revoked: revoked ?? [], release, events: all.sort((a, b) => a.seq - b.seq), lastSync,
  };
}

// ---------- audit chain ----------

/** Append a signed, hash-chained event. It stays local until the next synchronisation. */
export async function logEvent(kind: string, data: Record<string, unknown>): Promise<StoredEvent> {
  const identity = await kv.get<Identity>("identity");
  const device = await kv.get<CryptoKeyPair>("deviceKey");
  if (!identity || !device) throw new Error("This vault is not registered.");
  const all = (await events.all()).sort((a, b) => a.seq - b.seq);
  const last = all[all.length - 1];
  const at = nowIso();
  const body = JSON.stringify({
    type: "KAVACH-AIRLOCK-EVENT", v: 1, id: crypto.randomUUID(), seq: (last?.seq ?? 0) + 1, prev_hash: last?.hash ?? GENESIS,
    device: identity.deviceKeyId, centre: identity.centreCode, kind, at, data,
  });
  const parsed = JSON.parse(body) as { id: string; seq: number };
  const ev: StoredEvent = { seq: parsed.seq, id: parsed.id, kind, at, body, signature: await c.signText(device.privateKey, body), hash: await c.sha256(body), synced: false };
  await events.put(ev);
  return ev;
}

/** Re-check the whole local chain: every hash link and every device signature. */
export async function verifyChain(snapshot: VaultSnapshot): Promise<{ ok: boolean; detail: string }> {
  if (!snapshot.identity) return { ok: true, detail: "No events yet" };
  let prev = GENESIS;
  for (const e of snapshot.events) {
    const body = JSON.parse(e.body) as { seq: number; prev_hash: string };
    if (body.seq !== e.seq || body.prev_hash !== prev || (await c.sha256(e.body)) !== e.hash) {
      return { ok: false, detail: `Chain broken at event ${e.seq}` };
    }
    if (!(await c.verifyText(snapshot.identity.devicePublicKey, e.body, e.signature))) {
      return { ok: false, detail: `Signature invalid at event ${e.seq}` };
    }
    prev = e.hash;
  }
  return { ok: true, detail: `${snapshot.events.length} events, all signed and linked` };
}

// ---------- trust and time ----------

async function acceptTime(trustKey: string, signed: SignedTime): Promise<void> {
  if (!(await c.verifyText(trustKey, signed.time_json, signed.signature))) throw new Refused("The signed KAVACH time does not verify.");
  const at = (JSON.parse(signed.time_json) as { at: string }).at;
  const clock = (await kv.get<Clock>("clock")) ?? { floor: null, highWater: null };
  if (!clock.floor || at > clock.floor) clock.floor = new Date(at).toISOString();
  await kv.set("clock", clock);
}

/** First contact pins the distribution key (trust on first use, at registration). Later refreshes must
 *  carry the same key, and trustee keys are only taken from the list it signed. */
async function refreshTrust(bundle: TrustBundle): Promise<void> {
  const current = await kv.get<Trust>("trust");
  if (current && current.distributionPublicKey !== bundle.distribution_public_key) {
    throw new Refused("The server's distribution key differs from the key pinned in this vault. Nothing was changed.");
  }
  const key = current?.distributionPublicKey ?? bundle.distribution_public_key;
  if (!(await c.verifyText(key, bundle.trustees_json, bundle.trustees_signature))) throw new Refused("The trustee key list is not signed by KAVACH.");
  const trustees = (JSON.parse(bundle.trustees_json) as { trustees: TrusteeAnchor[] }).trustees;
  await kv.set("trust", { distributionPublicKey: key, signingKeyId: bundle.signing_key_id, trustees, pinnedAt: current?.pinnedAt ?? nowIso(), refreshedAt: nowIso() } satisfies Trust);
  await acceptTime(key, bundle.time);
}

/** Note the device time as seen now; returns a clock problem, if any. */
async function observeClock(): Promise<string | null> {
  const clock = (await kv.get<Clock>("clock")) ?? { floor: null, highWater: null };
  const now = Date.now();
  if (clock.floor && now + CLOCK_TOLERANCE_MS < Date.parse(clock.floor)) {
    return `Device clock (${new Date(now).toISOString()}) is behind the last signed KAVACH time (${clock.floor}).`;
  }
  if (clock.highWater && now + CLOCK_TOLERANCE_MS < Date.parse(clock.highWater)) {
    return `Device clock was wound back: this vault already saw ${clock.highWater}.`;
  }
  if (!clock.highWater || now > Date.parse(clock.highWater)) {
    clock.highWater = new Date(now).toISOString();
    await kv.set("clock", clock);
  }
  return null;
}

// ---------- online setup (needs the server and a signed-in operator) ----------

export function fetchState(): Promise<ServerState> {
  return apiFetch<ServerState>("/api/airlock/centre/state");
}

export async function registerVault(state: ServerState): Promise<void> {
  const existing = await kv.get<Identity>("identity");
  if (existing && existing.centreId !== state.centre_id) {
    throw new Refused(`This browser's vault belongs to ${existing.centreCode}. It can't be used for ${state.centre_code}.`);
  }
  if (existing) throw new Refused("This vault is already registered.");
  const { pair, publicHex } = await c.newDeviceKey();
  const device = await apiFetch<{ key_id: string; registered_at: string }>("/api/airlock/centre/device", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ public_key: publicHex }),
  });
  await wipeVault(); // a fresh vault starts a fresh audit chain
  await kv.set("deviceKey", pair);
  await kv.set("identity", {
    centreId: state.centre_id, centreCode: state.centre_code, centreName: state.centre_name, centreCity: state.centre_city,
    deviceKeyId: device.key_id, devicePublicKey: publicHex, registeredAt: device.registered_at,
  } satisfies Identity);
  await refreshTrust(state.trust);
  await logEvent("vault_registered", { by: state.me, device_key_id: device.key_id });
}

/** Called whenever the server is reachable: refresh trust, take revocations and check the binding. */
export async function syncFromState(state: ServerState): Promise<void> {
  const identity = await kv.get<Identity>("identity");
  if (!identity) return;
  if (identity.centreId !== state.centre_id) throw new Refused(`This vault belongs to ${identity.centreCode}, not ${state.centre_code}.`);
  await refreshTrust(state.trust);
  await applyRevocations(state.revocations);
}

export async function enrolCustodian(state: ServerState, passphrase: string): Promise<"A" | "B"> {
  const identity = await kv.get<Identity>("identity");
  if (!identity || identity.centreId !== state.centre_id) throw new Refused("Register this vault for your centre first.");
  if (passphrase.length < 10) throw new Refused("Use a passphrase of at least 10 characters.");
  const wrapped = await c.newCustodianKey(passphrase, identity.centreCode);
  const res = await apiFetch<CustodianInfo>("/api/airlock/centre/custodians", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ public_key: wrapped.publicKey, device_key_id: identity.deviceKeyId }),
  });
  const custodians = (await kv.get<VaultSnapshot["custodians"]>("custodians")) ?? {};
  custodians[res.slot] = { ...wrapped, slot: res.slot, user: res.username, name: res.name, enrolledAt: res.created_at };
  await kv.set("custodians", custodians);
  await logEvent("custodian_enrolled", { slot: res.slot, custodian: res.username, custodian_key_id: res.key_id });
  return res.slot;
}

// ---------- the two provisioning channels ----------

export async function downloadPackage(packageId: number): Promise<void> {
  const res = await fetch(`${API_BASE_URL}/api/airlock/centre/packages/${packageId}/file`, { credentials: "include" });
  if (!res.ok) throw new ApiError(`Package download failed (${res.status}).`, res.status);
  await stagePackage(new Uint8Array(await res.arrayBuffer()) as c.Bytes, "download");
}

export async function stagePackage(blob: c.Bytes, channel: "download" | "file"): Promise<void> {
  if (!c.hasPackageMagic(blob)) {
    await logEvent("provisioning_rejected", { reason: "Not a KAVACH package file", channel });
    throw new Refused("This is not a KAVACH sealed package (.kvpkg).");
  }
  const sha256 = await c.sha256(blob);
  await kv.set("stagedPackage", blob.buffer); // still encrypted
  await kv.set("stagedPackageInfo", { value: { size: blob.length, sha256 }, channel, at: nowIso() });
}

export async function downloadCapsule(): Promise<void> {
  const doc = await apiFetch<CapsuleDoc>("/api/airlock/centre/capsule");
  await stageCapsule(doc, "download");
}

/** A .kvtac file (capsule) or a revocations file carried by authorised transfer. */
export async function importAuthorizationFile(text: string): Promise<"capsule" | "revocations"> {
  let parsed: { format?: string; revocations?: RevocationDoc[] } & Partial<CapsuleDoc>;
  try {
    parsed = JSON.parse(text);
  } catch {
    throw new Refused("This file is not a KAVACH authorization file.");
  }
  if (parsed.format === "KAVACH-REVOCATIONS") {
    await applyRevocations(parsed.revocations ?? []);
    return "revocations";
  }
  if (parsed.format !== "KAVACH-TAC-FILE" || !parsed.manifest_json || !parsed.signature) {
    throw new Refused("This file is not a KAVACH authorization capsule (.kvtac).");
  }
  await applyRevocations(parsed.revocations ?? []);
  await stageCapsule({ capsule_id: parsed.capsule_id ?? 0, code: parsed.code ?? "", manifest_json: parsed.manifest_json,
    signature: parsed.signature, signing_key_id: parsed.signing_key_id ?? "" }, "file");
  return "capsule";
}

async function stageCapsule(doc: CapsuleDoc, channel: "download" | "file"): Promise<void> {
  const trust = await kv.get<Trust>("trust");
  if (!trust) throw new Refused("Register this vault first.");
  if (!(await c.verifyText(trust.distributionPublicKey, doc.manifest_json, doc.signature))) {
    await logEvent("provisioning_rejected", { reason: "Capsule signature invalid", channel });
    throw new Refused("The capsule's signature does not verify with the pinned KAVACH key. It was not accepted.");
  }
  await kv.set("stagedCapsule", { value: doc, channel, at: nowIso() } satisfies Staged<CapsuleDoc>);
}

// ---------- verification ----------

async function evidenceChecks(m: Capsule, trust: Trust): Promise<{ valid: string[]; problems: string[] }> {
  const pinned = new Map(trust.trustees.map((t) => [t.code, t.public_key]));
  const valid = new Set<string>();
  const problems: string[] = [];
  for (const e of m.approval.evidence) {
    let p: Record<string, string>;
    try {
      p = JSON.parse(e.payload);
    } catch {
      problems.push(`${e.trustee}: unreadable`);
      continue;
    }
    if (pinned.get(e.trustee) !== e.public_key) problems.push(`${e.trustee}: key is not the pinned trustee key`);
    else if (!(await c.verifyText(e.public_key, e.payload, e.signature))) problems.push(`${e.trustee}: signature invalid`);
    else if (p.trustee !== e.trustee || p.decision !== "approve") problems.push(`${e.trustee}: not an approval`);
    else if (p.round !== m.approval.round || p.package_sha256 !== m.approval.package_sha256) problems.push(`${e.trustee}: for a different paper version`);
    else if (p.exam !== m.exam.code || p.paper !== m.paper.code) problems.push(`${e.trustee}: for another exam or paper`);
    else valid.add(e.trustee);
  }
  return { valid: [...valid], problems };
}

/** All offline checks of a capsule (and, if given, the package). `forRelease` adds the time window. */
export async function checkCapsule(doc: CapsuleDoc, opts: { packageInfo?: { size: number; sha256: string }; forRelease?: boolean } = {}): Promise<{ checks: Check[]; manifest?: Capsule }> {
  const [identity, trust, custodians, revoked] = await Promise.all([
    kv.get<Identity>("identity"), kv.get<Trust>("trust"), kv.get<VaultSnapshot["custodians"]>("custodians"), kv.get<Revoked[]>("revoked"),
  ]);
  const checks: Check[] = [];
  const add = (key: string, label: string, ok: boolean, detail: string) => checks.push({ key, label, ok, detail });
  if (!identity || !trust) {
    add("vault", "Vault registered", false, "Register this vault first");
    return { checks };
  }
  const sigOk = await c.verifyText(trust.distributionPublicKey, doc.manifest_json, doc.signature);
  add("signature", "Capsule signature (Ed25519)", sigOk, sigOk ? `Signed by pinned key ${trust.signingKeyId}` : "Does not verify — modified or forged");
  if (!sigOk) return { checks };
  const m = JSON.parse(doc.manifest_json) as Capsule;
  const centreOk = m.type === "KAVACH-TAC" && m.centre.id === identity.centreId && m.centre.code === identity.centreCode;
  add("centre", "Centre binding", centreOk, centreOk ? `${m.centre.code} = this vault` : `Capsule is for ${m.centre.code}, this vault is ${identity.centreCode}`);
  if (opts.packageInfo) {
    const pkgOk = opts.packageInfo.sha256 === m.package.ciphertext_sha256 && opts.packageInfo.size === m.package.size;
    add("package", "Package hash (SHA-256)", pkgOk, pkgOk ? `${m.package.code} matches the capsule` : "The package is not the one this capsule authorises");
  }
  add("exam", "Exam and paper binding", true, `${m.exam.code} · paper ${m.paper.code} · variant ${m.paper.variant}`);
  const ev = await evidenceChecks(m, trust);
  const need = Math.max(3, m.approval.required);
  add("approvals", `Trustee approvals (${need} of ${m.approval.total_trustees})`, ev.valid.length >= need,
    `${ev.valid.length} valid: ${ev.valid.join(", ") || "none"}${ev.problems.length ? ` · rejected: ${ev.problems.join("; ")}` : ""} · round ${m.approval.round}`);
  const rev = (revoked ?? []).find((r) => r.capsule === m.capsule);
  add("revocation", "Not revoked", !rev, rev ? `Revoked: ${rev.reason}` : "No signed revocation received (as of the last sync or transfer)");
  const keys = new Set(Object.values(custodians ?? {}).map((k) => k?.keyId));
  const custodyOk = m.custody.custodians.length === 2 && m.custody.custodians.every((k) => keys.has(k.key_id));
  add("custody", "Custodians A and B", custodyOk, custodyOk ? m.custody.custodians.map((k) => `${k.slot}: ${k.user}`).join(" · ") : "Capsule custodians are not the ones enrolled on this vault");
  const now = Date.now();
  const expired = now > Date.parse(m.policy.not_after);
  if (opts.forRelease) {
    const clockProblem = await observeClock();
    add("clock", "Clock check", !clockProblem, clockProblem ?? "Device clock is consistent with the last signed KAVACH time");
    const open = now >= Date.parse(m.policy.not_before) && !expired;
    add("window", "Release window", open, open ? `Open until ${new Date(m.policy.not_after).toLocaleString()}`
      : expired ? `Expired at ${new Date(m.policy.not_after).toLocaleString()}` : `Opens ${new Date(m.policy.not_before).toLocaleString()}`);
  } else {
    add("expiry", "Not expired", !expired, expired ? `Expired at ${new Date(m.policy.not_after).toLocaleString()}` : `Valid until ${new Date(m.policy.not_after).toLocaleString()}`);
  }
  return { checks, manifest: m };
}

/** Accept the staged package and capsule together, after every check passes. Writes a signed receipt. */
export async function provision(): Promise<StoredEvent> {
  const stagedCapsule = await kv.get<Staged<CapsuleDoc>>("stagedCapsule");
  const stagedInfo = await kv.get<Staged<{ size: number; sha256: string }>>("stagedPackageInfo");
  const stagedBlob = await kv.get<ArrayBuffer>("stagedPackage");
  if (!stagedCapsule || !stagedInfo || !stagedBlob) throw new Refused("Both the package and the capsule are needed.");
  // Re-hash the stored bytes: the record is trusted only as far as the bytes match it.
  const sha = await c.sha256(new Uint8Array(stagedBlob) as c.Bytes);
  const { checks, manifest } = await checkCapsule(stagedCapsule.value, { packageInfo: { size: stagedBlob.byteLength, sha256: sha } });
  const failed = checks.filter((k) => !k.ok);
  if (failed.length || !manifest) {
    await logEvent("provisioning_rejected", { capsule: manifest?.capsule, reasons: failed.map((k) => `${k.label}: ${k.detail}`) });
    if (failed.some((k) => k.key === "package")) {
      await kv.del("stagedPackage");
      await kv.del("stagedPackageInfo");
    }
    if (failed.some((k) => k.key === "centre" || k.key === "signature")) await kv.del("stagedCapsule");
    throw new Refused(`Provisioning refused: ${failed.map((k) => k.label).join(", ")}.`);
  }
  const receipt = await logEvent("provisioned", {
    capsule: manifest.capsule, package: manifest.package.code, exam: manifest.exam.code, ciphertext_sha256: sha,
    package_channel: stagedInfo.channel, capsule_channel: stagedCapsule.channel,
  });
  await kv.set("package", stagedBlob);
  await kv.set("packageInfo", { size: stagedBlob.byteLength, sha256: sha, channel: stagedInfo.channel });
  await kv.set("provisioned", { doc: stagedCapsule.value, channel: stagedCapsule.channel, packageChannel: stagedInfo.channel, at: nowIso(),
    receiptHash: receipt.hash, receiptSeq: receipt.seq } satisfies Provisioned);
  await kv.del("release");
  for (const k of ["stagedPackage", "stagedPackageInfo", "stagedCapsule"]) await kv.del(k);
  return receipt;
}

export async function applyRevocations(docs: RevocationDoc[]): Promise<number> {
  const trust = await kv.get<Trust>("trust");
  const identity = await kv.get<Identity>("identity");
  if (!trust || !identity) return 0;
  const revoked = (await kv.get<Revoked[]>("revoked")) ?? [];
  let n = 0;
  for (const d of docs) {
    if (!(await c.verifyText(trust.distributionPublicKey, d.notice_json, d.signature))) continue; // forged: ignored
    const notice = JSON.parse(d.notice_json) as { capsule: string; centre: string; reason: string; revoked_at: string };
    if (notice.centre !== identity.centreCode || revoked.some((r) => r.capsule === notice.capsule)) continue;
    revoked.push({ capsule: notice.capsule, reason: notice.reason, revokedAt: notice.revoked_at, appliedAt: nowIso() });
    await kv.set("revoked", revoked);
    await logEvent("revocation_applied", { capsule: notice.capsule, reason: notice.reason });
    n++;
  }
  return n;
}

// ---------- dual custody ----------

export interface Confirmation { slot: "A" | "B"; user: string; share: c.Bytes; at: string }

/** One custodian proves possession of their key (passphrase) and recovers their half. The half is kept
 *  only in memory by the caller; it is never stored. */
export async function confirmCustodian(slot: "A" | "B", passphrase: string, attestedStart: boolean): Promise<Confirmation> {
  const snap = await loadVault();
  if (!snap.provisioned || !snap.capsule) throw new Refused("Provision the package and capsule first.");
  const { checks, manifest } = await checkCapsule(snap.provisioned.doc, { packageInfo: snap.packageInfo, forRelease: true });
  const failed = checks.filter((k) => !k.ok);
  if (failed.length || !manifest) {
    await logEvent(failed.some((k) => k.key === "clock") ? "clock_anomaly" : "release_refused",
      { capsule: snap.capsule.capsule, slot, reasons: failed.map((k) => `${k.label}: ${k.detail}`) });
    throw new Refused(`Release not allowed: ${failed.map((k) => `${k.label} — ${k.detail}`).join("; ")}`);
  }
  if (!attestedStart) throw new Refused("Confirm the exam start time on an independent clock first.");
  const local = snap.custodians[slot];
  const share = manifest.custody.custodians.find((k) => k.slot === slot);
  if (!local || !share) throw new Refused(`Custodian ${slot} is not enrolled on this vault.`);
  let key: CryptoKey;
  try {
    key = await c.unlockCustodian(local, passphrase, snap.identity!.centreCode);
  } catch (err) {
    await logEvent("custodian_failed", { capsule: manifest.capsule, slot, custodian: local.user, reason: "wrong passphrase" });
    throw err;
  }
  const part = await c.openShare(key, share, manifest.capsule);
  await logEvent("custodian_confirmed", { capsule: manifest.capsule, slot, custodian: local.user, attested_start: true });
  return { slot, user: local.user, share: part, at: nowIso() };
}

export interface ReleasedPaper {
  exam: { code: string; name: string; date: string; duration_minutes: number };
  centre: { code: string; name: string };
  paper_id: string;
  instructions: string[];
  sections: { topic: string; questions: { number: number; text: string; options: string[] }[] }[];
}

/** Both halves present: open the paper in memory. A first release is recorded once; after that the paper
 *  can only be re-opened (both custodians again, logged), never "released" a second time. */
export async function releasePaper(a: Confirmation | undefined, b: Confirmation | undefined): Promise<{ paper: ReleasedPaper; reopened: boolean }> {
  const snap = await loadVault();
  if (!snap.provisioned || !snap.capsule) throw new Refused("Nothing is provisioned.");
  const capsule = snap.capsule;
  if (!a || !b || a.slot !== "A" || b.slot !== "B" || a.user === b.user) {
    await logEvent("release_refused", { capsule: capsule.capsule, reason: "Both custodians must confirm" });
    throw new Refused("Both custodians (A and B, two different people) must confirm.");
  }
  const { checks } = await checkCapsule(snap.provisioned.doc, { packageInfo: snap.packageInfo, forRelease: true });
  const failed = checks.filter((k) => !k.ok);
  if (failed.length) {
    await logEvent("release_refused", { capsule: capsule.capsule, reasons: failed.map((k) => `${k.label}: ${k.detail}`) });
    throw new Refused(`Release not allowed: ${failed.map((k) => k.label).join(", ")}.`);
  }
  const blob = new Uint8Array((await kv.get<ArrayBuffer>("package"))!) as c.Bytes;
  let plain: c.Bytes;
  try {
    plain = await c.openPackage(a.share, b.share, blob, capsule.package.binding);
  } catch {
    await logEvent("verification_failed", { capsule: capsule.capsule, reason: "Package did not decrypt under the combined key" });
    throw new Refused("The package did not decrypt. It was not released.");
  } finally {
    a.share.fill(0);
    b.share.fill(0);
  }
  const contentSha = await c.sha256(plain);
  if (contentSha !== capsule.package.content_sha256) {
    await logEvent("verification_failed", { capsule: capsule.capsule, reason: "Content hash mismatch" });
    throw new Refused("The opened paper does not match the approved content hash.");
  }
  const paper = JSON.parse(new TextDecoder().decode(plain)) as ReleasedPaper;
  plain.fill(0);
  const existing = await kv.get<ReleaseRecord>("release");
  if (existing && existing.capsule === capsule.capsule) {
    await kv.set("release", { ...existing, opened: existing.opened + 1 });
    await logEvent("reopened", { capsule: capsule.capsule, custodian_a: a.user, custodian_b: b.user, opened: existing.opened + 1 });
    return { paper, reopened: true };
  }
  await logEvent("released", { capsule: capsule.capsule, custodian_a: a.user, custodian_b: b.user, content_sha256: contentSha,
    confirmed_a: a.at, confirmed_b: b.at });
  await kv.set("release", { capsule: capsule.capsule, at: nowIso(), custodianA: a.user, custodianB: b.user, contentSha256: contentSha, opened: 1 } satisfies ReleaseRecord);
  return { paper, reopened: false };
}

// ---------- synchronisation ----------

export async function syncAudit(): Promise<{ accepted: number; duplicates: number; rejected: SyncResult["rejected"]; revocations: number }> {
  const identity = await kv.get<Identity>("identity");
  const trust = await kv.get<Trust>("trust");
  if (!identity || !trust) throw new Refused("This vault is not registered.");
  const pending = (await events.all()).filter((e) => !e.synced).sort((x, y) => x.seq - y.seq);
  const res = await apiFetch<SyncResult>("/api/airlock/centre/sync", {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ device_key_id: identity.deviceKeyId, events: pending.map((e) => ({ body: e.body, signature: e.signature })) }),
  }, 20_000);
  const done = new Set([...res.accepted, ...res.duplicates]);
  await events.markSynced(pending.filter((e) => done.has(e.id)).map((e) => e.seq));
  await acceptTime(trust.distributionPublicKey, res.time);
  const revocations = await applyRevocations(res.revocations);
  await kv.set("lastSync", { at: nowIso(), serverSeq: res.server_seq });
  return { accepted: res.accepted.length, duplicates: res.duplicates.length, rejected: res.rejected, revocations };
}

/** The provisioning receipt, verifiable by anyone with the vault's registered public key. */
export async function receiptFile(): Promise<string> {
  const snap = await loadVault();
  const ev = snap.events.find((e) => e.seq === snap.provisioned?.receiptSeq);
  if (!ev || !snap.identity) throw new Refused("No provisioning receipt yet.");
  return JSON.stringify({ format: "KAVACH-PROVISIONING-RECEIPT", v: 1, centre: snap.identity.centreCode, device_key_id: snap.identity.deviceKeyId,
    device_public_key: snap.identity.devicePublicKey, event: ev.body, signature: ev.signature, event_sha256: ev.hash }, null, 1);
}
