"""Where learner code runs.

Two backends, chosen by GRADER_BACKEND:

* ``runner`` (deployments): POST the script to the sandboxed runner service
  (``runner/server.js``), which runs it in an isolated container with no
  network. The API process never executes learner code.
* ``local`` (development and tests only): run ``node`` as a child process of
  the API, under Node's permission model where available. Not a security
  boundary: network access is open. Production refuses to start with it
  unless ALLOW_LOCAL_GRADER=true.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from functools import lru_cache

from .settings import settings


@dataclass
class ExecResult:
    exit_code: int
    stdout: str
    stderr: str
    timed_out: bool = False
    infra_error: str | None = None  # the runner itself failed, not the learner's code


def execute_js(code: str, timeout: float = 5.0) -> ExecResult:
    backend = settings.GRADER_BACKEND.lower()
    if backend == "runner":
        return _execute_remote(code, timeout)
    if backend == "local":
        return _execute_local(code, timeout)
    raise RuntimeError(f"Unknown GRADER_BACKEND {settings.GRADER_BACKEND!r}")


# --- remote runner -----------------------------------------------------------

def _execute_remote(code: str, timeout: float) -> ExecResult:
    req = urllib.request.Request(  # noqa: S310
        settings.RUNNER_URL.rstrip("/") + "/run",
        data=json.dumps({"code": code, "timeout_ms": int(timeout * 1000)}).encode(),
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
