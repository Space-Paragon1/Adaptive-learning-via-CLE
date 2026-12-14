"""Grade through the real sandboxed runner service (runner/server.js)."""

import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from app.problems import PROBLEM_BANK, get_problem
from app.reference_solutions import REFERENCE_SOLUTIONS
from app.sequencer import grade
from app.settings import settings

SUM_TWO = get_problem("sum_two")
RUNNER_DIR = Path(__file__).resolve().parents[2] / "runner"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="Node.js not available")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def runner_url():
    port = _free_port()
    proc = subprocess.Popen(
        [shutil.which("node"), str(RUNNER_DIR / "server.js")],
        env={"PORT": str(port), "RUNNER_TOKEN": "integration-token-123"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    url = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            break
        except OSError:
            time.sleep(0.1)
    yield url
    proc.terminate()
    proc.wait(timeout=5)


@pytest.fixture()
def use_runner(runner_url, monkeypatch):
    monkeypatch.setattr(settings, "GRADER_BACKEND", "runner")
    monkeypatch.setattr(settings, "RUNNER_URL", runner_url)
    monkeypatch.setattr(settings, "RUNNER_TOKEN", "integration-token-123")


def test_all_reference_solutions_pass_via_runner(use_runner):
    failures = [p["id"] for p in PROBLEM_BANK if not grade(p, REFERENCE_SOLUTIONS[p["id"]])["correct"]]
    assert failures == []


def test_wrong_answer_via_runner(use_runner):
    r = grade(SUM_TWO, "function sum(a, b) { return a - b; }")
    assert not r["correct"] and r["error_kind"] == "wrong"


def test_escape_attempts_fail_via_runner(use_runner):
    r = grade(SUM_TWO, "require('child_process').execSync('id'); function sum(a,b){return a+b}")
    assert not r["correct"] and r["error_kind"] == "runtime"


def test_bad_token_is_infra_error(use_runner, monkeypatch):
    monkeypatch.setattr(settings, "RUNNER_TOKEN", "wrong-token-xxxxxxx")
    r = grade(SUM_TWO, "function sum(a, b) { return a + b; }")
    assert r["error_kind"] == "infra"


def test_runner_down_is_infra_error(monkeypatch):
    monkeypatch.setattr(settings, "GRADER_BACKEND", "runner")
    monkeypatch.setattr(settings, "RUNNER_URL", f"http://127.0.0.1:{_free_port()}")
    r = grade(SUM_TWO, "function sum(a, b) { return a + b; }")
    assert r["error_kind"] == "infra"
    assert "unavailable" in r["errors"][0]
