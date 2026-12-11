/**
 * Command Centre data service.
 *
 * Every figure is read from the FastAPI backend: /api/dashboard/summary (bank, setters, centres),
 * /api/dashboard/live (newest exam, audit activity, security counters), the newest approval round and the
 * distribution status. UI components receive one typed view model and never hard-code data.
 */

import type {
  ApprovalRoundInfo,
  CommandCentreData,
  DashboardLive,
  DashboardSummary,
  DistributionExamInfo,
  ExamSession,
  ReadinessStage,
  SecurityAlert,
  TrusteeStatus,
} from "@/lib/types";

import { api } from "./api";

const pct = (part: number, whole: number) => (whole > 0 ? Math.min(100, (part / whole) * 100) : 0);

/** The newest approval round (Phase 6), or null when none exists or this role can't read rounds. */
async function latestRound(): Promise<ApprovalRoundInfo | null> {
  try {
    return (await api.approvalRounds())[0] ?? null;
  } catch {
    return null;
  }
}

/** The released exam with packages (Phase 7), or null. */
async function latestDistribution(): Promise<DistributionExamInfo | null> {
  try {
    const exams = await api.distributionExams();
    return exams.find((e) => e.eligible && e.counts.packaged > 0) ?? null;
  } catch {
    return null;
  }
}

const ROUND_TO_EXAM: Record<ApprovalRoundInfo["status"], ExamSession["status"]> = {
  open: "awaiting_approval",
  approved: "approved",
  rejected: "rejected",
  withdrawn: "not_released",
  invalidated: "not_released",
};

/** The newest exam. Its approval round is used only if the round belongs to that exam. */
function buildExam(live: DashboardLive, round: ApprovalRoundInfo | null): ExamSession | null {
  const e = live.latest_exam;
  if (!e) return null;
  if (round && round.exam_code === e.code) {
    return {
      id: e.code, name: e.name, paperCode: round.paper_code, paperHash: round.package_sha256,
      status: ROUND_TO_EXAM[round.status], examDate: e.exam_date, source: "live",
    };
  }
  const status: ExamSession["status"] = !e.paper_code ? "no_paper" : e.paper_status === "draft" ? "paper_draft" : "finalised";
  return {
    id: e.code, name: e.name, paperCode: e.paper_code, paperHash: e.paper_sha256,
    status, examDate: e.exam_date, source: "live",
  };
}

/** Live decisions from the round; only decisions whose signature verifies count as approved. */
function buildTrustees(summary: DashboardSummary, round: ApprovalRoundInfo | null): TrusteeStatus[] {
  if (!round) return summary.trustees.map((t) => ({ ...t, decision: "idle" as const, at: summary.generated_at }));
  const byCode = new Map((round.decisions ?? []).map((d) => [d.trustee.code, d]));
  return summary.trustees.map((t) => {
    const d = byCode.get(t.code);
    if (!d) return { ...t, decision: round.status === "open" ? ("pending" as const) : ("idle" as const), at: round.submitted_at };
    const decision = d.decision === "reject" ? ("rejected" as const) : d.signature_valid ? ("approved" as const) : ("pending" as const);
    return { ...t, decision, at: d.decided_at };
  });
}

function buildReadiness(summary: DashboardSummary, live: DashboardLive, exam: ExamSession | null,
  received: number, required: number, round: ApprovalRoundInfo | null, distribution: DistributionExamInfo | null) {
  const q = summary.questions;
  const quotaTotal = summary.setters.reduce((sum, s) => sum + s.quota, 0);
  const submitted = summary.setters.reduce((sum, s) => sum + Math.min(s.submitted, s.quota), 0);
  const settersComplete = summary.setters.filter((s) => s.submitted >= s.quota).length;
  const delivered = distribution ? distribution.counts.verified + distribution.counts.transferred : 0;
  const assembled = !exam || exam.status === "no_paper" ? 0 : exam.status === "paper_draft" ? 50 : 100;

  const stages: ReadinessStage[] = [
    {
      label: "Question bank approved",
      percent: pct(q.approved, q.target),
      detail: `${q.approved.toLocaleString("en-IN")} of ${q.target.toLocaleString("en-IN")} approved` +
        (q.sample_approved ? ` (${q.sample_approved.toLocaleString("en-IN")} synthetic sample)` : ""),
      source: "live",
    },
    {
      label: "Setter submissions",
      percent: pct(submitted, quotaTotal),
      detail: `${settersComplete} of ${summary.setters.length} setters at full quota`,
      source: "live",
    },
    {
      label: "Paper assembled",
      percent: assembled,
      detail: !exam ? "No examination created yet"
        : exam.status === "no_paper" ? `${exam.id}: no paper generated yet`
        : exam.status === "paper_draft" ? `${exam.paperCode} generated, not finalised`
        : `${exam.paperCode} finalised`,
      source: "live",
    },
    {
      label: "Trustee approvals",
      percent: round ? pct(received, required) : 0,
      detail: round ? `${received} of ${required} required approvals` : "No paper submitted for approval",
      source: "live",
    },
    {
      label: "Packages distributed",
      percent: distribution ? pct(delivered, distribution.counts.assigned) : 0,
      detail: distribution
        ? `${delivered} of ${distribution.counts.assigned} centres verified or transferred`
        : "No packages built yet",
      source: "live",
    },
    {
      label: "Offline vaults registered",
      percent: pct(live.vaults_registered, live.offline_centres),
      detail: `${live.vaults_registered} of ${live.offline_centres} offline centres have an AIRLOCK vault`,
      source: "live",
    },
  ];
  const overall = stages.reduce((sum, s) => sum + s.percent, 0) / stages.length;
  return { overall, stages };
}

