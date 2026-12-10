"use client";

import { ArrowLeft, CalendarPlus } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ApiErrorState } from "@/components/kavach/api-error";
import { PageHeader } from "@/components/kavach/page-header";
import { Button } from "@/components/ui/button";
import { useApi } from "@/hooks/use-api";
import { api } from "@/services/api";

import { CardSkeleton } from "../portals/shared";
import { ExamForm } from "./exam-form";

export function NewExam() {
  const router = useRouter();
  const setup = useApi(api.examSetup);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader
        eyebrow="Paper Generator"
        title="New examination"
        icon={CalendarPlus}
        description="Set up the exam. You generate and review its paper on the next screen."
        actions={
          <Button variant="ghost" nativeButton={false} render={<Link href="/papers" />}>
            <ArrowLeft /> All exams
          </Button>
        }
      />
      {setup.error && !setup.data ? (
        <ApiErrorState error={setup.error} onRetry={() => void setup.refresh()} />
      ) : !setup.data ? (
        <CardSkeleton rows={8} />
      ) : (
        <ExamForm
          setup={setup.data}
          submitLabel="Create exam"
          onCancel={() => router.push("/papers")}
          onSubmit={async (input) => {
            const exam = await api.createExam(input);
            router.push(`/papers/${exam.id}`);
          }}
        />
      )}
    </div>
  );
}
