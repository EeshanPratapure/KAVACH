import type {
  AirlockCapsuleInfo,
  AirlockEventInfo,
  AirlockIssueResult,
  AirlockOverviewInfo,
  AccessOverview,
  AiStatus,
  ApprovalRoundInfo,
  ApprovalStatusInfo,
  AuditChain,
  AuditOverview,
  AuditPage,
  CentreOverview,
  CentrePackageInfo,
  CentrePackagesInfo,
  DashboardLive,
  DashboardSummary,
  Decision,
  DecisionResultInfo,
  DistributeResultInfo,
  DistributionExamInfo,
  DistributionOverviewInfo,
  EvidenceInfo,
  ForensicAnalysis,
  ForensicsOverviewInfo,
  InvestigationInfo,
  InvestigationStatus,
  ExamInfo,
  ExamInput,
  ExamSetup,
  GenerateInput,
  GenerateResult,
  HealthResponse,
  NotificationInfo,
  NotificationStatusInfo,
  TrustlineCount,
  TrustlineEventInfo,
  TrustlineMessage,
  TrustlineSimulation,
  TrustlineStatus,
  TrustlineView,
  OcrResult,
  OcrStatus,
  OverviewResponse,
  PackageVerifyResult,
  PaperInfo,
  PaperVariantInfo,
  ParsedQuestion,
  Question,
  QuestionInput,
  QuestionPage,
  QuestionQuery,
  QuestionStats,
  Readiness,
  ReplaceResult,
  RegistryEntry,
  RegistryEntryPage,
  RegistryVerifyReport,
  ReplacementCandidate,
  ReviewAction,
  ReviewPackage,
  ReviewResult,
  SessionInfo,
  SetterInfo,
  SetterOverview,
  SignedManifestInfo,
  TopicInfo,
  TransferMedium,
  TrusteeKey,
  TrusteeOverview,
  VerifyReport,
} from "@/lib/types";

/** Where the browser sends API requests. "same-origin" (the Vercel deployment) means this site's own /api/*,
 *  which Next.js forwards to the backend (KAVACH_API_ORIGIN) so the session cookie stays first-party. */
const RAW_API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const API_BASE_URL = RAW_API_URL === "same-origin" ? "" : RAW_API_URL.replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    public status?: number,
    /** Structured `detail` from the API, when it sent an object (e.g. a paper shortage report). */
    public data?: unknown,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Fired when the API answers 401 (session missing or expired) so the app can return to sign-in. */
export const UNAUTHORIZED_EVENT = "kavach:unauthorized";

/** Fetch JSON from the KAVACH backend with a timeout and readable errors.
 *  The session lives in an httpOnly cookie, so every request is sent with credentials. */
export async function apiFetch<T>(path: string, init: RequestInit = {}, timeoutMs = 8000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: init.signal ?? controller.signal,
      credentials: "include",
      headers: { Accept: "application/json", ...init.headers },
    });
    if (!res.ok) {
      let detail = res.statusText;
      let data: unknown;
      try {
        const body = await res.json();
        if (typeof body?.detail === "string") detail = body.detail;
        else if (body?.detail && typeof body.detail === "object" && typeof body.detail.message === "string") {
          detail = body.detail.message;
          data = body.detail;
        }
        // FastAPI validation errors: [{loc, msg}, ...] -> first readable message
        else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
          detail = String(body.detail[0].msg).replace(/^Value error, /, "");
        }
      } catch {
        /* response had no JSON body */
      }
      if (res.status === 401 && !path.startsWith("/api/auth/") && typeof window !== "undefined") {
        window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      }
      throw new ApiError(detail || `Request failed (${res.status})`, res.status, data);
    }
    if (res.status === 204) return undefined as T;
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("The KAVACH API did not respond in time.");
    }
    throw new ApiError(`Cannot reach the KAVACH API at ${API_BASE_URL || "this site's /api"}. Is the backend running?`);
  } finally {
    clearTimeout(timer);
  }
}

/** Send a JSON body (POST/PATCH) or no body (DELETE). */
function send<T>(path: string, method: string, body?: unknown, timeoutMs?: number): Promise<T> {
  return apiFetch<T>(
    path,
    {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    },
    timeoutMs,
  );
}

function toQuery(params: object): string {
  const q = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== "" && value !== null && value !== false) q.set(key, String(value));
  }
  const s = q.toString();
  return s ? `?${s}` : "";
}

