import type { Metadata } from "next";

import { OcrImport } from "@/components/questions/ocr-import";

export const metadata: Metadata = { title: "Import document · Question Vault" };

export default function ImportPage() {
  return <OcrImport />;
}

// Pages wait for the sign-in check in AuthGate, so navigation into them can't be instant.
export const instant = false;
