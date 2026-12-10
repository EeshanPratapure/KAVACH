import type { Metadata } from "next";

import { AirlockConsole } from "@/components/airlock/airlock-console";

export const metadata: Metadata = { title: "AIRLOCK Control" };

export default function Page() {
  return <AirlockConsole />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
