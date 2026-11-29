"""Centralized environment & application settings."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
INSTANCE_DIR = ROOT_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)


@dataclass(frozen=True)
class Settings:
    app_name: str = os.environ.get("APP_NAME", "Moni Merchant Platform")
    app_env: str = os.environ.get("APP_ENV", "development")
    app_version: str = "1.0.0-scaffold"
    database_url: str = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{(INSTANCE_DIR / 'moni_platform.db').as_posix()}",
    )
    jwt_secret_key: str = os.environ.get(
        "JWT_SECRET_KEY",
        "moni-dev-secret-change-me-in-production-2026",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = int(os.environ.get("JWT_EXPIRE_MINUTES", "480"))
    tax_config_path: Path = ROOT_DIR / "config" / "tax_2026.json"
    industry_profiles_path: Path = ROOT_DIR / "config" / "industry_profiles.json"

    @property
    def today(self) -> date:
        raw = os.environ.get("MONI_TODAY", "2026-11-26").strip()
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return date(2026, 11, 26)


def get_settings() -> Settings:
    return Settings()
