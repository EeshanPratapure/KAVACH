# KAVACH — hackathon demonstration guide

A 10–12 minute walkthrough of the whole paper lifecycle on the **demo workspace** (synthetic data in
`backend/demo-data/`, separate from `backend/kavach.db`).

## Before the demo (5 minutes, once)

```powershell
cd backend; .\.venv\Scripts\Activate.ps1
python -m sample_data.demo --reset
$env:DATA_DIR = "demo-data"; uvicorn main:app --port 8000
```

In a second terminal:

```powershell
cd frontend; npm run dev
```

- Open **http://localhost:3000** (not 127.0.0.1). The sign-in page and the sidebar footer say
  "demo data" when the API runs on the demo workspace.
- Passwords: `backend/demo-data/keys/demo-accounts.txt` (main accounts) and
  `backend/demo-data/keys/centre-operators.txt` (the second AIRLOCK custodian). To use one password for the
  main accounts instead, set `DEMO_PASSWORD=<at least 10 characters>` in `backend/.env` **before** the reset.
- One browser holds one session. Use a normal window, a private window and a second browser to show several
  roles side by side.
- Optional: a Twilio WhatsApp Sandbox in `backend/.env` makes TRUSTLINE notices real (see README → "Testing a real
  WhatsApp message"); otherwise they are shown
  as "Simulated".

| Role | Username | What to show |
|---|---|---|
| Exam Controller | `controller` | Question review, Paper Generator, distribution, AIRLOCK control |
| Question Setter | `setter01` | Own questions only |
| Trustee | `trustee1`, `trustee2`, `trustee3` | Signed 3-of-5 approval |
| Centre Operator (online) | `centre.online` | Download and verify the sealed package |
| Centre Operator (offline) | `centre.offline` + `op2.kv-ded-001` | AIRLOCK dual-custody release |
| Audit Officer | `auditor` | Audit Logs, leak investigation |
| Super Admin | `admin` | Accounts, permission matrix |

## The script

**1. The problem (30 s).** Paper leaks happen between setting and the exam hall. KAVACH controls every
hand-off and can trace a leaked copy back to a centre — as a lead, not as proof.

**2. Roles (1 min) — sign in as `setter01`.** The setter sees only "My Dashboard" and "My Questions".
Write a question, submit it for review. Point out: nobody can approve their own question.

**3. Review and bank (1 min) — `controller`.** Question Vault → approve the setter's question. Command
Centre: everything is read from the database; the 500 centres and 3,000 questions are labelled
**synthetic sample data**.

**4. Paper Generator (2 min) — `controller`.** Paper Generator → new exam (all centres) → Generate.
Show the validation: exactly 90 questions, 9 per topic, at most 6 per setter, balanced difficulty.
Finalise: the SHA-256 is fixed and 500 centre variants (Paper DNA) are created — same questions, different
order per centre. Submit for trustee approval.

**5. Trustee approval (2 min) — `trustee1`, `trustee2`, `trustee3`.** Each opens the paper, sees the
exact hash and approves (signed with that trustee's Ed25519 key). After two approvals the paper is still
locked; the third releases it. Mention: changing the paper voids all approvals.

**6. Online distribution (1.5 min).** `controller` → Centre Distribution → build packages (AES-256-GCM,
signed manifests). `centre.online` → Centre Desk → download → the browser checks SHA-256 and the Ed25519
signature → centre READY. Another centre's package is invisible to this operator.

**7. Offline centre (2 min, optional).** `centre.offline` opens `/airlock` and provisions the vault;
`controller` issues the authorization capsule in AIRLOCK Control; both custodians (`centre.offline` and
`op2.kv-ded-001`) enrol and, in the release window, unlock the paper together — with the API stopped to show
it works offline. Events sync when it reconnects. (Skip if short of time; `test_airlock.py` covers it.)

**8. Leak investigation (2 min) — `auditor`.** As `controller`, download one centre's variant PDF from the
paper page (the "leaked copy"). As `auditor`: Leak Investigation → New investigation → upload it. KAVACH
locates the questions, compares question and option order with all 500 registered copies and shows a
**strong lead** for that centre, with the score breakdown and the "investigative leads, not proof" notice.
Export the PDF report. Upload just one page: still traced. Upload unrelated text: "insufficient evidence".

**8b. TRUSTLINE (1 min).** Command Centre → TRUSTLINE: every step above produced role-specific notices
(setter, controller, trustees, centres, auditor) — "Simulated" unless Twilio is set up. Type `APPROVE` in "Try a
command as yourself": it is refused, because WhatsApp can never approve a paper. As `auditor`, the Incidents tab
shows security events.

**9. Audit (1 min) — `auditor`.** Audit Logs: every step above is there; open an entry to see its details
and hashes; "Verify again" re-hashes the whole chain.

**10. Close (30 s).** Limitations in one breath: prototype, single server, keys on the same machine, trustee
keys held by the server, synthetic data — see `docs/SECURITY.md`.

## After the demo

`python -m sample_data.demo --reset` (with the API stopped) gives a clean demo workspace again. Your
normal data in `backend/kavach.db` is never touched by the demo commands.
