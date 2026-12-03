"""Centralized environment & application settings (including optional Qwen / LLM .env loader)."""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
INSTANCE_DIR = ROOT_DIR / "instance"
INSTANCE_DIR.mkdir(parents=True, exist_ok=True)
DEFAULT_DEV_JWT_SECRET = "moni-dev-secret-change-me-in-production-2026"
DEV_LIKE_ENVS = {"development", "dev", "test", "testing"}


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


if os.environ.get("MONI_SKIP_DOTENV") != "1":
    _load_dotenv(ROOT_DIR / ".env")


@dataclass(frozen=True)
class Settings:
    app_name: str = os.environ.get("APP_NAME", "Moni Merchant Platform")
    app_version: str = "1.0.0-scaffold"
    database_url: str = os.environ.get(
        "DATABASE_URL",
        f"sqlite:///{(INSTANCE_DIR / 'moni_platform.db').as_posix()}",
    )
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = int(os.environ.get("JWT_EXPIRE_MINUTES", "480"))
    tax_config_path: Path = ROOT_DIR / "config" / "tax_2026.json"
    industry_profiles_path: Path = ROOT_DIR / "config" / "industry_profiles.json"

    @property
    def app_env(self) -> str:
        return os.environ.get("APP_ENV", "development").strip().lower()

    @property
    def jwt_secret_key(self) -> str:
        return os.environ.get("JWT_SECRET_KEY", DEFAULT_DEV_JWT_SECRET).strip()

    def validate_runtime_security(self) -> None:
        """Fail fast when running outside dev/test with weak or placeholder JWT secrets."""
        if self.app_env in DEV_LIKE_ENVS:
            return
        secret = self.jwt_secret_key
        if (
            not secret
            or secret == DEFAULT_DEV_JWT_SECRET
            or "change-me" in secret.lower()
            or len(secret) < 32
        ):
            raise RuntimeError(
                "Non-development environment requires a strong JWT_SECRET_KEY (>= 32 chars, not a default placeholder)."
            )

    @property
    def gemini_api_key(self) -> str:
        for k in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
            val = os.environ.get(k, "").strip()
            if val:
                return val
        return ""

    @property
    def gemini_base_url(self) -> str:
        return os.environ.get(
            "GEMINI_BASE_URL",
            "https://generativelanguage.googleapis.com/v1beta",
        ).strip().rstrip("/")

    @property
    def gemini_model(self) -> str:
        return os.environ.get("GEMINI_MODEL", "gemini-3.5-flash").strip()

    # ---- NVIDIA NIM (OpenAI-compatible): nguồn AI chính; Gemini là dự phòng ----
    @property
    def nvidia_api_key(self) -> str:
        return os.environ.get("NVIDIA_API_KEY", "").strip()

    @property
    def nvidia_base_url(self) -> str:
        return os.environ.get("NVIDIA_BASE_URL", "https://integrate.api.nvidia.com/v1").strip().rstrip("/")

    @property
    def nvidia_model(self) -> str:
        return os.environ.get("NVIDIA_MODEL", "nvidia/nemotron-3-ultra-550b-a55b").strip()

    @property
    def nvidia_fast_model(self) -> str:
        """Mô hình nhanh cho việc trả JSON có cấu trúc (Lập phương án): Ultra mất 15–40s cho việc này."""
        return os.environ.get("NVIDIA_FAST_MODEL", "nvidia/nemotron-3.5-lightning-30b-a3b").strip()

    @property
    def nvidia_embedding_model(self) -> str:
        return os.environ.get("NVIDIA_EMBEDDING_MODEL", "nvidia/nemotron-3.5-embed-1b").strip()

    @property
    def ai_available(self) -> bool:
        """Có ít nhất một nguồn LLM (NVIDIA chính, Gemini dự phòng)."""
        return bool(self.nvidia_api_key or self.gemini_api_key)

    @property
    def ai_label(self) -> str:
        if self.nvidia_api_key and self.gemini_api_key:
            return f"NVIDIA {self.nvidia_model} (dự phòng: Gemini {self.gemini_model})"
        if self.nvidia_api_key:
            return f"NVIDIA {self.nvidia_model}"
        if self.gemini_api_key:
            return f"Google Gemini {self.gemini_model}"
        return ""

    @property
    def moni_model(self) -> str:
        val = os.environ.get("MONI_MODEL", "").strip()
        return val or self.gemini_model

    @property
    def gemini_embedding_model(self) -> str:
        return os.environ.get("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001").strip()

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
    def demo_reset_owner_only(self) -> bool:
        """Bật nút Làm mới (đặt lại quán mẫu) ngoài môi trường dev: chỉ chủ quán đã đăng nhập, chỉ quán của mình."""
        return os.environ.get("DEMO_RESET_ENABLED", "").strip().lower() in ("1", "true", "yes")

    @property
    def today(self) -> date:
        raw = os.environ.get("MONI_TODAY", "").strip()
        if raw.lower() in ("auto", "today"):
            return date.today()
        if raw:
            try:
                return date.fromisoformat(raw)
            except ValueError:
                return date(2026, 11, 26) if self.app_env in DEV_LIKE_ENVS else date.today()
        if self.app_env in DEV_LIKE_ENVS:
            return date(2026, 11, 26)
        return date.today()


def get_settings() -> Settings:
    return Settings()
