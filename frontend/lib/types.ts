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
