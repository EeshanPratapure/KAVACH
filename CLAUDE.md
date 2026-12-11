# KAVACH — Project Instructions for Claude

**KAVACH** = Key-Authorized Verification and Audit for Confidential Exams.
A secure examination management prototype that prevents paper leaks, controls distribution,
supports offline centres and helps investigate suspected leaks. Built solo by a beginner for a
~10-hour hackathon. Explain each step clearly; prefer the smallest honest working version.

## Domain rules (never break these)

| Rule | Value |
|---|---|
| Exam centres | 500 total — 400 online, 100 offline |
| Question bank | 3,000 questions, 10 topics |
| Setters | 40 setters × 75 questions each |
| Paper | exactly 90 questions, exactly 9 per topic |
| Setter cap | max 6 questions per setter per paper |
| Trustees | 5 trustees, ≥ 3 **distinct** approvals to release a paper |

## Modules

1. Command Centre Dashboard — stats, setter/bank progress, approvals, alerts, audit feed
2. Question Vault — manual entry, PDF/image upload, PaddleOCR, topic/setter/difficulty, duplicate detection, approval
3. Intelligent Paper Generator — 90 Q / 9 per topic / ≤6 per setter, balanced difficulty, validation, PDF export
4. Trustee Approval — per-trustee authenticated approval, SHA-256 paper hash, history
5. WhatsApp Notifications — Twilio WhatsApp Sandbox; approval happens only in the KAVACH portal; simulation fallback
6. Offline Examination Vault — AES-256-GCM packages, Ed25519-signed tokens, centre binding, PWA + IndexedDB, local audit
7. Paper DNA & Leak Detection — centre-specific equivalent variants, OCR of leaked copy, similarity ranking, forensic report
8. Audit Logs — creation, approvals, distribution, offline opening, hash checks, investigations
9. Role-based access — six roles (Super Admin, Exam Controller, Question Setter, Trustee, Centre Operator, Audit Officer), sign-in, per-role portals

Build order: Phase 4 = roles (done), 5 = Paper Generator + Paper DNA variants (done), 6 = Trustee approval + WhatsApp (done), 7 = Centre portal + online distribution (done), 8 = AIRLOCK offline vault (done), 9 = Paper DNA registry + leak investigation (done), 10 = integration, security audit, demo prep (done), 11 = TRUSTLINE WhatsApp (done), 12 = cloud database + deployment.

## Stack

