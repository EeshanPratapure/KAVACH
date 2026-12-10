import { CommandCentre } from "@/components/dashboard/command-centre";

export default function CommandCentrePage() {
  return <CommandCentre />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
