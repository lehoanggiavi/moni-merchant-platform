"""Run offline regression tests and JavaScript syntax checks without changing the app DB."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT_DIR = Path(__file__).resolve().parent.parent
AI_KEYS = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "DASHSCOPE_API_KEY", "QWEN_API_KEY", "OPENAI_API_KEY")


def main() -> int:
    node = shutil.which("node")
    if node is None:
        print("BLOCKED: Node.js is required for JavaScript syntax checks.", flush=True)
        return 2

    env = os.environ.copy()
    env.update(
        APP_ENV="development",  # Existing reset-demo tests explicitly require this value.
        DATABASE_URL="sqlite://",  # Tests rebind to their own temporary databases.
        MONI_TODAY="2026-11-26",
        MONI_SKIP_DOTENV="1",
        JWT_SECRET_KEY="moni-offline-check-secret-for-temporary-tests",
        JWT_EXPIRE_MINUTES="480",
    )
    env.update({key: "" for key in AI_KEYS})
    checks = [
        [node, "--check", "frontend/js/api.js"],
        [node, "--check", "frontend/js/app.js"],
        [node, "--check", "frontend/js/admin.js"],
        [sys.executable, "-m", "pytest", "-q", "tests"],
    ]
    for command in checks:
        print(f"RUN: {' '.join(command)}", flush=True)
        try:
            result = subprocess.run(command, cwd=ROOT_DIR, env=env, check=False)
        except OSError as exc:
            print(f"BLOCKED: {exc}", flush=True)
            return 2
        if result.returncode:
            print(f"FAILED: exit code {result.returncode}", flush=True)
            return result.returncode

    print("AUTOMATED CHECKS PASSED. Browser, real AI, and production workflows are not verified.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
