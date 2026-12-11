# KAVACH database

SQLite (`backend/kavach.db`, or `backend/demo-data/kavach.db` for the demo workspace) through SQLAlchemy 2. Generated from `backend/models/`. On start, `init_db()` creates missing tables, adds new nullable or defaulted columns and creates missing indexes (forward-only); renamed or removed columns need `python -m sample_data.seed --reset` (deletes data).

Encrypted columns are noted: their plaintext never leaves the backend.

## Organisation (centres, setters, trustees, topics)

### `centres` (Centre)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(20) (unique); `name` varchar(160); `city` varchar(80); `state` varchar(80); `region` varchar(20); `mode` varchar(10); `capacity` integer; `status` varchar(20); `device_fingerprint` varchar(128) (nullable); `created_at` datetime.

### `setters` (Setter)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(12) (unique); `name` varchar(120); `institution` varchar(160); `email` varchar(160); `quota` integer; `primary_topic_id` integer (→ topics.id, nullable); `created_at` datetime.

### `topics` (Topic)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(10) (unique); `name` varchar(80) (unique); `description` varchar(255).

### `trustees` (Trustee)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(12) (unique); `name` varchar(120); `designation` varchar(160); `email` varchar(160); `phone` varchar(32); `password_hash` varchar(255) (nullable); `public_key` varchar(64) (nullable); `created_at` datetime.


## Question bank

### `questions` (Question)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(20) (unique); `text` text; `subtopic` varchar(120); `options` json; `correct_index` integer; `explanation` text; `difficulty` varchar(10); `status` varchar(12); `source` varchar(12); `source_detail` varchar(200); `content_hash` varchar(64); `duplicate_status` varchar(12); `duplicate_kind` varchar(10) (nullable); `duplicate_of_id` integer (nullable); `duplicate_score` integer (nullable); `review_note` text; `topic_id` integer (→ topics.id); `setter_id` integer (→ setters.id); `created_at` datetime; `updated_at` datetime (nullable); `reviewed_at` datetime (nullable).


## Accounts and sessions

### `permissions` (Permission)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(48) (unique); `description` varchar(200).

### `roles` (Role)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(32) (unique); `name` varchar(60); `description` varchar(255).

### `user_sessions` (UserSession)

Server-side login session. Only the SHA-256 of the session token is stored, so a copy of the database cannot be used to log in. Sessions expire and are revoked on logout.

Columns: `id` integer (PK); `user_id` integer (→ users.id); `token_hash` varchar(64) (unique); `created_at` datetime; `expires_at` datetime; `revoked_at` datetime (nullable); `user_agent` varchar(200).

### `users` (User)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `username` varchar(40) (unique); `full_name` varchar(120); `email` varchar(160); `password_hash` varchar(255); `role_id` integer (→ roles.id); `setter_id` integer (→ setters.id, unique, nullable); `trustee_id` integer (→ trustees.id, unique, nullable); `centre_id` integer (→ centres.id, nullable); `is_active` boolean; `created_at` datetime; `last_login_at` datetime (nullable); `password_changed_at` datetime (nullable).


## Audit log

### `audit_logs` (AuditLog)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `timestamp` datetime; `category` varchar(24); `action` varchar(64); `actor` varchar(120); `target` varchar(120); `severity` varchar(10); `details` json; `prev_hash` varchar(64); `entry_hash` varchar(64) (unique).


## Examinations

### `exams` (Exam)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(20) (unique); `name` varchar(200); `exam_date` datetime; `duration_minutes` integer; `instructions` text; `topic_order` json; `created_by` varchar(160); `created_at` datetime; `updated_at` datetime (nullable).


## Papers and Paper DNA variants

### `paper_dna` (PaperDNA)

The original-to-variant mapping of one variant, encrypted with AES-256-GCM. Kept for leak investigation (Phase 8); never returned by any API.

Columns: `id` integer (PK); `variant_id` integer (→ paper_variants.id, unique); `algorithm` varchar(20); `key_id` varchar(16); `nonce` blob; `ciphertext` blob; `created_at` datetime.

### `paper_questions` (PaperQuestion)

One of the 90 questions in the master paper. `snapshot` freezes the question exactly as it was selected (text, options, correct answer, explanation), so later edits in the question bank never change a generated paper.

Columns: `id` integer (PK); `paper_id` integer (→ papers.id); `question_id` integer (→ questions.id); `position` integer; `topic_id` integer (nullable); `setter_id` integer (nullable); `difficulty` varchar(10); `content_hash` varchar(64); `snapshot` json (nullable).

### `paper_variants` (PaperVariant)

A centre-specific version of a finalised paper: same 90 questions, its own question and option order. Holds only public identifiers; the order itself lives encrypted in PaperDNA.