/** Download a protected file (sent with the session cookie) and save it under `filename`. */
export async function downloadFile(path: string, filename: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}${path}`, { credentials: "include" });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
    } catch {
      /* not JSON */
    }
    if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
    throw new ApiError(detail || `Download failed (${res.status})`, res.status);
  }
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export const api = {
  // Sign-in (Phase 4)
  me: () => apiFetch<SessionInfo>("/api/auth/me"),
  login: (username: string, password: string) => send<SessionInfo>("/api/auth/login", "POST", { username, password }),
  logout: () => send<void>("/api/auth/logout", "POST"),
  changePassword: (current_password: string, new_password: string) =>
    send<void>("/api/auth/change-password", "POST", { current_password, new_password }),

  // Role dashboards (Phase 4)
  setterOverview: () => apiFetch<SetterOverview>("/api/setter/overview"),
  readiness: () => apiFetch<Readiness>("/api/controller/readiness"),
  accessOverview: () => apiFetch<AccessOverview>("/api/admin/access"),
  auditOverview: () => apiFetch<AuditOverview>("/api/audit/overview"),
  // Phase 10: Audit Logs page (Super Admin + Audit Officer)
  auditEvents: (params: { category?: string; severity?: string; q?: string; before_id?: number; limit?: number }) =>
    apiFetch<AuditPage>(`/api/audit/events${toQuery(params)}`),
  verifyAuditChain: () => apiFetch<AuditChain>("/api/audit/verify"),
  trusteeOverview: () => apiFetch<TrusteeOverview>("/api/trustee/overview"),
  centreOverview: () => apiFetch<CentreOverview>("/api/centre/overview"),

  // Paper Generator (Phase 5) — Exam Controller only
  examSetup: () => apiFetch<ExamSetup>("/api/exams/setup"),
  exams: () => apiFetch<ExamInfo[]>("/api/exams"),
  exam: (id: number) => apiFetch<ExamInfo>(`/api/exams/${id}`),
  createExam: (input: ExamInput) => send<ExamInfo>("/api/exams", "POST", input),
  updateExam: (id: number, input: Partial<ExamInput>) => send<ExamInfo>(`/api/exams/${id}`, "PATCH", input),
  deleteExam: (id: number) => send<void>(`/api/exams/${id}`, "DELETE"),
  paper: (examId: number) => apiFetch<PaperInfo>(`/api/exams/${examId}/paper`),
  generatePaper: (examId: number) => send<PaperInfo>(`/api/exams/${examId}/paper/generate`, "POST", undefined, 30_000),
  replacementCandidates: (examId: number, position: number) =>
    apiFetch<ReplacementCandidate[]>(`/api/exams/${examId}/paper/items/${position}/candidates`),
  replaceQuestion: (examId: number, position: number, questionId?: number) =>
    send<ReplaceResult>(`/api/exams/${examId}/paper/items/${position}/replace`, "POST", { question_id: questionId ?? null }),
  finalisePaper: (examId: number) => send<PaperInfo>(`/api/exams/${examId}/paper/finalise`, "POST", undefined, 60_000),
  reopenPaper: (examId: number) => send<PaperInfo>(`/api/exams/${examId}/paper/reopen`, "POST"),
  paperVariants: (examId: number) => apiFetch<PaperVariantInfo[]>(`/api/exams/${examId}/paper/variants`),

  // Trustee approval (Phase 6)
  approvalStatus: (examId: number) => apiFetch<ApprovalStatusInfo>(`/api/approvals/exams/${examId}`),
  // Phase 7: centre distribution (controller / oversight)
  distributionExams: () => apiFetch<DistributionExamInfo[]>("/api/distribution/exams", {}, 20_000),
  distributionOverview: (examId: number) => apiFetch<DistributionOverviewInfo>(`/api/distribution/exams/${examId}`, {}, 20_000),
  distribute: (examId: number, centreIds: number[] | null) =>
    send<DistributeResultInfo>(`/api/distribution/exams/${examId}/packages`, "POST", { centre_ids: centreIds }, 120_000),
  retryPackage: (packageId: number, reason: string) =>
    send<CentrePackageInfo>(`/api/distribution/packages/${packageId}/retry`, "POST", { reason }, 30_000),
  recordTransfer: (packageId: number, medium: TransferMedium, reference: string) =>
    send<CentrePackageInfo>(`/api/distribution/packages/${packageId}/transfer`, "POST", { medium, reference }),
  exportOfflinePackage: (packageId: number, code: string) =>
    downloadFile(`/api/distribution/packages/${packageId}/file`, `${code}.kvpkg`),
  // Phase 8: AIRLOCK control (controller manages; admin/auditor read)
  airlockOverview: (examId: number | null) =>
    apiFetch<AirlockOverviewInfo>(`/api/airlock/overview${examId ? `?exam_id=${examId}` : ""}`, {}, 20_000),
  issueCapsules: (examId: number, centreIds: number[] | null) =>
    send<AirlockIssueResult>(`/api/airlock/exams/${examId}/capsules`, "POST", { centre_ids: centreIds }, 120_000),
  revokeCapsule: (capsuleId: number, reason: string) => send<AirlockCapsuleInfo>(`/api/airlock/capsules/${capsuleId}/revoke`, "POST", { reason }),
  exportCapsule: (capsuleId: number, code: string) => downloadFile(`/api/airlock/capsules/${capsuleId}/file`, `${code}.kvtac`),
  exportRevocations: (centreId: number, code: string) =>
    downloadFile(`/api/airlock/centres/${centreId}/revocations`, `revocations-${code}.json`),
  airlockEvents: (centreId: number) => apiFetch<AirlockEventInfo[]>(`/api/airlock/centres/${centreId}/events`),
  // Phase 9: Paper DNA registry and leak investigations (Audit Officer only)
  forensicsOverview: () => apiFetch<ForensicsOverviewInfo>("/api/forensics/overview", {}, 20_000),
  registryVariants: (recordId: number, q: string, page: number) =>
    apiFetch<RegistryEntryPage>(`/api/forensics/registry/records/${recordId}/variants${toQuery({ q, page, page_size: 20 })}`),
  registryLookup: (q: string) => apiFetch<RegistryEntry[]>(`/api/forensics/registry/lookup${toQuery({ q })}`),
  verifyRegistry: (recordId: number) =>
    send<RegistryVerifyReport>(`/api/forensics/registry/records/${recordId}/verify`, "POST", undefined, 60_000),
  createInvestigation: (input: { title: string; description: string; exam_id: number | null }) =>
    send<InvestigationInfo>("/api/forensics/investigations", "POST", input),
  investigation: (id: number) => apiFetch<InvestigationInfo>(`/api/forensics/investigations/${id}`, {}, 20_000),
  setInvestigationStatus: (id: number, status: InvestigationStatus, reason: string) =>
    send<InvestigationInfo>(`/api/forensics/investigations/${id}`, "PATCH", { status, reason }),
  addInvestigationNote: (id: number, text: string) =>
    send<InvestigationInfo>(`/api/forensics/investigations/${id}/notes`, "POST", { text }),
  uploadEvidence: (id: number, file: File) => {
    const form = new FormData();
    form.append("file", file);
    // Images and scanned PDFs go through PaddleOCR; the first run loads its models.
    return apiFetch<EvidenceInfo>(`/api/forensics/investigations/${id}/evidence`, { method: "POST", body: form }, 300_000);
  },
  reviewEvidenceText: (id: number, evidenceId: number, text: string) =>
    send<EvidenceInfo>(`/api/forensics/investigations/${id}/evidence/${evidenceId}/review`, "PUT", { text }, 60_000),
  analyseEvidence: (id: number, evidenceId: number, source: "ocr" | "reviewed") =>
    send<EvidenceInfo>(`/api/forensics/investigations/${id}/evidence/${evidenceId}/analyse`, "POST", { source }, 60_000),
  /** The original evidence file as a Blob (decrypted and hash-checked by the API; the access is logged). */
  evidenceBlob: async (id: number, evidenceId: number): Promise<Blob> => {
    const res = await fetch(`${API_BASE_URL}/api/forensics/investigations/${id}/evidence/${evidenceId}/file`, { credentials: "include" });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        if (typeof body?.detail === "string") detail = body.detail;
      } catch {
        /* not JSON */
      }
      if (res.status === 401) window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
      throw new ApiError(detail || `Could not open the evidence (${res.status})`, res.status);
    }
    return res.blob();
  },
  forensicAnalysis: (id: number, analysisId: number) =>
    apiFetch<ForensicAnalysis>(`/api/forensics/investigations/${id}/analyses/${analysisId}`),
  investigationReport: (id: number, code: string) =>
    downloadFile(`/api/forensics/investigations/${id}/report.pdf`, `${code}-report.pdf`),
  // Phase 7: centre operator (own centre only)
  myPackages: () => apiFetch<CentrePackagesInfo>("/api/centre/packages"),
  packageManifest: (packageId: number) => apiFetch<SignedManifestInfo>(`/api/centre/packages/${packageId}/manifest`),
  verifyPackage: (packageId: number, body: { ciphertext_sha256: string; size: number; client_signature: "valid" | "invalid" | "unsupported" }) =>
    send<PackageVerifyResult>(`/api/centre/packages/${packageId}/verify`, "POST", body, 60_000),
  submitForApproval: (examId: number) => send<ApprovalStatusInfo>(`/api/approvals/exams/${examId}/submit`, "POST"),
  withdrawApproval: (examId: number, reason: string) =>
    send<ApprovalStatusInfo>(`/api/approvals/exams/${examId}/withdraw`, "POST", { reason }),
  approvalRounds: () => apiFetch<ApprovalRoundInfo[]>("/api/approvals/rounds"),
  approvalRound: (roundId: number) => apiFetch<ApprovalRoundInfo>(`/api/approvals/rounds/${roundId}`),
  reviewRound: (roundId: number) => send<ReviewPackage>(`/api/approvals/rounds/${roundId}/review`, "POST", undefined, 20_000),
  decideRound: (roundId: number, body: { decision: Decision; comment: string; package_sha256: string; review_token: string }) =>
    send<DecisionResultInfo>(`/api/approvals/rounds/${roundId}/decision`, "POST", body, 20_000),
  verifyRound: (roundId: number) => apiFetch<VerifyReport>(`/api/approvals/rounds/${roundId}/verify`),
  trusteeKeys: () => apiFetch<TrusteeKey[]>("/api/approvals/public-keys"),

  // Notifications (Phase 6)
  notificationStatus: () => apiFetch<NotificationStatusInfo>("/api/notifications/status"),
  notificationLog: () => apiFetch<NotificationInfo[]>("/api/notifications"),

  // KAVACH TRUSTLINE (Phase 11): WhatsApp status, history, webhook health and tests
  trustlineStatus: () => apiFetch<TrustlineStatus>("/api/trustline/status"),
  trustlineMessages: (view: TrustlineView = "all", limit = 12) =>
    apiFetch<TrustlineMessage[]>(`/api/trustline/messages${toQuery({ view, limit })}`),
  trustlineEvents: () => apiFetch<TrustlineEventInfo[]>("/api/trustline/events?limit=8"),
  trustlineSimulate: (text: string) => send<TrustlineSimulation>("/api/trustline/simulate", "POST", { text }),
  trustlineTest: () => send<TrustlineMessage>("/api/trustline/test", "POST", {}),
  /** One test message to every linked WhatsApp number. */
  trustlineTestAll: () => send<TrustlineMessage[]>("/api/trustline/test-all", "POST", {}),
  trustlineRetry: () => send<TrustlineCount>("/api/trustline/retry", "POST"),
  trustlineReminders: () => send<TrustlineCount>("/api/trustline/reminders", "POST"),
  myNotifications: () => apiFetch<NotificationInfo[]>("/api/notifications/mine"),
  markNotificationsRead: () => send<void>("/api/notifications/mine/read", "POST"),

  health: () => apiFetch<HealthResponse>("/api/health"),
  overview: () => apiFetch<OverviewResponse>("/api/system/overview"),
  dashboard: () => apiFetch<DashboardSummary>("/api/dashboard/summary"),
  dashboardLive: () => apiFetch<DashboardLive>("/api/dashboard/live"),

  // Question Vault (Phase 3)
  questions: (query: QuestionQuery) => apiFetch<QuestionPage>(`/api/questions${toQuery(query)}`),
  questionStats: () => apiFetch<QuestionStats>("/api/questions/stats"),
  question: (id: number) => apiFetch<Question>(`/api/questions/${id}`),
  createQuestion: (input: QuestionInput) => send<Question>("/api/questions", "POST", input),
  createQuestions: (items: QuestionInput[]) =>
    send<{ created: Question[]; duplicates_flagged: number }>("/api/questions/bulk", "POST", { items }),
  updateQuestion: (id: number, input: Partial<QuestionInput>) => send<Question>(`/api/questions/${id}`, "PATCH", input),
  deleteQuestion: (id: number) => send<void>(`/api/questions/${id}`, "DELETE"),
  reviewQuestions: (ids: number[], action: ReviewAction, note = "") =>
    send<ReviewResult>("/api/questions/review", "POST", { ids, action, note }),
  scanDuplicates: () =>
    send<{ checked: number; newly_flagged: number; suspected_total: number }>(
      "/api/questions/scan-duplicates",
      "POST",
      undefined,
      60_000,
    ),
  aiStatus: () => apiFetch<AiStatus>("/api/questions/ai-status"),
  generateQuestions: (input: GenerateInput) => send<GenerateResult>("/api/questions/generate", "POST", input, 150_000),
  ocrStatus: () => apiFetch<OcrStatus>("/api/questions/ocr-status"),
  ocrUpload: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    // The first OCR run loads the PaddleOCR models, which can take a while.
    return apiFetch<OcrResult>("/api/questions/ocr", { method: "POST", body: form }, 300_000);
  },
  parseText: (text: string) => send<{ candidates: ParsedQuestion[] }>("/api/questions/parse", "POST", { text }),
  topics: () => apiFetch<TopicInfo[]>("/api/topics"),
  updateTopic: (id: number, input: { name?: string; description?: string }) =>
    send<TopicInfo>(`/api/topics/${id}`, "PATCH", input),
  setters: () => apiFetch<SetterInfo[]>("/api/setters"),
};
