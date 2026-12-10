"""SQLite connection and session handling (SQLAlchemy 2.x)."""

from collections.abc import Generator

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


def init_db() -> None:
    """Create all tables that do not exist yet, then add any new columns."""
    import models  # noqa: F401  (registers every model with Base)

    Base.metadata.create_all(bind=engine)
    _add_missing_columns()
