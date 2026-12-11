// Types mirroring the FastAPI response models in backend/schemas.

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  version: string;
  database: "connected" | "error";
  time: string;
  audit_chain_intact: boolean;
  /** The API runs on the resettable demo workspace (backend/demo-data). */
  demo_workspace: boolean;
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
    /** Approved questions created by the synthetic seed script (approved without a human review). */
    sample_approved: number;
    by_difficulty: Record<"easy" | "medium" | "hard", number>;
    by_topic: TopicProgress[];
  };
  setters: SetterProgress[];
  trustees: TrusteeIdentity[];
  papers: number;
  rules: Record<string, number>;
}

/* ---------- /api/dashboard/live (Phase 10) ---------- */

export interface DashboardLive {
  latest_exam: {
    code: string;
    name: string;
    exam_date: string;
    paper_code: string | null;
    paper_status: string | null;
    paper_sha256: string | null;
  } | null;
  activity: AuditEvent[];
  failed_logins_24h: number;
  security_warnings_24h: number;
  chain_intact: boolean;
  chain_checked: number;
  offline_centres: number;
  vaults_registered: number;
}

/* ---------- Command Centre view model (all read from the database) ---------- */

/** Where a piece of data comes from. Every Command Centre figure is "live" since Phase 10; "demo" remains for
 *  the SourceBadge component. */
export type DataSource = "live" | "demo";

export interface ExamSession {
  id: string;
  name: string;
  paperCode: string | null;
  paperHash: string | null;
  status: "no_paper" | "paper_draft" | "finalised" | "awaiting_approval" | "approved" | "rejected" | "not_released";
  examDate: string;
  source: DataSource;
}

/** "idle" = no approval round is open, so nothing has been asked of this trustee. */
export type TrusteeDecision = "approved" | "pending" | "rejected" | "idle";

export interface TrusteeStatus extends TrusteeIdentity {
  decision: TrusteeDecision;
  /** When the decision was recorded (approved/rejected) or the trustee was notified (pending). */
  at: string;
}

/** The audit-log category of an activity item. */
export type ActivityKind = "system" | "question" | "paper" | "approval" | "distribution" | "offline" | "airlock";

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
  id: "pending_approvals" | "unverified_packages" | "security_events" | "audit_chain";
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

