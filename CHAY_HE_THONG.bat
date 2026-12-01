@echo off
title Moni Merchant Platform - FastAPI Production Scaffold
cd /d "%~dp0"
echo =========================================================
echo   MONI MERCHANT PLATFORM (FastAPI + SQLAlchemy 2.0)
echo   User App  : http://127.0.0.1:8000
echo   MoMo Ops  : http://127.0.0.1:8000/admin
echo   Swagger   : http://127.0.0.1:8000/docs
echo =========================================================
start "" http://127.0.0.1:8000
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload --reload-dir backend
pause
