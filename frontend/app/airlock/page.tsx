import type { Metadata } from "next";

import { AirlockVault } from "@/components/airlock/airlock-vault";

export const metadata: Metadata = { title: "AIRLOCK Vault" };

/** The offline centre's vault. It renders without the sign-in gate so it keeps working when the KAVACH
 *  server is unreachable; every server action it takes still needs a signed-in operator. */
export default function Page() {
  return <AirlockVault />;
}