export interface CommandCentreData {
  summary: DashboardSummary;
  /** The newest examination, or null when none has been created. */
  exam: ExamSession | null;
  trustees: TrusteeStatus[];
  approvals: { received: number; required: number; total: number; pending: number; source: DataSource };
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

// ---------- Question Vault (Phase 3) ----------

export type Difficulty = "easy" | "medium" | "hard";
export type QuestionStatus = "draft" | "pending" | "approved" | "rejected";
export type QuestionSource = "manual" | "ai" | "ocr" | "seed";
export type ReviewAction = "submit" | "approve" | "reject" | "clear_duplicate";

export interface Ref {
  id: number;
  code: string;
  name: string;
}

export interface DuplicateInfo {
  status: "none" | "suspected" | "cleared";
  kind: "exact" | "similar" | null;
  of_id: number | null;
  of_code: string | null;
  score: number | null;
}

export interface Question {
  id: number;
  code: string;
  text: string;
  subtopic: string;
  options: string[];
  correct_index: number;
  explanation: string;
  difficulty: Difficulty;
  status: QuestionStatus;
  source: QuestionSource;
  source_detail: string;
  topic: Ref;
  setter: Ref;
  duplicate: DuplicateInfo;
  review_note: string;
  created_at: string;
  updated_at: string | null;
  reviewed_at: string | null;
}

export interface QuestionPage {
  items: Question[];
  total: number;
  page: number;
  page_size: number;
}

export interface QuestionStats {
  total: number;
  draft: number;
  pending: number;
  approved: number;
  rejected: number;
  duplicates: number;
  eligible_for_paper: number;
  by_source: Record<string, number>;
}

export interface QuestionQuery {
  search?: string;
  topic_id?: number;
  setter_id?: number;
  status?: QuestionStatus;
  difficulty?: Difficulty;
  source?: QuestionSource;
  duplicates?: boolean;
  sort?: "code" | "created_at" | "updated_at" | "difficulty" | "status" | "topic" | "setter";
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface QuestionInput {
  text: string;
  subtopic: string;
  options: string[];
  correct_index: number;
  explanation: string;
  difficulty: Difficulty;
  topic_id: number;
  setter_id: number;
  status?: "draft" | "pending";
  source?: "manual" | "ocr";
  source_detail?: string;
}

export interface ReviewResult {
  action: ReviewAction;
  updated: Question[];
  skipped: { id: number; code: string | null; reason: string }[];
}

export interface GenerateInput {
  topic_id: number;
  setter_id: number;
  difficulty: Difficulty;
  count: number;
  subtopic: string;
  instructions: string;
}

export interface GenerateResult {
  model: string;
  requested: number;
  created: Question[];
  rejected: { index: number; text: string; reason: string }[];
  duplicates_flagged: number;
}

export interface ParsedQuestion {
  text: string;
  options: string[];
  correct_index: number | null;
  warnings: string[];
}

export interface OcrResult {
  filename: string;
  sha256: string;
  kind: "pdf" | "image";
  pages: number;
  method: string;
  text: string;
  candidates: ParsedQuestion[];
  warnings: string[];
}

export interface AiStatus {
  configured: boolean;
  model: string;
}

export interface OcrStatus {
  available: boolean;
  engine: string;
  detail: string;
  max_mb: number;
  max_pdf_pages: number;
}

export interface TopicInfo {
  id: number;
  code: string;
  name: string;
  description: string;
  target: number;
  submitted: number;
  approved: number;
  pending: number;
  rejected: number;
  draft: number;
  easy: number;
  medium: number;
  hard: number;
}

export interface SetterInfo {
  id: number;
  code: string;
  name: string;
  institution: string;
  quota: number;
  primary_topic: Ref | null;
  submitted: number;
  approved: number;
  pending: number;
  rejected: number;
  draft: number;
  by_source: Record<string, number>;
}

/* ---------------- Phase 4: sign-in and role dashboards ---------------- */

export type RoleCode =
  | "SUPER_ADMIN"
  | "EXAM_CONTROLLER"
  | "QUESTION_SETTER"
  | "TRUSTEE"
  | "CENTRE_OPERATOR"
  | "AUDIT_OFFICER";

export interface LinkedRecord {
  id: number;
  code: string;
  name: string;
  detail: string;
}

export interface CurrentUser {
  id: number;
  username: string;
  full_name: string;
  email: string;
  role: { code: RoleCode; name: string; description: string };
  permissions: string[];
  home: string;
  setter: LinkedRecord | null;
  trustee: LinkedRecord | null;
  centre: LinkedRecord | null;
  last_login_at: string | null;
}

export interface SessionInfo {
  user: CurrentUser;
  expires_at: string;
}

export interface CountByKey {
  key: string;
  label: string;
  count: number;
}

export interface SetterOverview {
  setter: LinkedRecord;
  quota: number;
  total: number;
  draft: number;
  pending: number;
  approved: number;
  rejected: number;
  duplicates: number;
  by_topic: CountByKey[];
  by_difficulty: CountByKey[];
  rejections: { id: number; code: string; text: string; note: string; reviewed_at: string | null }[];
}

export interface TopicReadiness {
  id: number;
  code: string;
  name: string;
  easy: number;
  medium: number;
  hard: number;
  eligible: number;
  setters: number;
  ready: boolean;
  issues: string[];
}

export interface Readiness {
  ready: boolean;
  eligible: number;
  pending_review: number;
  duplicates: number;
  setter_capacity: number;
  paper_size: number;
  per_topic: number;
  per_difficulty: number;
  max_per_setter: number;
  topics: TopicReadiness[];
  issues: string[];
}

export interface AdminUser {
  id: number;
  username: string;
  full_name: string;
  role: RoleCode;
  role_name: string;
  linked: string;
  is_active: boolean;
  last_login_at: string | null;
  active_sessions: number;
}

export interface AccessOverview {
  users: AdminUser[];
  roles: { code: RoleCode; name: string; description: string; users: number; permissions: string[] }[];
  permissions: { code: string; description: string }[];
  failed_logins_24h: number;
}

export interface AuditEvent {
  id: number;
  timestamp: string;
  category: string;
  action: string;
  actor: string;
  target: string;
  severity: string;
  entry_hash: string;
}

export interface AuditOverview {
  chain_intact: boolean;
  checked: number;
  broken_at_id: number | null;
  total: number;
  by_category: Record<string, number>;
  last_24h: number;
  warnings_24h: number;
  failed_logins_24h: number;
  recent: AuditEvent[];
  security: AuditEvent[];
}

export interface TrusteeSummary {
  code: string;
  name: string;
  designation: string;
  has_account: boolean;
  last_login_at: string | null;
}

export interface TrusteeOverview {
  me: TrusteeSummary;
  trustees: TrusteeSummary[];
  required_approvals: number;
  papers_awaiting: number;
}

export interface CentreOverview {
  code: string;
  name: string;
  city: string;
  state: string;
  region: string;
  mode: "online" | "offline";
  capacity: number;
  status: string;
  device_bound: boolean;
  operators: number;
}

// ---------- Phase 5: exams, papers, centre variants ----------

export interface Ref {
  id: number;
  code: string;
  name: string;
}

export interface CentreBrief {
  id: number;
  code: string;
  name: string;
  city: string;
  state: string;
  region: string;
  mode: "online" | "offline";
}

export interface TopicSetup {
  id: number;
  code: string;
  name: string;
  eligible: number;
  easy: number;
  medium: number;
  hard: number;
  setters: number;
}

export interface PaperRules {
  questions: number;
  topics: number;
  per_topic: number;
  per_difficulty: number;
  max_per_setter: number;
}

export interface ExamSetup {
  rules: PaperRules;
  topics: TopicSetup[];
  centres: CentreBrief[];
  default_instructions: string[];
}

export type PaperStatus = "draft" | "finalised" | "pending_approval" | "approved" | "rejected" | "distributed" | "revoked";

export interface PaperSummary {
  id: number;
  code: string;
  status: PaperStatus;
  version: number;
  sha256: string | null;
  questions: number;
  variants: number;
  generated_by: string;
  generated_at: string | null;
  finalised_at: string | null;
  approved_at?: string | null;
}

export interface ExamInfo {
  id: number;
  code: string;
  name: string;
  exam_date: string;
  duration_minutes: number;
  instructions: string;
  topic_order: number[];
  centre_ids: number[];
  centres: number;
  online: number;
  offline: number;
  created_by: string;
  created_at: string;
  updated_at: string | null;
  paper: PaperSummary | null;
}

export interface ExamInput {
  name: string;
  exam_date: string;
  duration_minutes: number;
  instructions: string;
  topic_order: number[];
  centre_ids: number[];
}

export interface PaperItem {
  position: number;
  question_id: number;
  code: string;
  text: string;
  options: string[];
  correct_index: number;
  explanation: string;
  difficulty: Difficulty;
  topic: Ref;
  setter: Ref;
}

export interface PaperCheck {
  key: string;
  label: string;
  ok: boolean;
  detail: string;
}

export interface PaperDistribution {
  topics: { topic: Ref; total: number; easy: number; medium: number; hard: number }[];
  setters: { setter: Ref; count: number }[];
  difficulty: Record<Difficulty, number>;
}

export interface PaperInfo extends PaperSummary {
  exam_id: number;
  items: PaperItem[];
  validation: { valid: boolean; checks: PaperCheck[] };
  distribution: PaperDistribution;
}

export interface ReplacementCandidate {
  question_id: number;
  code: string;
  text: string;
  options: string[];
  correct_index: number;
  difficulty: Difficulty;
  setter: Ref;
  setter_in_paper: number;
}

export interface ReplaceResult {
  replaced: string;
  with_code: string;
  paper: PaperInfo;
}

export interface PaperVariantInfo {
  code: string;
  centre: CentreBrief;
  fingerprint: string;
  created_at: string;
}

/** 409 body when the bank can't supply a valid paper. */
export interface PaperShortage {
  message: string;
  shortages: { topic: string; topic_name: string; difficulty: Difficulty; available: number; needed: number; reason: string }[];
}

// ---------- Trustee approval (Phase 6) ----------

export interface TrusteeBrief {
  code: string;
  name: string;
  designation: string;
}

export type Decision = "approve" | "reject";
export type RoundStatus = "open" | "approved" | "rejected" | "withdrawn" | "invalidated";

export interface DecisionInfo {
  trustee: TrusteeBrief;
  decision: Decision;
  comment: string;
  decided_at: string;
  package_sha256: string;
  key_id: string;
  signature: string;
  signature_valid: boolean;
  problems: string[];
}

export interface ApprovalRoundInfo {
  id: number;
  code: string;
  round_no: number;
  status: RoundStatus;
  required: number;
  total_trustees: number;
  exam_id: number;
  exam_code: string;
  exam_name: string;
  exam_date: string;
  paper_code: string;
  paper_status: PaperStatus;
  paper_sha256: string;
  package_sha256: string;
  centres: number;
  online: number;
  offline: number;
  submitted_by: string;
  submitted_at: string;
  closed_at: string | null;
  closed_reason: string;
  /** null = hidden from trustees while the round is open (independent review). */
  approvals: number | null;
  rejections: number | null;
  decisions: DecisionInfo[] | null;
  my_decision: Decision | null;
  can_decide: boolean;
}

export interface ApprovalStatusInfo {
  paper_status: PaperStatus;
  current: ApprovalRoundInfo | null;
  rounds: ApprovalRoundInfo[];
  can_submit: boolean;
  eligible_for_distribution: boolean;
}

export interface DecisionCheck {
  decision_id: number;
  trustee: string;
  decision: Decision;
  signature_valid: boolean;
  hash_matches: boolean;
  valid: boolean;
  problems: string[];
}

export interface VerifyReport {
  round: string;
  package_sha256: string;
  current_package_sha256: string;
  package_ok: boolean;
  paper_ok: boolean;
  decisions: DecisionCheck[];
  valid_approvals: number;
  required: number;
  all_signatures_valid: boolean;
}

export interface ReviewPackage {
  round: ApprovalRoundInfo;
  instructions: string;
  duration_minutes: number;
  topic_names: string[];
  items: PaperItem[];
  variants: { code: string; centre: CentreBrief }[];
  review_token: string;
  token_expires_at: string;
}

export interface DecisionResultInfo {
  round: ApprovalRoundInfo;
  outcome: "recorded" | "approved" | "rejected";
  message: string;
}

export interface TrusteeKey {
  trustee: TrusteeBrief;
  algorithm: string;
  public_key: string | null;
  key_id: string | null;
}

export type NotificationDelivery =
  | "queued" | "sent" | "failed" | "simulated"
  // TRUSTLINE (Phase 11)
  | "retrying" | "delivered" | "read" | "in_app" | "replied";

export interface NotificationInfo {
  id: number;
  event: string;
  recipient: string;
  to_masked: string;
  title: string;
  body: string;
  href: string;
  status: NotificationDelivery;
  error: string;
  created_at: string;
  sent_at: string | null;
  read: boolean;
}

export interface NotificationStatusInfo {
  mode: "twilio" | "simulated";
  configured_recipients: number;
  detail: string;
}

// ---------- Phase 7: centre distribution ----------

export type PackageStatus =
  | "published"
  | "downloading"
  | "downloaded"
  | "verified"
  | "failed"
  | "awaiting_transfer"
  | "transferred"
  | "superseded";

export interface CentrePackageInfo {
  id: number;
  code: string;
  attempt: number;
  status: PackageStatus;
  mode: "online" | "offline";
  exam_id: number;
  exam_code: string;
  exam_name: string;
  exam_date: string;
  paper_code: string;
  variant_code: string;
  round_code: string;
  centre_code: string;
  size_bytes: number;
  ciphertext_sha256: string;
  package_sha256: string;
  signing_key_id: string;
  created_at: string;
  first_download_at: string | null;
  downloaded_at: string | null;
  verified_at: string | null;
  verified_by: string;
  failed_at: string | null;
  failure_reason: string;
  transferred_at: string | null;
  transfer_medium: string;
  transfer_reference: string;
  transferred_by: string;
  superseded_at: string | null;
}

export interface PackageEventInfo {
  id: number;
  package_code: string;
  centre_code: string;
  actor: string;
  kind: "built" | "download" | "verify" | "denied" | "transfer" | "retry" | "export";
  outcome: "ok" | "partial" | "failed" | "refused";
  range_start: number | null;
  range_end: number | null;
  bytes_served: number | null;
  detail: Record<string, unknown> | null;
  created_at: string;
}

export interface DistributionCounts {
  assigned: number;
  online: number;
  offline: number;
  packaged: number;
  pending: number;
  downloaded: number;
  verified: number;
  failed: number;
  awaiting_transfer: number;
  transferred: number;
  not_built: number;
}

export interface DistributionExamInfo {
  exam_id: number;
  exam_code: string;
  exam_name: string;
  exam_date: string;
  paper_code: string | null;
  paper_status: string | null;
  round_code: string | null;
  eligible: boolean;
  counts: DistributionCounts;
}

export interface DistributionCentreRow {
  id: number;
  code: string;
  name: string;
  city: string;
  state: string;
  region: string;
  mode: "online" | "offline";
  assigned: boolean;
  operators: number;
  package: CentrePackageInfo | null;
}

export interface DistributionOverviewInfo extends DistributionExamInfo {
  total_centres: number;
  total_online: number;
  total_offline: number;
  signing_key_id: string;
  centres: DistributionCentreRow[];
  events: PackageEventInfo[];
}

export interface DistributeResultInfo {
  created: number;
  skipped: number;
  online: number;
  offline: number;
  message: string;
}

export interface SignedManifestInfo {
  package_id: number;
  manifest_json: string;
  signature: string;
  algorithm: "Ed25519";
  public_key: string;
  signing_key_id: string;
}

export interface PackageCheck {
  name: string;
  ok: boolean;
  detail: string;
}

export interface PackageVerifyResult {
  ok: boolean;
  status: PackageStatus;
  ready: boolean;
  checks: PackageCheck[];
  package: CentrePackageInfo;
}

export interface CentrePackagesInfo {
  centre_code: string;
  centre_mode: "online" | "offline";
  ready: boolean;
  packages: CentrePackageInfo[];
  events: PackageEventInfo[];
}

export type TransferMedium = "courier" | "secure-usb" | "hand-delivery" | "other";

// ---------- AIRLOCK (Phase 8) ----------

export interface AirlockCapsuleInfo {
  id: number;
  code: string;
  status: "active" | "revoked";
  exam_code: string;
  package_code: string;
  round_code: string;
  not_before: string;
  not_after: string;
  issued_by: string;
  issued_at: string;
  revoked_at: string | null;
  revoked_by: string;
  revoke_reason: string;
  provisioned_at: string | null;
  released_at: string | null;
  released_by: string;
  release_flag: string;
}

export type AirlockReadiness =
  | "no_package" | "needs_device" | "needs_custodians" | "ready_to_issue" | "issued" | "provisioned" | "released" | "revoked" | "flagged";

export interface AirlockCentreRow {
  centre_id: number;
  centre_code: string;
  centre_name: string;
  city: string;
  operators: number;
  device_key_id: string | null;
  custodians: string[];
  package_id: number | null;
  package_code: string | null;
  package_status: string | null;
  capsule: AirlockCapsuleInfo | null;
  last_sync_at: string | null;
  synced_events: number;
  readiness: AirlockReadiness;
}

export interface AirlockExamInfo {
  id: number;
  code: string;
  name: string;
  exam_date: string;
  released: boolean;
}

export interface AirlockOverviewInfo {
  exam: AirlockExamInfo | null;
  exams: AirlockExamInfo[];
  counts: {
    centres: number;
    with_package: number;
    devices: number;
    custodians_complete: number;
    capsules_active: number;
    provisioned: number;
    released: number;
    revoked: number;
    flagged: number;
  };
  centres: AirlockCentreRow[];
  not_before: string | null;
  not_after: string | null;
}

export interface AirlockIssueResult {
  issued: AirlockCapsuleInfo[];
  skipped: { centre_code: string; reason: string }[];
}

export interface AirlockEventInfo {
  event_id: string;
  seq: number;
  kind: string;
  hash: string;
  device_time: string | null;
  received_at: string;
  received_by: string;
  capsule_code: string;
  data: Record<string, unknown>;
}

// ---------- Phase 9: Paper DNA registry and leak investigations (Audit Officer) ----------

export type InvestigationStatus = "open" | "in_review" | "escalated" | "closed";
export type ForensicOutcome = "strong" | "moderate" | "inconclusive" | "insufficient";

export interface RegistryRecord {
  id: number;
  paper_code: string;
  paper_version: number;
  paper_sha256: string;
  exam_id: number | null;
  exam_code: string;
  exam_name: string;
  exam_date: string | null;
  questions: number;
  status: "active" | "discarded";
  variants: number;
  active_variants: number;
  registered_at: string;
  discarded_at: string | null;
}

export interface RegistryEntry {
  id: number;
  record_id: number;
  paper_code: string;
  paper_version: number;
  exam_code: string;
  variant_code: string;
  centre_code: string;
  centre_name: string;
  centre_city: string;
  centre_mode: string;
  fingerprint: string;
  status: "active" | "discarded";
  registered_at: string;
  discarded_at: string | null;
}

export interface RegistryEntryPage {
  items: RegistryEntry[];
  total: number;
  page: number;
  page_size: number;
}

export interface RegistryVerifyReport {
  record_id: number;
  paper_code: string;
  ok: boolean;
  checks: { name: string; ok: boolean; detail: string }[];
  variants_checked: number;
  failures: { variant: string; centre: string; problems: string[] }[];
}

export interface ForensicSignal {
  matches: number;
  mismatches: number;
  bits: number;
}

export interface ForensicCandidate {
  rank: number;
  kind: "variant" | "master";
  entry_id: number | null;
  variant_code: string;
  fingerprint: string;
  status: string;
  centre: { code: string; name: string; city: string; mode: string };
  score_bits: number;
  behind_top_bits: number;
  sequence: ForensicSignal;
  options: ForensicSignal;
}

export interface ForensicQuestionRow {
  evidence_index: number;
  evidence_number: number | null;
  master_position: number;
  master_code: string;
  topic: string;
  excerpt: string;
  text_similarity: number;
  option_similarity: number;
  options_seen: string;
  candidates: {
    rank: number;
    position: number;
    sequence_match: boolean | null;
    options_match: boolean | null;
    option_order: string;
  }[];
}

export interface ForensicResult {
  engine: string;
  text_sha256: string;
  text_source: "ocr" | "reviewed";
  disclaimer: string;
  generated_at: string;
  error_rate: number;
  outcome: ForensicOutcome;
  outcome_text: string;
  quality: {
    characters: number;
    registry_papers: number;
    questions_identified: number;
    numbers_read: number;
    options_full: number;
    options_partial: number;
    ambiguous_dropped: number;
    implausible_numbers: number;
  };
  paper: {
    record_id: number;
    paper_code: string;
    version: number;
    exam_id: number | null;
    exam_code: string;
    exam_name: string;
    status: string;
    variants: number;
  } | null;
  other_papers: { paper_code: string; version: number; exam_code: string; questions_identified: number }[];
  candidates: ForensicCandidate[];
  candidates_considered: number;
  margin_bits: number;
  tied_candidates?: number;
  questions: ForensicQuestionRow[];
  printed_identifiers: {
    variant_codes: string[];
    paper_codes: string[];
    centre_codes: string[];
    exam_codes: string[];
    agrees_with_top: boolean | null;
    note: string;
  };
  notes: string[];
}

export interface ForensicAnalysisSummary {
  id: number;
  run_no: number;
  text_source: "ocr" | "reviewed";
  outcome: ForensicOutcome;
  top_label: string;
  created_by: string;
  created_at: string;
}

export interface ForensicAnalysis extends ForensicAnalysisSummary {
  text_sha256: string;
  result: ForensicResult;
}

export interface EvidenceInfo {
  id: number;
  filename: string;
  kind: "pdf" | "image";
  content_type: string;
  size: number;
  sha256: string;
  pages: number;
  ocr_method: string;
  ocr_text: string;
  ocr_warnings: string[];
  reviewed_text: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  uploaded_by: string;
  uploaded_at: string;
  analyses: ForensicAnalysisSummary[];
  latest: ForensicAnalysis | null;
}

export interface ExamRef {
  id: number;
  code: string;
  name: string;
}

export interface InvestigationSummary {
  id: number;
  code: string;
  title: string;
  status: InvestigationStatus;
  exam: ExamRef | null;
  evidence: number;
  latest_outcome: ForensicOutcome | null;
  latest_lead: string;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface InvestigationInfo extends InvestigationSummary {
  description: string;
  closed_at: string | null;
  evidence_files: EvidenceInfo[];
  history: { id: number; kind: string; actor: string; at: string; text: string; details: Record<string, unknown> }[];
}

export interface ForensicsOverviewInfo {
  investigations: InvestigationSummary[];
  counts: Record<InvestigationStatus, number>;
  registry: RegistryRecord[];
  exams: ExamRef[];
  limits: { max_mb: number; max_pdf_pages: number; types: string[]; ocr: string; disclaimer: string };
}

/* ---------- /api/audit (Phase 10: Audit Logs page) ---------- */

export interface AuditEntry extends AuditEvent {
  details: Record<string, unknown>;
  /** True when the entry has details this role may not read (leak investigations). */
  details_hidden: boolean;
  prev_hash: string;
}

export interface AuditPage {
  items: AuditEntry[];
  total: number;
  has_more: boolean;
  categories: string[];
}

export interface AuditChain {
  intact: boolean;
  checked: number;
  total: number;
  broken_at_id: number | null;
}

// ---------- KAVACH TRUSTLINE (Phase 11) ----------

export interface TrustlineStatus {
  provider: "twilio" | "mock";
  live: boolean;
  detail: string;
  configured_recipients: number;
  counts: { total: number; sent: number; delivered: number; failed: number; pending: number; simulated: number; in_app: number };
  webhook: {
    enabled: boolean;
    public_url_set: boolean;
    inbound_path: string;
    status_path: string;
    receipts_enabled: boolean;
    last_inbound_at: string | null;
    last_status_at: string | null;
    rejected_24h: number;
    duplicates_24h: number;
  };
  worker_seconds: number;
  max_attempts: number;
  reminder_hours: number;
  can_manage: boolean;
  can_remind: boolean;
}

export interface TrustlineMessage {
  id: number;
  event: string;
  category: string;
  recipient: string;
  to_masked: string;
  title: string;
  body: string;
  href: string;
  status: NotificationDelivery;
  provider: string;
  attempts: number;
  error: string;
  created_at: string;
  sent_at: string | null;
  delivered_at: string | null;
  next_attempt_at: string | null;
}

export interface TrustlineEventInfo {
  id: number;
  kind: "inbound" | "status" | "rejected" | "duplicate" | "simulated";
  provider: string;
  from_masked: string;
  user: string | null;
  command: string;
  outcome: string;
  detail: string;
  received_at: string;
}

export type TrustlineView = "all" | "pending" | "failed" | "incidents";

export interface TrustlineSimulation {
  command: string;
  outcome: string;
  reply: string;
  simulated: boolean;
}

export interface TrustlineCount {
  count: number;
  detail: string;
}
