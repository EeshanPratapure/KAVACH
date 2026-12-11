"use client";

import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight, BadgeCheck, Building2, Eye, EyeOff, FileStack, FlaskConical, KeyRound, Layers, Loader2, LockKeyhole,
  PackageCheck, ScrollText, ShieldCheck, Stamp,
} from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useState, type FormEvent } from "react";

import { useAuth } from "@/components/kavach/auth";
import { KavachMark, KavachWordmark } from "@/components/kavach/logo";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { useApi } from "@/hooks/use-api";
import { canAccess, ROLE_META, safeNext } from "@/lib/roles";
import type { CurrentUser, RoleCode } from "@/lib/types";
import { api } from "@/services/api";
import { cn } from "@/lib/utils";

/** One demo username per role. Passwords are never shown here — they live in a git-ignored file. */
const DEMO_USERS: { role: RoleCode; username: string }[] = [
  { role: "SUPER_ADMIN", username: "admin" },
  { role: "EXAM_CONTROLLER", username: "controller" },
  { role: "QUESTION_SETTER", username: "setter01" },
  { role: "TRUSTEE", username: "trustee1" },
  { role: "CENTRE_OPERATOR", username: "centre.online" },
  { role: "AUDIT_OFFICER", username: "auditor" },
];

const POINTS = [
  { icon: KeyRound, title: "Role-based access" },
  { icon: ShieldCheck, title: "Separation of duties" },
  { icon: ScrollText, title: "Hash-chained audit" },
];

/** The journey every paper takes in KAVACH (illustration of the workflow, not live data). */
const STAGES: { icon: LucideIcon; title: string; detail: string }[] = [
  { icon: FileStack, title: "Question vault", detail: "Written by setters, reviewed by controllers" },
  { icon: Layers, title: "Paper generated", detail: "90 questions · 9 per topic · ≤ 6 per setter" },
  { icon: Stamp, title: "Trustee seals", detail: "3 of 5 distinct signed approvals" },
  { icon: PackageCheck, title: "Sealed package", detail: "AES-256-GCM · Ed25519 signature" },
  { icon: Building2, title: "Verified at centre", detail: "Online download or AIRLOCK offline vault" },
];
const STEP_MS = 1300;
const HOLD_STEPS = 2; // pause on the last stage before starting again

