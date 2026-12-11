"""Populate the database with realistic SAMPLE data.

Run from the backend folder:
    python -m sample_data.seed          # seeds only if the database is empty
    python -m sample_data.seed --reset  # drops all tables and re-seeds (deletes data!)

Everything here is synthetic: centre names, people and questions are generated.
The random seed is fixed, so every run produces identical data.
"""

import random
import sys
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from config import settings
from database import Base, SessionLocal, engine, init_db
from models import Centre, Question, Setter, Topic, Trustee
from sample_data.accounts import seed_accounts
from sample_data.question_templates import TOPICS
from services.audit import log_event
from utils import constants as C
from utils.hashing import normalise_text, sha256_hex

RNG_SEED = 2026

# (city, state, region, 3-letter code)
CITIES = [
    ("New Delhi", "Delhi", "North", "DEL"), ("Lucknow", "Uttar Pradesh", "North", "LKO"),
    ("Kanpur", "Uttar Pradesh", "North", "KNP"), ("Varanasi", "Uttar Pradesh", "North", "VNS"),
    ("Jaipur", "Rajasthan", "North", "JAI"), ("Jodhpur", "Rajasthan", "North", "JDH"),
    ("Chandigarh", "Chandigarh", "North", "CHD"), ("Amritsar", "Punjab", "North", "ATQ"),
    ("Dehradun", "Uttarakhand", "North", "DED"), ("Shimla", "Himachal Pradesh", "North", "SLV"),
    ("Srinagar", "Jammu & Kashmir", "North", "SXR"), ("Leh", "Ladakh", "North", "IXL"),
    ("Mumbai", "Maharashtra", "West", "BOM"), ("Pune", "Maharashtra", "West", "PNQ"),
    ("Nagpur", "Maharashtra", "West", "NAG"), ("Nashik", "Maharashtra", "West", "ISK"),
    ("Ahmedabad", "Gujarat", "West", "AMD"), ("Surat", "Gujarat", "West", "STV"),
    ("Vadodara", "Gujarat", "West", "BDQ"), ("Panaji", "Goa", "West", "GOI"),
    ("Bengaluru", "Karnataka", "South", "BLR"), ("Mysuru", "Karnataka", "South", "MYQ"),
    ("Chennai", "Tamil Nadu", "South", "MAA"), ("Coimbatore", "Tamil Nadu", "South", "CJB"),
    ("Madurai", "Tamil Nadu", "South", "IXM"), ("Hyderabad", "Telangana", "South", "HYD"),
    ("Visakhapatnam", "Andhra Pradesh", "South", "VTZ"), ("Vijayawada", "Andhra Pradesh", "South", "VGA"),
    ("Kochi", "Kerala", "South", "COK"), ("Thiruvananthapuram", "Kerala", "South", "TRV"),
    ("Puducherry", "Puducherry", "South", "PNY"), ("Port Blair", "Andaman & Nicobar", "South", "IXZ"),
    ("Kolkata", "West Bengal", "East", "CCU"), ("Siliguri", "West Bengal", "East", "IXB"),
    ("Patna", "Bihar", "East", "PAT"), ("Gaya", "Bihar", "East", "GAY"),
    ("Ranchi", "Jharkhand", "East", "IXR"), ("Bhubaneswar", "Odisha", "East", "BBI"),
    ("Cuttack", "Odisha", "East", "CTC"), ("Bhopal", "Madhya Pradesh", "Central", "BHO"),
    ("Indore", "Madhya Pradesh", "Central", "IDR"), ("Jabalpur", "Madhya Pradesh", "Central", "JLR"),
    ("Raipur", "Chhattisgarh", "Central", "RPR"), ("Bilaspur", "Chhattisgarh", "Central", "PAB"),
    ("Guwahati", "Assam", "North-East", "GAU"), ("Dibrugarh", "Assam", "North-East", "DIB"),
    ("Shillong", "Meghalaya", "North-East", "SHL"), ("Imphal", "Manipur", "North-East", "IMF"),
    ("Aizawl", "Mizoram", "North-East", "AJL"), ("Agartala", "Tripura", "North-East", "IXA"),
    ("Kohima", "Nagaland", "North-East", "KOH"), ("Itanagar", "Arunachal Pradesh", "North-East", "HGI"),
    ("Gangtok", "Sikkim", "North-East", "GTK"),
]
# Remote / low-connectivity locations get a higher chance of being offline centres.
REMOTE = {"Leh", "Srinagar", "Port Blair", "Imphal", "Aizawl", "Kohima", "Itanagar", "Gangtok",
          "Shillong", "Dibrugarh", "Agartala", "Shimla", "Bilaspur", "Gaya"}
