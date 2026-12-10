"use client";

import { FileScan, FileUp, Loader2, RefreshCw, Save } from "lucide-react";
import Link from "next/link";
import { useRef, useState } from "react";

import { HashDisplay } from "@/components/kavach/hash-display";
import { SectionCard } from "@/components/kavach/section-card";
import { StatusBadge } from "@/components/kavach/status-badge";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useApi } from "@/hooks/use-api";
import type { Difficulty, OcrResult, ParsedQuestion } from "@/lib/types";
import { api } from "@/services/api";

import { Notice } from "./notice";
import {
  DIFFICULTY_OPTIONS,
  QuestionForm,
  setterOptions,
  toInput,
  topicOptions,
  validateForm,
  type FormErrors,
  type QuestionFormValue,
} from "./question-form";
import { SimpleSelect } from "./simple-select";
import { useVault } from "./vault-context";

const ACCEPT = ".pdf,.png,.jpg,.jpeg";
const EXT = /\.(pdf|png|jpe?g)$/i;

interface Candidate {
  include: boolean;
  form: QuestionFormValue;
  warnings: string[];
  errors: FormErrors;
}

function toCandidate(p: ParsedQuestion): Candidate {
  const options = [...p.options];
  while (options.length < 4) options.push("");
  return {
    include: true,
    form: { text: p.text, subtopic: "", options, correct_index: p.correct_index, explanation: "", difficulty: "", topic_id: "", setter_id: "" },
    warnings: p.warnings,
    errors: {},
  };
}

