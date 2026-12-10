// Types mirroring the FastAPI response models in backend/schemas.

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  version: string;
  database: "connected" | "error";
  time: string;
  audit_chain_intact: boolean;
}

export interface AuditEntry {
  id: number;
  timestamp: string;
  category: string;
  action: string;
  actor: string;
  target: string;
  severity: "info" | "warning" | "critical";
  entry_hash: string;
}

export interface TopicStat {
  code: string;
  name: string;
  total: number;
  approved: number;
}

/* ---------- /api/dashboard/summary (live database aggregates) ---------- */

export interface RegionCentres {
  region: string;
  online: number;
  offline: number;
}

export interface TopicProgress {
  code: string;
  name: string;
  target: number;
  total: number;
  approved: number;
  pending: number;
  rejected: number;
  easy: number;
  medium: number;
  hard: number;
}

export interface SetterProgress {
  code: string;
  name: string;
  institution: string;
  quota: number;
  submitted: number;
  approved: number;
  pending: number;
  rejected: number;
}

export interface TrusteeIdentity {
  code: string;
  name: string;
  designation: string;
}

export interface DashboardSummary {
  generated_at: string;
  centres: { total: number; online: number; offline: number; by_region: RegionCentres[] };
  questions: {
    target: number;
    total: number;
    approved: number;
    pending: number;
    rejected: number;
    by_difficulty: Record<"easy" | "medium" | "hard", number>;
    by_topic: TopicProgress[];
  };
  setters: SetterProgress[];
  trustees: TrusteeIdentity[];
  papers: number;
  rules: Record<string, number>;
}

/* ---------- Command Centre view model (live + clearly labelled demo data) ---------- */

/** Where a piece of dashboard data comes from. "demo" = sample data until its module is built. */
export type DataSource = "live" | "demo";

export interface ExamSession {
  id: string;
  name: string;
  paperCode: string;
  paperHash: string;
  status: "awaiting_approval" | "approved" | "distributing" | "live";
  examDate: string;
  source: DataSource;
}

export type TrusteeDecision = "approved" | "pending" | "rejected";

export interface TrusteeStatus extends TrusteeIdentity {
  decision: TrusteeDecision;
  /** When the decision was recorded (approved/rejected) or the trustee was notified (pending). */
  at: string;
}

export type ActivityKind =
  | "paper_generated"
  | "approval_received"
  | "hash_verified"
  | "package_prepared"
  | "offline_access"
  | "investigation_opened";

export interface ActivityEvent {
  id: string;
  kind: ActivityKind;
  title: string;
  detail: string;
  actor: string;
  at: string;
  hash?: string;
  severity: "info" | "warning" | "critical";
}

export type AlertSeverity = "ok" | "warning" | "critical";

export interface SecurityAlert {
  id: "pending_approvals" | "unverified_packages" | "suspicious_uploads" | "centre_connectivity";
  label: string;
  value: string;
  detail: string;
  severity: AlertSeverity;
  href: string;
}

export interface ReadinessStage {
  label: string;
  /** 0–100 */
  percent: number;
  detail: string;
  source: DataSource;
}

export interface DemoNotification {
  id: string;
  title: string;
  detail: string;
  at: string;
  href: string;
  unread: boolean;
}

export interface CommandCentreData {
  summary: DashboardSummary;
  exam: ExamSession;
  trustees: TrusteeStatus[];
  approvals: { received: number; required: number; total: number; pending: number };
  activity: ActivityEvent[];
  alerts: SecurityAlert[];
  readiness: { overall: number; stages: ReadinessStage[] };
}

export interface OverviewResponse {
  centres: { total: number; online: number; offline: number };
  questions: {
    total: number;
    approved: number;
    pending: number;
    rejected: number;
    by_difficulty: Record<"easy" | "medium" | "hard", number>;
  };
  topics: TopicStat[];
  setters: number;
  trustees: number;
  papers: number;
  audit_entries: number;
  recent_audit: AuditEntry[];
  rules: Record<string, number>;
}
