// Sandboxed code runner.
//
// POST /run  {"code": "<js or python>", "timeout_ms": 5000, "language": "javascript" | "python"}
//   -> {"exit_code", "stdout", "stderr", "timed_out", "output_truncated"}
// GET  /health
//
// Each job runs as a separate Node child process:
//   - Node permission model: the child may read only its own script; no file
//     writes, child processes, worker threads, native addons or WASI.
//   - V8 heap capped, wall-clock timeout, output capped; the whole process
//     group is SIGKILLed on timeout or overflow.
//   - Empty environment.
// The container adds the outer layers (see docker-compose.yml): no network
// egress, read-only root filesystem, non-root user, no capabilities, memory,
// CPU and PID limits. Never run this outside such a container in production.
//
// Python jobs run as `python3 -I -B` with sandbox.py prepended: an irremovable audit
// hook that refuses file writes, reads outside the Python installation, subprocesses,
// sockets and native code, plus an address-space cap (Python has no permission model).
//
// Requests must carry X-Runner-Token when RUNNER_TOKEN is set.

"use strict";

const http = require("node:http");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const crypto = require("node:crypto");
const { spawn } = require("node:child_process");

const PORT = Number(process.env.PORT || 8080);
const TOKEN = process.env.RUNNER_TOKEN || "";
const MAX_CONCURRENCY = Number(process.env.MAX_CONCURRENCY || 2);
const MAX_QUEUE = Number(process.env.MAX_QUEUE || 16);
const MAX_BODY_BYTES = 256 * 1024;
const MAX_OUTPUT_BYTES = 256 * 1024;
const MAX_TIMEOUT_MS = 10_000;
const HEAP_MB = Number(process.env.JOB_HEAP_MB || 64);
const WORK_DIR = process.env.WORK_DIR || os.tmpdir();
const PYTHON = process.env.PYTHON || "python3";
const SANDBOX_PY = fs.readFileSync(path.join(__dirname, "sandbox.py"), "utf8");
const LANGUAGES = new Set(["javascript", "python"]);

function permissionFlag() {
  const [major, minor] = process.versions.node.split(".").map(Number);
  // --permission is stable from Node 22.13 / 23.5; older 20-22 use the experimental name.
  if (major > 23 || (major === 23 && minor >= 5) || (major === 22 && minor >= 13)) return "--permission";
  if (major >= 20) return "--experimental-permission";
  return null;
}
const PERMISSION_FLAG = permissionFlag();

let running = 0;
const queue = [];

function acquire() {
  if (running < MAX_CONCURRENCY) {
    running++;
    return Promise.resolve();
  }
  if (queue.length >= MAX_QUEUE) return null;
  return new Promise((resolve) => queue.push(resolve));
}

function release() {
  const next = queue.shift();
  if (next) next();
  else running--;
}

function runJob(code, timeoutMs, language = "javascript") {
  return new Promise((resolve) => {
    const dir = fs.mkdtempSync(path.join(WORK_DIR, "job-"));
    const python = language === "python";
    const file = path.join(dir, python ? "main.py" : "main.js");
    fs.writeFileSync(file, python ? `${SANDBOX_PY}\n${code}` : code, { mode: 0o400 });

    let cmd = process.execPath;
    let args;
    if (python) {
      cmd = PYTHON;
      args = ["-I", "-B", file];
    } else {
      args = [`--max-old-space-size=${HEAP_MB}`];
      if (PERMISSION_FLAG) args.push(PERMISSION_FLAG, `--allow-fs-read=${file}`);
      args.push(file);
    }

    const child = spawn(cmd, args, {
      env: {},
      cwd: dir,
      detached: true, // own process group, so we can kill everything it starts
      stdio: ["ignore", "pipe", "pipe"],
    });

    let stdout = "";
    let stderr = "";
    let truncated = false;
    let timedOut = false;
    let done = false;

    const kill = () => {
      try {
        process.kill(-child.pid, "SIGKILL");
      } catch {
        // already gone
      }
    };
    const collect = (which) => (chunk) => {
      if (which === "out") stdout += chunk;
      else stderr += chunk;
      if (stdout.length + stderr.length > MAX_OUTPUT_BYTES) {
        truncated = true;
        kill();
      }
    };
    child.stdout.setEncoding("utf8").on("data", collect("out"));
    child.stderr.setEncoding("utf8").on("data", collect("err"));

    const timer = setTimeout(() => {
      timedOut = true;
      kill();
    }, timeoutMs);

    const finish = (exitCode) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      fs.rmSync(dir, { recursive: true, force: true });
      resolve({
        exit_code: exitCode,
        stdout: stdout.slice(0, MAX_OUTPUT_BYTES),
        stderr: stderr.slice(0, 4000),
        timed_out: timedOut,
        output_truncated: truncated,
      });
    };
    child.on("error", (err) => {
      stderr += String(err);
      finish(-1);
    });
    child.on("close", (code) => finish(code === null ? -1 : code));
  });
}

function send(res, status, body) {
  const data = JSON.stringify(body);
  res.writeHead(status, { "Content-Type": "application/json", "Content-Length": Buffer.byteLength(data) });
  res.end(data);
}

function tokenOk(req) {
  if (!TOKEN) return true;
  const got = Buffer.from(String(req.headers["x-runner-token"] || ""));
  const want = Buffer.from(TOKEN);
  return got.length === want.length && crypto.timingSafeEqual(got, want);
}

function createServer() {
  return http.createServer((req, res) => {
    if (req.method === "GET" && req.url === "/health") {
      return send(res, 200, { ok: true, running, queued: queue.length, permission: PERMISSION_FLAG });
    }
    if (req.method !== "POST" || req.url !== "/run") return send(res, 404, { error: "not found" });
    if (!tokenOk(req)) return send(res, 401, { error: "bad token" });

    let size = 0;
    const chunks = [];
    req.on("data", (c) => {
      size += c.length;
      if (size > MAX_BODY_BYTES) {
        send(res, 413, { error: "request too large" });
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on("end", async () => {
      if (res.headersSent) return;
      let body;
      try {
        body = JSON.parse(Buffer.concat(chunks).toString("utf8"));
      } catch {
        return send(res, 400, { error: "invalid JSON" });
      }
      if (typeof body.code !== "string") return send(res, 400, { error: "code must be a string" });
      const language = body.language ?? "javascript";
      if (!LANGUAGES.has(language)) return send(res, 400, { error: "unsupported language" });
      const timeoutMs = Math.min(Math.max(Number(body.timeout_ms) || 5000, 100), MAX_TIMEOUT_MS);

      const slot = acquire();
      if (slot === null) return send(res, 503, { error: "runner busy" });
      await slot;
      try {
        send(res, 200, await runJob(body.code, timeoutMs, language));
      } catch (err) {
        send(res, 500, { error: String(err) });
      } finally {
        release();
      }
    });
  });
}

if (require.main === module) {
  if (process.env.NODE_ENV === "production" && !TOKEN) {
    console.error("RUNNER_TOKEN must be set in production");
    process.exit(1);
  }
  createServer().listen(PORT, () => {
    console.log(JSON.stringify({ msg: "runner listening", port: PORT, permission: PERMISSION_FLAG }));
  });
}

module.exports = { createServer, runJob, PERMISSION_FLAG };
