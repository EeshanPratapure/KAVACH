import type { Metadata } from "next";

import { ControllerDesk } from "@/components/portals/controller-desk";

export const metadata: Metadata = { title: "Controller Desk" };

export default function Page() {
  return <ControllerDesk />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
