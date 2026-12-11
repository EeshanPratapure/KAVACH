# KAVACH security design and known limitations

> KAVACH is a hackathon prototype. It uses standard primitives (SHA-256, AES-256-GCM, Ed25519, ECDH P-256,
> scrypt) through the `cryptography` library and Web Crypto, and every control below has automated tests.
> It has **not** had an independent security review or penetration test, runs on one machine with keys
> on the same disk as the database, and is **not production-ready**.

## Controls and how they are tested

Test files are in `backend/tests/`. Run all of them with `python -m pytest -q` (349 tests at Phase 11).

| Control | How it works | Evidence |
|---|---|---|
| Authentication | scrypt password hashes; random session token in an httpOnly, SameSite=Lax cookie (DB stores only its SHA-256); 8 h expiry; revoked on sign-out and password change; 5 failures in 15 min lock the account | `test_roles.py` (sign-in, same error for wrong user/password, lockout, logout, garbage token) |
| Authorization | Six roles, permissions in `utils/roles.py`; every endpoint checks a permission (`401` signed out, `403` wrong role, `404` outside own scope). The UI only hides things. | `test_security_sweep.py` sends a signed-out request to **every** API route: every route except health, sign-in, sign-out and the two Twilio webhooks refuses with 401; the webhooks refuse unsigned calls; role matrices in each module's tests |
| Separation of duties | Setters see and edit only their own questions and never review; nobody approves their own question; only the Exam Controller generates papers; Super Admin cannot generate, approve or investigate | `test_roles.py`, `test_papers.py`, `test_forensics.py` |
| Paper integrity | Finalised paper snapshotted and hashed (SHA-256); any reopen/change voids the approval round | `test_trustee_approval.py::test_modified_paper_voids_the_round_and_needs_new_approvals` |
| 3-of-5 trustee approval | One-time review token; each trustee signs the package hash with their own Ed25519 key; duplicates refused; release requires 3 **distinct** valid signatures, re-verifiable later | `test_trustee_approval.py` (two approvals stay pending, duplicate/self approval refused, replayed token refused, tampered decision fails verification) |
| Package confidentiality and integrity | AES-256-GCM per package with a per-package data key wrapped by a master key; GCM additional data binds package, exam, centre and variant; Ed25519-signed manifest; browser and server both check SHA-256 and signature | `test_distribution.py` (tampered file, invalid signature, package substituted from another centre, interrupted download) |
| Centre isolation | Operators can list, download and verify only their own centre's package; other centres' IDs return 404 and are logged | `test_distribution.py`, end-to-end run |
| Offline release (AIRLOCK) | Signed capsule with approval evidence and release window; key split into two halves for two custodians; checked offline; repeated release prevented; device-signed hash-chained events synced on reconnection; revocation | `test_airlock.py` (with `airlock_vault.py`, a Python model of the browser vault) |
| Paper DNA confidentiality | Variant orders encrypted (AES-256-GCM, bound to paper/variant/centre); no API returns a variant's mapping; centre operators cannot reach their own variant's order | `test_papers.py`, `test_forensics.py` |
| Leak investigation | Audit Officer only (`forensics.investigate`, excluded from Super Admin); evidence encrypted at rest with its SHA-256 re-checked; every view/export logged; results labelled leads, not proof | `test_forensics.py`; Audit Logs hide investigation details from the Super Admin (`test_security_sweep.py`) |
| Audit log | Append-only SHA-256 hash chain; `/api/audit/verify` re-hashes every entry; readable by Super Admin and Audit Officer only | `test_security_sweep.py::test_tampering_with_a_stored_entry_breaks_the_chain` |
| Secrets | `.env`, keys, DB, packages, evidence and password files are git-ignored; API responses never contain private keys, data keys or password hashes; the only frontend variable is the public API URL | `test_security_sweep.py::test_responses_never_contain_private_key_material`; repository and history scanned before each commit |
| WhatsApp (TRUSTLINE) | Messages only point to the portal and carry codes/counts, never paper content, keys, capsules or tokens; WhatsApp cannot approve, reject or release (such replies are refused and logged); webhooks need a valid Twilio HMAC-SHA1 signature for the exact public URL and are off in mock mode; inbound commands use the sender's own permissions and centre; unknown or shared numbers learn nothing; duplicate webhooks ignored; sends happen after commit so provider failures never block KAVACH | `test_trustline.py` (forged/missing/replayed signatures, "APPROVE" by WhatsApp leaves the round open, centre isolation, unknown sender, duplicates, out-of-order receipts, retries, no paper text or 64-hex values in any message) |
| Uploads | Type checked by extension **and** file signature, size and page limits; OCR text shown for review before anything is saved | `test_question_vault.py`, `test_forensics.py` |

## Known limitations (stated honestly)

**Platform**
- Single server, SQLite, no TLS in local development (`SESSION_COOKIE_SECURE=false` on http://localhost).
- All keys (Paper DNA, package master, distribution signing, trustee signing, evidence) are files in
  `backend/keys/` on the same machine as the database. Encryption protects copied files and backups, not a
  compromised server. Production would need an HSM/KMS and separate custody.
- Trustee private keys are generated and held **by the server**, so a server compromise could forge
  approvals. Real deployments would keep each trustee's key on their own device or token.
- No MFA, no password-reset e-mail; the login lockout counter is in memory (resets on restart, one process).
- The audit chain detects edits to stored entries, but someone with database write access could rebuild the
  whole chain; there is no external anchoring (e.g. periodic signed checkpoints held elsewhere).
- No rate limiting beyond login lockout; no virus scanning of uploads.

**AIRLOCK**
- The offline vault trusts the browser and the device clock within a signed window; a compromised centre
  computer can read a released paper (as with any paper delivered to a centre).
- Revocation reaches a disconnected centre only when it reconnects or receives the revocation file.

**Leak investigation**
- Results are investigative leads, never proof that a centre or person leaked anything.
- A copy retyped in a different order or with reworded options cannot be traced; heavy blur gives
  "insufficient evidence"; the sequence model is conservative for unnumbered fragments.
- Printed codes on a leaked copy are reported but never scored (they are easy to alter).

**Data**
- The bundled data is synthetic: 500 generated centre records (not real or connected sites), 40 setters,
  5 trustees and 3,000 template questions whose approved status was set by the seed script, not by a reviewer.
  The UI labels these figures as sample data.
- WhatsApp notifications are real only when Twilio Sandbox credentials are configured; otherwise they are
  labelled "simulated". The tests use a fake Twilio API; real delivery depends on the sandbox (recipients must
  join it, sandbox sessions expire after 24 h of silence) and was not part of the automated tests.
- TRUSTLINE identifies senders by phone number only (WhatsApp numbers can be spoofed outside Twilio, which is
  why replies are read-only and webhooks must be signed). Phone numbers live in `backend/.env`, not in the
  database. The Meta WhatsApp Cloud API is an interface stub only. Gemini generation needs an API key; without it the feature reports that it is off.