- **frontend/** — Next.js (App Router) + React + TypeScript, Tailwind CSS, shadcn/ui, Lucide, Framer Motion, Recharts. PWA (service worker, IndexedDB, Web Crypto).
- **backend/** — Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2.x, SQLite (`backend/kavach.db`).
- **OCR** — PaddleOCR, PyMuPDF, Pillow. **Crypto** — `cryptography` (AES-256-GCM, SHA-256, Ed25519).
- **Notifications** — Twilio WhatsApp Sandbox (optional; simulated when credentials are absent).
- Everything runs locally and free. No Docker, no paid APIs, no paid hosting.

## Layout

```
KAVACH/
  frontend/   app/ components/ (ui/ = shadcn) services/ hooks/ lib/ public/
  backend/    main.py database.py models/ schemas/ routes/ services/ utils/ sample_data/
  README.md  CLAUDE.md  .gitignore
```

## Running locally (Windows, PowerShell)

- Backend: `cd backend; .\.venv\Scripts\Activate.ps1; uvicorn main:app --reload --port 8000`
- Frontend: `cd frontend; npm run dev` → http://localhost:3000
- API base URL lives in `frontend/.env.local` as `NEXT_PUBLIC_API_URL=http://localhost:8000`.
- Always use the backend virtualenv (`backend/.venv`), never global pip. Pin new packages in `backend/requirements.txt`.
- The API seeds sample data on first start; `python -m sample_data.seed --reset` rebuilds the DB. New columns are added automatically on startup; for renamed/removed columns, reset the DB.
- `.claude/launch.json` defines `kavach-backend` and `kavach-frontend` for the preview browser.

## Framework notes (learned in Phase 1)

- Next.js **16** with `cacheComponents` + `partialPrefetching`. Read `frontend/AGENTS.md` and the docs in `frontend/node_modules/next/dist/docs/` before using unfamiliar Next APIs.
- Pages fetch backend data **client-side** via `useApi(api.x)` (stable fetcher from `services/api.ts`); routes stay statically prerendered.
- shadcn style is `base-nova` (Base UI, not Radix): compose with the `render` prop, not `asChild`. `DropdownMenuLabel` must sit inside `DropdownMenuGroup`.
- React lint forbids synchronous `setState` in effects — set state from promise callbacks/subscriptions.
- SQLite returns naive datetimes; response schemas use `UtcDatetime` so the browser gets UTC.
- Dashboard data flows `services/api.ts` → `services/dashboard.ts` (view model) → `components/dashboard/*`. Components never hard-code data; `<SourceBadge>` marks where data comes from (all live since Phase 10).
- Chart colours are validated tokens in `globals.css` (`--viz-online` blue, `--viz-offline` teal, `--viz-easy/medium/hard` ramp, `--viz-neutral`). Blue + indigo failed the colour-blindness check — never use indigo as a second data series. Status colours (success/warning/danger) are for state only, always with an icon + label.
- Grids that must shrink on phones need `grid-cols-1` (implicit grid tracks grow to content width).
- On Windows, `uvicorn --reload` sometimes keeps serving old routes after a change; restart the server if a new endpoint returns 404.
- Question Vault (Phase 3): only `services/question_bank.eligible_for_paper()` may feed the paper generator. Backend tests live in `backend/tests` (`python -m pytest -q`, temp DB). PaddleOCR on Windows needs `enable_mkldnn=False`. `init_db()` adds new nullable/defaulted columns automatically (forward-only), so small model additions no longer need a DB reset.
- Base UI `Select` needs the `items` prop to show labels — use `components/questions/simple-select.tsx`. Don't call `python` in Bash on this machine (Store alias hangs); use `backend/.venv/Scripts/python.exe`.
- Shared UI lives in `components/kavach/`: `PageHeader`, `SectionCard`, `StatCard`, `StatusBadge`, `HashDisplay`, `EmptyState`, `ApiErrorState`, `ModulePlaceholder`, `FadeIn`/`Stagger`/`AnimatedNumber`. When a module is built, set its `status` to `"live"` in `lib/navigation.ts`.
- Roles (Phase 4): permissions are defined in `backend/utils/roles.py` and synced to the DB on every start. Protect every new endpoint with `user: User = Depends(require("perm.code"))` from `services/auth.py`, and log actions with `actor_label(user)`. Setters only ever see their own questions (404 for others); nobody reviews a question they wrote. The frontend mirror is `frontend/lib/roles.ts` (`ROUTE_ACCESS`, longest prefix wins, unknown paths denied) — keep it in step with `roles.py`, and add new pages to `lib/navigation.ts`. Backend enforcement is the real control; the UI only hides things.
- Auth routes: `/api/auth/*` (login/logout/me/change-password); role dashboards in `routes/portals.py`. Demo account passwords live in git-ignored `backend/keys/demo-accounts.txt`. Open the app on `localhost:3000`, not `127.0.0.1` (SameSite cookie). Tests: the `client` fixture is signed in as `controller`; use `auth("setter01")` for Bearer headers and `anon` for signed-out requests.
- Every page except `/login` waits for the client-side AuthGate, so gated pages export `instant = false` (otherwise Next 16 logs dev-only "instant navigation" errors). Add it to new pages too.
- Paper Generator (Phase 5): `services/paper_generator.py` (max-flow selection, `validate_paper`, replacement, `paper_hash`), `services/paper_dna.py` (variants + AES-256-GCM mapping, key in `backend/keys/paper-dna.key`), `services/paper_pdf.py` (PyMuPDF Story; one block per question so none splits across pages), `routes/papers.py` (`/api/exams/*`, `papers.generate` = Exam Controller only). Paper questions are snapshotted; never read live bank rows when rendering a paper. No API may return a variant's mapping. Mutations use the `transaction()` helper (all or nothing). Dynamic routes (`app/papers/[examId]`) read `params` inside `<Suspense>` (cacheComponents).
- `init_db()` also rebuilds an EMPTY table that still has required columns the model dropped; a non-empty one stops startup with a reset hint. Unused legacy tables listed in `database.LEGACY_TABLES` are dropped only while empty.
- Trustee approval (Phase 6): rules in `services/approvals.py` (package hash = recomputed paper hash + exam + variant fingerprints; rounds; one-time review tokens; `record_decision`; `verify_round`; `release_eligible` is the gate Phase 7 must use). `services/signing.py` = per-trustee Ed25519 keys in `backend/keys/trustees/` (public key in `trustees.public_key`). `services/notify.py` = Twilio REST via httpx after commit (BackgroundTasks) or status "simulated"; the `notifications` table is also the in-app inbox. Routes: `/api/approvals/*`, `/api/notifications/*`; permission `approvals.read` = read-only oversight. `transaction()` now lives in `database.py`. Load rounds with `populate_existing=True` (sessions don't expire on commit). Exams whose paper has approval rounds can't be deleted. In tests avoid `trustee5` for API calls (test_roles changes its password).
- Centre distribution (Phase 7): `services/distribution.py` (sealing: AES-256-GCM per-package data key wrapped by `keys/package-master.key`, GCM AAD binding, Ed25519 manifest via `keys/distribution.ed25519`; `verify_package` = the server checks; `distribute`/`retry`; gate = `approvals.release_eligible`). Models `CentrePackage` (one live package per paper+centre via partial unique index) and `PackageEvent`. Routes: `/api/distribution/*` (`distribution.manage` = controller, `distribution.read` = oversight) and `/api/centre/packages*` (`centre.packages`, own centre only, others 404 + logged). Package content never includes answer keys, explanations or master positions; data keys never leave the backend. Files in `backend/packages/` (git-ignored). Frontend: `services/package-download.ts` (Range + If-Range resume, Web Crypto SHA-256/Ed25519), `components/distribution/*`. `init_db()` now also creates indexes missing from existing tables. Only one `next dev` may run per project (Next 16 lock); for a second instance use `next build` + `next start`.
- AIRLOCK (Phase 8): `services/airlock.py` (capsule = Ed25519-signed manifest with approval evidence, policy and the package key split into two XOR halves each wrapped to a custodian's P-256 key via ECDH+HKDF+AES-GCM; `revoke`, signed time, `ingest` = verify device-signed hash-chained events, `apply_effect`). Models `VaultDevice`, `CustodianKey`, `AuthorizationCapsule`, `AirlockEvent` (`models/airlock.py`). Routes `/api/airlock/centre/*` (`airlock.custody`, offline centres only) and `/api/airlock/*` controller (`distribution.manage`/`.read`). Reissuing a package revokes its capsule. The browser vault is `frontend/services/airlock/{crypto,store,vault}.ts` + `components/airlock/*`; `/airlock` is in `PUBLIC_PATHS` so it renders without the AuthGate (works with the API down). `backend/tests/airlock_vault.py` is a Python model of the browser vault — keep both in step. Never store plaintext papers in IndexedDB or the SW cache (`public/airlock-sw.js` caches only the page shell and `/_next/static`). The in-app browser pane refuses service-worker registration; offline was verified by stopping the backend.
- Leak investigation (Phase 9): `services/forensics.py` (append-only registry `DnaPaperRecord`/`DnaRegistryEntry` filled by `register_paper` at finalise and by `sync()` for older papers; `verify_record`; encrypted evidence store; `locate` + `analyse` = fuzzy question location confirmed by options, then sequence and option-order log2 LLR scoring with 5% error; outcomes strong/moderate/inconclusive/insufficient). `services/forensic_report.py` (PDF). Routes `/api/forensics/*`, permission `forensics.investigate` = AUDIT_OFFICER only (excluded from SUPER_ADMIN). Models in `models/forensics.py`; evidence in git-ignored `backend/evidence/` under `keys/evidence.key`. `ocr.extract` takes `max_mb`/`max_pages`. Never return a variant's full order; printed codes are reported, never scored; results are labelled leads, not proof. Frontend: `components/forensics/*`, pages `/leak-detection` and `/leak-detection/[id]`. Tests stub `ocr._ocr_image_bytes` for images; real PaddleOCR was checked in the browser on a blurred photo.
- Phase 10: the Command Centre has no demo data any more (`services/dashboard.ts` uses `/api/dashboard/summary` + `/api/dashboard/live`; `services/demo/` was removed). Audit Logs page `/audit` (`routes/audit.py`, `audit.read`; forensics entry details hidden unless `forensics.investigate`). Per-role menus are `ROLE_MENU` in `lib/navigation.ts`. `DATA_DIR` setting moves DB/keys/packages/evidence; `python -m sample_data.demo --reset` rebuilds only `backend/demo-data/` (git-ignored) and refuses paths outside it; run the API on it with `$env:DATA_DIR="demo-data"`. Seeded audit entries are written by "seed script" and never claim reviews. `tests/test_security_sweep.py` hits every route signed-out (add new public routes to its `PUBLIC` set only deliberately). Docs live in `docs/` (API.md and DATABASE.md were generated from the routes and models at Phase 10; update them when routes or models change). When testing on the demo workspace, blank `TWILIO_*` so no real WhatsApp messages go out.
- TRUSTLINE (Phase 11): `services/trustline.py` (numbers from `TRUSTLINE_NUMBERS`/Phase 6 settings, `enqueue` inside the caller's transaction → sent after commit via `dispatcher`, retries, receipts, reminders, worker started in `main.lifespan`), `services/trustline_providers.py` (Twilio/mock/Meta stub, Twilio signature), `services/trustline_rules.py` (audit action → recipients; called by `log_event`, errors swallowed), `services/trustline_commands.py` (read-only inbound commands with the sender's RBAC), `routes/trustline.py`, model `TrustlineEvent`; `notify.py` now delegates to it. New notification types: add a rule keyed by the audit action, never send paper content/keys/tokens, give it a `dedupe_key` if it can repeat. Category "security" notices are visible only with `audit.read`. Tests: `test_trustline.py` (fake Twilio via `httpx.post`, `tl.dispatcher = tl.deliver`); conftest sets `TRUSTLINE_WORKER_SECONDS=0`. Never write audit entries from the delivery thread (hash-chain race).
- Cloud (Phase 12, `docs/DEPLOYMENT.md`): Vercel (frontend) → Render `kavach-api` (`render.yaml`, free plan, `requirements-cloud.txt` = no PaddleOCR) → Supabase Postgres + private Storage bucket. `ENVIRONMENT=production` refuses unsafe settings at startup (`settings.production_problems()`). Postgres schema = Alembic (`backend/migrations`, applied by `init_db` on start); SQLite keeps its forward-only `init_db`. Partial unique indexes need BOTH `sqlite_where` and `postgresql_where`. Postgres sessions run in UTC (audit hash covers timestamp text). Packages/evidence go through `services/storage.py` (`local` | `supabase`), never `Path` directly; keys through `utils/keyfile.py` (raw or base64, no auto-creation in production; Render Secret Files in `/etc/secrets`, prepared by `scripts.prepare_cloud_keys`). Data moves with `scripts.migrate_to_cloud --env-file .env.cloud` (backup, empty-target check, one transaction, sequence reset, per-row SHA-256 + KAVACH integrity checks). Frontend uses `NEXT_PUBLIC_API_URL=same-origin` + `KAVACH_API_ORIGIN` rewrite so the session cookie stays first-party. Tests on Postgres: `KAVACH_TEST_DATABASE_URL` (throwaway schema `kavach_test`). Postgres gotchas fixed in Phase 12: no `SUM(boolean)` (use `case`); a failed statement aborts the whole transaction, so TRUSTLINE rules run in a savepoint, and SQLAlchemy fires `after_commit`/`after_rollback` on SAVEPOINT release too (hooks check `in_nested_transaction()`); audit appends take a write lock first (`pg_advisory_xact_lock` / SQLite no-op UPDATE) so concurrent requests can't fork the hash chain. The API is not a Vercel Function (background TRUSTLINE threads, in-memory login lockout, 20 MB uploads, secret files). Vercel project `kavach` (root `frontend`) is linked via `frontend/.vercel` (git-ignored).

## Design system (highest priority)

Premium, original dark identity — think Linear / Vercel / Raycast / Stripe quality. Not a generic admin template.

- Surfaces: near-black background, graphite cards, hairline borders (low-contrast, 1px).
- Accents: electric blue primary, subtle indigo secondary. Semantic: emerald = verified, amber = pending, rose = alert.
- Font: Geist Sans (+ Geist Mono for hashes, IDs, code).
- Generous whitespace, consistent spacing scale, rounded-xl cards, quiet shadows.
- Collapsible sidebar, smooth Framer Motion micro-interactions (short, subtle — no bounce).
- Avoid: heavy gradients, neon glow, decoration without purpose.
- All colours are CSS-variable tokens in `globals.css`; components use tokens, never hard-coded hex.
- Reuse components from `components/ui` and `components/kavach` before creating new ones.
- Every page must be responsive and have loading, empty and error states.

## Development rules

- Work phase by phase (see README). Before coding: explain the plan, inspect files, list dependencies and files to change. After coding: run it, test it, fix errors, explain, give exact commands.
- Keep code modular and simple. Preserve working features. Do not touch unrelated modules.
- **Honesty:** never present a simulated feature as real. Label simulations in the UI (e.g. "Simulated — Twilio not configured"). Never claim production-grade security. Leak detection produces **investigative leads, not proof** — say so in the UI and reports.

## Security & secrets

- Never commit `.env`, API keys, passwords, Twilio credentials, private signing keys (`*.pem`, `backend/keys/`), the SQLite DB or uploaded files.
- Secrets go in `backend/.env` (template: `backend/.env.example` with placeholder values only).
- Ed25519 private keys are generated locally on first run and stored in `backend/keys/` (git-ignored).

## Git rules

- Use the existing GitHub repository **KAVACH**. Never create another repository.
- Commit and push each completed, tested phase with a meaningful message (e.g. `Phase 2: Command Centre dashboard`).
- Never force-push, rewrite history or run destructive git commands without explicit permission.
- Check `git status` before every commit; make sure no secrets are staged.
