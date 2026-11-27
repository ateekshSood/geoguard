"""Application configuration loaded from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DB_PATH = BACKEND_DIR / "geoguard.db"


@dataclass(frozen=True, slots=True)
class Settings:
    """Runtime settings for GeoGuard backend."""

    database_url: str
    data_dir: Path
    cors_origins: tuple[str, ...]

    @classmethod
    def from_env(cls) -> Settings:
        db_url = os.getenv("DATABASE_URL") or os.getenv("GEOGUARD_DATABASE_URL")
        if not db_url:
            db_url = f"sqlite:///{DEFAULT_DB_PATH}"

        data_dir_env = os.getenv("GEOGUARD_DATA_DIR")
        data_dir = Path(data_dir_env) if data_dir_env else REPO_ROOT / "data"

        raw_origins = os.getenv(
            "GEOGUARD_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
        )
        origins = tuple(o.strip() for o in raw_origins.split(",") if o.strip())

        return cls(
            database_url=db_url,
            data_dir=data_dir,
            cors_origins=origins,
        )
