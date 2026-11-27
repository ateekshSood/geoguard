"""SQLAlchemy 2.0 database engine setup with PostgreSQL/PostGIS detection and SQLite fallback."""

from __future__ import annotations

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    """Declarative base for all GeoGuard ORM models."""


def create_db_engine(database_url: str) -> Engine:
    """Create a SQLAlchemy engine configured for SQLite or PostgreSQL."""
    connect_args: dict[str, object] = {}
    if database_url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    return create_engine(database_url, future=True, connect_args=connect_args)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build a session factory bound to the given engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(engine: Engine) -> None:
    """Create all database tables if they do not already exist."""
    from app.persistence import models  # noqa: F401

    Base.metadata.create_all(bind=engine)


def detect_db_backend(engine: Engine) -> str:
    """Identify whether the active connection is SQLite, PostgreSQL, or PostgreSQL+PostGIS."""
    dialect = engine.dialect.name
    if dialect == "sqlite":
        return "sqlite"
    if dialect.startswith("postgresql"):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT PostGIS_Version()"))
            return "postgresql+postgis"
        except Exception:
            return "postgresql"
    return dialect
