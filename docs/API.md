# KAVACH API reference

Generated from the FastAPI routes (`backend/routes/*.py`). Interactive docs with request/response schemas: http://localhost:8000/docs.

**Access** shows the permission each endpoint checks on the server (`backend/utils/roles.py` maps permissions to roles). A signed-out caller gets `401`, a signed-in caller without the permission `403`, and an object outside the caller's scope (another setter's question, another centre's package) `404`.

## airlock

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/airlock/centre/state` | `airlock.custody` |  |
| POST | `/api/airlock/centre/device` | `airlock.custody` | Bind this centre's AIRLOCK vault (its Ed25519 public key). A new device replaces the old one and |
| POST | `/api/airlock/centre/custodians` | `airlock.custody` | The signed-in operator becomes custodian A or B. Only the public key is sent; the private key |
| GET | `/api/airlock/centre/capsule` | `airlock.custody` | Channel 2 (online): the signed authorization capsule. It holds no usable key on its own. |
| GET | `/api/airlock/centre/packages/{package_id}/file` | `airlock.custody` | Channel 1 (online, in advance): the sealed package of this offline centre. Still encrypted. |
| POST | `/api/airlock/centre/sync` | `airlock.custody` | Accept the vault's signed, hash-chained audit events after reconnection. Events already received |
| GET | `/api/airlock/overview` | `distribution.read` | All offline centres for one exam: package, vault, custodians, capsule, provisioning and release. |
| POST | `/api/airlock/exams/{exam_id}/capsules` | `distribution.manage` | Issue a capsule to every offline centre (or the given ones) that has a current package, a |
| POST | `/api/airlock/capsules/{capsule_id}/revoke` | `distribution.manage` | Emergency revocation. A signed notice is created; a disconnected centre only learns of it at its |
| GET | `/api/airlock/capsules/{capsule_id}/file` | `distribution.manage` | Channel 2 by authorised file transfer: the signed capsule as a .kvtac file (no usable key inside). |
| GET | `/api/airlock/centres/{centre_id}/revocations` | `distribution.manage` | Signed revocation notices for one centre, as a file to carry to a disconnected centre. |
| GET | `/api/airlock/centres/{centre_id}/events` | `distribution.read` |  |

## approvals

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/approvals/exams/{exam_id}` | `papers.generate` or `approvals.read` |  |
| POST | `/api/approvals/exams/{exam_id}/submit` | `papers.generate` |  |
| POST | `/api/approvals/exams/{exam_id}/withdraw` | `papers.generate` |  |
| GET | `/api/approvals/rounds` | `papers.generate` or `papers.approve` or `approvals.read` |  |
| GET | `/api/approvals/rounds/{round_id}` | `papers.generate` or `papers.approve` or `approvals.read` |  |
| GET | `/api/approvals/rounds/{round_id}/verify` | `papers.generate` or `papers.approve` or `approvals.read` |  |
| GET | `/api/approvals/public-keys` | `papers.generate` or `papers.approve` or `approvals.read` |  |
| POST | `/api/approvals/rounds/{round_id}/review` | `papers.approve` | Open the paper for review. Returns the content and a one-time token for the decision. |
| POST | `/api/approvals/rounds/{round_id}/decision` | `papers.approve` |  |

## audit

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/audit/events` | `audit.read` | Newest first. Page with `before_id` (the last id of the previous page). |
| GET | `/api/audit/verify` | `audit.read` | Recompute every entry's hash from the first one. Any edited, removed or reordered entry breaks it. |

## auth

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/auth/login` | public |  |
| POST | `/api/auth/logout` | public |  |
| GET | `/api/auth/me` | signed in |  |
| POST | `/api/auth/change-password` | signed in |  |

## catalog

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/topics` | `questions.read_all`, `questions.read_own`, any_of=True |  |
| PATCH | `/api/topics/{topic_id}` | `topics.manage` |  |
| GET | `/api/setters` | `setters.read` |  |

## dashboard

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/dashboard/summary` | `dashboard.view` |  |
| GET | `/api/dashboard/live` | `dashboard.view` | Real-time figures for the Command Centre: the newest exam, recent audit events and security counters. |

