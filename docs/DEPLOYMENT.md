# KAVACH cloud deployment (Phase 12)

| Part | Service | Plan |
|---|---|---|
| Frontend (Next.js) | Vercel | Hobby (free) |
| Backend (FastAPI) | Render web service `kavach-api` (`render.yaml`) | Free (512 MB) |
| Database | Supabase PostgreSQL | Free |
| Packages + evidence | Supabase Storage, **private** bucket `kavach-private` | Free |

Local development is unchanged: SQLite (`backend/kavach.db`), files in `backend/packages` and `backend/evidence`,
keys in `backend/keys`, full PaddleOCR.

## How the pieces talk

```
browser ──https──> Vercel (Next.js)  ── /api/*, /docs (rewrite) ──>  Render (FastAPI) ──TLS──> Supabase Postgres
                                                                             └──https──> Supabase Storage (private)
Twilio ──https (signed webhooks)──────────────────────────────────>  Render
```

* The browser only ever talks to the Vercel domain. `NEXT_PUBLIC_API_URL=same-origin` makes it call the site's
  own `/api/*`, which Next.js forwards to `KAVACH_API_ORIGIN` (server-side setting, never sent to the browser).
  The session cookie is therefore first-party (`SameSite=Lax`, `Secure`, `HttpOnly`) — no cross-site cookies.
* Only the backend knows the database URL, the storage service key, Twilio credentials and the private keys.
* Packages and evidence are AES-256-GCM ciphertext before they are stored. The bucket is private and has no
  public or signed URLs: the API reads a file and streams it to a signed-in user after its usual checks.

## What used to depend on the local disk

| Data | Local | Cloud |
|---|---|---|
| Database | `kavach.db` (SQLite) | Supabase Postgres; schema by Alembic (`backend/migrations`) |
| Sealed centre packages | `backend/packages/` | bucket `kavach-private/packages/...` |
| Leak evidence (encrypted) | `backend/evidence/` | bucket `kavach-private/evidence/...` |
| Paper DNA, package master, distribution, evidence, 5 trustee keys | `backend/keys/` | Render Secret Files in `/etc/secrets/` |
| Demo account passwords | `backend/keys/demo-accounts.txt` | not needed: password hashes are migrated with the users |
| OCR uploads | temp file, deleted after reading | same (temp only); PaddleOCR is not installed on the free plan |

Production never creates a key by itself (`ALLOW_KEY_CREATION` is off): a missing key file stops that operation
with a clear message instead of making a new key that would not match existing data.

## One-time setup

### 1. Supabase
1. Create a project (region **Southeast Asia (Singapore)**, the same region as the Render service). Save the
   database password in your password manager.
2. **Connect** → copy the **Session pooler** connection string (port 5432). Render cannot reach the IPv6-only
   direct connection. Use a database password of letters and digits only: characters such as `@`, `:`, `/`,
   `#` or `%` break the URL unless they are percent-encoded (`@` → `%40`).
3. **Project Settings → API keys** → copy the project URL and the **secret** (service_role) key.
4. Create `backend/.env.cloud` from `backend/.env.cloud.example` and fill in the three values. It is git-ignored.

### 2. Migrate the data (from your computer)
```powershell
cd backend
.\.venv\Scripts\python.exe -m scripts.migrate_to_cloud --env-file .env.cloud
```
It backs up `kavach.db` to `backend/backups/`, creates the schema with Alembic, refuses a non-empty target,
copies all 34 tables in one transaction keeping every id, fixes the id sequences, compares row counts and a
SHA-256 of every row, runs KAVACH's own checks (audit hash chain, trustee signatures, paper hashes, Paper DNA
registry), then uploads packages/evidence to the private bucket and reads each one back. Your local database
and files are only read. Re-check any time with `--check`.

### 3. Keys for Render
```powershell
.\.venv\Scripts\python.exe -m scripts.prepare_cloud_keys
```
Writes base64 copies of the 9 backend keys to `backend/cloud-secrets/` (git-ignored) and prints their IDs.
In Render → `kavach-api` → **Environment → Secret Files**, add each file with the **same name**
(`paper-dna.key`, `package-master.key`, `distribution.ed25519`, `evidence.key`, `T-1.ed25519` … `T-5.ed25519`).
Keep `backend/keys/` backed up: the cloud and local deployments share these keys.

### 4. Render (backend)
1. Render → **New → Blueprint** → connect the GitHub repository → it reads `render.yaml`.
2. Fill in the `sync: false` values: `DATABASE_URL`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`,
   `CORS_ORIGINS` and `APP_URL` (the Vercel URL), `TRUSTLINE_PUBLIC_URL` (the Render URL), and optionally
   `GEMINI_API_KEY`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TRUSTLINE_NUMBERS`.
3. Add the secret files (step 3). Deploy. Health check: `https://<service>.onrender.com/api/health`.

