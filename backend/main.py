"""FastAPI application entrypoint for Moni Merchant Platform."""
from __future__ import annotations

import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.api.v1.router import api_v1_router
from backend.core.config import get_settings
from backend.core.database import SessionLocal, init_database
from backend.schemas.common import HealthResponse
from backend.services.bootstrap_service import ensure_dev_seed
from backend.services.sono.seed import ensure_sono_seed

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = get_settings()
    if cfg.app_env == "production" and ("change-me" in cfg.jwt_secret_key or len(cfg.jwt_secret_key) < 32):
        raise RuntimeError("APP_ENV=production nhưng JWT_SECRET_KEY còn mặc định/quá ngắn. Đặt biến môi trường trên host.")
    from backend.core import database

    database.init_database()
    db = database.SessionLocal()  # lấy lúc chạy, để reconfigure_database (test) có hiệu lực
    try:
        ensure_dev_seed(db)
        ensure_sono_seed(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description="Hệ thống hoàn chỉnh Moni Merchant CFO & Risk Guard (FastAPI + SQLAlchemy 2.0 + JWT RBAC).",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def attach_request_id(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())[:12]
        response = await call_next(request)
        response.headers["X-Request-ID"] = req_id
        # Trang và JS/CSS: trình duyệt phải hỏi lại server mỗi lần (ETag) để bản deploy mới hiện ngay.
        path = request.url.path
        if path in ("/", "/admin", "/sono", "/thu-cau") or (path.startswith("/static/") and not path.startswith("/static/fonts/")):
            response.headers["Cache-Control"] = "no-cache"
        return response

    @app.get("/healthz", response_model=HealthResponse, tags=["System"])
    def healthz() -> HealthResponse:
        cfg = get_settings()
        return HealthResponse(
            status="ok",
            app_name=cfg.app_name,
            version=cfg.app_version,
            environment=cfg.app_env,
            today=cfg.today.isoformat(),
        )

    app.include_router(api_v1_router)

    if FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

        @app.get("/", include_in_schema=False)
        def serve_app_shell():
            return FileResponse(str(FRONTEND_DIR / "index.html"))

        @app.get("/admin", include_in_schema=False)
        def serve_admin_portal():
            return FileResponse(str(FRONTEND_DIR / "admin.html"))

        @app.get("/sono", include_in_schema=False)
        def serve_sono_demo():
            return FileResponse(str(FRONTEND_DIR / "sono.html"))

        @app.get("/thu-cau", include_in_schema=False)
        def serve_sample_collector():
            return FileResponse(str(FRONTEND_DIR / "thu-cau.html"))

    return app


app = create_app()