## distribution

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/distribution/public-key` | `distribution.read` or `centre.packages` |  |
| GET | `/api/distribution/exams` | `distribution.read` | Exams whose paper reached trustee approval (approved first, then newest). |
| GET | `/api/distribution/exams/{exam_id}` | `distribution.read` |  |
| POST | `/api/distribution/exams/{exam_id}/packages` | `distribution.manage` |  |
| POST | `/api/distribution/packages/{package_id}/retry` | `distribution.manage` |  |
| POST | `/api/distribution/packages/{package_id}/transfer` | `distribution.manage` | Offline centres: record the physical hand-over. Only then is the centre counted as delivered. |
| GET | `/api/distribution/packages/{package_id}/file` | `distribution.manage` | The sealed file of an OFFLINE package, for physical transfer. Still encrypted; no key included. |
| GET | `/api/centre/packages` | `centre.packages` |  |
| GET | `/api/centre/packages/{package_id}/manifest` | `centre.packages` |  |
| GET | `/api/centre/packages/{package_id}/file` | `centre.packages` | The sealed (encrypted) package. Supports Range requests so an interrupted download resumes; |
| POST | `/api/centre/packages/{package_id}/verify` | `centre.packages` | The centre reports what it downloaded; the backend repeats every check. READY only if all pass. |

## forensics

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/forensics/registry/records/{record_id}/variants` | `forensics.investigate` |  |
| GET | `/api/forensics/registry/lookup` | `forensics.investigate` | Find variants by fingerprint (at least 8 hex characters) or by variant / centre code. |
| POST | `/api/forensics/registry/records/{record_id}/verify` | `forensics.investigate` |  |
| GET | `/api/forensics/overview` | `forensics.investigate` |  |
| POST | `/api/forensics/investigations` | `forensics.investigate` |  |
| GET | `/api/forensics/investigations/{inv_id}` | `forensics.investigate` |  |
| PATCH | `/api/forensics/investigations/{inv_id}` | `forensics.investigate` |  |
| POST | `/api/forensics/investigations/{inv_id}/notes` | `forensics.investigate` |  |
| POST | `/api/forensics/investigations/{inv_id}/evidence` | `forensics.investigate` |  |
| GET | `/api/forensics/investigations/{inv_id}/evidence/{evidence_id}/file` | `forensics.investigate` |  |
| PUT | `/api/forensics/investigations/{inv_id}/evidence/{evidence_id}/review` | `forensics.investigate` | Save investigator-corrected text (the OCR text is kept unchanged) and analyse it. |
| POST | `/api/forensics/investigations/{inv_id}/evidence/{evidence_id}/analyse` | `forensics.investigate` |  |
| GET | `/api/forensics/investigations/{inv_id}/analyses/{analysis_id}` | `forensics.investigate` |  |
| GET | `/api/forensics/investigations/{inv_id}/report.pdf` | `forensics.investigate` |  |

## notifications

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/notifications/status` | signed in |  |
| GET | `/api/notifications` | `approvals.read` or `papers.generate` or `papers.approve` |  |
| GET | `/api/notifications/mine` | signed in |  |
| POST | `/api/notifications/mine/read` | signed in |  |

## papers

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/exams/setup` | `papers.generate` | Everything the configuration form needs: rules, topics with their eligible pool, centres. |
| GET | `/api/exams` | `papers.generate` |  |
| POST | `/api/exams` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}` | `papers.generate` |  |
| PATCH | `/api/exams/{exam_id}` | `papers.generate` |  |
| DELETE | `/api/exams/{exam_id}` | `papers.generate` |  |
| POST | `/api/exams/{exam_id}/paper/generate` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper/items/{position}/candidates` | `papers.generate` |  |
| POST | `/api/exams/{exam_id}/paper/items/{position}/replace` | `papers.generate` |  |
| POST | `/api/exams/{exam_id}/paper/finalise` | `papers.generate` |  |
| POST | `/api/exams/{exam_id}/paper/reopen` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper/variants` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper/pdf` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper/answer-key.pdf` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper/variants/{code}/pdf` | `papers.generate` |  |
| GET | `/api/exams/{exam_id}/paper/variants/{code}/answer-key.pdf` | `papers.generate` |  |

## portals

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/setter/overview` | `questions.read_own` |  |
| GET | `/api/controller/readiness` | `questions.read_all` | Can the bank supply a valid paper? (90 questions, 9 per topic, 3 per difficulty, ≤6 per setter.) |
| GET | `/api/admin/access` | `users.manage` |  |
| GET | `/api/audit/overview` | `audit.read` |  |
| GET | `/api/trustee/overview` | `papers.approve` |  |
| GET | `/api/centre/overview` | `centre.view_own` |  |

## questions

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/questions` | `questions.read_all` or `questions.read_own` |  |
| GET | `/api/questions/stats` | `questions.read_all` or `questions.read_own` |  |
| GET | `/api/questions/ai-status` | `questions.manage` or `system.read` |  |
| GET | `/api/questions/ocr-status` | `questions.manage` or `system.read` |  |
| POST | `/api/questions` | `questions.manage` or `questions.write_own` |  |
| POST | `/api/questions/bulk` | `questions.manage` |  |
| POST | `/api/questions/review` | `questions.review` or `questions.manage` or `questions.submit_own` |  |
| POST | `/api/questions/scan-duplicates` | `questions.review` |  |
| POST | `/api/questions/generate` | `questions.manage` |  |
| POST | `/api/questions/parse` | `questions.manage` |  |
| POST | `/api/questions/ocr` | `questions.manage` |  |
| GET | `/api/questions/{question_id}` | `questions.read_all` or `questions.read_own` |  |
| PATCH | `/api/questions/{question_id}` | `questions.manage` or `questions.write_own` |  |
| DELETE | `/api/questions/{question_id}` | `questions.manage` or `questions.write_own` |  |

## system

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/health` | public |  |
| GET | `/api/system/overview` | `system.read` |  |
