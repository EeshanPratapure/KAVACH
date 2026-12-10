import type { Metadata } from "next";

import { PapersHome } from "@/components/papers/papers-home";

export const metadata: Metadata = { title: "Paper Generator" };

export default function Page() {
  return <PapersHome />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
