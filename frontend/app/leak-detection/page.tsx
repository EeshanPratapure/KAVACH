import type { Metadata } from "next";

import { InvestigationsConsole } from "@/components/forensics/investigations-console";

export const metadata: Metadata = { title: "Leak Investigation" };

export default function Page() {
  return <InvestigationsConsole />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
