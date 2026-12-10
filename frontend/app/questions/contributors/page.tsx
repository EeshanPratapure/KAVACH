import type { Metadata } from "next";

import { Contributors } from "@/components/questions/contributors";

export const metadata: Metadata = { title: "Setters & topics · Question Vault" };

export default function ContributorsPage() {
  return <Contributors />;
}
