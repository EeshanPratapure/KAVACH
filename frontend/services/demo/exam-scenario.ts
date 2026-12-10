/**
 * DEMO DATA — a sample examination scenario for the Command Centre.
 *
 * These records stand in for modules that are not built yet (Paper Generator,
 * Trustee Approval, Offline Vault, Paper DNA). Every value produced here is
 * marked `source: "demo"` and shown with a "Demo data" label in the UI.
 * Replace each part with a real API call when its phase is delivered.
 */

import type { ActivityEvent, DemoNotification, ExamSession, SecurityAlert, TrusteeDecision } from "@/lib/types";

const MIN = 60_000;
const DAY = 24 * 60 * MIN;

/** Timestamps are relative to "now" so the scenario always looks current. */
const ago = (minutes: number) => new Date(Date.now() - minutes * MIN).toISOString();

/** Sample paper fingerprint (not the hash of a real paper — no paper exists yet). */
export const DEMO_PAPER_HASH = "7c1e9a04b8f35d62e0a7c4b19f83d5e2a6b0c97d41f2e8a35c6d0b7e94f1a238";

export function demoExamSession(): ExamSession {
  return {
    id: "KVX-2026-NAT-01",
    name: "National Aptitude Examination 2026",
    paperCode: "KVP-2026-001",
    paperHash: DEMO_PAPER_HASH,
    status: "awaiting_approval",
    examDate: new Date(Date.now() + 12 * DAY).toISOString(),
    source: "demo",
  };
}

/** Demo decisions keyed by trustee code; identities come from the live database. */
export function demoTrusteeDecisions(): Record<string, { decision: TrusteeDecision; at: string }> {
  return {
    "T-1": { decision: "approved", at: ago(190) },
    "T-2": { decision: "pending", at: ago(240) },
    "T-3": { decision: "approved", at: ago(75) },
    "T-4": { decision: "pending", at: ago(240) },
    "T-5": { decision: "pending", at: ago(240) },
  };
}

export const DEMO_PACKAGES = { prepared: 360, total: 500, unverified: 12 };
export const DEMO_CONNECTIVITY = { reachable: 486, total: 500 };

export function demoActivity(): ActivityEvent[] {
  return [
    {
      id: "evt-6",
      kind: "investigation_opened",
      title: "Leak investigation initiated",
      detail: "Case INV-0042 opened for a suspected photo of a practice paper circulating online.",
      actor: "Forensics desk",
      at: ago(12),
      severity: "warning",
    },
    {
      id: "evt-5",
      kind: "offline_access",
      title: "Offline vault access recorded",
      detail: "KV-IXL-001 (Leh) verified its signed token and opened a rehearsal package.",
      actor: "Centre KV-IXL-001",
      at: ago(34),
      severity: "info",
    },
    {
      id: "evt-4",
      kind: "package_prepared",
      title: "Centre packages prepared",
      detail: "360 of 500 centre packages encrypted with AES-256-GCM.",
      actor: "Distribution service",
      at: ago(58),
      severity: "info",
    },
    {
      id: "evt-3",
      kind: "hash_verified",
      title: "Paper hash verified",
      detail: "SHA-256 of KVP-2026-001 matches the copy shown to trustees.",
      actor: "Integrity check",
      at: ago(70),
      hash: DEMO_PAPER_HASH,
      severity: "info",
    },
    {
      id: "evt-2",
      kind: "approval_received",
      title: "Trustee approval received",
      detail: "Ms. Farah Siddiqui (T-3) approved KVP-2026-001.",
      actor: "Trustee T-3",
      at: ago(75),
      severity: "info",
    },
    {
      id: "evt-1",
      kind: "paper_generated",
      title: "Examination paper generated",
      detail: "KVP-2026-001: 90 questions, 9 per topic, at most 6 per setter.",
      actor: "Paper generator",
      at: ago(260),
      hash: DEMO_PAPER_HASH,
      severity: "info",
    },
  ];
}

export function demoAlerts(approvalsMissing: number): SecurityAlert[] {
  const unreachable = DEMO_CONNECTIVITY.total - DEMO_CONNECTIVITY.reachable;
  return [
    {
      id: "pending_approvals",
      label: "Pending approvals",
      value: approvalsMissing > 0 ? `${approvalsMissing} needed` : "Complete",
      detail: approvalsMissing > 0 ? "KVP-2026-001 cannot be released yet" : "Paper released",
      severity: approvalsMissing > 0 ? "warning" : "ok",
      href: "/approvals",
    },
    {
      id: "unverified_packages",
      label: "Unverified paper packages",
      value: String(DEMO_PACKAGES.unverified),
      detail: "Centres have not confirmed the package hash",
      severity: "warning",
      href: "/offline-vault",
    },
    {
      id: "suspicious_uploads",
      label: "Suspicious document uploads",
      value: "2",
      detail: "Flagged for metadata mismatch in the Question Vault",
      severity: "critical",
      href: "/questions",
    },
    {
      id: "centre_connectivity",
      label: "Centre connectivity",
      value: `${DEMO_CONNECTIVITY.reachable}/${DEMO_CONNECTIVITY.total}`,
      detail: `${unreachable} centres not reporting a heartbeat`,
      severity: unreachable > 0 ? "warning" : "ok",
      href: "/offline-vault",
    },
  ];
}

export function demoNotifications(): DemoNotification[] {
  return [
    {
      id: "n-1",
      title: "Leak investigation opened",
      detail: "Case INV-0042 needs a forensic review.",
      at: ago(12),
      href: "/leak-detection",
      unread: true,
    },
    {
      id: "n-2",
      title: "1 more trustee approval needed",
      detail: "KVP-2026-001 has 2 of 3 required approvals.",
      at: ago(75),
      href: "/approvals",
      unread: true,
    },
    {
      id: "n-3",
      title: "12 packages awaiting verification",
      detail: "Centres have not confirmed the package hash yet.",
      at: ago(58),
      href: "/offline-vault",
      unread: true,
    },
    {
      id: "n-4",
      title: "Paper KVP-2026-001 generated",
      detail: "Ready for trustee review.",
      at: ago(260),
      href: "/papers",
      unread: false,
    },
  ];
}
