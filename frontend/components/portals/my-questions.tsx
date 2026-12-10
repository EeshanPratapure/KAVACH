"use client";

import { ListChecks, Plus } from "lucide-react";
import { useState } from "react";

import { PageHeader } from "@/components/kavach/page-header";
import { QuestionSheet } from "@/components/questions/question-sheet";
import { QuestionTable } from "@/components/questions/question-table";
import { VaultProvider } from "@/components/questions/vault-context";
import { Button } from "@/components/ui/button";

/** A setter's own questions: create, edit drafts, submit, and resubmit rejected ones. */
export function MyQuestions() {
  const [creating, setCreating] = useState(false);
  return (
    <VaultProvider>
      <div className="flex flex-col gap-6">
        <PageHeader
          eyebrow="Question Setter"
          title="My questions"
          icon={ListChecks}
          description="Drafts and rejected questions can be edited. Submitted questions are locked while the Exam Controller reviews them."
          actions={
            <Button onClick={() => setCreating(true)}>
              <Plus /> New question
            </Button>
          }
        />
        <QuestionTable
          actions={["submit"]}
          emptyTitle="You haven't written any questions yet"
          emptyDescription="Start with “New question”. Save it as a draft or submit it straight to the Exam Controller."
        />
        <QuestionSheet open={creating} onOpenChange={setCreating} />
      </div>
    </VaultProvider>
  );
}
