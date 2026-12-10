"use client";

import { Check, CopyCheck, Loader2, Send, Trash2, X } from "lucide-react";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Textarea } from "@/components/ui/textarea";
import { useAuth } from "@/components/kavach/auth";
import { formatDate, formatTime } from "@/lib/format";
import { hasPermission } from "@/lib/roles";
import type { Question, ReviewAction } from "@/lib/types";
import { api } from "@/services/api";

import { DuplicateBadge, QuestionStatusBadge, SourceLabel } from "./badges";
import { Notice } from "./notice";
import { emptyForm, formFromQuestion, QuestionForm, toInput, validateForm, type FormErrors } from "./question-form";
import { useVault } from "./vault-context";

interface QuestionSheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  /** Existing question to view/edit; omit to create a new one. */
  question?: Question | null;
}

export function QuestionSheet({ open, onOpenChange, question }: QuestionSheetProps) {
  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full gap-0 data-[side=right]:w-full data-[side=right]:sm:max-w-xl">
        {open && <SheetBody key={question?.id ?? "new"} initial={question ?? null} close={() => onOpenChange(false)} />}
      </SheetContent>
    </Sheet>
  );
}

function when(iso: string | null) {
  return iso ? `${formatDate(iso)}, ${formatTime(iso)}` : "—";
}

