"""SQLAlchemy engine / session yapılandırması (SQLite)."""
from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

# SQLite + FastAPI: check_same_thread=False çoklu thread erişimine izin verir.
engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False},
    future=True,
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


class Base(DeclarativeBase):
    pass


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency — istek başına bir DB session açar ve kapatır."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db() -> None:
    """Tabloları oluşturur (yoksa). models import edilmiş olmalı."""
    from app import models  # noqa: F401  (tabloların register olması için)

    Base.metadata.create_all(bind=engine)
