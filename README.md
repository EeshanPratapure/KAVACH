# KAVACH

**Key-Authorized Verification and Audit for Confidential Exams** — a secure examination management
prototype that prevents paper leaks, controls distribution, supports offline centres and helps
investigate suspected leaks.

> Hackathon prototype. Security features are implemented with standard primitives
> (SHA-256, AES-256-GCM, Ed25519) and covered by automated tests, but have **not** been independently
> audited — do not use in production. See [docs/SECURITY.md](docs/SECURITY.md).

## Documentation

| Document | Contents |
|---|---|
| [docs/DEMO.md](docs/DEMO.md) | Step-by-step hackathon demonstration with demo accounts |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Architecture, technology stack, paper lifecycle, code layout |
| [docs/SECURITY.md](docs/SECURITY.md) | Security design, test evidence and known limitations |
| [docs/API.md](docs/API.md) | Every API endpoint with the permission it checks |
| [docs/DATABASE.md](docs/DATABASE.md) | Every table and column |

## Status

| Phase | Scope | Status |
|---|---|---|
| 1 | Project setup, API ↔ UI connection, database, design system, navigation | ✅ Done |
| 2 | Command Centre dashboard | ✅ Done |
| 3 | Question Vault: manual entry, Gemini generation, OCR import, duplicate detection, review | ✅ Done |
| 4 | Role-based access: sign-in, six roles, permissions, Setter / Controller portals, role dashboards | ✅ Done |
| 5 | Paper Generator: exam setup, rule-checked 90-question papers, replacement, centre variants (Paper DNA), PDFs | ✅ Done |
| 6 | Trustee portal, 3-of-5 Ed25519-signed approval, WhatsApp notifications (Twilio or labelled simulation) | ✅ Done |
| 7 | Centre portal and secure online distribution: sealed AES-256-GCM packages, signed manifests, resumable verified downloads, offline transfers | ✅ Done |
| 8 | KAVACH AIRLOCK: signed Trustee Authorization Capsules, two-channel provisioning, offline browser vault, dual-custody release, synchronised local audit | ✅ Done |
| 9 | Paper DNA registry and forensic leak investigation (evidence upload, OCR, ranked investigative leads, reports) | ✅ Done |
| 10 | Integration and security audit, live Command Centre, Audit Logs page, resettable demo workspace, documentation | ✅ Done |
| 11 | KAVACH TRUSTLINE: role-based WhatsApp notifications, signed webhooks, read-only commands, retries, Command Centre panel | ✅ Done |

## Stack

- **Frontend** — Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4, shadcn/ui (Base UI), Lucide, Framer Motion, Recharts
- **Backend** — Python 3.13, FastAPI, Pydantic v2, SQLAlchemy 2, SQLite, pytest
- **Question Vault** — Google Gemini (`google-genai` SDK), PaddleOCR 3 + PaddlePaddle (CPU), PyMuPDF, RapidFuzz
- **Papers** — PyMuPDF (PDF layout with built-in fonts), `cryptography` (AES-256-GCM for Paper DNA)
- **Approval** — `cryptography` Ed25519 signatures; Twilio WhatsApp Sandbox over its REST API (`httpx`), optional
- **Distribution** — `cryptography` (AES-256-GCM packages, Ed25519 manifests); Web Crypto (SHA-256, Ed25519) in the centre portal
- **AIRLOCK** — Web Crypto (Ed25519 device key, ECDH P-256 + HKDF + AES-256-GCM key halves, PBKDF2), IndexedDB, a service worker for the vault page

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