With `ENVIRONMENT=production` the API **refuses to start** if: the database is SQLite, storage is local, the
cookie is not `Secure`, `CORS_ORIGINS` is missing or includes localhost, key creation is on, or
`DEMO_PASSWORD` is set. The reason is printed in the Render log.

### 5. Vercel (frontend)
1. vercel.com → **Add New → Project** → import the GitHub repository `KAVACH`.
2. **Root Directory**: `frontend` (Framework preset: Next.js is detected; keep the default build command).
3. **Environment Variables** (Production and Preview) — these two only, no secrets:

| Variable | Value | Exposed to browser? |
|---|---|---|
| `NEXT_PUBLIC_API_URL` | `same-origin` | yes (not secret) |
| `KAVACH_API_ORIGIN` | `https://<service>.onrender.com` (no trailing slash) | no (used by the server-side rewrite) |

4. **Deploy**. Every push to `main` then redeploys automatically. Rewrites are fixed at build time: after
   changing `KAVACH_API_ORIGIN`, redeploy.
5. Put the Vercel URL into Render's `CORS_ORIGINS` and `APP_URL`.

#### Why the API is not a Vercel Function
Vercel's Python runtime could import the FastAPI app, but KAVACH relies on things a serverless function does not
keep, so moving it would silently weaken features. The API therefore stays a long-running Render service:

| KAVACH needs | On Vercel Functions |
|---|---|
| TRUSTLINE sends WhatsApp messages from a background thread after commit, and a worker retries failures and sends trustee reminders (`main.lifespan`) | The instance is frozen once the response is sent; threads and the worker do not keep running, so messages would be late or lost and reminders would never run |
| Login lockout (5 failures → 15 min) counts attempts in process memory | Many short-lived instances each have their own count, so the lockout stops working |
| Question uploads up to 10 MB, leak evidence up to 20 MB | Function request bodies are capped at 4.5 MB (a 20 MiB opt-in is in beta) |
| Private keys as files in a secret store (`/etc/secrets`) | No secret files; keys would have to move into environment variables (code change) |
| Startup runs Alembic and the seed check once | Would run on every cold start |

### 6. Twilio (optional)
In the WhatsApp Sandbox settings set **When a message comes in** to
`https://<service>.onrender.com/api/trustline/webhook/inbound` (POST). Delivery receipts use
`TRUSTLINE_PUBLIC_URL` automatically. Unsigned or wrongly signed webhook calls are refused (403).

## Migrations later on
Change a model → `alembic revision --autogenerate -m "..."` against a Postgres database → review the file →
commit. The API applies pending migrations on start (`init_db` → `alembic upgrade head`); the free plan runs a
single instance, so there is no migration race. SQLite (local) keeps its forward-only `init_db` upgrade.

## Running the tests against PostgreSQL
```powershell
$env:KAVACH_TEST_DATABASE_URL = "<a Postgres URL>"   # tests use a throwaway schema "kavach_test", never public
.\.venv\Scripts\python.exe -m pytest -q
```

## Health checks and troubleshooting

| Symptom | Likely cause / fix |
|---|---|
| Render deploy fails with "Unsafe production settings" | Read the listed items in the log and fix those env vars. |
| "failed to resolve host" / odd host name in the error | The password contains `@` or another URL character — reset it to letters and digits, or percent-encode it. Also make sure the host is `…pooler.supabase.com`, not `db.<ref>.supabase.co`. |
| `/api/health` says `database: error` | Wrong `DATABASE_URL` (use the Session pooler URL) or the Supabase project is paused (free projects pause after a week without activity — resume it in the dashboard). |
| `audit_chain_intact: false` | An audit row was changed in the database. Compare with `scripts.migrate_to_cloud --check`. |
| "… key is missing (/etc/secrets/…)" | A secret file was not added, or has a different name. |
| Package download / evidence: 503 | Storage unreachable or wrong `SUPABASE_SERVICE_KEY`; the bucket must exist and be private. |
| First request after a while takes ~1 minute | Render's free plan sleeps after 15 minutes idle; the first request wakes it. |
| WhatsApp replies missing after idle | Twilio gives up after 15 s, before a sleeping free instance wakes. Send again. |
| Image OCR says "not available" | Expected on the free plan (no PaddleOCR). Text-based PDFs and manual entry work. |

## Free-plan limits (honest list)
* Render free: sleeps when idle (cold start ~1 min), 512 MB memory (no PaddleOCR), no persistent disk (hence
  Supabase Storage and secret files), single instance.
* Vercel → Render: Vercel's CDN waits up to 120 s for the backend to answer, enough for a Render cold start.
* Supabase free: 500 MB database, 1 GB storage, pauses after 7 days without activity.
* This remains a hackathon prototype: no load testing, no penetration test, no formal key ceremony (keys are
  files copied into the host's secret store, not an HSM/KMS).
