"use client";

import { RotateCw, ServerCrash } from "lucide-react";

import { Button } from "@/components/ui/button";

import { EmptyState } from "./empty-state";

/** Standard error state when the backend can't be reached. */
export function ApiErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <EmptyState
      tone="danger"
      icon={ServerCrash}
      title="Couldn't load data from the KAVACH API"
      description={
        <div className="flex flex-col gap-3">
          <span>{error.message}</span>
          <code className="mx-auto rounded-md bg-white/[0.04] px-2.5 py-1.5 font-mono text-xs text-muted-foreground ring-1 ring-border">
            cd backend; .\.venv\Scripts\Activate.ps1; uvicorn main:app --reload --port 8000
          </code>
        </div>
      }
      action={
        onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            <RotateCw /> Try again
          </Button>
        )
      }
    />
  );
}