export function OcrImport() {
  const { topics, setters, changed } = useVault();
  const status = useApi(api.ocrStatus);
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [fileError, setFileError] = useState<string | null>(null);
  const [busy, setBusy] = useState<"upload" | "parse" | "save" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [ocr, setOcr] = useState<OcrResult | null>(null);
  const [text, setText] = useState("");
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [topic, setTopic] = useState("");
  const [setter, setSetter] = useState("");
  const [difficulty, setDifficulty] = useState<Difficulty | "">("");
  const [saved, setSaved] = useState<{ count: number; flagged: number } | null>(null);
  const [metaError, setMetaError] = useState<string | null>(null);

  const maxMb = status.data?.max_mb ?? 10;

  function choose(f: File | undefined) {
    setFileError(null);
    setFile(null);
    if (!f) return;
    if (!EXT.test(f.name)) return setFileError("Choose a PDF, PNG or JPG file.");
    if (f.size > maxMb * 1024 * 1024) return setFileError(`The file is larger than ${maxMb} MB.`);
    if (f.size === 0) return setFileError("The file is empty.");
    setFile(f);
  }

  async function upload() {
    if (!file) return;
    setBusy("upload");
    setError(null);
    setSaved(null);
    try {
      const r = await api.ocrUpload(file);
      setOcr(r);
      setText(r.text);
      setCandidates(r.candidates.map(toCandidate));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function reparse() {
    setBusy("parse");
    setError(null);
    try {
      const r = await api.parseText(text);
      setCandidates(r.candidates.map(toCandidate));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  async function save() {
    if (!ocr) return;
    if (!topic || !setter || !difficulty) {
      setMetaError("Choose a topic, setter and difficulty for the imported questions.");
      return;
    }
    setMetaError(null);
    let invalid = false;
    const checked = candidates.map((c) => {
      if (!c.include) return c;
      const full = { ...c.form, topic_id: topic, setter_id: setter, difficulty };
      const errors = validateForm(full);
      if (Object.keys(errors).length) invalid = true;
      return { ...c, errors };
    });
    setCandidates(checked);
    const chosen = checked.filter((c) => c.include);
    if (invalid || !chosen.length) return;
    setBusy("save");
    setError(null);
    try {
      const detail = `${ocr.filename} · sha256 ${ocr.sha256.slice(0, 12)}`.slice(0, 200);
      const r = await api.createQuestions(
        chosen.map((c) => ({
          ...toInput({ ...c.form, topic_id: topic, setter_id: setter, difficulty }),
          status: "draft" as const,
          source: "ocr" as const,
          source_detail: detail,
        })),
      );
      setSaved({ count: r.created.length, flagged: r.duplicates_flagged });
      setCandidates([]);
      changed();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(null);
    }
  }

  const included = candidates.filter((c) => c.include).length;

  return (
    <div className="flex flex-col gap-4">
      <SectionCard
        title="1 · Upload a question paper"
        description="PDF, PNG or JPG. Text-based PDFs are read directly; scanned pages and images are read with PaddleOCR. The file itself is not stored — only its SHA-256 goes into the audit log."
        action={
          status.data ? (
            status.data.available ? <StatusBadge tone="success" dot>OCR ready</StatusBadge> : <StatusBadge tone="warning">OCR unavailable</StatusBadge>
          ) : undefined
        }
      >
        <div className="flex flex-col gap-4">
          {status.data && !status.data.available && <Notice tone="warning" title="PaddleOCR is unavailable">{status.data.detail}</Notice>}
          <div
            className="flex flex-col items-center gap-3 rounded-xl border border-dashed border-border-strong px-6 py-8 text-center"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              choose(e.dataTransfer.files?.[0]);
            }}
          >
            <FileUp className="size-6 text-subtle" aria-hidden />
            <div>
              <p className="text-sm text-foreground">{file ? file.name : "Drop a file here, or choose one"}</p>
              <p className="mt-1 text-xs text-subtle">
                {file ? `${(file.size / 1024).toFixed(0)} KB` : `Up to ${maxMb} MB${status.data ? ` · PDFs up to ${status.data.max_pdf_pages} pages` : ""}`}
              </p>
            </div>
            <input ref={input} type="file" accept={ACCEPT} className="sr-only" id="ocr-file" onChange={(e) => choose(e.target.files?.[0])} />
            <div className="flex gap-2">
              <Button variant="outline" onClick={() => input.current?.click()} disabled={busy === "upload"}>Choose file</Button>
              <Button onClick={() => void upload()} disabled={!file || busy === "upload"}>
                {busy === "upload" ? <Loader2 className="animate-spin" /> : <FileScan />} Extract text
              </Button>
            </div>
            {fileError && <p className="text-xs text-danger" role="alert">{fileError}</p>}
            {busy === "upload" && <p className="text-xs text-subtle">Reading the document… the first OCR run loads the models and can take a minute.</p>}
          </div>
          {error && <Notice tone="error" title="Something went wrong">{error}</Notice>}
          {saved && (
            <Notice tone={saved.flagged ? "warning" : "success"} title={`${saved.count} question${saved.count === 1 ? "" : "s"} saved as drafts`}>
              {saved.flagged ? `${saved.flagged} flagged as possible duplicates. ` : ""}
              OCR imports are never approved automatically — find them in the{" "}
              <Link href="/questions" className="text-primary underline-offset-2 hover:underline">question bank</Link> (source: OCR import) and submit them for review.
            </Notice>
          )}
        </div>
      </SectionCard>

      {ocr && (
        <SectionCard
          title="2 · Check the extracted text"
          description="Correct any OCR mistakes here, then detect questions again. Numbered questions with A–D options and an “Answer:” line are recognised."
          action={
            <Button size="sm" variant="outline" onClick={() => void reparse()} disabled={busy === "parse" || !text.trim()}>
              {busy === "parse" ? <Loader2 className="animate-spin" /> : <RefreshCw />} Detect questions again
            </Button>
          }
        >
          <div className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-muted-foreground">
              <span className="text-foreground">{ocr.filename}</span>
              <span>{ocr.pages} page{ocr.pages === 1 ? "" : "s"}</span>
              <span>Method: {ocr.method}</span>
              <HashDisplay value={ocr.sha256} label="SHA-256" />
            </div>
            {ocr.warnings.map((w) => <Notice key={w} tone="warning" title={w} />)}
            <Label htmlFor="ocr-text" className="sr-only">Extracted text</Label>
            <Textarea id="ocr-text" value={text} onChange={(e) => setText(e.target.value)} rows={12} className="font-mono text-xs" />
          </div>
        </SectionCard>
      )}

      {ocr && (
        <SectionCard
          title={`3 · Review ${candidates.length} detected question${candidates.length === 1 ? "" : "s"}`}
          description="Fix each question, untick any you don't want, then save them as drafts."
        >
          {candidates.length === 0 ? (
            <p className="py-6 text-center text-sm text-muted-foreground">
              No questions detected. Edit the text above so each question is numbered with A–D options, then detect again.
            </p>
          ) : (
            <div className="flex flex-col gap-5">
              <div className="grid grid-cols-1 gap-3 rounded-lg bg-white/[0.02] p-3 ring-1 ring-border sm:grid-cols-3">
                <div className="flex flex-col gap-2">
                  <Label htmlFor="ocr-topic">Topic for all</Label>
                  <SimpleSelect id="ocr-topic" ariaLabel="Topic for all" value={topic} onChange={setTopic} options={topicOptions(topics)} placeholder="Choose topic" />
                </div>
                <div className="flex flex-col gap-2">
                  <Label htmlFor="ocr-setter">Setter for all</Label>
                  <SimpleSelect id="ocr-setter" ariaLabel="Setter for all" value={setter} onChange={setSetter} options={setterOptions(setters)} placeholder="Choose setter" />
                </div>
                <div className="flex flex-col gap-2">
                  <Label htmlFor="ocr-difficulty">Difficulty for all</Label>
                  <SimpleSelect id="ocr-difficulty" ariaLabel="Difficulty for all" value={difficulty} onChange={(v) => setDifficulty(v as Difficulty)} options={DIFFICULTY_OPTIONS} placeholder="Choose" />
                </div>
              </div>
              {metaError && <Notice tone="error" title={metaError} />}

              <ol className="flex flex-col gap-4">
                {candidates.map((c, i) => (
                  <li key={i} className="rounded-xl p-4 ring-1 ring-border">
                    <div className="mb-4 flex items-center justify-between gap-3">
                      <label className="flex items-center gap-2 text-sm font-medium text-foreground">
                        <Checkbox checked={c.include} onCheckedChange={(v) =>
                          setCandidates(candidates.map((x, j) => (j === i ? { ...x, include: v === true } : x)))} />
                        Question {i + 1}
                      </label>
                      {!c.include && <span className="text-xs text-subtle">Will not be saved</span>}
                    </div>
                    {c.warnings.length > 0 && (
                      <ul className="mb-4 flex flex-col gap-1">
                        {c.warnings.map((w) => <li key={w} className="text-xs text-warning">⚠ {w}</li>)}
                      </ul>
                    )}
                    <QuestionForm idPrefix={`ocr-${i}`} value={c.form} errors={c.errors} topics={topics} setters={setters} hideMeta
                      disabled={!c.include || busy === "save"}
                      onChange={(form) => setCandidates(candidates.map((x, j) => (j === i ? { ...x, form } : x)))} />
                  </li>
                ))}
              </ol>
              <div className="flex flex-wrap items-center justify-end gap-3">
                <span className="text-xs text-subtle">Saved as drafts — a reviewer must still approve them.</span>
                <Button onClick={() => void save()} disabled={!included || busy === "save"}>
                  {busy === "save" ? <Loader2 className="animate-spin" /> : <Save />} Save {included} as draft{included === 1 ? "" : "s"}
                </Button>
              </div>
            </div>
          )}
        </SectionCard>
      )}
    </div>
  );
}
