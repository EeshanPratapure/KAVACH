import type { Metadata } from "next";

import { ApprovalsRegister } from "@/components/approvals/approvals-register";

export const metadata: Metadata = { title: "Trustee Approval" };

export default function Page() {
  return <ApprovalsRegister />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