function CustodyTrail() {
  const reduce = useReducedMotion();
  const [tick, setTick] = useState(STAGES.length - 1);
  useEffect(() => {
    if (reduce) return;
    const id = window.setInterval(() => setTick((t) => (t + 1) % (STAGES.length + HOLD_STEPS)), STEP_MS);
    return () => window.clearInterval(id);
  }, [reduce]);
  const stage = reduce ? STAGES.length - 1 : Math.min(tick, STAGES.length - 1);
  const done = stage === STAGES.length - 1;

  return (
    <div className="rounded-2xl bg-card/70 p-5 ring-1 ring-border backdrop-blur-sm">
      <div className="mb-4 flex items-center justify-between">
        <p className="text-xs font-medium text-muted-foreground">Chain of custody</p>
        <span className={cn("inline-flex items-center gap-1.5 text-xs transition-colors", done ? "text-success" : "text-subtle")}>
          <BadgeCheck className="size-3.5" /> {done ? "Verified" : "In custody"}
        </span>
      </div>
      <ol className="relative flex flex-col gap-4">
        <span aria-hidden className="absolute top-4 bottom-4 left-[17px] w-px bg-border" />
        <motion.span
          aria-hidden
          className="absolute top-4 left-[17px] w-px origin-top bg-primary"
          initial={false}
          animate={{ height: `calc((100% - 2rem) * ${stage / (STAGES.length - 1)})` }}
          transition={{ duration: reduce ? 0 : 0.5, ease: "easeOut" }}
        />
        {STAGES.map(({ icon: Icon, title, detail }, i) => {
          const reached = i <= stage;
          const current = i === stage && !done;
          return (
            <li key={title} className="relative flex items-center gap-3.5">
              <span
                className={cn(
                  "relative z-10 inline-flex size-9 shrink-0 items-center justify-center rounded-xl ring-1 transition-colors duration-300",
                  reached ? "bg-primary/12 text-primary ring-primary/35" : "bg-background text-subtle ring-border",
                  i === STAGES.length - 1 && done && "bg-success/12 text-success ring-success/35",
                )}
              >
                <Icon className="size-4" strokeWidth={1.9} />
                {current && (
                  <motion.span
                    aria-hidden
                    className="absolute inset-0 rounded-xl ring-1 ring-primary/50"
                    initial={{ opacity: 0.8, scale: 1 }}
                    animate={{ opacity: 0, scale: 1.35 }}
                    transition={{ duration: 1.1, repeat: Infinity, ease: "easeOut" }}
                  />
                )}
              </span>
              <div className="min-w-0">
                <p className={cn("text-sm font-medium transition-colors duration-300", reached ? "text-foreground" : "text-muted-foreground")}>
                  {title}
                </p>
                <p className="truncate text-xs text-subtle">{detail}</p>
              </div>
              {i === 2 && (
                <span className="ml-auto flex gap-1" aria-label="Three of five trustee approvals">
                  {[0, 1, 2, 3, 4].map((d) => (
                    <span
                      key={d}
                      className={cn(
                        "size-2 rounded-full ring-1 transition-colors duration-300",
                        reached && d < 3 ? "bg-primary ring-primary" : "bg-transparent ring-border-strong",
                      )}
                    />
                  ))}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </div>
  );
}

function destination(user: CurrentUser): string {
  const next = safeNext(typeof window === "undefined" ? null : new URLSearchParams(window.location.search).get("next"));
  return next && canAccess(user.role.code, next) ? next : user.home;
}

export function LoginScreen() {
  const router = useRouter();
  const { status, user, expired, signIn } = useAuth();
  const demo = useApi(api.health).data?.demo_workspace ?? false;
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();

  // Already signed in? Go straight to the workspace.
  useEffect(() => {
    if (status === "signed-in" && user) router.replace(destination(user));
  }, [status, user, router]);

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!username.trim() || !password) {
      setError("Enter your username and password.");
      return;
    }
    setBusy(true);
    setError(undefined);
    try {
      const signedIn = await signIn(username.trim(), password);
      router.replace(destination(signedIn));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed.");
      setPassword("");
      setBusy(false);
    }
  }

  return (
    <div className="kv-canvas grid min-h-dvh grid-cols-1 lg:grid-cols-[1.1fr_1fr]">
      {/* Brand panel: the custody trail every paper follows */}
      <aside className="kv-grid relative hidden flex-col justify-between overflow-hidden border-r border-border px-12 py-12 lg:flex">
        <div aria-hidden className="kv-spotlight pointer-events-none absolute inset-0" />
        <div className="relative flex items-center gap-3">
          <KavachMark />
          <KavachWordmark />
        </div>

        <div className="relative flex max-w-lg flex-col gap-10">
          <div>
            <p className="mb-4 inline-flex items-center gap-2 rounded-full bg-white/[0.03] px-3 py-1 text-[11px] font-medium tracking-[0.12em] text-muted-foreground uppercase ring-1 ring-border">
              <span className="size-1.5 rounded-full bg-primary" /> Key-Authorized Verification and Audit
            </p>
            <h1 className="text-4xl leading-[1.1] font-semibold tracking-tight text-balance text-foreground">
              Every paper sealed, <span className="text-primary">from question to centre.</span>
            </h1>
          </div>
          <CustodyTrail />
        </div>

        <ul className="relative flex flex-wrap gap-2">
          {POINTS.map(({ icon: Icon, title }) => (
            <li key={title} className="inline-flex items-center gap-1.5 rounded-full bg-card/70 px-3 py-1.5 text-xs text-muted-foreground ring-1 ring-border">
              <Icon className="size-3.5 text-primary" strokeWidth={2} /> {title}
            </li>
          ))}
        </ul>
      </aside>

      {/* Sign-in form */}
      <main className="flex items-center justify-center px-5 py-12 sm:px-10">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, ease: "easeOut" }}
          className="flex w-full max-w-sm flex-col gap-7"
        >
          <div className="flex items-center gap-3 lg:hidden">
            <KavachMark />
            <KavachWordmark />
          </div>

          <div className="flex flex-col gap-6 rounded-2xl bg-card/60 p-6 ring-1 ring-border backdrop-blur-sm sm:p-7">
            <div>
              <span className="mb-4 inline-flex size-10 items-center justify-center rounded-xl bg-primary/10 text-primary ring-1 ring-primary/25">
                <LockKeyhole className="size-5" strokeWidth={1.9} />
              </span>
              <h2 className="text-xl font-semibold tracking-tight text-foreground">Welcome back</h2>
              <p className="mt-1.5 text-sm text-muted-foreground">Sign in with the account issued for your role.</p>
            </div>

            {demo && (
              <p className="flex items-center gap-2 rounded-lg bg-warning/10 px-3 py-2 text-xs text-warning ring-1 ring-warning/25" role="note">
                <FlaskConical className="size-3.5 shrink-0" /> Demo workspace — synthetic sample data.
              </p>
            )}
            {expired && !error && (
              <p className="rounded-lg bg-warning/10 px-3 py-2 text-sm text-warning ring-1 ring-warning/25" role="status">
                Your session ended. Please sign in again.
              </p>
            )}

            <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="username">Username</Label>
                <Input
                  id="username"
                  autoComplete="username"
                  autoCapitalize="none"
                  spellCheck={false}
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  placeholder="e.g. controller"
                  className="h-10"
                  autoFocus
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <Label htmlFor="password">Password</Label>
                <div className="relative">
                  <Input
                    id="password"
                    type={show ? "text" : "password"}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="h-10 pr-10"
                    aria-invalid={!!error}
                  />
                  <button
                    type="button"
                    onClick={() => setShow((v) => !v)}
                    aria-label={show ? "Hide password" : "Show password"}
                    className="absolute top-1/2 right-1.5 inline-flex size-7 -translate-y-1/2 items-center justify-center rounded-md text-subtle outline-none hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                  </button>
                </div>
              </div>
              {error && (
                <p className="text-sm text-danger" role="alert">
                  {error}
                </p>
              )}
              <Button type="submit" size="lg" className="mt-1 h-10" disabled={busy || status === "loading"}>
                {busy ? <Loader2 className="animate-spin" /> : null}
                {busy ? "Signing in…" : "Sign in"}
                {!busy && <ArrowRight data-icon="inline-end" />}
              </Button>
            </form>
          </div>

          <div className="flex flex-col gap-3">
            <p className="flex items-center gap-3 text-[11px] font-medium tracking-[0.12em] text-subtle uppercase">
              <span className="h-px flex-1 bg-border" /> Sign in as <span className="h-px flex-1 bg-border" />
            </p>
            <div className="flex flex-wrap justify-center gap-2">
              {DEMO_USERS.map(({ role, username: name }) => {
                const meta = ROLE_META[role];
                const Icon = meta.icon;
                const active = username === name;
                return (
                  <button
                    key={role}
                    type="button"
                    title={name}
                    aria-pressed={active}
                    onClick={() => {
                      setUsername(name);
                      setError(undefined);
                      document.getElementById("password")?.focus();
                    }}
                    className={cn(
                      "inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs ring-1 transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring",
                      active
                        ? "bg-primary/10 text-foreground ring-primary/50"
                        : "bg-card/60 text-muted-foreground ring-border hover:text-foreground hover:ring-border-strong",
                    )}
                  >
                    <Icon className={cn("size-3.5", active ? "text-primary" : "text-subtle")} strokeWidth={2} />
                    {meta.short}
                  </button>
                );
              })}
            </div>
          </div>
        </motion.div>
      </main>
    </div>
  );
}
