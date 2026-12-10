"""Importing this package registers every table with SQLAlchemy."""

from models.approval import ApprovalRound, Notification, ReviewChallenge, TrusteeDecision
from models.audit import AuditLog
from models.auth import Permission, Role, User, UserSession
from models.exam import Exam, exam_centres
from models.organisation import Centre, Setter, Topic, Trustee
from models.paper import Paper, PaperDNA, PaperQuestion, PaperVariant
from models.question import Question

__all__ = [
    "ApprovalRound",
    "AuditLog",
    "Centre",
    "Exam",
    "Notification",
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
    "User",
    "UserSession",
    "exam_centres",
]
