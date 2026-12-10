"""KAVACH domain rules. Every module reads these instead of hard-coding numbers."""

TOTAL_CENTRES = 500
ONLINE_CENTRES = 400
OFFLINE_CENTRES = 100

TOTAL_TOPICS = 10
TOTAL_SETTERS = 40
QUESTIONS_PER_SETTER = 75
TOTAL_QUESTIONS = TOTAL_SETTERS * QUESTIONS_PER_SETTER  # 3,000

QUESTIONS_PER_PAPER = 90
QUESTIONS_PER_TOPIC_IN_PAPER = 9
MAX_QUESTIONS_PER_SETTER_IN_PAPER = 6

TOTAL_TRUSTEES = 5
MIN_TRUSTEE_APPROVALS = 3

DIFFICULTIES = ("easy", "medium", "hard")
QUESTION_STATUSES = ("draft", "pending", "approved", "rejected")
PAPER_STATUSES = ("draft", "finalised", "pending_approval", "approved", "distributed", "revoked")


def rules_dict() -> dict:
    return {
        "total_centres": TOTAL_CENTRES,
        "online_centres": ONLINE_CENTRES,
        "offline_centres": OFFLINE_CENTRES,
        "total_topics": TOTAL_TOPICS,
        "total_setters": TOTAL_SETTERS,
        "questions_per_setter": QUESTIONS_PER_SETTER,
        "total_questions": TOTAL_QUESTIONS,
        "questions_per_paper": QUESTIONS_PER_PAPER,
        "questions_per_topic_in_paper": QUESTIONS_PER_TOPIC_IN_PAPER,
        "max_questions_per_setter_in_paper": MAX_QUESTIONS_PER_SETTER_IN_PAPER,
        "total_trustees": TOTAL_TRUSTEES,
        "min_trustee_approvals": MIN_TRUSTEE_APPROVALS,
    }
