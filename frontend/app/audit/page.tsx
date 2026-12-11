import type { Metadata } from "next";

import { AuditLogPage } from "@/components/audit/audit-log";

export const metadata: Metadata = { title: "Audit Logs" };

export default function Page() {
  return <AuditLogPage />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
