"use client";

import { FileQuestion } from "lucide-react";
import Link from "next/link";
import { use } from "react";

import { EmptyState } from "@/components/kavach/empty-state";
import { Button } from "@/components/ui/button";

import { ExamWorkspace } from "./exam-workspace";

export function ExamRoute({ params }: { params: Promise<{ examId: string }> }) {
  const { examId } = use(params);
  const id = Number(examId);
  if (!Number.isInteger(id) || id <= 0) {
    return (
      <EmptyState icon={FileQuestion} title="Exam not found" description="That link doesn't point to an exam."
        action={<Button nativeButton={false} render={<Link href="/papers" />}>All exams</Button>} />
    );
  }
  return <ExamWorkspace key={id} examId={id} />;
}
