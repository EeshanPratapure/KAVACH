"use client";

import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import type { Difficulty, Question, QuestionInput, SetterInfo, TopicInfo } from "@/lib/types";
import { cn } from "@/lib/utils";

import { SimpleSelect } from "./simple-select";

export interface QuestionFormValue {
  text: string;
  subtopic: string;
  options: string[];
  correct_index: number | null;
  explanation: string;
  difficulty: Difficulty | "";
  topic_id: string;
  setter_id: string;
}

export type FormErrors = Partial<Record<"text" | "options" | "correct_index" | "difficulty" | "topic_id" | "setter_id", string>>;

export const LETTERS = ["A", "B", "C", "D"];

export const DIFFICULTY_OPTIONS = [
  { value: "easy", label: "Easy" },
  { value: "medium", label: "Medium" },
  { value: "hard", label: "Hard" },
];

export function emptyForm(): QuestionFormValue {
  return { text: "", subtopic: "", options: ["", "", "", ""], correct_index: null, explanation: "", difficulty: "", topic_id: "", setter_id: "" };
}

export function formFromQuestion(q: Question): QuestionFormValue {
  return {
    text: q.text,
    subtopic: q.subtopic,
    options: [...q.options],
    correct_index: q.correct_index,
    explanation: q.explanation,
    difficulty: q.difficulty,
    topic_id: String(q.topic.id),
    setter_id: String(q.setter.id),
  };
}

/** Same rules as the backend, checked before sending. */
export function validateForm(v: QuestionFormValue): FormErrors {
  const e: FormErrors = {};
  const text = v.text.trim();
  if (text.length < 10) e.text = "Write at least 10 characters.";
  else if (text.length > 2000) e.text = "Keep the question under 2,000 characters.";
  const opts = v.options.map((o) => o.trim());
  if (opts.some((o) => !o)) e.options = "Fill in all four options.";
  else if (new Set(opts.map((o) => o.toLowerCase())).size !== 4) e.options = "The four options must all be different.";
  else if (opts.some((o) => o.length > 300)) e.options = "Each option must be at most 300 characters.";
  if (v.correct_index === null) e.correct_index = "Choose the correct answer.";
  if (!v.difficulty) e.difficulty = "Choose a difficulty.";
  if (!v.topic_id) e.topic_id = "Choose a topic.";
  if (!v.setter_id) e.setter_id = "Choose a setter.";
  return e;
}

export function toInput(v: QuestionFormValue): QuestionInput {
  return {
    text: v.text.trim(),
    subtopic: v.subtopic.trim(),
    options: v.options.map((o) => o.trim()),
    correct_index: v.correct_index ?? 0,
    explanation: v.explanation.trim(),
    difficulty: v.difficulty as Difficulty,
    topic_id: Number(v.topic_id),
    setter_id: Number(v.setter_id),
  };
}

export function topicOptions(topics: TopicInfo[]) {
  return topics.map((t) => ({ value: String(t.id), label: `${t.code} · ${t.name}` }));
}

export function setterOptions(setters: SetterInfo[]) {
  return setters.map((s) => ({ value: String(s.id), label: `${s.code} · ${s.name}` }));
}

function FieldError({ id, message }: { id: string; message?: string }) {
  if (!message) return null;
  return (
    <p id={id} className="text-xs text-danger" role="alert">
      {message}
    </p>
  );
}

interface QuestionFormProps {
  idPrefix: string;
  value: QuestionFormValue;
  onChange: (next: QuestionFormValue) => void;
  errors?: FormErrors;
  topics: TopicInfo[];
  setters: SetterInfo[];
  disabled?: boolean;
  /** Hide topic/setter/difficulty when a parent form sets them for a whole batch. */
  hideMeta?: boolean;
}

