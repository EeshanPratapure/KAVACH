"""SQLite connection and session handling (SQLAlchemy 2.x)."""

import logging
from collections.abc import Generator
from contextlib import contextmanager

from fastapi import HTTPException
from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config import settings

engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},  # needed for SQLite + FastAPI threads
)


@event.listens_for(engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _record) -> None:
    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency that yields a database session per request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _add_missing_columns() -> None:
    """Tiny forward-only migration for SQLite: add columns that a model gained since the
    database was created (e.g. Phase 3 added question subtopic/explanation/duplicate fields).
    Only adds nullable columns or columns with a simple default; never drops or rewrites data."""
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {row[1] for row in conn.exec_driver_sql(f'PRAGMA table_info("{table.name}")')}
            if not existing:
                continue
            for col in table.columns:
                if col.name in existing:
                    continue
                col_type = col.type.compile(dialect=engine.dialect)
                default = col.default.arg if col.default is not None and col.default.is_scalar else None
                sql = f'ALTER TABLE "{table.name}" ADD COLUMN "{col.name}" {col_type}'
                if isinstance(default, str):
                    sql += " DEFAULT '" + default.replace("'", "''") + "'"
                elif isinstance(default, (int, float)):
                    sql += f" DEFAULT {default}"
                conn.exec_driver_sql(sql)
                print(f"KAVACH: added column {table.name}.{col.name}")


@contextmanager
def transaction(db: Session):
    """Commit on success; on any error roll everything back so nothing is half-saved."""
    try:
        yield
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        logging.getLogger("kavach.db").exception("Transaction rolled back")
        raise HTTPException(500, f"Nothing was saved: {type(exc).__name__}.") from exc


def init_db() -> None:
    """Create all tables that do not exist yet, then add any new columns and indexes."""
    import models  # noqa: F401  (registers every model with Base)

    Base.metadata.create_all(bind=engine)
    _drop_empty_legacy_tables()
    _rebuild_empty_stale_tables()
    _add_missing_columns()
    _create_missing_indexes()


def _create_missing_indexes() -> None:
    """create_all() skips the indexes of tables that already exist, so an index a model gained later
    (or one a failed start never created) is added here. Forward-only; never drops an index."""
    with engine.begin() as conn:
        for table in Base.metadata.sorted_tables:
            existing = {row[1] for row in conn.exec_driver_sql(f'PRAGMA index_list("{table.name}")')}
            for index in table.indexes:
                if index.name and index.name not in existing:
                    index.create(bind=conn)
                    print(f"KAVACH: created index {index.name} on {table.name}")


# Tables from earlier designs that no model uses any more. Dropped only while empty.
LEGACY_TABLES = ("approvals",)  # Phase 1 placeholder, replaced by approval_rounds/trustee_decisions


def _drop_empty_legacy_tables() -> None:
    with engine.begin() as conn:
        for name in LEGACY_TABLES:
            exists = conn.exec_driver_sql(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).first()
            if exists and not conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{name}"').scalar():
                conn.exec_driver_sql(f'DROP TABLE "{name}"')
                print(f"KAVACH: dropped unused empty table {name}")


def _rebuild_empty_stale_tables() -> None:
    """A table left over from an older design may have required columns the current model no longer
    sets (inserts would fail). If such a table is EMPTY it is dropped and recreated; if it holds data,
    startup stops and asks for a reset instead — data is never dropped silently."""
    rebuilt = False
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):  # children before parents
            info = list(conn.exec_driver_sql(f'PRAGMA table_info("{table.name}")'))
            known = {c.name for c in table.columns}
            # PRAGMA row: (cid, name, type, notnull, default, pk)
            blocking = [r[1] for r in info if r[1] not in known and r[3] and r[4] is None]
            if not blocking:
                continue
            rows = conn.exec_driver_sql(f'SELECT COUNT(*) FROM "{table.name}"').scalar()
            if rows:
                raise RuntimeError(
                    f"Table {table.name} has outdated required columns {blocking} and contains {rows} rows. "
                    "Back up kavach.db, then run: python -m sample_data.seed --reset")
            conn.exec_driver_sql(f'DROP TABLE "{table.name}"')
            print(f"KAVACH: rebuilt empty outdated table {table.name} (dropped columns {blocking})")
            rebuilt = True
    if rebuilt:
        Base.metadata.create_all(bind=engine)
