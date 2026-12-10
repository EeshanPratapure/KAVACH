import type { Metadata } from "next";

import { Contributors } from "@/components/questions/contributors";

export const metadata: Metadata = { title: "Setters & topics · Question Vault" };

export default function ContributorsPage() {
  return <Contributors />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
