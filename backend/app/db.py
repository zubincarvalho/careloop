"""SQLAlchemy engine and session. SQLite locally; Postgres when DATABASE_URL points at one."""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings


def engine_url(url: str) -> str:
    """Use the psycopg 3 driver for the postgres:// and postgresql:// URLs hosts hand out."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


URL = engine_url(settings.database_url)
if URL.startswith("sqlite"):
    # The agent run and the event stream use separate threads.
    engine = create_engine(URL, connect_args={"check_same_thread": False})
else:
    # Hosted Postgres drops idle connections; check each one before use.
    engine = create_engine(URL, pool_pre_ping=True, pool_size=5, max_overflow=5)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
