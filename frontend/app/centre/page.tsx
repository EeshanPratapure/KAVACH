import type { Metadata } from "next";

import { CentreDesk } from "@/components/portals/centre-desk";

export const metadata: Metadata = { title: "Centre Desk" };

export default function Page() {
  return <CentreDesk />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
