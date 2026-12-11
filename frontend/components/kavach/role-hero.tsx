"use client";

import { motion, useReducedMotion } from "framer-motion";
import { Building2, ClipboardCheck, PenLine, ScanEye, Stamp, Truck } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { useState, type ReactNode } from "react";

import type { RoleCode } from "@/lib/types";
import { cn } from "@/lib/utils";

import { useUser } from "./auth";

/** The custody chain every paper follows, and which role owns each link. */
const CHAIN: { icon: LucideIcon; title: string; who: string; roles: RoleCode[] }[] = [
  { icon: PenLine, title: "Write", who: "Question Setters", roles: ["QUESTION_SETTER"] },
  { icon: ClipboardCheck, title: "Review & assemble", who: "Exam Controller", roles: ["EXAM_CONTROLLER"] },
  { icon: Stamp, title: "Seal", who: "Trustees · 3 of 5", roles: ["TRUSTEE"] },
  { icon: Truck, title: "Distribute", who: "Exam Controller", roles: ["EXAM_CONTROLLER"] },
  { icon: Building2, title: "Verify at centre", who: "Centre Operators", roles: ["CENTRE_OPERATOR"] },
  { icon: ScanEye, title: "Audit", who: "Audit Officers", roles: ["AUDIT_OFFICER"] },
];

const TITLES = /^(dr|prof|shri|smt|ms|mr|mrs|sri)\.?$/i;

function firstName(fullName: string): string {
  return fullName.split(/\s+/).find((w) => w && !TITLES.test(w)) ?? fullName;
}

function greeting(hour: number): string {
  return hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";
}

interface RoleHeroProps {
  title: string;
  description?: string;
  icon?: LucideIcon;
  eyebrow?: ReactNode;
  actions?: ReactNode;
}

/**
 * Home-page header for every role: personal greeting, the page's title and actions, and the custody chain
 * with this role's links highlighted (the Super Admin oversees all of them).
 */
export function RoleHero({ title, description, icon: Icon, eyebrow, actions }: RoleHeroProps) {
  const user = useUser();
  const reduce = useReducedMotion();
  // Read the clock once, on the client (gated pages never prerender with a user).
  const [hour] = useState(() => new Date().getHours());
  const role = user?.role.code;
  const admin = role === "SUPER_ADMIN";

  return (
    <motion.section
      initial={reduce ? false : { opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: "easeOut" }}
      className="kv-hero relative overflow-hidden rounded-3xl bg-card/40 ring-1 ring-border"
    >
      <div className="flex flex-col gap-6 p-6 sm:p-8 lg:flex-row lg:items-end lg:justify-between">
        <div className="flex min-w-0 items-start gap-4">
          {Icon && (
            <span className="mt-1 hidden size-12 shrink-0 items-center justify-center rounded-2xl bg-primary/12 text-primary ring-1 ring-primary/30 sm:inline-flex">
              <Icon className="size-[22px]" strokeWidth={1.8} />
            </span>
          )}
          <div className="min-w-0">
            {eyebrow && (
              <div className="mb-3 inline-flex max-w-full items-center gap-2 rounded-full bg-white/[0.04] px-2.5 py-1 text-[11px] font-medium text-muted-foreground ring-1 ring-border">
                <span aria-hidden className="size-1.5 shrink-0 rounded-full bg-primary" />
                <span className="truncate">{eyebrow}</span>
              </div>
            )}
            {user && (
              <p className="text-sm text-muted-foreground">
                {greeting(hour)}, <span className="text-foreground">{firstName(user.full_name)}</span>
              </p>
            )}
            <h1 className="mt-1 text-3xl font-semibold tracking-tight text-balance text-foreground sm:text-4xl">{title}</h1>
            {description && <p className="mt-3 max-w-2xl text-sm text-pretty text-muted-foreground">{description}</p>}
          </div>
        </div>
        {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
      </div>

      {role && (
        <div className="border-t border-border/70 bg-background/20 px-6 py-4 sm:px-8">
          <p className="mb-3 text-[11px] font-medium tracking-[0.12em] text-subtle uppercase">
            {admin ? "You oversee the whole chain of custody" : "Your place in the chain of custody"}
          </p>
          <ol className="grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-6">
            {CHAIN.map(({ icon: StepIcon, title: step, who, roles }, i) => {
              const mine = roles.includes(role);
              return (
                <motion.li
                  key={step}
                  initial={reduce ? false : { opacity: 0, y: 4 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: 0.1 + i * 0.05, duration: 0.25 }}
                  className={cn(
                    "relative flex min-w-0 items-center gap-2.5 rounded-xl px-3 py-2.5 ring-1",
                    mine
                      ? "bg-primary/10 ring-primary/40"
                      : admin
                        ? "bg-white/[0.03] ring-border-strong"
                        : "bg-white/[0.015] ring-border",
                  )}
                >
                  <span
                    className={cn(
                      "inline-flex size-7 shrink-0 items-center justify-center rounded-lg ring-1",
                      mine ? "bg-primary text-primary-foreground ring-primary" : "bg-background/60 text-subtle ring-border",
                    )}
                  >
                    <StepIcon className="size-3.5" strokeWidth={2} />
                  </span>
                  <span className="min-w-0">
                    <span className={cn("block truncate text-xs font-medium", mine || admin ? "text-foreground" : "text-muted-foreground")}>
                      <span className="mr-1 font-mono text-[10px] text-subtle">{String(i + 1).padStart(2, "0")}</span>
                      {step}
                    </span>
                    <span className="block truncate text-[11px] text-subtle">{mine ? "You" : who}</span>
                  </span>
                </motion.li>
              );
            })}
          </ol>
        </div>
      )}
    </motion.section>
  );
}
