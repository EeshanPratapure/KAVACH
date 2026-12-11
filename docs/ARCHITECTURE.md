# KAVACH architecture

KAVACH is a local, single-server prototype: a Next.js frontend talks to a FastAPI backend over JSON. The
backend owns every rule, key and record; the frontend only renders and, at centres, verifies.

```
 Browser (Next.js 16, React 19)                         FastAPI backend (Python 3.13)
 ┌──────────────────────────────┐   HTTPS/JSON +      ┌──────────────────────────────────────────┐
 │ role portals  /admin /setter │   session cookie    │ routes/   auth · questions · papers ·    │
 │ /controller /trustee /centre │ ─────────────────▶  │           approvals · distribution ·     │
 │ /auditor /leak-detection     │                     │           airlock · forensics · audit    │
 │ Command Centre, Audit Logs   │ ◀─────────────────  │ services/ business rules + crypto         │
 │                              │                     │ models/   SQLAlchemy 2 ─▶ SQLite          │
 │ Centre portal: Web Crypto    │                     │ keys/     AES / Ed25519 keys (git-ignored)│
 │  SHA-256 + Ed25519 verify    │                     │ packages/ sealed centre packages          │
 │ AIRLOCK vault (/airlock):    │                     │ evidence/ encrypted leak evidence         │
 │  IndexedDB + service worker  │                     └──────────────────────────────────────────┘
 └──────────────────────────────┘                        │ optional: Twilio WhatsApp, Google Gemini,
                                                         │ PaddleOCR (local)
```

## Technology stack

| Layer | Technology |
|---|---|
| Frontend | Next.js 16 (App Router, `cacheComponents`), React 19, TypeScript, Tailwind CSS 4, shadcn/ui on Base UI, Lucide, Framer Motion, Recharts |
| Browser crypto | Web Crypto: SHA-256, Ed25519 verify, ECDH P-256 + HKDF + AES-256-GCM, PBKDF2; IndexedDB; a service worker for `/airlock` |
| Backend | Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite, pytest |
| Crypto | `cryptography`: AES-256-GCM, Ed25519, ECDH P-256, HKDF; SHA-256 everywhere; scrypt for passwords |
| Documents | PyMuPDF (paper PDFs, forensic reports, PDF text), PaddleOCR 3 (scans and photos), RapidFuzz (duplicates, forensic matching) |
| Optional services | Google Gemini (question drafts), Twilio WhatsApp Sandbox via KAVACH TRUSTLINE (role-based notices, signed webhooks, read-only commands; mock provider with labelled simulation when not configured) |

## Lifecycle of a paper

1. **Question Vault** — setters write questions (or import by OCR / draft with Gemini); every question is
   checked for exact and near duplicates and must be approved by a reviewer who is not its author.
   Only `services/question_bank.eligible_for_paper()` feeds the generator.
2. **Paper Generator** — the Exam Controller creates an exam (date, centres, topic order). A max-flow
   selection picks exactly 90 questions, 9 per topic, at most 6 per setter, with balanced difficulty.
   Finalising snapshots the questions, computes the paper SHA-256 and creates one **Paper DNA variant per
   centre** (questions shuffled within each topic section, options shuffled per question). Each variant's
   order is AES-256-GCM encrypted; only its fingerprint is visible.
3. **Trustee approval** — the controller submits the paper. Each trustee opens it with a one-time review
   token and signs approve/reject over the package hash with their own Ed25519 key. Three distinct
   approvals release it; any change to the paper voids the round.
4. **Online distribution** — for every centre: a sealed package (AES-256-GCM with a per-package data key
   wrapped by the master key, GCM additional data binding exam/centre/variant) and an Ed25519-signed
   manifest. The centre operator downloads (resumable), the browser checks SHA-256 and the signature, the
   server re-checks, and the centre becomes READY. Operators see only their own centre (others: 404).
5. **AIRLOCK offline centres** — the package travels in advance; a signed Trustee Authorization Capsule
   carries the approval evidence, release policy and the package key split in two halves, each wrapped to
   one custodian's P-256 key. Release needs both custodians, the signed time window and a matching
   capsule, all checked in the browser without internet. Vault events are device-signed and hash-chained
   and sync to the server when the centre reconnects.
6. **Leak investigation** — the append-only Paper DNA registry keeps every finalised variant. The Audit
   Officer uploads a suspected copy; OCR text is matched to master questions and every registered copy is
   scored on question order and option order. Results are ranked **investigative leads, not proof**.
7. **Audit** — every sensitive action is appended to a SHA-256 hash chain (`audit_logs`); the Audit Logs
   page re-hashes the whole chain on demand.

## Backend layout

```
backend/
  main.py          app, CORS, routers, startup (init_db + seed)
  config.py        settings from env / backend/.env (DATA_DIR moves all data paths)
  database.py      engine, init_db() (forward-only migrations), transaction() helper
  models/          SQLAlchemy models — see docs/DATABASE.md
  schemas/         Pydantic request/response models
  routes/          HTTP endpoints — see docs/API.md
  services/        rules and crypto: question_bank, duplicates, ocr, gemini, paper_generator,
                   paper_dna, paper_pdf, approvals, signing, notify, distribution, airlock,
                   forensics, forensic_report, audit, auth
  utils/roles.py   six roles and their permissions (synced to the DB on start)
  sample_data/     seed.py (synthetic data), accounts.py (demo accounts), demo.py (demo workspace)
  tests/           pytest suite (temporary database and keys)
```

## Frontend layout

```
frontend/
  app/                 one folder per route; every gated page exports `instant = false`
  components/kavach/   design system: shell, sidebar, PageHeader, SectionCard, StatCard, badges…
  components/<module>/ dashboard, questions, papers, approvals, distribution, airlock, forensics, audit, portals
  components/ui/       shadcn/ui (Base UI)
  services/api.ts      typed API client (fetch with credentials)
  services/dashboard.ts Command Centre view model (all live data)
  services/package-download.ts, services/airlock/  centre-side verification and the offline vault
  lib/roles.ts         route access per role (mirror of the backend; the backend is the real control)
  lib/navigation.ts    per-role menus
```

## Data and configuration

- Default data: `backend/kavach.db`, `backend/keys/`, `backend/packages/`, `backend/evidence/`.
- Demo workspace: the same structure under `backend/demo-data/` when `DATA_DIR=demo-data` is set
  (`python -m sample_data.demo --reset` rebuilds only that folder).
- All of these are git-ignored. Settings and secrets live in `backend/.env` (template: `backend/.env.example`).
