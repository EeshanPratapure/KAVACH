import { CheckCheck, CheckCircle2, Clock3, FlaskConical, Inbox, MessageSquareReply, RotateCw, XCircle } from "lucide-react";

import { StatusBadge } from "@/components/kavach/status-badge";
import type { NotificationDelivery } from "@/lib/types";

/** One badge per message status (Phase 6 log and TRUSTLINE). Simulated is never shown as delivered. */
export function DeliveryBadge({ status }: { status: NotificationDelivery }) {
  switch (status) {
    case "sent":
      return <StatusBadge tone="info" icon={<CheckCircle2 />}>Sent</StatusBadge>;
    case "delivered":
      return <StatusBadge tone="success" icon={<CheckCheck />}>Delivered</StatusBadge>;
    case "read":
      return <StatusBadge tone="success" icon={<CheckCheck />}>Read</StatusBadge>;
    case "failed":
      return <StatusBadge tone="danger" icon={<XCircle />}>Failed</StatusBadge>;
    case "queued":
      return <StatusBadge tone="info" icon={<Clock3 />}>Sending</StatusBadge>;
    case "retrying":
      return <StatusBadge tone="warning" icon={<RotateCw />}>Retrying</StatusBadge>;
    case "in_app":
      return <StatusBadge tone="neutral" icon={<Inbox />}>In-app only</StatusBadge>;
    case "replied":
      return <StatusBadge tone="info" icon={<MessageSquareReply />}>Reply</StatusBadge>;
    default:
      return <StatusBadge tone="neutral" icon={<FlaskConical />}>Simulated</StatusBadge>;
  }
}
