import type { Metadata } from "next";

import { DistributionConsole } from "@/components/distribution/distribution-console";

export const metadata: Metadata = { title: "Centre Distribution" };

export default function Page() {
  return <DistributionConsole />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
