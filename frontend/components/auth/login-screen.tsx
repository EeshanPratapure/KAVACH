"use client";

import { motion } from "framer-motion";
import { ArrowRight, Eye, EyeOff, Fingerprint, KeyRound, Loader2, ScrollText, ShieldCheck } from "lucide-react";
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
  { icon: KeyRound, title: "Role-based access", text: "Six roles, each limited to its own workspace — enforced by the API." },
  { icon: ShieldCheck, title: "Separation of duties", text: "Setters write, controllers review. Nobody approves their own work." },
  { icon: ScrollText, title: "Every action audited", text: "Sign-ins and decisions land in a hash-chained audit log." },
];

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
    <div className="kv-canvas grid min-h-dvh grid-cols-1 lg:grid-cols-[1.05fr_1fr]">
      {/* Brand panel */}
      <aside className="kv-grid relative hidden flex-col justify-between overflow-hidden border-r border-border px-12 py-12 lg:flex">
        <div className="flex items-center gap-3">
          <KavachMark />
          <KavachWordmark />
        </div>
        <div className="flex max-w-md flex-col gap-8">
          <div>
            <p className="mb-3 text-xs font-medium tracking-wide text-subtle uppercase">
              Key-Authorized Verification and Audit
            </p>
            <h1 className="text-3xl font-semibold tracking-tight text-balance text-foreground">
              Confidential exams, from question to centre.
            </h1>
          </div>
          <ul className="flex flex-col gap-5">
            {POINTS.map(({ icon: Icon, title, text }, i) => (
              <motion.li
                key={title}
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.1 + i * 0.06 }}
                className="flex items-start gap-3.5"
              >
                <span className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-card text-primary ring-1 ring-border-strong">
                  <Icon className="size-4" strokeWidth={1.9} />
                </span>
                <div>
                  <p className="text-sm font-medium text-foreground">{title}</p>
                  <p className="mt-0.5 text-sm text-muted-foreground">{text}</p>
                </div>
              </motion.li>
            ))}
          </ul>
        </div>
        <p className="flex items-center gap-2 text-xs text-subtle">
          <Fingerprint className="size-3.5" /> Hackathon prototype — not certified for production use.
        </p>
      </aside>

      {/* Sign-in form */}
      <main className="flex items-center justify-center px-5 py-12 sm:px-10">
        <motion.div
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          className="flex w-full max-w-sm flex-col gap-8"
        >
          <div className="flex items-center gap-3 lg:hidden">
            <KavachMark />
            <KavachWordmark />
          </div>
          <div>
            <h2 className="text-xl font-semibold tracking-tight text-foreground">Sign in to KAVACH</h2>
            <p className="mt-1.5 text-sm text-muted-foreground">Use the account issued for your role.</p>
          </div>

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

          <div className="flex flex-col gap-3 border-t border-border pt-6">
            <p className="text-xs font-medium text-muted-foreground">Demo accounts</p>
            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
              {DEMO_USERS.map(({ role, username: name }) => {
                const meta = ROLE_META[role];
                const Icon = meta.icon;
                return (
                  <button
                    key={role}
                    type="button"
                    onClick={() => {
                      setUsername(name);
                      setError(undefined);
                      document.getElementById("password")?.focus();
                    }}
                    className={cn(
                      "flex flex-col items-start gap-1 rounded-lg bg-card px-2.5 py-2 text-left ring-1 ring-border transition-colors outline-none hover:ring-border-strong focus-visible:ring-2 focus-visible:ring-ring",
                      username === name && "ring-primary/60",
                    )}
                  >
                    <Icon className="size-3.5 text-primary" strokeWidth={2} />
                    <span className="text-xs font-medium text-foreground">{meta.short}</span>
                    <span className="font-mono text-[10px] text-subtle">{name}</span>
                  </button>
                );
              })}
            </div>
            <p className="text-xs leading-relaxed text-subtle">
              {demo && <span className="mb-1 block font-medium text-warning">Demo workspace — synthetic sample data.</span>}
              Passwords are generated on the first start and saved only on this computer in{" "}
              <code className="font-mono text-muted-foreground">
                {demo ? "backend/demo-data/keys/demo-accounts.txt" : "backend/keys/demo-accounts.txt"}
              </code>{" "}
              (git-ignored).
            </p>
          </div>
        </motion.div>
      </main>
    </div>
  );
}
