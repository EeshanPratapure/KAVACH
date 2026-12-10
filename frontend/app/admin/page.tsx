import type { Metadata } from "next";

import { AdminConsole } from "@/components/portals/admin-console";

export const metadata: Metadata = { title: "Administration" };

export default function Page() {
  return <AdminConsole />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
