import type { Metadata } from "next";

import { AiGenerator } from "@/components/questions/ai-generator";

export const metadata: Metadata = { title: "Generate with AI · Question Vault" };

export default function GeneratePage() {
  return <AiGenerator />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
