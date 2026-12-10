import type { DashboardSummary, HealthResponse, OverviewResponse } from "@/lib/types";

export const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(
    message: string,
    public status?: number,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

/** Fetch JSON from the KAVACH backend with a timeout and readable errors. */
export async function apiFetch<T>(path: string, init: RequestInit = {}, timeoutMs = 8000): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      signal: init.signal ?? controller.signal,
      headers: { Accept: "application/json", ...init.headers },
    });
    if (!res.ok) {
      let detail = res.statusText;
      try {
        const body = await res.json();
        detail = typeof body?.detail === "string" ? body.detail : detail;
      } catch {
        /* response had no JSON body */
      }
      throw new ApiError(detail || `Request failed (${res.status})`, res.status);
    }
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError("The KAVACH API did not respond in time.");
    }
    throw new ApiError(`Cannot reach the KAVACH API at ${API_BASE_URL}. Is the backend running?`);
  } finally {
    clearTimeout(timer);
  }
}

export const api = {
  health: () => apiFetch<HealthResponse>("/api/health"),
  overview: () => apiFetch<OverviewResponse>("/api/system/overview"),
  dashboard: () => apiFetch<DashboardSummary>("/api/dashboard/summary"),
};
