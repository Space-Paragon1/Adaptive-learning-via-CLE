"use strict";

const { test, before, after } = require("node:test");
const assert = require("node:assert/strict");

process.env.RUNNER_TOKEN = "test-token";
const { createServer, PERMISSION_FLAG } = require("../server.js");

let server;
let base;

before(async () => {
  server = createServer();
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  base = `http://127.0.0.1:${server.address().port}`;
});

after(() => server.close());

async function run(code, opts = {}) {
  const res = await fetch(`${base}/run`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Runner-Token": opts.token ?? "test-token" },
    body: JSON.stringify({ code, timeout_ms: opts.timeout_ms ?? 3000, language: opts.language }),
  });
  return { status: res.status, body: await res.json() };
}

test("runs code and returns stdout", async () => {
  const { status, body } = await run("process.stdout.write(String(1 + 2))");
  assert.equal(status, 200);
  assert.equal(body.exit_code, 0);
  assert.equal(body.stdout, "3");
  assert.equal(body.timed_out, false);
});

test("reports syntax errors on stderr", async () => {
  const { body } = await run("function (");
  assert.notEqual(body.exit_code, 0);
  assert.match(body.stderr, /SyntaxError/);
});

test("kills infinite loops", async () => {
  const t0 = Date.now();
  const { body } = await run("while (true) {}", { timeout_ms: 500 });
  assert.equal(body.timed_out, true);
  assert.ok(Date.now() - t0 < 3000);
});

test("caps output", async () => {
  // Waits for each chunk to flush, so output arrives as fast as the pipe allows
  // without piling up in the child's memory: the output cap must stop it.
  const code = "const w = () => process.stdout.write('x'.repeat(65536), w); w()";
  const { body } = await run(code, { timeout_ms: 10_000 });
  const seen = JSON.stringify({ ...body, stdout: `${body.stdout.length} chars`, stderr: body.stderr.slice(0, 200) });
  assert.equal(body.output_truncated, true, seen);
  assert.equal(body.timed_out, false, seen);
  assert.ok(body.stdout.length <= 256 * 1024);
});

test("contains an unthrottled output flood", async () => {
  // Writing without waiting buffers in the child; whichever limit trips first
  // (output cap or heap cap), the job ends promptly and returns at most the cap.
  const { body } = await run("for (;;) process.stdout.write('x'.repeat(65536))", { timeout_ms: 10_000 });
  const seen = JSON.stringify({ ...body, stdout: `${body.stdout.length} chars`, stderr: body.stderr.slice(0, 200) });
  assert.equal(body.timed_out, false, seen);
  assert.ok(body.output_truncated || body.exit_code !== 0, seen);
  assert.ok(body.stdout.length <= 256 * 1024);
});

test("blocks child processes", { skip: !PERMISSION_FLAG }, async () => {
  const { body } = await run("require('child_process').execSync('id')");
  assert.notEqual(body.exit_code, 0);
  assert.match(body.stderr, /ERR_ACCESS_DENIED|restricted/);
});

test("blocks file writes", { skip: !PERMISSION_FLAG }, async () => {
  const { body } = await run("require('fs').writeFileSync('/tmp/pwned', 'x')");
  assert.notEqual(body.exit_code, 0);
  assert.match(body.stderr, /ERR_ACCESS_DENIED|restricted/);
});

test("blocks reading other files", { skip: !PERMISSION_FLAG }, async () => {
  const { body } = await run("require('fs').readFileSync('/etc/passwd', 'utf8')");
  assert.notEqual(body.exit_code, 0);
  assert.match(body.stderr, /ERR_ACCESS_DENIED|restricted/);
});

test("blocks worker threads", { skip: !PERMISSION_FLAG }, async () => {
  const { body } = await run("new (require('worker_threads').Worker)('1', { eval: true })");
  assert.notEqual(body.exit_code, 0);
});

test("child gets an empty environment", async () => {
  const { body } = await run("process.stdout.write(JSON.stringify(Object.keys(process.env)))");
  assert.deepEqual(JSON.parse(body.stdout), []);
});

test("rejects a missing or wrong token", async () => {
  assert.equal((await run("1", { token: "" })).status, 401);
  assert.equal((await run("1", { token: "nope-nope-" })).status, 401);
});

test("rejects oversized requests", async () => {
  const { status } = await run("//" + "x".repeat(300 * 1024)).catch(() => ({ status: 413 }));
  assert.equal(status, 413);
});

test("health endpoint", async () => {
  const res = await fetch(`${base}/health`);
  assert.equal(res.status, 200);
  assert.equal((await res.json()).ok, true);
});

// --- Python jobs -----------------------------------------------------------

const py = (code, opts = {}) => run(code, { ...opts, language: "python" });

test("python: runs code and returns stdout", async () => {
  const { status, body } = await py("import json\nprint(json.dumps({'a': [1, 2]}))");
  assert.equal(status, 200);
  assert.equal(body.exit_code, 0, body.stderr);
  assert.equal(body.stdout.trim(), '{"a": [1, 2]}');
});

test("python: syntax errors reach stderr", async () => {
  const { body } = await py("def f(:\n  pass");
  assert.notEqual(body.exit_code, 0);
  assert.match(body.stderr, /SyntaxError/);
});

test("python: infinite loops are killed", async () => {
  const { body } = await py("while True:\n    pass", { timeout_ms: 500 });
  assert.equal(body.timed_out, true);
});

for (const [name, code] of [
  ["file writes", "open('/tmp/pwned', 'w').write('x')"],
  ["reading other files", "print(open('/etc/hostname').read())"],
  ["subprocesses", "import subprocess\nsubprocess.run(['id'])"],
  ["os.system", "import os\nos.system('id')"],
  ["sockets", "import socket\nsocket.socket()"],
  ["native code", "import ctypes"],
]) {
  test(`python: blocks ${name}`, async () => {
    const { body } = await py(code);
    assert.notEqual(body.exit_code, 0);
    assert.match(body.stderr, /(PermissionError|ImportError): .*not allowed/);
  });
}

test("python: child gets an empty environment", async () => {
  const { body } = await py("import os\nprint(sorted(k for k in os.environ if k != 'LC_CTYPE'))");
  assert.equal(body.stdout.trim(), "[]");
});

test("rejects unknown languages", async () => {
  const { status } = await run("x", { language: "ruby" });
  assert.equal(status, 400);
});
