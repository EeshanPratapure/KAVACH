import type { Metadata } from "next";

import { AuditOverviewPage } from "@/components/portals/audit-overview";

export const metadata: Metadata = { title: "Audit Overview" };

export default function Page() {
  return <AuditOverviewPage />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
