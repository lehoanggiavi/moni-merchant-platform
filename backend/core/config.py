"""Centralized environment & application settings (including optional Qwen / LLM .env loader)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
INSTANCE_DIR = ROOT_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)


def _load_dotenv(env_path: Path) -> None:
    if not env_path.exists():
        return
    try:
        for raw_line in env_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip('"').strip("'")
            if key and val and key not in os.environ:
                os.environ[key] = val
    except Exception:
        pass


_load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str = os.environ.get("APP_NAME", "Moni Merchant Platform")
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
    def app_env(self) -> str:
        return os.environ.get("APP_ENV", "development").strip().lower()

    @property
    def llm_api_key(self) -> str:
        for k in ("DASHSCOPE_API_KEY", "QWEN_API_KEY", "OPENAI_API_KEY"):
            val = os.environ.get(k, "").strip()
            if val:
                return val
        return ""

    @property
    def llm_base_url(self) -> str:
        return os.environ.get(
            "QWEN_BASE_URL",
            "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions",
        ).strip()

    @property
    def llm_model(self) -> str:
        return os.environ.get("QWEN_MODEL", "qwen-plus").strip()

    @property
    def today(self) -> date:
        raw = os.environ.get("MONI_TODAY", "2026-11-26").strip()
        try:
            return date.fromisoformat(raw)
        except ValueError:
            return date(2026, 11, 26)


def get_settings() -> Settings:
    return Settings()
