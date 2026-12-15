"""Where learner code runs.

Two backends, chosen by GRADER_BACKEND:

* ``runner`` (deployments): POST the script to the sandboxed runner service
  (``runner/server.js``), which runs it in an isolated container with no
  network. The API process never executes learner code.
* ``local`` (development and tests only): run ``node`` as a child process of
  the API, under Node's permission model where available. Not a security
  boundary: network access is open. Production refuses to start with it
  unless ALLOW_LOCAL_GRADER=true.

Python items run as ``python3 -I -B`` with ``runner/sandbox.py`` prepended (an
audit-hook sandbox; see that file), by the runner service or, locally, here.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from .settings import settings


@dataclass
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    infra_error: str | None = None  # the runner itself failed, not the learner's code


LANGUAGES = ("javascript", "python")


def execute(code: str, language: str = "javascript", timeout: float = 5.0) -> ExecResult:
    if language not in LANGUAGES:
        raise ValueError(f"unsupported language {language!r}")
    backend = settings.GRADER_BACKEND.lower()
    if backend == "runner":
        return _execute_remote(code, timeout, language)
    if backend == "local":
        return _execute_local_python(code, timeout) if language == "python" else _execute_local(code, timeout)
    raise RuntimeError(f"Unknown GRADER_BACKEND {settings.GRADER_BACKEND!r}")


def execute_js(code: str, timeout: float = 5.0) -> ExecResult:
    return execute(code, "javascript", timeout)


def runner_file(name: str) -> Path:
    """A file shipped next to the JS harness (runner/), e.g. harness.py or sandbox.py."""
    override = {"harness.py": settings.PY_HARNESS_PATH, "sandbox.py": settings.SANDBOX_PATH}.get(name)
    return override or settings.HARNESS_PATH.parent / name


# --- remote runner -----------------------------------------------------------

def _execute_remote(code: str, timeout: float, language: str = "javascript") -> ExecResult:
    req = urllib.request.Request(  # noqa: S310
        settings.RUNNER_URL.rstrip("/") + "/run",
        data=json.dumps({"code": code, "timeout_ms": int(timeout * 1000), "language": language}).encode(),
        headers={"Content-Type": "application/json", "X-Runner-Token": settings.RUNNER_TOKEN},
        method="POST",
    )
    try:
        # RUNNER_URL is operator config, validated as http(s) in settings.
        with urllib.request.urlopen(req, timeout=timeout + 10) as resp:  # noqa: S310
            body = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        msg = "Grader is busy, please try again" if e.code == 503 else f"Grader error (HTTP {e.code})"
        return ExecResult(-1, "", "", infra_error=msg)
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError) as e:
        return ExecResult(-1, "", "", infra_error=f"Grader unavailable: {e}")
    return ExecResult(
        exit_code=int(body.get("exit_code", -1)),
        stdout=body.get("stdout", ""),
        stderr=body.get("stderr", ""),
        timed_out=bool(body.get("timed_out")),
    )


# --- local (dev only) --------------------------------------------------------

@lru_cache(maxsize=1)
def _permission_flag() -> str | None:
    """The Node permission-model flag this Node supports, if any."""
    for flag in ("--permission", "--experimental-permission"):
        try:
            r = subprocess.run(["node", flag, "-e", "0"], capture_output=True, timeout=10)
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return None
        if r.returncode == 0:
            return flag
    return None


def _execute_local(code: str, timeout: float) -> ExecResult:
    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".js", delete=False) as f:
            f.write(code)
            tmp_path = f.name
        cmd = ["node", "--max-old-space-size=128"]
        flag = _permission_flag()
        if flag:
            cmd += [flag, f"--allow-fs-read={tmp_path}"]
        cmd.append(tmp_path)
        r = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={"PATH": os.environ.get("PATH", "")},
        )
        return ExecResult(r.returncode, r.stdout[-256_000:], r.stderr[-4000:])
    except subprocess.TimeoutExpired:
        return ExecResult(-1, "", "", timed_out=True)
    except FileNotFoundError:
        return ExecResult(-1, "", "", infra_error="Node.js not found; install Node.js or set GRADER_BACKEND=runner")
    finally:
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)


def _execute_local_python(code: str, timeout: float) -> ExecResult:
    """Dev/tests only: the same sandbox prelude the runner uses, in a child interpreter."""
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "main.py")
        with open(path, "w") as f:
            f.write(_sandbox_prelude() + "\n" + code)
        try:
            r = subprocess.run(
                [sys.executable, "-I", "-B", path],
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=tmp,
                env={"PATH": os.environ.get("PATH", "")},
            )
        except subprocess.TimeoutExpired:
            return ExecResult(-1, "", "", timed_out=True)
        return ExecResult(r.returncode, r.stdout[-256_000:], r.stderr[-4000:])


@lru_cache(maxsize=1)
def _sandbox_prelude() -> str:
    return runner_file("sandbox.py").read_text()
