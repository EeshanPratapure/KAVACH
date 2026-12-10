/**
 * Command Centre data service.
 *
 * Combines LIVE figures from the FastAPI backend (/api/dashboard/summary) with the
 * clearly labelled DEMO scenario in services/demo/ for modules not built yet.
 * UI components receive one typed view model and never hard-code data.
 */

import type { CommandCentreData, DashboardSummary, ReadinessStage, TrusteeStatus } from "@/lib/types";

import { api } from "./api";
import {
  DEMO_CONNECTIVITY,
  DEMO_PACKAGES,
  demoActivity,
  demoAlerts,
  demoExamSession,
  demoNotifications,
  demoTrusteeDecisions,
} from "./demo/exam-scenario";

const pct = (part: number, whole: number) => (whole > 0 ? Math.min(100, (part / whole) * 100) : 0);

function buildTrustees(summary: DashboardSummary): TrusteeStatus[] {
  const decisions = demoTrusteeDecisions();
  return summary.trustees.map((t) => ({
    ...t,
    ...(decisions[t.code] ?? { decision: "pending" as const, at: new Date().toISOString() }),
  }));
}

function buildReadiness(summary: DashboardSummary, approvalsReceived: number, approvalsRequired: number) {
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
      detail: "KVP-2026-001 passed rule validation",
      source: "demo",
    },
    {
      label: "Trustee approvals",
      percent: pct(approvalsReceived, approvalsRequired),
      detail: `${approvalsReceived} of ${approvalsRequired} required approvals`,
      source: "demo",
    },
    {
      label: "Packages distributed",
      percent: pct(DEMO_PACKAGES.prepared, DEMO_PACKAGES.total),
      detail: `${DEMO_PACKAGES.prepared} of ${DEMO_PACKAGES.total} centre packages`,
      source: "demo",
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

export async function getCommandCentre(): Promise<CommandCentreData> {
  const summary = await api.dashboard();
  const trustees = buildTrustees(summary);
  const required = summary.rules.min_trustee_approvals;
  const received = trustees.filter((t) => t.decision === "approved").length;
  const approvals = {
    received,
    required,
    total: trustees.length,
    pending: trustees.filter((t) => t.decision === "pending").length,
  };

  return {
    summary,
    exam: demoExamSession(),
    trustees,
    approvals,
    activity: demoActivity(),
    alerts: demoAlerts(Math.max(0, required - received)),
    readiness: buildReadiness(summary, received, required),
  };
}

/** Header notifications — demo only until the Notifications module (Phase 5). */
export async function getNotifications() {
  return demoNotifications();
}
