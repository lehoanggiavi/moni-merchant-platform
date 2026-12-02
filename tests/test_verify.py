"""The verification command must isolate credentials and propagate failed checks."""
import os
import subprocess
from unittest.mock import patch

import pytest

from scripts import verify


def test_success_uses_isolated_child_environment_without_changing_parent():
    with (
        patch.dict(os.environ, {"APP_ENV": "production", "DATABASE_URL": "sqlite:///do-not-touch.db", "GEMINI_API_KEY": "fake-key"}),
        patch.object(verify.shutil, "which", return_value="node"),
        patch.object(verify.subprocess, "run", return_value=subprocess.CompletedProcess([], 0)) as run,
    ):
        original_env = os.environ.copy()
        assert verify.main() == 0
        assert os.environ == original_env
        assert run.call_count == 4
        for call in run.call_args_list:
            assert call.kwargs["cwd"] == verify.ROOT_DIR
            child_env = call.kwargs["env"]
            assert child_env["DATABASE_URL"] == "sqlite://"
            assert child_env["APP_ENV"] == "development"
            assert all(child_env[key] == "" for key in verify.AI_KEYS)
        assert run.call_args.args[0] == [verify.sys.executable, "-m", "pytest", "-q", "tests"]


@pytest.mark.parametrize("failed_check", [0, 3])
def test_javascript_or_pytest_failure_stops_checks_and_returns_failure(failed_check):
    results = [subprocess.CompletedProcess([], 0) for _ in range(failed_check)]
    results.append(subprocess.CompletedProcess([], 7))
    with (
        patch.object(verify.shutil, "which", return_value="node"),
        patch.object(verify.subprocess, "run", side_effect=results) as run,
    ):
        assert verify.main() == 7
        assert run.call_count == failed_check + 1


def test_missing_node_blocks_verification_instead_of_silently_skipping_it():
    with (
        patch.object(verify.shutil, "which", return_value=None),
        patch.object(verify.subprocess, "run") as run,
    ):
        assert verify.main() == 2
        run.assert_not_called()
