"""Configuration from the environment. Every setting has a safe local default except SECRET_KEY in production."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _bool(name: str, default: bool) -> bool:
    return os.environ.get(name, str(default)).strip().lower() in {"1", "true", "yes"}


@dataclass(frozen=True)
class Settings:
    environment: str = field(default_factory=lambda: os.environ.get("LEDGERWATCH_ENV", "development"))
    serving_db: Path = field(
        default_factory=lambda: Path(
            os.environ.get("LEDGERWATCH_SERVING_DB", ROOT / "serving/ledgerwatch_serving.duckdb")
        )
    )
    database_url: str = field(default_factory=lambda: os.environ.get("DATABASE_URL", f"sqlite:///{ROOT / 'ops.db'}"))
    secret_key: str = field(default_factory=lambda: os.environ.get("SECRET_KEY", ""))
    session_hours: int = field(default_factory=lambda: int(os.environ.get("SESSION_HOURS", "8")))
    secure_cookies: bool = field(default_factory=lambda: _bool("SECURE_COOKIES", False))
    static_dir: Path | None = field(
        default_factory=lambda: Path(p) if (p := os.environ.get("LEDGERWATCH_STATIC_DIR")) else None
    )

    def __post_init__(self) -> None:
        if not self.secret_key:
            if self.environment == "production":
                raise RuntimeError("SECRET_KEY must be set in production")
            object.__setattr__(self, "secret_key", secrets.token_urlsafe(32))  # sessions end on restart
        if len(self.secret_key.encode()) < 32:
            raise RuntimeError("SECRET_KEY must be at least 32 bytes")
        if self.database_url.startswith("postgres://"):  # Render and Neon hand out this older scheme
            object.__setattr__(self, "database_url", "postgresql+psycopg://" + self.database_url[len("postgres://") :])
        elif self.database_url.startswith("postgresql://"):
            object.__setattr__(
                self, "database_url", "postgresql+psycopg://" + self.database_url[len("postgresql://") :]
            )
