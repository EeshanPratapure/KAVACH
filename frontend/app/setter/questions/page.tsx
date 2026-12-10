import type { Metadata } from "next";

import { MyQuestions } from "@/components/portals/my-questions";

export const metadata: Metadata = { title: "My Questions" };

export default function Page() {
  return <MyQuestions />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
