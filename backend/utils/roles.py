"""The six KAVACH roles and what each may do. This file is the single source of truth:
the roles/permissions tables are synced from it on every start."""

PERMISSIONS: dict[str, str] = {
    "dashboard.view": "View the Command Centre dashboard",
    "system.read": "View system status, rules and integrations",
    "questions.read_all": "Read every question in the bank",
    "questions.read_own": "Read questions written by the setter linked to this account",
    "questions.write_own": "Create, edit and delete own drafts",
    "questions.submit_own": "Submit own questions for review",
    "questions.manage": "Create, edit or delete any question; AI generation, OCR import and duplicate scans",
    "questions.review": "Approve or reject submitted questions and clear duplicate flags",
    "topics.manage": "Edit topic names and descriptions",
    "setters.read": "View every setter's contribution progress",
    "papers.generate": "Configure exams, generate papers and centre variants, export papers and answer keys",
    "papers.approve": "Review a submitted paper and approve or reject it as a trustee (signed decision)",
    "approvals.read": "View approval rounds, trustee decisions, signature checks and notification logs",
    "centre.view_own": "View the examination centre linked to this account",
    "centre.packages": "Download and verify the encrypted paper package of the centre linked to this account",
    "distribution.read": "View package distribution status across all centres",
    "distribution.manage": "Distribute approved papers to centres, retry failed deliveries and record offline transfers",
    "airlock.custody": "Register the centre's AIRLOCK vault, enrol as a release custodian and synchronise its audit",
    "audit.read": "Read the audit log and verify its hash chain",
    "forensics.investigate": "Run leak investigations: upload evidence, match it against the Paper DNA registry, export reports",
    "users.manage": "View user accounts and the role-permission matrix",
    "trustline.read": "View TRUSTLINE WhatsApp status, message history and webhook health; try commands as yourself",
    "trustline.manage": "Send TRUSTLINE test messages and retry failed messages",
}

ROLES: dict[str, dict] = {
    "SUPER_ADMIN": {
        "name": "Super Admin",
        "description": "Oversees the platform, accounts and roles.",
        # Separation of duties: only the Exam Controller builds papers and sees answer keys, and only
        # trustees decide on papers. The Super Admin can watch both, not act. Distribution is run by the
        # Exam Controller; packages are downloaded only by each centre's own operator.
        "permissions": [p for p in PERMISSIONS if p not in ("papers.generate", "papers.approve",
                                                            "distribution.manage", "centre.packages",
                                                            "airlock.custody", "forensics.investigate")],
    },
    "EXAM_CONTROLLER": {
        "name": "Exam Controller",
        "description": "Reviews questions, manages bank readiness and generates papers.",
        "permissions": [
            "dashboard.view", "system.read", "questions.read_all", "questions.manage", "questions.review",
            "topics.manage", "setters.read", "papers.generate", "approvals.read",
            "distribution.read", "distribution.manage", "trustline.read",
        ],
    },
    "QUESTION_SETTER": {
        "name": "Question Setter",
        "description": "Writes questions and submits them for review. Sees only their own questions.",
        "permissions": ["questions.read_own", "questions.write_own", "questions.submit_own"],
    },
    "TRUSTEE": {
        "name": "Trustee",
        "description": "Independently reviews the final paper and approves or rejects its exact hash (3 of 5 release it).",
        "permissions": ["papers.approve"],
    },
    "CENTRE_OPERATOR": {
        "name": "Centre Operator",
        "description": "Downloads and verifies the sealed paper package for one centre only.",
        "permissions": ["centre.view_own", "centre.packages", "airlock.custody"],
    },
    "AUDIT_OFFICER": {
        "name": "Audit Officer",
        "description": "Read-only oversight of the audit trail and platform status.",
        "permissions": ["audit.read", "dashboard.view", "system.read", "approvals.read", "distribution.read",
                        "forensics.investigate", "trustline.read"],
    },
}

# Where each role lands after signing in (mirrors frontend/lib/roles.ts).
HOME_PATH = {
    "SUPER_ADMIN": "/admin",
    "EXAM_CONTROLLER": "/controller",
    "QUESTION_SETTER": "/setter",
    "TRUSTEE": "/trustee",
    "CENTRE_OPERATOR": "/centre",
    "AUDIT_OFFICER": "/auditor",
}
