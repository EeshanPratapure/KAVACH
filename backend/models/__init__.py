"""Importing this package registers every table with SQLAlchemy."""

from models.audit import AuditLog
from models.organisation import Centre, Setter, Topic, Trustee
from models.paper import Approval, Paper, PaperQuestion
from models.question import Question

__all__ = [
    "AuditLog",
    "Approval",
    "Centre",
    "Paper",
    "PaperQuestion",
    "Question",
    "Setter",
    "Topic",
    "Trustee",
]
