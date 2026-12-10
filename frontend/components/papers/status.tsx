import { CircleDashed, FilePen, Lock } from "lucide-react";

import { StatusBadge } from "@/components/kavach/status-badge";
import type { PaperStatus } from "@/lib/types";

/** Paper lifecycle badge (icon + label, never colour alone). */
export function PaperStatusBadge({ status }: { status: PaperStatus | null }) {
  if (status === null) return <StatusBadge tone="neutral" icon={<CircleDashed />}>No paper</StatusBadge>;
  if (status === "draft") return <StatusBadge tone="warning" icon={<FilePen />}>Draft</StatusBadge>;
  if (status === "finalised") return <StatusBadge tone="success" icon={<Lock />}>Finalised</StatusBadge>;
  return <StatusBadge tone="info">{status.replace("_", " ")}</StatusBadge>;
}
