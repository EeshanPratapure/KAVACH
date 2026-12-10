"use client";

import { KeyRound, Loader2, UserRound } from "lucide-react";
import { useState, type FormEvent } from "react";

import { useUser } from "@/components/kavach/auth";
import { FadeIn } from "@/components/kavach/motion";
import { PageHeader } from "@/components/kavach/page-header";
import { SectionCard } from "@/components/kavach/section-card";
import { Notice } from "@/components/questions/notice";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { formatDate, formatTime } from "@/lib/format";
import { ROLE_META } from "@/lib/roles";
import { api } from "@/services/api";

import { Facts } from "./shared";

export function AccountPage() {
  const user = useUser();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<{ tone: "success" | "error"; title: string } | null>(null);
  const linked = user.setter ?? user.trustee ?? user.centre;
  const Icon = ROLE_META[user.role.code].icon;

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (next.length < 10) return setResult({ tone: "error", title: "Use at least 10 characters for the new password." });
    if (next !== confirm) return setResult({ tone: "error", title: "The new passwords don't match." });
    setBusy(true);
    setResult(null);
    try {
      await api.changePassword(current, next);
      setResult({ tone: "success", title: "Password changed. Your other sessions were signed out." });
      setCurrent("");
      setNext("");
      setConfirm("");
    } catch (err) {
      setResult({ tone: "error", title: err instanceof Error ? err.message : "Couldn't change the password." });
    } finally {
      setBusy(false);
    }
  }

  const facts: [string, React.ReactNode][] = [
    ["Username", <span key="u" className="font-mono">@{user.username}</span>],
    ["Role", <span key="r" className="inline-flex items-center gap-1.5"><Icon className="size-3.5 text-primary" /> {user.role.name}</span>],
    ["What you can do", user.role.description],
  ];
  if (linked) facts.push(["Linked record", `${linked.code} · ${linked.name}`]);
  facts.push(["Last sign-in", user.last_login_at ? `${formatDate(user.last_login_at)}, ${formatTime(user.last_login_at)}` : "—"]);

  return (
    <div className="flex flex-col gap-8">
      <PageHeader eyebrow="Account" title={user.full_name} icon={UserRound} description="Your profile and sign-in details." />
      <FadeIn className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <SectionCard title="Profile">
          <Facts items={facts} />
          <div className="mt-5 flex flex-wrap gap-1.5" aria-label="Permissions">
            {user.permissions.map((p) => (
              <span key={p} className="rounded-md bg-white/[0.04] px-2 py-0.5 font-mono text-[11px] text-muted-foreground ring-1 ring-border">
                {p}
              </span>
            ))}
          </div>
        </SectionCard>
        <SectionCard title="Change password" description="At least 10 characters. Changing it signs out your other sessions."
          action={<KeyRound className="size-4 text-subtle" />}>
          <form onSubmit={onSubmit} className="flex flex-col gap-4" noValidate>
            <input type="text" name="username" autoComplete="username" value={user.username} readOnly hidden />
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="current-password">Current password</Label>
              <Input id="current-password" type="password" autoComplete="current-password" value={current}
                onChange={(e) => setCurrent(e.target.value)} />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="new-password">New password</Label>
              <Input id="new-password" type="password" autoComplete="new-password" value={next} onChange={(e) => setNext(e.target.value)} />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="confirm-password">Confirm new password</Label>
              <Input id="confirm-password" type="password" autoComplete="new-password" value={confirm}
                onChange={(e) => setConfirm(e.target.value)} />
            </div>
            {result && <Notice tone={result.tone} title={result.title} />}
            <div>
              <Button type="submit" disabled={busy || !current || !next}>
                {busy && <Loader2 className="animate-spin" />} Change password
              </Button>
            </div>
          </form>
        </SectionCard>
      </FadeIn>
    </div>
  );
}