**Run the tests** (backend tests use a temporary database and keys, never `kavach.db`):

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; python -m pytest -q
```

```powershell
cd frontend; npx tsc --noEmit; npm run lint; npm run build
```

The frontend has no unit-test suite; it is checked by the TypeScript compiler, ESLint, the production build
and browser walkthroughs.

**Demo workspace** (recommended for presentations — a separate, resettable copy that never touches
`backend/kavach.db`):

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; python -m sample_data.demo --reset
```

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; $env:DATA_DIR = "demo-data"; uvicorn main:app --reload --port 8000
```

Everything (database, keys, packages, evidence, password files) then lives in `backend/demo-data/`
(git-ignored). Stop the API before resetting. The UI shows "demo data" in the sidebar footer and on the
sign-in page. See [docs/DEMO.md](docs/DEMO.md).

**Reset your main sample data** (deletes everything in `backend/kavach.db`):

```powershell
cd backend; .\.venv\Scripts\Activate.ps1; python -m sample_data.seed --reset
```

## Sample data

All data is synthetic and generated deterministically by `backend/sample_data/seed.py`:

- 500 **centre records** (400 online, 100 offline — remote locations weighted towards offline). They are
  generated names, not real or connected exam sites.
- 10 topics, 40 setters × 75 questions = 3,000 unique questions (each setter writes 25 questions in 3 topics)
- Questions are parameterised templates with **computed correct answers** (maths, physics, chemistry,
  reasoning, computing, finance) and mixed easy / medium / hard difficulty
- About 93% of the seeded questions are marked approved **by the seed script, not by a reviewer**, so a
  valid 90-question paper can be generated straight away. The dashboard shows how many approved questions
  are synthetic ("seed-approved"), and the audit log records exactly what the seed script did.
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
| Super Admin | `admin` | Everything except generating, approving papers and leak investigations; accounts, permission matrix, Audit Logs, read-only approvals |
| Exam Controller | `controller` | Whole question bank, review, topics, setter monitor, bank readiness, **Paper Generator** (only this role), submits papers for approval |
| Question Setter | `setter01` … `setter40` | Only their own questions: draft, edit, submit, resubmit after rejection |
| Trustee | `trustee1` … `trustee5` | Review submitted papers and approve or reject them (signed); approval history |
| Centre Operator | `centre.online`, `centre.offline`, `op.<centre id>`, `op2.<centre id>` | Their own centre only: download and verify its package; at offline centres, run the AIRLOCK vault as custodian A or B |
| Audit Officer | `auditor` | Audit Logs, security events and approval register, read-only; the only role that runs leak investigations |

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

## Paper Generator (Phase 5)

Exam Controller only (`papers.generate`; the Super Admin is deliberately excluded — separation of duties).

1. **Configure** an exam: name, date and time, duration, candidate instructions, the order of the 10
   topic sections, and the centres (all / online / offline / hand-picked).
2. **Generate.** The backend picks exactly 90 **approved, non-duplicate** questions: 9 per topic, 3 easy +
   3 medium + 3 hard per topic (30/30/30), at most 6 from any setter, no repeated question or text. The
   setter limit is solved as a maximum-flow problem, so if any valid paper exists it is found; if none
   exists the API returns `409` with the exact shortage (e.g. *"Physics has only 2 approved hard
   questions"*) and nothing is saved. Each question is **snapshotted** (text, options, correct answer,
   explanation) so later edits in the bank never change a generated paper. Every rule is re-checked
   from the saved rows and shown as a validation report.
3. **Review and replace.** Any question can be swapped for a candidate that keeps every rule (same topic
   and difficulty, setter stays ≤ 6, not already in the paper); the backend re-validates each swap.
4. **Finalise.** Locks the content, fixes the paper's SHA-256 (what trustees will approve in Phase 6) and
   creates one **variant per centre**: same 90 questions and difficulty mix, questions shuffled inside each
   section, options shuffled per question, its own Paper ID (`KVP-2027-001-V001`). The original-to-variant
   mapping (**Paper DNA**) is stored only encrypted with AES-256-GCM (key in git-ignored
   `backend/keys/paper-dna.key`, bound to its paper/variant/centre) and is never returned by any API — it
   is kept for leak investigation in Phase 8. A finalised paper can be reopened (variants discarded) until
   it is sent for approval.
5. **Export PDFs:** master paper, master answer key (with explanations), and per-centre paper and answer
   key. Candidate papers are built from a structure that has no answer fields; answer keys are stamped
   RESTRICTED on every page. Every export is audited.

Generation, replacement and finalising each run in one database transaction — saved completely or not
at all. **Back up `backend/keys/paper-dna.key`:** without it, existing variants can't be decrypted. The
key sits on the same machine as the database, so this protects a copied database or export, not a
compromised server.

## Trustee approval (Phase 6)

1. **Submit.** The Exam Controller submits a finalised paper. A new **approval round** records the SHA-256 of
   the canonical examination package — the master paper hash (recomputed from the stored questions), exam
   details, and every centre variant's Paper ID and DNA fingerprint — and the paper moves to
   `pending_approval`. All five trustees are notified.
2. **Review.** A trustee opens the paper in the portal (`/trustee`). Opening it is audited and issues a
   **one-time review token** bound to that trustee and round (expires after 30 minutes, used once).
3. **Decide.** The trustee approves or rejects (a reason is required to reject), quoting the package hash they
   reviewed. The backend checks the paper is unchanged, then stores the decision **signed with that trustee's
   Ed25519 key**. One decision per trustee per round is enforced by a database unique constraint; repeats,
   wrong tokens, other trustees' tokens and a different hash are refused.
4. **Release rule.** Before marking a paper `approved`, the backend re-verifies every signature, the signing
   key and the package hash; only **3 distinct valid approvals** release it. **One rejection** closes the round,
   marks the paper `rejected` and notifies the Exam Controller (reopen to fix, or resubmit).
5. **Changes void approvals.** If the paper changes after submission, the next action detects the hash
   mismatch, voids the round (critical audit event) and a new round with new approvals is required.
6. Only an `approved` paper whose round still verifies is eligible for Centre Distribution (Phase 7).

Separation of duties: the Exam Controller can submit and withdraw but never decide (and whoever submitted a
round can't approve it); the Super Admin and Audit Officer can only watch (`/approvals`). Trustees don't see
other trustees' decisions until a round closes, so each decides independently.

**Signing keys.** Each trustee's Ed25519 private key is created on first use in `backend/keys/trustees/`
(git-ignored, never sent to the browser); public keys are stored in the database and listed on `/approvals`.
Back this folder up. Honest limit: because the server holds the keys, a signature proves the record wasn't
altered after the authenticated trustee decided — not that the trustee's own device signed it (that would
need trustee-held keys such as a hardware token or WebAuthn).

**WhatsApp.** With `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM` and recipient numbers
(`TWILIO_TRUSTEE_NUMBERS=T-1=+91…,T-2=+91…`, `TWILIO_CONTROLLER_NUMBER`) in `backend/.env`, notices go out
through the Twilio WhatsApp Sandbox (each recipient must first join the sandbox). Otherwise they are recorded
as **"Simulated — Twilio not configured"**. Either way they appear in each person's in-app inbox (bell) and the
delivery log on `/notifications`. Messages only point to the portal: there is no reply handler, so nothing can
be approved by WhatsApp.

## Centre distribution (Phase 7)

1. **Gate.** The Exam Controller opens **Centre Distribution** (`/distribution`) and picks an exam. Packages can
   be built only if the paper passes `release_eligible` — 3 distinct, valid Ed25519 trustee signatures over the
   current package hash. This is re-checked when building and again at every centre verification.
2. **Seal.** For each target centre KAVACH takes that centre's own Paper DNA variant and writes its question
   paper (questions and shuffled options in that centre's order — **no answer key, explanations or master
   positions**). It encrypts it with **AES-256-GCM** under a fresh data key; the GCM associated data binds it
   to the package, exam, centre, paper, variant and approval round. The data key is stored only wrapped with
   the package master key and is **not given to centres in this phase** — packages stay sealed until a later
   key release. The file goes to `backend/packages/` (git-ignored).
3. **Sign.** A manifest (package, exam ID, centre ID, paper and variant IDs, approval round and hash,
   ciphertext SHA-256, size) is signed with the KAVACH distribution **Ed25519** key.
4. **Download.** An operator signs in and sees only their own centre's packages (`/centre`); another
   centre's package ID returns 404 and the attempt is logged as a critical security event. The browser
   downloads in small `Range` requests, so an interrupted download resumes from the last byte; `If-Range`
   with the package hash restarts it if the package was replaced meanwhile.
5. **Verify.** The browser checks the SHA-256 against the signed manifest, the Ed25519 signature (Web
   Crypto) and the exam/centre IDs, then reports to the server, which repeats every check — file present,
   hash, signature, exam and centre binding, trustee approval still valid, and authenticated decryption
   against the content hash. **Only then is the centre READY.** A failure marks the package failed for the
   controller, who can let the centre retry or **reissue** it (new data key, old file withdrawn).
6. **Offline centres** have no network download. The controller exports the sealed file for physical
   transfer and **records the hand-over** (medium and reference); only then does the centre count as
   delivered. Opening it at the centre is the next phase (Offline Vault).

Every build, download part, verification, refusal, transfer, export and reissue is stored in
`package_events` (with the user and time) and summarised in the hash-chained audit log.

**Operator accounts.** `centre.online` and `centre.offline` exist from the start. Create one account for every
other centre (username `op.<centre id>`, random passwords written to git-ignored
`backend/keys/centre-operators.txt`; existing accounts are not touched):

```powershell
cd backend; .\.venv\Scripts\python.exe -m sample_data.accounts --centre-operators
```

**Keys.** `backend/keys/package-master.key` (wraps package data keys) and `backend/keys/distribution.ed25519`
(signs manifests) are created on first use, git-ignored and must be backed up. Honest limit: both sit on the
backend machine, so this protects against substituted, corrupted or wrong-centre packages and a copied
database — not against someone who controls the server.

## KAVACH AIRLOCK — offline centres (Phase 8)

The 100 offline centres have no internet on exam day. AIRLOCK authorises the release **in advance** and lets the
centre verify everything locally. Pages: **AIRLOCK Control** (`/offline-vault`, Exam Controller; admin and
auditor read-only) and the centre's **AIRLOCK Vault** (`/airlock`, opened from the Centre Desk).

1. **Vault and custodians (online, ahead of time).** An operator registers the centre's computer: the browser makes a
   non-extractable Ed25519 **device key** and KAVACH stores only its public half. The vault pins the KAVACH signing
   key (trust on first use) and a trustee key list signed by it. Two **different** operators of the centre, each
   signed in as themselves, enrol as **custodian A** and **custodian B**: each gets a P-256 key pair made in the
   browser; the private key is stored only encrypted under that custodian's passphrase (PBKDF2 + AES-256-GCM).
2. **Trustee Authorization Capsule (TAC).** After 3-of-5 approval the controller issues a capsule per centre. It is
   signed with Ed25519 and binds exam ID, centre ID, paper and variant, the package's SHA-256, the approval round and
   its hash, and the **release policy** (window from 30 min before the start to 30 min after the end, one release,
   dual custody). It carries every approving trustee's exact signed decision (the approval evidence), all for the
   same round and paper hash. The package key is split into two random halves (XOR); each half is encrypted to one
   custodian (ECDH P-256 + HKDF-SHA256 + AES-256-GCM). The capsule holds no usable key on its own.
3. **Two channels.** The sealed package (Phase 7) and the capsule arrive **separately** — downloaded in advance or
   carried as files (`.kvpkg`, `.kvtac`). The vault accepts them only together and only when every check passes, then
   writes a **signed provisioning receipt**. Another centre's capsule or package is rejected.
4. **Offline checks (no internet).** Capsule signature, centre binding, package hash, the 3 trustee signatures
   against the pinned trustee keys (same round and paper hash), known revocations, the release window, and the clock:
   the device time must not be behind the last signed KAVACH time or wound back, and each custodian confirms the start
   on an independent clock.
5. **Dual-custody release.** Custodian A and custodian B each enter their passphrase; each recovers only their half.
   With both, the vault decrypts the package in memory, checks the content hash and shows the paper. The release is
   recorded once; re-opening (e.g. after a page reload) needs both custodians again and is logged as a re-open. There
   is no override code. The plaintext paper is never written to IndexedDB or the service-worker cache.
6. **Audit and sync.** Every step (including refusals) becomes a local event signed by the device key and hash-chained
   to the previous one. When the centre reconnects, **Sync audit** uploads them; the server verifies each signature and
   the chain order, stores each event once (re-sent events are reported as duplicates), marks the package delivered
   from the signed receipt, records who released it, and flags a release whose device time is outside the window.
7. **Revocation.** The controller can revoke a capsule (reissuing a package revokes its capsule too). The notice is
   signed; the vault honours it at its next sync or when a signed revocation file is carried in.

**Second custodian accounts.** AIRLOCK needs two operators per offline centre. Create `op2.<centre id>` for each
offline centre that has only one (random passwords appended to git-ignored `backend/keys/centre-operators.txt`):

```powershell
cd backend; .\.venv\Scripts\python.exe -m sample_data.accounts --airlock-custodians
```

**Honest limits.** This is a browser prototype, not hardware security:
- Everything lives in one browser profile. Someone with the computer can copy the sealed package and the
  passphrase-wrapped custodian keys and try to guess passphrases offline; clearing site data erases the vault
  and its one-time release record. Production should hold custodian keys and the release counter in hardware
  (TPM/HSM or a smart card per custodian).
- A disconnected browser cannot prove the true time; the window and clock checks reduce, not remove, that risk.
  Out-of-window releases are only detected when the audit syncs.
- Emergency revocation **cannot reach a disconnected centre** until its next sync or an authorised transfer.
- The backend that seals packages can also open them, and the vault trusts the key it pinned at registration.

## Paper DNA and leak investigation (Phase 9)

**Leak Investigation** (`/leak-detection`) is for the **Audit Officer only**; the backend refuses everyone else
(permission `forensics.investigate`), including the Super Admin, the Exam Controller, setters and centre operators.

- **Paper DNA registry.** When a paper is finalised, KAVACH records that version and every centre variant in an
  append-only registry: exam, paper, centre, the variant's public fingerprint and an encrypted copy of its
  question/option order (same AES-256-GCM key as Phase 5). Question content is stored encrypted, without answers.
  Reopening a paper marks its variants "discarded" but keeps them, so an old copy stays traceable. Papers finalised
  before Phase 9 are added automatically. The registry tab offers fingerprint / variant / centre lookup and an
  integrity check (every variant decrypts, holds the same 90 questions with the same marks and difficulty mix per
  section, and still matches its fingerprint). No API returns a variant's order.
- **Evidence.** Upload a suspected leaked copy (PDF, PNG or JPG, up to 20 MB / 30 PDF pages; type, magic bytes and
  size are checked). The original is stored **encrypted** in `backend/evidence/` (git-ignored, key
  `backend/keys/evidence.key`) with its SHA-256, which is re-checked on every download. Text comes from the PDF text
  layer or PaddleOCR. The OCR text is never changed; the investigator can save a corrected "reviewed" text and
  re-run the analysis — every run records which text it used.
- **Matching.** KAVACH finds the master questions in the text (fuzzy matching of the question, confirmed by its
  options — many questions differ only in a number) and compares two independent signals with every registered
  copy (all variants plus the master): **question sequence** (the printed number, or the relative order of
  questions in a section when numbers are unreadable) and **option order**. Each observation adds or subtracts
  log₂ likelihood-ratio "bits", allowing 5% OCR error. Results: *strong lead*, *moderate lead*, *inconclusive*
  (copies can't be told apart, or too little signal) or *insufficient evidence* (fewer than 3 questions — no
  candidate is shown). Printed codes in a header are shown but never scored, because they are easy to alter.
- **Case management.** Notes, status (open → in review → escalated → closed; closing or reopening needs a
  reason), full case history and a PDF report. Viewing a case, opening the original evidence, registry lookups,
  integrity checks and report exports are all written to the case history and the hash-chained audit log.

**Honest limits.** Results are **investigative leads, not proof** that a leak happened at a centre or that any person
is responsible. The sequence model treats question pairs as independent, which under-counts evidence from unnumbered
fragments (it errs towards "inconclusive"). A copy retyped in a different order, or with options reworded, defeats it.
OCR quality limits what can be read; a very blurred photo gives "insufficient evidence". The Audit Officer sees
where the evidence questions sit in the top-ranked variants, which is part of the mapping. Evidence and registry keys
live on the same machine as the database, so encryption protects copies and backups, not a compromised server.

## Command Centre and Audit Logs (Phase 10)

- **Every Command Centre figure is read from the database** — `GET /api/dashboard/summary` (centres,
  question bank, setters, difficulty), `GET /api/dashboard/live` (newest exam, recent audit activity,
  failed sign-ins and security warnings in 24 h, audit-chain status, AIRLOCK vaults registered), the newest
  approval round and the distribution status. The former demo scenario has been removed. Synthetic sample
  data (centre records, seed-approved questions) is labelled as such. The activity feed leaves out
  sign-ins (counted separately) and leak investigations (Audit Officer only).
- **Audit Logs** (`/audit`, Super Admin and Audit Officer): every entry newest first, search, category
  and severity filters, paging, each entry's details and hashes, and a re-hash of the whole chain
  (`GET /api/audit/events`, `GET /api/audit/verify`). Details of investigation entries are shown only to
  the Audit Officer.
- **Role menus:** each role's sidebar lists only the pages its job needs; the server still enforces access.

## KAVACH TRUSTLINE — WhatsApp (Phase 11)

TRUSTLINE tells each role what needs its attention, by WhatsApp (Twilio WhatsApp Sandbox) and in the in-app
inbox (bell). **WhatsApp never approves, rejects or releases anything**: trustees decide only in the signed-in
portal, bound to the exact paper hash and approval round, and the 3-of-5 and AIRLOCK rules are unchanged.
Messages carry codes, counts and portal links — never paper content, keys, capsules or review tokens.

| Role | Messages |
|---|---|
| Question Setter | Submission received; questions approved; questions needing correction (with the reviewer's note) |
| Exam Controller | Questions awaiting review; paper generated / finalised; trustee decisions and quorum (Phase 6); packages built; verification failures; all online centres verified; offline centre reconnected and synchronised; AIRLOCK release |
| Trustee | Approval requested (Phase 6); reminders while undecided (automatic after `TRUSTLINE_REMINDER_HOURS`, or the controller's "Remind pending trustees") |
| Centre Operator | Own package ready (online download, or AIRLOCK pre-provisioning); AIRLOCK authorization ready; verification failed; release recorded or authorization revoked |
| Audit Officer | Security incidents: wrong-centre access, invalid package hash/signature, voided rounds, rejected AIRLOCK sync, repeated failed sign-ins, forged webhooks, WhatsApp "approval" attempts |
| Super Admin | The same incidents, plus failed WhatsApp deliveries (in-app) |

**How it works.** Notices are created from audit-log events (`services/trustline_rules.py`) inside the same
database transaction and sent only after it commits, in the background, so a slow or failing provider never
blocks or rolls back a KAVACH action. Temporary failures (network, 429, 5xx) are retried up to
`TRUSTLINE_MAX_ATTEMPTS` with back-off; permanent ones (e.g. the person never joined the sandbox) are marked
failed and reported to the Super Admin. Duplicates are prevented per event and recipient.

**Inbound commands** (read-only, answered with the sender's own permissions and centre): `STATUS`,
`MY TASKS`, `PENDING APPROVALS`, `CENTRE STATUS [centre code]`, `HELP`. The sender is recognised by the numbers
in `backend/.env`; unknown or shared numbers get no information. Replies such as "APPROVE" are refused and
logged as security warnings. Webhooks (`/api/trustline/webhook/inbound` and `/webhook/status`) require Twilio's
`X-Twilio-Signature` and are switched off in mock mode; repeated deliveries of the same message or receipt
are ignored.

**Command Centre** (Super Admin, Exam Controller, Audit Officer): provider and mode, sent / delivered /
failed / pending / simulated counts, history, pending and failed messages, incidents (Audit Officer and
Super Admin only), webhook status, recent commands and receipts, "Try a command as yourself" (nothing is
sent), "Send test message" and "Retry failed" (Super Admin) and "Remind pending trustees" (Exam Controller).

**Modes.** Without Twilio settings everything runs on the **mock provider**: messages are stored and shown as
"Simulated", never as sent or delivered. `TRUSTLINE_PROVIDER=meta` is only an interface stub for a future
Meta WhatsApp Cloud API adapter and falls back to the mock provider.

### Testing a real WhatsApp message (Twilio Sandbox)

1. Create a free Twilio account → Messaging → Try it out → **Send a WhatsApp message**. From your phone, send
   the shown `join <code>` message to the sandbox number (+1 415 523 8886).
2. In `backend/.env`: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_WHATSAPP_FROM=whatsapp:+14155238886`
   and `TRUSTLINE_NUMBERS=admin=+91XXXXXXXXXX` (your number in international format; add more as
   `username=number`, comma-separated). Restart the API.
