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
| 3 | Question Vault, uploads, OCR, duplicate detection | Planned |
| 4 | Intelligent Paper Generator and validation | Planned |
| 5 | Trustee Approval and WhatsApp notifications | Planned |
| 6 | Encryption and Offline Examination Vault | Planned |
| 7 | Paper DNA and Leak Detection | Planned |
| 8 | Integration, testing, polish, demo prep | Planned |

## Stack

- **Frontend** — Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, shadcn/ui (Base UI), Lucide, Framer Motion, Recharts
- **Backend** — Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite
- **Planned** — PaddleOCR, PyMuPDF, `cryptography`, PWA / IndexedDB / Web Crypto, Twilio WhatsApp Sandbox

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

Open http://localhost:3000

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

Copy `backend/.env.example` to `backend/.env` for local settings (Twilio credentials in Phase 5).
`.env` files and private keys are git-ignored and must never be committed.
