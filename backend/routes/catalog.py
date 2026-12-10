"""Topics and setters with contribution progress (Phase 3)."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session

from database import get_db
from models import Question, Setter, Topic, User
from schemas.questions import Ref, SetterOut, TopicOut, TopicUpdate
from services.audit import log_event
from services.auth import actor_label, require
from utils import constants as C

router = APIRouter(prefix="/api", tags=["catalog"])

PER_TOPIC_TARGET = C.TOTAL_QUESTIONS // C.TOTAL_TOPICS  # 300


def _count_if(cond):
    return func.sum(case((cond, 1), else_=0))


def _topic_rows(db: Session, topic_id: int | None = None):
    stmt = (
        select(
            Topic,
            _count_if(and_(Question.id.is_not(None), Question.status != "draft")),
            _count_if(Question.status == "approved"),
            _count_if(Question.status == "pending"),
            _count_if(Question.status == "rejected"),
            _count_if(Question.status == "draft"),
            _count_if(and_(Question.status != "draft", Question.difficulty == "easy")),
            _count_if(and_(Question.status != "draft", Question.difficulty == "medium")),
            _count_if(and_(Question.status != "draft", Question.difficulty == "hard")),
        )
        .join(Question, Question.topic_id == Topic.id, isouter=True)
        .group_by(Topic.id)
        .order_by(Topic.id)
    )
    if topic_id is not None:
        stmt = stmt.where(Topic.id == topic_id)
    return [
        TopicOut(id=t.id, code=t.code, name=t.name, description=t.description, target=PER_TOPIC_TARGET,
                 submitted=s or 0, approved=a or 0, pending=p or 0, rejected=r or 0, draft=d or 0,
                 easy=e or 0, medium=m or 0, hard=h or 0)
        for t, s, a, p, r, d, e, m, h in db.execute(stmt).all()
    ]


@router.get("/topics", response_model=list[TopicOut])
def list_topics(db: Session = Depends(get_db),
                _user: User = Depends(require("questions.read_all", "questions.read_own", any_of=True))) -> list[TopicOut]:
    return _topic_rows(db)


@router.patch("/topics/{topic_id}", response_model=TopicOut)
def update_topic(topic_id: int, data: TopicUpdate, db: Session = Depends(get_db),
                 user: User = Depends(require("topics.manage"))) -> TopicOut:
    topic = db.get(Topic, topic_id)
    if topic is None:
        raise HTTPException(404, "Topic not found.")
    before = {"name": topic.name, "description": topic.description}
    if data.name is not None:
        name = data.name.strip()
        clash = db.scalar(select(Topic.id).where(func.lower(Topic.name) == name.lower(), Topic.id != topic_id))
        if clash:
            raise HTTPException(409, "Another topic already has that name.")
        topic.name = name
    if data.description is not None:
        topic.description = data.description.strip()
    log_event(db, category="system", action="Topic updated", actor=actor_label(user), target=topic.code,
              details={"before": before, "after": {"name": topic.name, "description": topic.description}},
              commit=False)
    db.commit()
    return _topic_rows(db, topic_id)[0]


@router.get("/setters", response_model=list[SetterOut])
def list_setters(db: Session = Depends(get_db), _user: User = Depends(require("setters.read"))) -> list[SetterOut]:
    topics = {t.id: t for t in db.scalars(select(Topic))}
    rows = db.execute(
        select(
            Setter,
            _count_if(and_(Question.id.is_not(None), Question.status != "draft")),
            _count_if(Question.status == "approved"),
            _count_if(Question.status == "pending"),
            _count_if(Question.status == "rejected"),
            _count_if(Question.status == "draft"),
        )
        .join(Question, Question.setter_id == Setter.id, isouter=True)
        .group_by(Setter.id)
        .order_by(Setter.id)
    ).all()
    sources: dict[int, dict[str, int]] = {}
    for sid, src, n in db.execute(
        select(Question.setter_id, Question.source, func.count(Question.id)).group_by(Question.setter_id, Question.source)
    ):
        sources.setdefault(sid, {})[src] = n
    out = []
    for s, sub, a, p, r, d in rows:
        t = topics.get(s.primary_topic_id) if s.primary_topic_id else None
        out.append(SetterOut(
            id=s.id, code=s.code, name=s.name, institution=s.institution, quota=s.quota,
            primary_topic=Ref(id=t.id, code=t.code, name=t.name) if t else None,
            submitted=sub or 0, approved=a or 0, pending=p or 0, rejected=r or 0, draft=d or 0,
            by_source=sources.get(s.id, {}),
        ))
    return out