Columns: `id` integer (PK); `paper_id` integer (→ papers.id); `centre_id` integer (→ centres.id); `code` varchar(32) (unique); `fingerprint` varchar(64) (unique); `created_at` datetime.

### `papers` (Paper)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(24) (unique); `title` varchar(200); `status` varchar(20); `sha256` varchar(64) (nullable); `exam_date` datetime (nullable); `notes` text; `created_at` datetime; `exam_id` integer (→ exams.id, unique, nullable); `version` integer; `generated_by` varchar(160); `generated_at` datetime (nullable); `finalised_at` datetime (nullable); `approved_at` datetime (nullable).


## Trustee approval and notifications

### `approval_rounds` (ApprovalRound)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(40) (unique); `paper_id` integer (→ papers.id); `round_no` integer; `status` varchar(16); `required` integer; `paper_sha256` varchar(64); `package_sha256` varchar(64); `manifest` json; `submitted_by` varchar(160); `submitted_by_user_id` integer (→ users.id, nullable); `submitted_at` datetime; `closed_at` datetime (nullable); `closed_reason` text.

### `notifications` (Notification)

Delivery log for WhatsApp notices (Twilio sandbox) and their simulated fallback. Messages only point people to the portal; nothing can be approved by message.

Columns: `id` integer (PK); `event` varchar(40); `channel` varchar(16); `user_id` integer (→ users.id, nullable); `recipient` varchar(160); `to_masked` varchar(40); `title` varchar(160); `body` text; `href` varchar(200); `status` varchar(12); `provider_sid` varchar(64); `error` text; `round_id` integer (→ approval_rounds.id, nullable); `created_at` datetime; `sent_at` datetime (nullable); `read_at` datetime (nullable); Phase 11: `category` varchar(16); `provider` varchar(16); `attempts` integer; `next_attempt_at` datetime (nullable); `delivered_at` datetime (nullable); `status_at` datetime (nullable); `dedupe_key` varchar(120) (indexed). Statuses: queued, retrying, sent, delivered, read, failed, simulated, in_app, replied.

### `trustline_events` (TrustlineEvent)

Phase 11. One row per webhook event: inbound message, delivery receipt, refused call (bad signature), duplicate, or portal simulation. `(kind, ref)` is unique, so a provider retrying the same webhook is recognised.

Columns: `id` integer (PK); `kind` varchar(16); `provider` varchar(16); `ref` varchar(80); `from_masked` varchar(40); `user_id` integer (→ users.id, nullable); `command` varchar(40); `outcome` varchar(24); `detail` varchar(300); `received_at` datetime.

### `review_challenges` (ReviewChallenge)

A single-use token issued when a trustee opens a paper for review. A decision must present it; it is bound to that user and round, expires, and is consumed — so a captured or repeated request can't be replayed. Only its SHA-256 is stored.

Columns: `id` integer (PK); `token_hash` varchar(64) (unique); `user_id` integer (→ users.id); `round_id` integer (→ approval_rounds.id); `issued_at` datetime; `expires_at` datetime; `used_at` datetime (nullable).

### `trustee_decisions` (TrusteeDecision)

One trustee's signed decision in one round. `payload` is the exact canonical text that was signed; verification rebuilds it from the row, so editing any field breaks the signature.

Columns: `id` integer (PK); `round_id` integer (→ approval_rounds.id); `trustee_id` integer (→ trustees.id); `user_id` integer (→ users.id); `decision` varchar(10); `comment` text; `package_sha256` varchar(64); `nonce` varchar(64) (unique); `decided_at` datetime; `algorithm` varchar(16); `key_id` varchar(16); `payload` text; `signature` varchar(128).


## Centre distribution

### `centre_packages` (CentrePackage)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(48) (unique); `exam_id` integer (→ exams.id); `paper_id` integer (→ papers.id); `round_id` integer (→ approval_rounds.id); `centre_id` integer (→ centres.id); `variant_id` integer (→ paper_variants.id); `mode` varchar(10); `attempt` integer; `status` varchar(20); `file_name` varchar(120); `size_bytes` integer; `ciphertext_sha256` varchar(64); `content_sha256` varchar(64); `package_sha256` varchar(64); `manifest` json; `signature` varchar(128); `signing_key_id` varchar(16); `wrapped_key` blob; `wrap_nonce` blob; `master_key_id` varchar(16); `created_by` varchar(160); `created_at` datetime; `first_download_at` datetime (nullable); `downloaded_at` datetime (nullable); `verified_at` datetime (nullable); `verified_by` varchar(160); `failed_at` datetime (nullable); `failure_reason` text; `transferred_at` datetime (nullable); `transfer_medium` varchar(60); `transfer_reference` varchar(160); `transferred_by` varchar(160); `superseded_at` datetime (nullable).

### `package_events` (PackageEvent)

One download attempt, verification, refusal, transfer or retry.

