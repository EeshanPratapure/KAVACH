"""Importing this package registers every table with SQLAlchemy."""

from models.audit import AuditLog
from models.auth import Permission, Role, User, UserSession
from models.exam import Exam, exam_centres
from models.organisation import Centre, Setter, Topic, Trustee
from models.paper import Approval, Paper, PaperDNA, PaperQuestion, PaperVariant
from models.question import Question

__all__ = [
    "AuditLog",
    "Approval",
    "Centre",
    "Exam",
    "Paper",
    "PaperDNA",
    "PaperQuestion",
    "PaperVariant",
    "Permission",
    "Question",
    "Role",
    "Setter",
    "Topic",
    "Trustee",
    "User",
    "UserSession",
    "exam_centres",
]