VENUE_TYPES = ["Government College", "Public School", "Institute of Technology", "Polytechnic",
               "University Campus", "Kendriya Vidyalaya", "Engineering College", "Higher Secondary School"]

FIRST = ["Aarav", "Ananya", "Vivaan", "Diya", "Aditya", "Isha", "Arjun", "Kavya", "Rohan", "Meera",
         "Kabir", "Nisha", "Siddharth", "Priya", "Rahul", "Sneha", "Vikram", "Pooja", "Karan", "Neha",
         "Manish", "Lakshmi", "Farhan", "Zoya", "Harpreet", "Gurleen", "Tenzin", "Lalremsiami", "Joseph", "Fatima"]
LAST = ["Sharma", "Iyer", "Banerjee", "Reddy", "Patel", "Nair", "Singh", "Khan", "Das", "Menon",
        "Kulkarni", "Chatterjee", "Joshi", "Gupta", "Rao", "Bhat", "Sangma", "Bora", "D'Souza", "Verma"]
INSTITUTIONS = ["Indian Institute of Science Education", "National Institute of Technology",
                "Central University", "State Institute of Education", "Regional Engineering College",
                "Institute of Mathematical Sciences", "College of Applied Sciences", "School of Planning"]

TRUSTEES = [
    ("T-1", "Dr. Meenakshi Raghavan", "Chairperson, Examination Board"),
    ("T-2", "Shri Anil Deshmukh", "Controller of Examinations"),
    ("T-3", "Ms. Farah Siddiqui", "Independent Auditor"),
    ("T-4", "Prof. Rajat Mukherjee", "Director, Information Security"),
    ("T-5", "Dr. Kezia Lyngdoh", "Academic Council Nominee"),
]


def _person(rng: random.Random, used: set[str]) -> str:
    while True:
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        if name not in used:
            used.add(name)
            return name


def _email(name: str, domain: str) -> str:
    local = name.lower().replace(".", "").replace("'", "").replace(" ", ".")
    return f"{local}@{domain}"


def seed_centres(db: Session, rng: random.Random) -> None:
    counters: dict[str, int] = {}
    centres = []
    for n in range(C.TOTAL_CENTRES):
        city, state, region, code = CITIES[n % len(CITIES)] if n < len(CITIES) else rng.choice(CITIES)
        counters[code] = counters.get(code, 0) + 1
        idx = counters[code]
        centres.append(Centre(
            code=f"KV-{code}-{idx:03d}",
            name=f"{rng.choice(VENUE_TYPES)}, {city} — Centre {idx}",
            city=city, state=state, region=region,
            mode="online",
            capacity=rng.randrange(120, 801, 20),
        ))
    # Choose exactly 100 offline centres, favouring remote locations.
    weights = [5 if c.city in REMOTE else 1 for c in centres]
    offline: set[int] = set()
    while len(offline) < C.OFFLINE_CENTRES:
        offline.add(rng.choices(range(len(centres)), weights=weights)[0])
    for i in offline:
        centres[i].mode = "offline"
    db.add_all(centres)
    db.flush()


def seed_people(db: Session, rng: random.Random, topics: list[Topic]) -> list[Setter]:
    used: set[str] = set()
    setters = []
    for i in range(C.TOTAL_SETTERS):
        name = _person(rng, used)
        setters.append(Setter(
            code=f"S-{i + 1:02d}", name=name, institution=rng.choice(INSTITUTIONS),
            email=_email(name, "setters.kavach.local"), quota=C.QUESTIONS_PER_SETTER,
            primary_topic_id=topics[i % C.TOTAL_TOPICS].id,
        ))
    for code, name, designation in TRUSTEES:
        db.add(Trustee(code=code, name=name, designation=designation,
                       email=_email(name.split(" ", 1)[1], "trustees.kavach.local")))
    db.add_all(setters)
    db.flush()
    return setters


