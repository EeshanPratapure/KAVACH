"""Phase 12: concurrent audit appends must not fork the hash chain (PostgreSQL runs them in parallel)."""

from concurrent.futures import ThreadPoolExecutor

from database import SessionLocal
from services.audit import log_event, verify_chain


def test_concurrent_audit_appends_keep_the_chain_intact(client):
    def write(i: int) -> None:
        with SessionLocal() as db:
            for j in range(3):
                log_event(db, category="system", action="Concurrency check", actor="test", target=f"{i}-{j}")

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write, range(8)))
    with SessionLocal() as db:
        result = verify_chain(db)
    assert result["intact"], result