function SheetBody({ initial, close }: { initial: Question | null; close: () => void }) {
  const { topics, setters, changed, ownOnly } = useVault();
  const { user } = useAuth();
  // Reviewing is a separate permission; the server also refuses it for a question you wrote.
  const canReview = hasPermission(user, "questions.review");
  const [current, setCurrent] = useState<Question | null>(initial);
  const [form, setForm] = useState(() =>
    initial
      ? formFromQuestion(initial)
      : { ...emptyForm(), setter_id: ownOnly && setters[0] ? String(setters[0].id) : "" },
  );
  const [errors, setErrors] = useState<FormErrors>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ tone: "success" | "error" | "warning"; title: string; body?: string } | null>(null);
  const [note, setNote] = useState("");
  const [confirmDelete, setConfirmDelete] = useState(false);

  const isNew = current === null;
  const dirty = !isNew && JSON.stringify(form) !== JSON.stringify(formFromQuestion(current));

  async function run(label: string, task: () => Promise<void>) {
    setBusy(label);
    setMessage(null);
    try {
      await task();
    } catch (err) {
      setMessage({ tone: "error", title: "That didn't work", body: err instanceof Error ? err.message : String(err) });
    } finally {
      setBusy(null);
    }
  }

  function save(status?: "draft" | "pending") {
    const errs = validateForm(form);
    setErrors(errs);
    if (Object.keys(errs).length) return;
    void run(status ?? "save", async () => {
      if (isNew) {
        const created = await api.createQuestion({ ...toInput(form), status, source: "manual" });
        changed();
        setCurrent(created);
        setForm(formFromQuestion(created));
        setMessage(
          created.duplicate.status === "suspected"
            ? { tone: "warning", title: `${created.code} saved — possible duplicate`, body: "It is flagged for review and can't be approved until a reviewer clears the flag." }
            : { tone: "success", title: `${created.code} saved as ${created.status === "draft" ? "a draft" : "pending review"}` },
        );
      } else {
        const wasApproved = current.status === "approved";
        const updated = await api.updateQuestion(current.id, toInput(form));
        changed();
        setCurrent(updated);
        setForm(formFromQuestion(updated));
        setMessage({
          tone: updated.duplicate.status === "suspected" ? "warning" : "success",
          title: "Changes saved",
          body: [
            wasApproved && updated.status === "pending" ? "It was approved, so it has gone back to the review queue." : "",
            updated.duplicate.status === "suspected" ? "The edited text looks like a duplicate and is flagged for review." : "",
          ].filter(Boolean).join(" ") || undefined,
        });
      }
    });
  }

  function act(action: ReviewAction) {
    if (!current) return;
    if (action === "reject" && !note.trim()) {
      setMessage({ tone: "error", title: "Add a reason", body: "Write a short note explaining why the question is rejected." });
      return;
    }
    void run(action, async () => {
      const res = await api.reviewQuestions([current.id], action, note.trim());
      if (res.skipped.length) {
        setMessage({ tone: "error", title: "Not changed", body: res.skipped[0].reason });
        return;
      }
      changed();
      setCurrent(res.updated[0]);
      setNote("");
      const titles: Record<ReviewAction, string> = {
        submit: "Submitted for review",
        approve: "Approved — now available to the paper generator",
        reject: "Rejected",
        clear_duplicate: "Duplicate flag cleared",
      };
      setMessage({ tone: "success", title: titles[action] });
    });
  }

  function remove() {
    if (!current) return;
    void run("delete", async () => {
      await api.deleteQuestion(current.id);
      changed();
      close();
    });
  }

  const status = current?.status;
  const suspected = current?.duplicate.status === "suspected";
  // Setters may change only their drafts and rejected questions.
  const setterEditable = !current || status === "draft" || status === "rejected";
  const locked = ownOnly && !setterEditable;
  const canDelete = !!current && (ownOnly ? setterEditable : status !== "approved");

  return (
    <>
      <SheetHeader className="border-b border-border">
        <SheetTitle className="flex flex-wrap items-center gap-2">
          {isNew ? "New question" : <span className="font-mono">{current.code}</span>}
          {current && <QuestionStatusBadge status={current.status} />}
          {current && <DuplicateBadge duplicate={current.duplicate} />}
        </SheetTitle>
        <SheetDescription>
          {isNew
            ? "Save as a draft to finish later, or submit it straight to the review queue. Saving never approves a question."
            : `${current.topic.name} · ${current.setter.code} ${current.setter.name}`}
        </SheetDescription>
      </SheetHeader>

      <div className="flex-1 overflow-y-auto px-4 py-5">
        <div className="flex flex-col gap-5">
          {message && <Notice tone={message.tone} title={message.title}>{message.body}</Notice>}

          {current && (
            <dl className="grid grid-cols-2 gap-x-4 gap-y-2 rounded-lg bg-white/[0.02] p-3 text-xs ring-1 ring-border">
              <dt className="text-subtle">Source</dt>
              <dd className="flex items-center gap-1.5"><SourceLabel source={current.source} />
                {current.source_detail && <span className="truncate font-mono text-[11px] text-subtle">{current.source_detail}</span>}</dd>
              <dt className="text-subtle">Created</dt>
              <dd className="text-muted-foreground">{when(current.created_at)}</dd>
              <dt className="text-subtle">Last edited</dt>
              <dd className="text-muted-foreground">{when(current.updated_at)}</dd>
              <dt className="text-subtle">Reviewed</dt>
              <dd className="text-muted-foreground">{when(current.reviewed_at)}</dd>
              {current.review_note && (
                <>
                  <dt className="text-subtle">Review note</dt>
                  <dd className="text-muted-foreground">{current.review_note}</dd>
                </>
              )}
            </dl>
          )}

          {ownOnly && status === "rejected" && (
            <Notice tone="error" title="Returned by the Exam Controller">
              {current?.review_note ? <>&ldquo;{current.review_note}&rdquo; </> : null}
              Edit the question to fix it, then submit it again.
            </Notice>
          )}
          {ownOnly && status === "pending" && (
            <Notice tone="warning" title="Waiting for review">You can&apos;t edit it while the Exam Controller reviews it.</Notice>
          )}
          {ownOnly && status === "approved" && (
            <Notice tone="success" title="Approved">Approved questions are locked and may be used in a paper.</Notice>
          )}
          {suspected && current && (
            <Notice tone="warning" title={current.duplicate.kind === "exact" ? "Exact duplicate" : `Similar question (${current.duplicate.score}% match)`}>
              {ownOnly
                ? "It looks like a question already in the bank. The Exam Controller will compare them before it can be approved."
                : <>Matches {current.duplicate.of_code ?? "a question that was deleted"}. Compare them, then either clear the flag
                  (they are different questions) or reject this one. Nothing is deleted automatically.</>}
            </Notice>
          )}
          {!ownOnly && status === "approved" && (
            <Notice tone="warning" title="This question is approved">Saving changes sends it back to the review queue.</Notice>
          )}

          <QuestionForm idPrefix={current ? `q${current.id}` : "new"} value={form} onChange={setForm} errors={errors}
            topics={topics} setters={setters} disabled={!!busy || locked} />

          {canReview && current && (status === "pending" || status === "draft" || status === "approved" || suspected) && (
            <div className="flex flex-col gap-2">
              <Label htmlFor="review-note">Review note <span className="font-normal text-subtle">(required to reject)</span></Label>
              <Textarea id="review-note" value={note} onChange={(e) => setNote(e.target.value)} rows={2} maxLength={500}
                placeholder="e.g. Two options are correct" />
            </div>
          )}

          {current && canDelete && (
            <div className="rounded-lg p-3 ring-1 ring-danger/20">
              {confirmDelete ? (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-sm text-muted-foreground">Delete {current.code} permanently? This is recorded in the audit log.</p>
                  <div className="flex gap-2">
                    <Button variant="outline" size="sm" onClick={() => setConfirmDelete(false)}>Cancel</Button>
                    <Button variant="destructive" size="sm" onClick={remove} disabled={!!busy}>
                      {busy === "delete" ? <Loader2 className="animate-spin" /> : <Trash2 />} Delete
                    </Button>
                  </div>
                </div>
              ) : (
                <Button variant="ghost" size="sm" className="text-danger hover:text-danger" onClick={() => setConfirmDelete(true)}>
                  <Trash2 /> Delete question
                </Button>
              )}
            </div>
          )}
        </div>
      </div>

      <SheetFooter className="flex-row flex-wrap justify-end gap-2 border-t border-border">
        {isNew ? (
          <>
            <Button variant="outline" onClick={() => save("draft")} disabled={!!busy}>
              {busy === "draft" && <Loader2 className="animate-spin" />} Save draft
            </Button>
            <Button onClick={() => save("pending")} disabled={!!busy}>
              {busy === "pending" ? <Loader2 className="animate-spin" /> : <Send />} Submit for review
            </Button>
          </>
        ) : (
          <>
            {canReview && suspected && (
              <Button variant="outline" onClick={() => act("clear_duplicate")} disabled={!!busy}>
                <CopyCheck /> Not a duplicate
              </Button>
            )}
            {canReview && (status === "draft" || status === "pending" || status === "approved") && (
              <Button variant="outline" onClick={() => act("reject")} disabled={!!busy}>
                {busy === "reject" ? <Loader2 className="animate-spin" /> : <X />} Reject
              </Button>
            )}
            {dirty && !locked ? (
              <Button onClick={() => save()} disabled={!!busy}>
                {busy === "save" && <Loader2 className="animate-spin" />} Save changes
              </Button>
            ) : status === "draft" || status === "rejected" ? (
              <Button onClick={() => act("submit")} disabled={!!busy}>
                {busy === "submit" ? <Loader2 className="animate-spin" /> : <Send />} Submit for review
              </Button>
            ) : status === "pending" && canReview ? (
              <Button onClick={() => act("approve")} disabled={!!busy || suspected}
                title={suspected ? "Clear or reject the duplicate flag first" : undefined}>
                {busy === "approve" ? <Loader2 className="animate-spin" /> : <Check />} Approve
              </Button>
            ) : null}
          </>
        )}
      </SheetFooter>
    </>
  );
}