export function QuestionForm({ idPrefix, value, onChange, errors = {}, topics, setters, disabled, hideMeta }: QuestionFormProps) {
  const set = <K extends keyof QuestionFormValue>(key: K, v: QuestionFormValue[K]) => onChange({ ...value, [key]: v });
  const id = (name: string) => `${idPrefix}-${name}`;

  return (
    <fieldset className="flex flex-col gap-5" disabled={disabled}>
      <div className="flex flex-col gap-2">
        <Label htmlFor={id("text")}>Question</Label>
        <Textarea
          id={id("text")}
          value={value.text}
          onChange={(e) => set("text", e.target.value)}
          rows={4}
          placeholder="Type the question stem…"
          aria-invalid={!!errors.text || undefined}
          aria-describedby={errors.text ? id("text-error") : undefined}
        />
        <FieldError id={id("text-error")} message={errors.text} />
      </div>

      <div className="flex flex-col gap-2" role="radiogroup" aria-labelledby={id("options-label")}>
        <div className="flex items-baseline justify-between gap-3">
          <span id={id("options-label")} className="text-sm font-medium text-foreground">
            Options
          </span>
          <span className="text-xs text-subtle">Select the correct answer</span>
        </div>
        <div className="flex flex-col gap-2">
          {value.options.map((opt, i) => {
            const checked = value.correct_index === i;
            return (
              <div
                key={i}
                className={cn(
                  "flex items-center gap-2 rounded-lg p-1 pr-1.5 ring-1 transition-colors",
                  checked ? "bg-success/[0.06] ring-success/30" : "ring-border",
                )}
              >
                <label className="flex shrink-0 cursor-pointer items-center gap-2 pl-2">
                  <input
                    type="radio"
                    name={id("correct")}
                    checked={checked}
                    onChange={() => set("correct_index", i)}
                    className="size-3.5 accent-[var(--success)]"
                    aria-label={`Option ${LETTERS[i]} is correct`}
                  />
                  <span className="w-4 font-mono text-xs text-subtle">{LETTERS[i]}</span>
                </label>
                <Input
                  value={opt}
                  onChange={(e) => {
                    const options = [...value.options];
                    options[i] = e.target.value;
                    set("options", options);
                  }}
                  placeholder={`Option ${LETTERS[i]}`}
                  aria-label={`Option ${LETTERS[i]}`}
                  className="border-0 bg-transparent shadow-none focus-visible:ring-0 dark:bg-transparent"
                />
                {checked && <span className="shrink-0 text-[11px] font-medium text-success">Correct</span>}
              </div>
            );
          })}
        </div>
        <FieldError id={id("options-error")} message={errors.options ?? errors.correct_index} />
      </div>

      {!hideMeta && (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-2">
            <Label htmlFor={id("topic")}>Topic</Label>
            <SimpleSelect id={id("topic")} ariaLabel="Topic" value={value.topic_id} onChange={(v) => set("topic_id", v)}
              options={topicOptions(topics)} placeholder="Choose topic" invalid={!!errors.topic_id} />
            <FieldError id={id("topic-error")} message={errors.topic_id} />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={id("subtopic")}>Subtopic <span className="font-normal text-subtle">(optional)</span></Label>
            <Input id={id("subtopic")} value={value.subtopic} onChange={(e) => set("subtopic", e.target.value)}
              maxLength={120} placeholder="e.g. Percentages" />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={id("difficulty")}>Difficulty</Label>
            <SimpleSelect id={id("difficulty")} ariaLabel="Difficulty" value={value.difficulty}
              onChange={(v) => set("difficulty", v as Difficulty)} options={DIFFICULTY_OPTIONS} placeholder="Choose difficulty"
              invalid={!!errors.difficulty} />
            <FieldError id={id("difficulty-error")} message={errors.difficulty} />
          </div>
          <div className="flex flex-col gap-2">
            <Label htmlFor={id("setter")}>Setter</Label>
            <SimpleSelect id={id("setter")} ariaLabel="Setter" value={value.setter_id} onChange={(v) => set("setter_id", v)}
              options={setterOptions(setters)} placeholder="Choose setter" invalid={!!errors.setter_id} />
            <FieldError id={id("setter-error")} message={errors.setter_id} />
          </div>
        </div>
      )}

      <div className="flex flex-col gap-2">
        <Label htmlFor={id("explanation")}>Explanation <span className="font-normal text-subtle">(optional)</span></Label>
        <Textarea id={id("explanation")} value={value.explanation} onChange={(e) => set("explanation", e.target.value)}
          rows={2} placeholder="Why is the answer correct?" />
      </div>
    </fieldset>
  );
}
