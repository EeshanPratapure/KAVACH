import type { Metadata } from "next";

import { SetterDashboard } from "@/components/portals/setter-dashboard";

export const metadata: Metadata = { title: "My Dashboard" };

export default function Page() {
  return <SetterDashboard />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