function buildAlerts(live: DashboardLive, round: ApprovalRoundInfo | null, received: number, required: number,
  distribution: DistributionExamInfo | null): SecurityAlert[] {
  const missing = Math.max(0, required - received);
  const open = round?.status === "open";
  const failed = distribution?.counts.failed ?? 0;
  const waiting = distribution ? distribution.counts.assigned - distribution.counts.verified - distribution.counts.transferred : 0;
  const security = live.failed_logins_24h + live.security_warnings_24h;
  return [
    {
      id: "pending_approvals",
      label: "Pending trustee approvals",
      value: open ? `${missing} needed` : "None open",
      detail: open ? `${round.paper_code}: ${received} of ${required} signed approvals` : "No approval round is open",
      severity: open && missing > 0 ? "warning" : "ok",
      href: "/approvals",
    },
    {
      id: "unverified_packages",
      label: "Centre packages",
      value: distribution ? `${failed} failed` : "—",
      detail: distribution ? `${waiting} of ${distribution.counts.assigned} not yet verified or transferred` : "Nothing distributed yet",
      severity: failed > 0 ? "critical" : waiting > 0 ? "warning" : "ok",
      href: "/distribution",
    },
    {
      id: "security_events",
      label: "Security events (24 h)",
      value: String(security),
      detail: `${live.failed_logins_24h} failed sign-in${live.failed_logins_24h === 1 ? "" : "s"} · ${live.security_warnings_24h} warning${live.security_warnings_24h === 1 ? "" : "s"}`,
      severity: live.security_warnings_24h > 0 || live.failed_logins_24h >= 5 ? "warning" : "ok",
      href: "/audit",
    },
    {
      id: "audit_chain",
      label: "Audit hash chain",
      value: live.chain_intact ? "Intact" : "Broken",
      detail: `${live.chain_checked.toLocaleString("en-IN")} entries re-hashed just now`,
      severity: live.chain_intact ? "ok" : "critical",
      href: "/audit",
    },
  ];
}

export async function getCommandCentre(): Promise<CommandCentreData> {
  const [summary, live, round, distribution] = await Promise.all([
    api.dashboard(), api.dashboardLive(), latestRound(), latestDistribution(),
  ]);
  const exam = buildExam(live, round);
  // Approvals shown only for the round of the newest exam.
  const examRound = round && exam && round.exam_code === exam.id ? round : null;
  const trustees = buildTrustees(summary, examRound);
  const required = summary.rules.min_trustee_approvals;
  const received = trustees.filter((t) => t.decision === "approved").length;

  return {
    summary,
    exam,
    trustees,
    approvals: {
      received,
      required,
      total: trustees.length,
      pending: trustees.filter((t) => t.decision === "pending").length,
      source: "live",
    },
    activity: live.activity.map((e) => ({
      id: String(e.id),
      kind: e.category as CommandCentreData["activity"][number]["kind"],
      title: e.action,
      detail: e.target,
      actor: e.actor,
      at: e.timestamp,
      hash: e.entry_hash,
      severity: e.severity === "critical" ? "critical" : e.severity === "warning" ? "warning" : "info",
    })),
    alerts: buildAlerts(live, examRound, received, required, distribution),
    readiness: buildReadiness(summary, live, exam, received, required, examRound, distribution),
  };
}
