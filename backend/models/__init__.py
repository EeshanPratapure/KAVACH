"""Importing this package registers every table with SQLAlchemy."""

from models.airlock import AirlockEvent, AuthorizationCapsule, CustodianKey, VaultDevice
from models.approval import ApprovalRound, Notification, ReviewChallenge, TrusteeDecision
from models.audit import AuditLog
from models.distribution import CentrePackage, PackageEvent
from models.auth import Permission, Role, User, UserSession
from models.exam import Exam, exam_centres
from models.forensics import (DnaPaperRecord, DnaRegistryEntry, EvidenceFile, ForensicAnalysis, Investigation,
                              InvestigationEntry)
from models.organisation import Centre, Setter, Topic, Trustee
from models.paper import Paper, PaperDNA, PaperQuestion, PaperVariant
from models.question import Question
from models.trustline import TrustlineEvent

__all__ = [
    "AirlockEvent",
    "AuthorizationCapsule",
    "CustodianKey",
    "VaultDevice",
    "ApprovalRound",
    "AuditLog",
    "Centre",
    "CentrePackage",
    "Exam",
    "Notification",
    "PackageEvent",
    "Paper",
    "PaperDNA",
    "PaperQuestion",
    "PaperVariant",
    "Permission",
    "Question",
    "ReviewChallenge",
    "Role",
    "Setter",
    "Topic",
    "Trustee",
    "TrusteeDecision",
    "TrustlineEvent",
    "User",
    "UserSession",
    "DnaPaperRecord",
    "DnaRegistryEntry",
    "EvidenceFile",
    "ForensicAnalysis",
    "Investigation",
    "InvestigationEntry",
    "exam_centres",
]
