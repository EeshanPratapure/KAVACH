import { Bot, Check, Clock3, Copy, FilePen, FileScan, Keyboard, Sprout, X } from "lucide-react";

import { StatusBadge } from "@/components/kavach/status-badge";
import type { Difficulty, DuplicateInfo, QuestionSource, QuestionStatus } from "@/lib/types";

const STATUS = {
  draft: { tone: "neutral", label: "Draft", icon: FilePen },
  pending: { tone: "warning", label: "Pending", icon: Clock3 },
  approved: { tone: "success", label: "Approved", icon: Check },
  rejected: { tone: "danger", label: "Rejected", icon: X },
} as const;

export function QuestionStatusBadge({ status }: { status: QuestionStatus }) {
  const s = STATUS[status];
  const Icon = s.icon;
  return (
    <StatusBadge tone={s.tone} icon={<Icon className="size-3" />}>
      {s.label}
    </StatusBadge>
  );
}

const DIFFICULTY_DOT: Record<Difficulty, string> = {
  easy: "bg-viz-easy",
  medium: "bg-viz-medium",
  hard: "bg-viz-hard",
};

export function DifficultyLabel({ difficulty }: { difficulty: Difficulty }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground capitalize">
      <span className={`size-2 rounded-full ${DIFFICULTY_DOT[difficulty]}`} aria-hidden />
      {difficulty}
    </span>
  );
}

const SOURCE = {
  manual: { label: "Manual", icon: Keyboard },
  ai: { label: "AI draft", icon: Bot },
  ocr: { label: "OCR import", icon: FileScan },
  seed: { label: "Sample", icon: Sprout },
} as const;

export function SourceLabel({ source }: { source: QuestionSource }) {
  const s = SOURCE[source];
  const Icon = s.icon;
  return (
    <span className="inline-flex items-center gap-1.5 text-xs whitespace-nowrap text-muted-foreground">
      <Icon className="size-3.5 text-subtle" aria-hidden />
      {s.label}
    </span>
  );
}

export function DuplicateBadge({ duplicate }: { duplicate: DuplicateInfo }) {
  if (duplicate.status === "none") return null;
  if (duplicate.status === "cleared") {
    return (
      <StatusBadge tone="neutral" icon={<Check className="size-3" />}>
        Duplicate cleared
      </StatusBadge>
    );
  }
  return (
    <StatusBadge tone="warning" icon={<Copy className="size-3" />}>
      {duplicate.kind === "exact" ? "Exact duplicate" : `Similar ${duplicate.score ?? ""}%`}
      {duplicate.of_code ? ` of ${duplicate.of_code}` : ""}
    </StatusBadge>
  );
}
