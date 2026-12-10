# KAVACH

**Key-Authorized Verification and Audit for Confidential Exams** — a secure examination management
prototype that prevents paper leaks, controls distribution, supports offline centres and helps
investigate suspected leaks.

> Hackathon prototype. Security features are implemented with standard primitives
> (SHA-256, AES-256-GCM, Ed25519) but have **not** been audited — do not use in production.

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Project setup, API ↔ UI connection, database, design system, navigation | ✅ Done |
| 2 | Command Centre dashboard | ✅ Done |
| 3 | Question Vault: manual entry, Gemini generation, OCR import, duplicate detection, review | ✅ Done |
| 4 | Role-based access: sign-in, six roles, permissions, Setter / Controller portals, role dashboards | ✅ Done |
| 5 | Intelligent Paper Generator and validation | Planned |
| 6 | Trustee Approval and WhatsApp notifications | Planned |
| 7 | Encryption and Offline Examination Vault | Planned |
| 8 | Paper DNA and Leak Detection | Planned |
| 9 | Integration, testing, polish, demo prep | Planned |

## Stack

- **Frontend** — Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, shadcn/ui (Base UI), Lucide, Framer Motion, Recharts
- **Backend** — Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite, pytest
- **Question Vault** — Google Gemini (`google-genai` SDK), PaddleOCR 3 + PaddlePaddle (CPU), PyMuPDF, RapidFuzz
- **Planned** — `cryptography`, PWA / IndexedDB / Web Crypto, Twilio WhatsApp Sandbox

## Run locally (Windows PowerShell)

Requirements: Node.js 20+, Python 3.13, Git.

**Backend** (first time):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Start it:

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; uvicorn main:app --reload --port 8000
```

On first start the API creates `backend/kavach.db` and loads sample data automatically.
API docs: http://localhost:8000/docs

**Frontend** (first time: `cd frontend; npm install`):

```powershell
cd frontend; npm run dev
```

Open http://localhost:3000 and sign in (see [Sign-in and roles](#sign-in-and-roles)). Use
`localhost`, not `127.0.0.1` — the session cookie is only sent to the API on the same site.

**Run the backend tests** (they use a temporary database, never `kavach.db`):

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; python -m pytest -q
```

**Reset the sample data** (deletes everything in the local database):

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; python -m sample_data.seed --reset
```

## Sample data

All data is synthetic and generated deterministically by `backend/sample_data/seed.py`:

- 500 centres (400 online, 100 offline — remote locations weighted towards offline)
- 10 topics, 40 setters × 75 questions = 3,000 unique questions (each setter writes 25 questions in 3 topics)
- Questions are parameterised templates with **computed correct answers** (maths, physics, chemistry,
  reasoning, computing, finance) and mixed easy / medium / hard difficulty
- 5 trustees; release requires ≥ 3 distinct approvals
- A hash-chained audit log (each entry stores the SHA-256 of the previous one)

## Question Vault (Phase 3)

- **Lifecycle:** `draft → pending → approved | rejected`. Saving never approves; OCR and AI questions
  are always saved as drafts. Only **approved questions that are not flagged as duplicates** are
  available to the paper generator (`services/question_bank.eligible_for_paper`).
- **Gemini generation** runs only on the backend with `GEMINI_API_KEY` from `backend/.env`. Batches
  of 10–20 MCQs are validated (4 distinct options, one correct answer) before saving. There is no
  fallback: without a key, or when Gemini fails (invalid key, quota, timeout), the UI shows the error
  and nothing is saved.
- **OCR import** accepts PDF/PNG/JPG (≤ 10 MB, PDFs ≤ 10 pages; extension and file signature are both
  checked). Text-based PDFs are read with PyMuPDF; scans and images with PaddleOCR (the first run
  downloads its models). The extracted text and detected questions are shown for editing before
  anything is saved. The file is not stored — only its SHA-256 goes into the audit log.
- **Duplicate detection** flags, never deletes. *Exact*: same normalised text (SHA-256).
  *Similar*: same topic, ≥ 85% RapidFuzz token-sort similarity, same numbers and same answer. A
  flagged question can't be approved until a reviewer clears the flag or rejects it. "Scan whole
  bank" checks existing questions too.
- **Topics** (names/descriptions) are editable; codes and targets (300 per topic, 75 per setter)
  are fixed. Drafts don't count towards targets or the dashboard.
- Every action is written to the hash-chained audit log with the signed-in user (e.g.
  `controller (Exam Controller)`).

## Sign-in and roles (Phase 4)

| Role | Demo account(s) | Can do |
|---|---|---|
| Super Admin | `admin` | Everything; accounts and permission matrix |
| Exam Controller | `controller` | Whole question bank, review, topics, setter monitor, bank readiness |
| Question Setter | `setter01` … `setter40` | Only their own questions: draft, edit, submit, resubmit after rejection |
| Trustee | `trustee1` … `trustee5` | Trustee desk (approval workflow arrives in Phase 6) |
| Centre Operator | `centre.online`, `centre.offline` | Their own centre (package workflow arrives in Phase 7) |
| Audit Officer | `auditor` | Audit log and security events, read-only |

- **Passwords are never hard-coded.** On first start the API creates the 50 demo accounts with
  random passwords and writes them to `backend/keys/demo-accounts.txt` (git-ignored). To use one
  shared password instead, set `DEMO_PASSWORD` in `backend/.env` before the first start. To issue
  new passwords later:

  ```powershell
  cd backend; .\.venv\Scripts\Activate.ps1; python -m sample_data.accounts --reset-passwords
  ```

- **Sessions:** a random token in an httpOnly, SameSite=Lax cookie; the database stores only its
  SHA-256. Sessions expire after `SESSION_HOURS` (8) and are revoked on sign-out or password change.
  Passwords are hashed with scrypt; 5 failed sign-ins in 15 minutes lock the account for a while.
- **Enforcement is on the API.** Every endpoint checks the role's permissions (`401` signed out,
  `403` wrong role). Setters get `404` for anyone else's question, can change a question only while
  it is a draft or rejected, and can never review — nobody can approve a question they wrote.
  The frontend hides what a role can't use, but security does not depend on it.
- **Limits (prototype):** no MFA, the lockout counter is in memory, and one browser holds one
  session at a time (use a private window to sign in as a second role).

## Live vs demo data

The Command Centre reads **live** figures from `GET /api/dashboard/summary` (centres, question bank,
setters, difficulty, trustee identities). Sections that depend on modules not built yet — the current
examination, trustee decisions, security activity, alerts and header notifications — use a **demo
scenario** from `frontend/services/demo/exam-scenario.ts`. Every such section carries a "Demo" badge
in the UI, and each part is replaced by real data when its phase is delivered.

## Project layout

```
backend/    FastAPI app — main.py, config.py, database.py, models/, schemas/, routes/, services/, utils/, sample_data/
frontend/   Next.js app — app/ (routes), components/kavach (design system), components/ui (shadcn), hooks/, lib/, services/
```

## Configuration

Copy `backend/.env.example` to `backend/.env` for local settings: `GEMINI_API_KEY` and
`GEMINI_MODEL` for AI generation (free key from Google AI Studio), sign-in settings
(`DEMO_PASSWORD`, `SESSION_HOURS`, `SESSION_COOKIE_SECURE`), Twilio credentials in Phase 6.
`.env` files and private keys are git-ignored and must never be committed.
