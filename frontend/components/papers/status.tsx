import { CheckCircle2, CircleDashed, Clock3, FilePen, Lock, XCircle } from "lucide-react";

import { StatusBadge } from "@/components/kavach/status-badge";
import type { PaperStatus } from "@/lib/types";

/** Paper lifecycle badge (icon + label, never colour alone). */
export function PaperStatusBadge({ status }: { status: PaperStatus | null }) {
  if (status === null) return <StatusBadge tone="neutral" icon={<CircleDashed />}>No paper</StatusBadge>;
  if (status === "draft") return <StatusBadge tone="warning" icon={<FilePen />}>Draft</StatusBadge>;
  if (status === "finalised") return <StatusBadge tone="info" icon={<Lock />}>Finalised</StatusBadge>;
  if (status === "pending_approval") return <StatusBadge tone="warning" icon={<Clock3 />}>Awaiting trustees</StatusBadge>;
  if (status === "approved") return <StatusBadge tone="success" icon={<CheckCircle2 />}>Approved</StatusBadge>;
  if (status === "rejected") return <StatusBadge tone="danger" icon={<XCircle />}>Rejected</StatusBadge>;
  return <StatusBadge tone="info">{status.replace("_", " ")}</StatusBadge>;
}
