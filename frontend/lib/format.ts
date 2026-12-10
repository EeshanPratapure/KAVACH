/** Shared formatting helpers (Indian locale). */

export const formatNumber = (n: number) => n.toLocaleString("en-IN");

export const formatPercent = (n: number, digits = 1) => `${n.toFixed(digits)}%`;

export function initials(name: string): string {
  const parts = name
    .replace(/^(Dr|Prof|Shri|Smt|Ms|Mr|Mrs)\.?\s+/i, "")
    .split(/\s+/)
    .filter(Boolean);
  return ((parts[0]?.[0] ?? "") + (parts.at(-1)?.[0] ?? "")).toUpperCase();
}

/** "just now", "12 min ago", "3 h ago", "2 days ago"; future dates as "in 12 days". */
export function relativeTime(iso: string, now = Date.now()): string {
  const diff = new Date(iso).getTime() - now;
  const abs = Math.abs(diff);
  const future = diff > 0;
  const min = Math.round(abs / 60_000);
  let text: string;
  if (min < 1) return "just now";
  if (min < 60) text = `${min} min`;
  else if (min < 60 * 24) text = `${Math.round(min / 60)} h`;
  else {
    const days = Math.round(min / (60 * 24));
    text = `${days} day${days === 1 ? "" : "s"}`;
  }
  return future ? `in ${text}` : `${text} ago`;
}

export const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });

export const formatTime = (iso: string) =>
  new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
