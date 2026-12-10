/**
 * Command Centre data service.
 *
 * Combines LIVE figures from the FastAPI backend (/api/dashboard/summary) with the
 * clearly labelled DEMO scenario in services/demo/ for modules not built yet.
 * UI components receive one typed view model and never hard-code data.
 */

import type {
  ApprovalRoundInfo,
  CommandCentreData,
  DashboardSummary,
  DistributionExamInfo,
  ExamSession,
  ReadinessStage,
  TrusteeStatus,
} from "@/lib/types";

import { api } from "./api";
import {
  DEMO_CONNECTIVITY,
  DEMO_PACKAGES,
  demoActivity,
  demoAlerts,
  demoExamSession,
  demoTrusteeDecisions,
} from "./demo/exam-scenario";

const pct = (part: number, whole: number) => (whole > 0 ? Math.min(100, (part / whole) * 100) : 0);

/** The newest approval round (Phase 6), or null when none exists or this role can't read rounds. */
async function latestRound(): Promise<ApprovalRoundInfo | null> {
  try {
    return (await api.approvalRounds())[0] ?? null;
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

function liveExam(round: ApprovalRoundInfo): ExamSession {
  return {
    id: round.exam_code,
    name: round.exam_name,
    paperCode: round.paper_code,
    paperHash: round.package_sha256,
    status: ROUND_TO_EXAM[round.status],
    examDate: round.exam_date,
    source: "live",
  };
}

/** Live decisions from the round; only decisions whose signature verifies count as approved. */
function liveTrustees(summary: DashboardSummary, round: ApprovalRoundInfo): TrusteeStatus[] {
  const byCode = new Map((round.decisions ?? []).map((d) => [d.trustee.code, d]));
  return summary.trustees.map((t) => {
    const d = byCode.get(t.code);
    if (!d) return { ...t, decision: "pending" as const, at: round.submitted_at };
    const decision = d.decision === "reject" ? ("rejected" as const) : d.signature_valid ? ("approved" as const) : ("pending" as const);
    return { ...t, decision, at: d.decided_at };
  });
}

function buildTrustees(summary: DashboardSummary): TrusteeStatus[] {
  const decisions = demoTrusteeDecisions();
  return summary.trustees.map((t) => ({
    ...t,
    ...(decisions[t.code] ?? { decision: "pending" as const, at: new Date().toISOString() }),
  }));
}

function buildReadiness(summary: DashboardSummary, approvalsReceived: number, approvalsRequired: number,
  round: ApprovalRoundInfo | null, distribution: DistributionExamInfo | null) {
  // Phase 7: delivered = online centres verified + offline transfers recorded, of the centres sitting the exam.
  const delivered = distribution ? distribution.counts.verified + distribution.counts.transferred : 0;
  const q = summary.questions;
  const quotaTotal = summary.setters.reduce((sum, s) => sum + s.quota, 0);
  const submitted = summary.setters.reduce((sum, s) => sum + Math.min(s.submitted, s.quota), 0);
  const settersComplete = summary.setters.filter((s) => s.submitted >= s.quota).length;

  const stages: ReadinessStage[] = [
    {
      label: "Question bank approved",
      percent: pct(q.approved, q.target),
      detail: `${q.approved.toLocaleString("en-IN")} of ${q.target.toLocaleString("en-IN")} approved`,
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
      percent: 100,
      detail: round ? `${round.paper_code} finalised with ${round.centres} centre variants` : "KVP-2026-001 passed rule validation",
      source: round ? "live" : "demo",
    },
    {
      label: "Trustee approvals",
      percent: pct(approvalsReceived, approvalsRequired),
      detail: `${approvalsReceived} of ${approvalsRequired} required approvals`,
      source: round ? "live" : "demo",
    },
    {
      label: "Packages distributed",
      percent: distribution ? pct(delivered, distribution.counts.assigned) : pct(DEMO_PACKAGES.prepared, DEMO_PACKAGES.total),
      detail: distribution
        ? `${delivered} of ${distribution.counts.assigned} centres verified or transferred`
        : `${DEMO_PACKAGES.prepared} of ${DEMO_PACKAGES.total} centre packages`,
      source: distribution ? "live" : "demo",
    },
    {
      label: "Centres reachable",
      percent: pct(DEMO_CONNECTIVITY.reachable, DEMO_CONNECTIVITY.total),
      detail: `${DEMO_CONNECTIVITY.reachable} of ${DEMO_CONNECTIVITY.total} reporting`,
      source: "demo",
    },
  ];
  const overall = stages.reduce((sum, s) => sum + s.percent, 0) / stages.length;
  return { overall, stages };
}

/** The released exam with packages (Phase 7), or null — the stage then stays on demo data. */
async function latestDistribution(): Promise<DistributionExamInfo | null> {
  try {
    const exams = await api.distributionExams();
    return exams.find((e) => e.eligible && e.counts.packaged > 0) ?? null;
  } catch {
    return null;
  }
}

export async function getCommandCentre(): Promise<CommandCentreData> {
  const [summary, round, distribution] = await Promise.all([api.dashboard(), latestRound(), latestDistribution()]);
  const trustees = round ? liveTrustees(summary, round) : buildTrustees(summary);
  const required = summary.rules.min_trustee_approvals;
  const received = trustees.filter((t) => t.decision === "approved").length;
  const approvals = {
    received,
    required,
    total: trustees.length,
    pending: trustees.filter((t) => t.decision === "pending").length,
    source: round ? ("live" as const) : ("demo" as const),
  };

  return {
    summary,
    exam: round ? liveExam(round) : demoExamSession(),
    trustees,
    approvals,
    activity: demoActivity(),
    alerts: demoAlerts(Math.max(0, required - received), round?.paper_code),
    readiness: buildReadiness(summary, received, required, round, distribution),
  };
}

