import type { Metadata } from "next";

import { QuestionTable } from "@/components/questions/question-table";

export const metadata: Metadata = { title: "Question Vault" };

export default function QuestionBankPage() {
  return (
    <QuestionTable
      emptyDescription="Create a question, generate drafts with AI or import a document to get started."
    />
  );
}