3. Sign in as `admin` → Command Centre → TRUSTLINE shows **Live · Twilio Sandbox** → **Send test message**.
4. For replies and delivery receipts, expose the API (e.g. `ngrok http 8000`), set
   `TRUSTLINE_PUBLIC_URL=https://<your-tunnel>` and in the Twilio sandbox settings set "When a message comes
   in" to `https://<your-tunnel>/api/trustline/webhook/inbound` (POST). Then send `HELP` or `STATUS` from your
   phone. Link a number to **one** account for commands; a number shared by several accounts gets no answer.

## Project layout

```
backend/    FastAPI app — main.py, config.py, database.py, models/, schemas/, routes/, services/, utils/, sample_data/
frontend/   Next.js app — app/ (routes), components/kavach (design system), components/ui (shadcn), hooks/, lib/, services/
```

## Configuration

Copy `backend/.env.example` to `backend/.env` for local settings: `GEMINI_API_KEY` and
`GEMINI_MODEL` for AI generation (free key from Google AI Studio), sign-in settings
(`DEMO_PASSWORD`, `SESSION_HOURS`, `SESSION_COOKIE_SECURE`), `DNA_KEY_FILE` (Paper DNA key location),
`TRUSTEE_KEY_DIR` (trustee signing keys), `PACKAGE_DIR` / `PACKAGE_KEY_FILE` / `DISTRIBUTION_KEY_FILE`
(centre packages and their keys), `DATA_DIR` (move all data to another folder — used by the demo workspace),
`TRUSTLINE_PROVIDER`, `TRUSTLINE_NUMBERS`, `TRUSTLINE_PUBLIC_URL`, `TRUSTLINE_WORKER_SECONDS`,
`TRUSTLINE_MAX_ATTEMPTS`, `TRUSTLINE_REMINDER_HOURS` (Phase 11, WhatsApp), `AIRLOCK_RELEASE_LEAD_MINUTES` / `AIRLOCK_RELEASE_GRACE_MINUTES` (the capsule
release window), `EVIDENCE_DIR` / `EVIDENCE_KEY_FILE` / `EVIDENCE_MAX_MB` / `EVIDENCE_MAX_PDF_PAGES` (leak
evidence storage and limits) and the optional Twilio WhatsApp Sandbox settings.
`.env` files and private keys are git-ignored and must never be committed.
