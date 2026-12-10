import type { ReactNode } from "react";

import { VaultShell } from "@/components/questions/vault-shell";

export default function QuestionVaultLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <VaultShell>{children}</VaultShell>;
}