def seed_questions(db: Session, rng: random.Random, topics: list[Topic], setters: list[Setter]) -> dict:
    """300 questions per topic. Each setter writes 25 questions in each of 3 topics (= 75),
    so every topic has 12 contributing setters."""
    now = datetime.now(timezone.utc)
    per_topic = C.TOTAL_QUESTIONS // C.TOTAL_TOPICS  # 300
    per_setter_topic = C.QUESTIONS_PER_SETTER // 3  # 25
    status_counts = {"approved": 0, "pending": 0, "rejected": 0}
    seen_hashes: set[str] = set()

    for t_index, topic in enumerate(topics):
        generators = TOPICS[t_index][3]
        contributors = [s for i, s in enumerate(setters)
                        if t_index in {i % 10, (i + 3) % 10, (i + 7) % 10}]
        assert len(contributors) * per_setter_topic == per_topic
        made = 0
        attempts = 0
        while made < per_topic:
            attempts += 1
            if attempts > 50_000:
                raise RuntimeError(f"Could not generate enough unique questions for {topic.name}")
            text, options, correct, difficulty = rng.choice(generators)(rng)
            h = sha256_hex(normalise_text(text))
            if h in seen_hashes:
                continue
            seen_hashes.add(h)
            setter = contributors[made // per_setter_topic]
            roll = rng.random()
            status = "approved" if roll < 0.93 else ("pending" if roll < 0.98 else "rejected")
            status_counts[status] += 1
            created = now - timedelta(days=rng.uniform(3, 60), minutes=rng.randint(0, 1440))
            made += 1
            db.add(Question(
                code=f"{topic.code}-{made:04d}", text=text, options=options, correct_index=correct,
                difficulty=difficulty, status=status, source="seed", content_hash=h,
                topic_id=topic.id, setter_id=setter.id, created_at=created,
                reviewed_at=None if status == "pending" else created + timedelta(days=rng.uniform(0.5, 2)),
            ))
    db.flush()
    return status_counts


def seed_audit(db: Session, status_counts: dict) -> None:
    """Record what the seed script actually did, at the time it ran. Nothing here claims a human review."""
    sample = {"source": "synthetic sample data (sample_data/seed.py)"}
    events = [
        ("system", "Sample dataset created", "KAVACH", {**sample, "rules": C.rules_dict()}),
        ("system", "Sample centre records created", f"{C.TOTAL_CENTRES} centres",
         {**sample, "online": C.ONLINE_CENTRES, "offline": C.OFFLINE_CENTRES,
          "note": "generated records, not real or connected exam sites"}),
        ("system", "Sample trustees and setters created", f"{C.TOTAL_SETTERS} setters, 5 trustees", sample),
        ("question", "Synthetic sample questions loaded", f"{C.TOTAL_QUESTIONS} questions",
         {**sample, "statuses": status_counts,
          "note": "statuses assigned by the seed script; no person reviewed these questions"}),
    ]
    for category, action, target, details in events:
        log_event(db, category=category, action=action, actor="seed script", target=target, severity="info",
                  details=details, commit=False)


def seed(reset: bool = False) -> bool:
    """Returns True if data was written."""
    if reset:
        if settings.is_production:
            raise RuntimeError("Refusing to reset a production database.")
        import models  # noqa: F401
        Base.metadata.drop_all(bind=engine)
        if not settings.is_sqlite:
            with engine.begin() as conn:  # let Alembic recreate the schema from scratch
                conn.exec_driver_sql("DROP TABLE IF EXISTS alembic_version")
    init_db()
    rng = random.Random(RNG_SEED)
    with SessionLocal() as db:
        wrote = False
        if settings.is_production and not db.scalar(select(func.count(Centre.id))):
            # Never invent sample data or demo passwords in production: the real data is migrated in.
            print("KAVACH: the production database is empty. Migrate the data first (docs/DEPLOYMENT.md).")
            return False
        if not db.scalar(select(func.count(Centre.id))):
            topics = [Topic(code=code, name=name, description=desc) for code, name, desc, _ in TOPICS]
            db.add_all(topics)
            db.flush()
            seed_centres(db, rng)
            setters = seed_people(db, rng, topics)
            counts = seed_questions(db, rng, topics, setters)
            seed_audit(db, counts)
            wrote = True
        # Roles are synced on every start; demo accounts are created once (Phase 4).
        if seed_accounts(db):
            wrote = True
        db.commit()
    return wrote


if __name__ == "__main__":
    do_reset = "--reset" in sys.argv
    if do_reset:
        print("Resetting database (all existing data will be deleted)...")
    wrote = seed(reset=do_reset)
    print("Sample data created." if wrote else "Database already has data — nothing to do. Use --reset to rebuild.")
