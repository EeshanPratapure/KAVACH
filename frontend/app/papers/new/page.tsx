import type { Metadata } from "next";

import { NewExam } from "@/components/papers/new-exam";

export const metadata: Metadata = { title: "New examination" };

export default function Page() {
  return <NewExam />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
