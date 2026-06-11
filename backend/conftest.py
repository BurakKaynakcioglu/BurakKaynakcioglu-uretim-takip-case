"""Pytest ortak fixtureları — izole, geçici SQLite veritabanı."""
import os
import sys
import tempfile

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# backend/ dizinini import path'ine ekle (app paketi için)
sys.path.insert(0, os.path.dirname(__file__))

from app.db import Base  # noqa: E402
import app.models  # noqa: E402,F401  (tabloların register olması için)


@pytest.fixture()
def db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()
        os.unlink(path)


@pytest.fixture()
def csv_bytes():
    """Sağlanan gerçek production_data.csv'yi bytes olarak okur."""
    here = os.path.dirname(__file__)
    path = os.path.join(here, "..", "data", "production_data.csv")
    with open(path, "rb") as f:
        return f.read()
