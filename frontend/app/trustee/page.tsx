import type { Metadata } from "next";

import { TrusteeDesk } from "@/components/portals/trustee-desk";

export const metadata: Metadata = { title: "Trustee Desk" };

export default function Page() {
  return <TrusteeDesk />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