Columns: `id` integer (PK); `package_id` integer (→ centre_packages.id); `centre_id` integer; `user_id` integer (nullable); `actor` varchar(160); `kind` varchar(20); `outcome` varchar(20); `range_start` integer (nullable); `range_end` integer (nullable); `bytes_served` integer (nullable); `detail` json (nullable); `created_at` datetime.


## AIRLOCK offline vault

### `airlock_events` (AirlockEvent)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `device_id` integer (→ vault_devices.id); `centre_id` integer; `event_id` varchar(64) (unique); `seq` integer; `kind` varchar(40); `body` text; `hash` varchar(64); `prev_hash` varchar(64); `signature` varchar(128); `device_time` datetime (nullable); `capsule_code` varchar(48); `received_at` datetime; `received_by` varchar(160).

### `authorization_capsules` (AuthorizationCapsule)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(48) (unique); `package_id` integer (→ centre_packages.id); `centre_id` integer (→ centres.id); `exam_id` integer (→ exams.id); `round_id` integer (→ approval_rounds.id); `status` varchar(12); `manifest` json; `signature` varchar(128); `signing_key_id` varchar(16); `not_before` datetime; `not_after` datetime; `issued_by` varchar(160); `issued_at` datetime; `revoked_at` datetime (nullable); `revoked_by` varchar(160); `revoke_reason` text; `revocation` json (nullable); `revocation_signature` varchar(128) (nullable); `provisioned_at` datetime (nullable); `released_at` datetime (nullable); `released_by` varchar(320); `release_flag` varchar(200).

### `custodian_keys` (CustodianKey)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `centre_id` integer (→ centres.id); `user_id` integer (→ users.id); `slot` varchar(1); `algorithm` varchar(20); `public_key` varchar(130); `key_id` varchar(16); `device_key_id` varchar(16); `created_at` datetime; `revoked_at` datetime (nullable).

### `vault_devices` (VaultDevice)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `centre_id` integer (→ centres.id); `public_key` varchar(64); `key_id` varchar(16) (unique); `registered_by_user_id` integer; `registered_by` varchar(160); `registered_at` datetime; `revoked_at` datetime (nullable); `last_seq` integer; `last_hash` varchar(64); `last_sync_at` datetime (nullable).


## Paper DNA registry and leak investigation

### `dna_paper_records` (DnaPaperRecord)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `paper_id` integer (nullable); `paper_code` varchar(24); `paper_version` integer; `paper_sha256` varchar(64); `exam_id` integer (nullable); `exam_code` varchar(20); `exam_name` varchar(200); `exam_date` datetime (nullable); `questions` integer; `sections` json; `content_sha256` varchar(64); `key_id` varchar(16); `nonce` blob; `ciphertext` blob; `status` varchar(12); `registered_at` datetime; `discarded_at` datetime (nullable).

### `dna_registry` (DnaRegistryEntry)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `record_id` integer (→ dna_paper_records.id); `variant_code` varchar(32); `centre_id` integer (nullable); `centre_code` varchar(20); `centre_name` varchar(200); `centre_city` varchar(100); `centre_mode` varchar(10); `fingerprint` varchar(64) (unique); `key_id` varchar(16); `nonce` blob; `ciphertext` blob; `status` varchar(12); `registered_at` datetime; `discarded_at` datetime (nullable).

### `forensic_analyses` (ForensicAnalysis)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `evidence_id` integer (→ forensic_evidence.id); `run_no` integer; `text_source` varchar(10); `text_sha256` varchar(64); `outcome` varchar(14); `record_id` integer (nullable); `top_entry_id` integer (nullable); `top_label` varchar(80); `result` json; `created_by` varchar(160); `created_at` datetime.

### `forensic_evidence` (EvidenceFile)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `investigation_id` integer (→ investigations.id); `filename` varchar(160); `kind` varchar(10); `content_type` varchar(40); `size` integer; `sha256` varchar(64); `stored_name` varchar(160); `key_id` varchar(16); `nonce` blob; `pages` integer; `ocr_method` varchar(60); `ocr_text` text; `ocr_warnings` json; `reviewed_text` text (nullable); `reviewed_by` varchar(160) (nullable); `reviewed_at` datetime (nullable); `uploaded_by_user_id` integer; `uploaded_by` varchar(160); `uploaded_at` datetime.

### `investigation_entries` (InvestigationEntry)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `investigation_id` integer (→ investigations.id); `kind` varchar(16); `actor` varchar(160); `actor_user_id` integer (nullable); `at` datetime; `text` text; `details` json.

### `investigations` (Investigation)

Base class used for declarative class definitions.

Columns: `id` integer (PK); `code` varchar(24) (unique); `title` varchar(200); `description` text; `exam_id` integer (nullable); `status` varchar(12); `created_by_user_id` integer; `created_by` varchar(160); `created_at` datetime; `updated_at` datetime; `closed_at` datetime (nullable).

