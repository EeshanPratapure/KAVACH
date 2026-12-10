import type { Metadata } from "next";

import { NotificationsLog } from "@/components/approvals/notifications-log";

export const metadata: Metadata = { title: "Notifications" };

export default function Page() {
  return <NotificationsLog />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
