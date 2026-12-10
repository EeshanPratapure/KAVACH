import { cn } from "@/lib/utils";

/** KAVACH mark: a shield with a keyhole — "key-authorised" protection. */
export function KavachMark({ className }: { className?: string }) {
  return (
    <span
      className={cn(
        "relative inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground ring-1 ring-white/15 ring-inset",
        className,
      )}
    >
      <svg viewBox="0 0 32 32" fill="none" aria-hidden className="size-[72%]">
        <path
          d="M16 4.5 25.5 8v7.6c0 5.6-3.9 10-9.5 11.9-5.6-1.9-9.5-6.3-9.5-11.9V8L16 4.5Z"
          stroke="currentColor"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <circle cx="16" cy="13.6" r="2.6" fill="currentColor" />
        <rect x="14.9" y="15" width="2.2" height="6" rx="1.1" fill="currentColor" />
      </svg>
    </span>
  );
}

export function KavachWordmark({ className }: { className?: string }) {
  return (
    <div className={cn("flex min-w-0 flex-col leading-none", className)}>
      <span className="text-[15px] font-semibold tracking-[0.14em] text-foreground">KAVACH</span>
      <span className="mt-1 truncate text-[11px] text-subtle">Confidential Exam Security</span>
    </div>
  );
}
