/**
 * Python items in the browser: Pyodide in a module Web Worker (public/python/worker.mjs),
 * for instant feedback only. The server re-grades every submission in its own sandbox.
 *
 * The worker is loaded once and kept warm. On a timeout it is killed (Pyodide can't
 * interrupt a running loop) and a fresh one starts loading for the next run.
 */
import type { ErrorKind, RunRequest, RunResult, TestOutcome } from "./browserRunner";

const COMPILE_ERRORS = ["SyntaxError", "IndentationError", "TabError"];

interface HarnessResult {
  pass: boolean;
  got?: string;
  error?: string;
  error_name?: string;
}

/** The useful line of a Python traceback: the last one, e.g. "NameError: name 'x' is not defined". */
export function lastErrorLine(traceback: string): string {
  const lines = traceback.split("\n").map((l) => l.trimEnd()).filter((l) => l && !l.startsWith(" "));
  return lines[lines.length - 1] ?? traceback.trim();
}

/** Turn the harness output (or the error that stopped it) into a RunResult, as the server does. */
export function interpretRun(stdout: string, error: string | null, marker: string, total: number): RunResult {
  const at = stdout.indexOf(marker);
  if (at < 0) {
    const line = error ? lastErrorLine(error) : "Program exited without producing results";
    const compile = COMPILE_ERRORS.some((k) => line.startsWith(k));
    return { passed: 0, total, outcomes: [], fatal: line, errorKind: compile ? "compile" : "runtime" };
  }
  let results: HarnessResult[];
  try {
    results = JSON.parse(stdout.slice(at + marker.length).split("\n")[0]);
  } catch {
    return { passed: 0, total, outcomes: [], fatal: "Could not read the test results", errorKind: "runtime" };
  }
  const outcomes: TestOutcome[] = results.map((r) =>
    r.pass ? { pass: true, got: r.got } : r.error ? { pass: false, error: r.error } : { pass: false, got: r.got },
  );
  const passed = outcomes.filter((o) => o.pass).length;
  const threw = outcomes.some((o) => o.error);
  const errorKind: ErrorKind = passed === total ? null : threw ? "runtime" : "wrong";
  return { passed, total, outcomes, errorKind };
}

type Pending = { resolve: (r: { stdout: string; error: string | null }) => void };

class PythonWorker {
  private worker: Worker;
  readonly ready: Promise<void>;
  private pending = new Map<number, Pending>();
  private nextId = 1;

  constructor() {
    this.worker = new Worker("/python/worker.mjs", { type: "module" });
    this.ready = new Promise((resolve, reject) => {
      this.worker.onmessage = (e: MessageEvent) => {
        const d = e.data;
        if (d.type === "ready") return resolve();
        if (d.type === "load_error") return reject(new Error(d.error));
        const p = this.pending.get(d.id);
        if (p) {
          this.pending.delete(d.id);
          p.resolve({ stdout: d.stdout, error: d.error });
        }
      };
      this.worker.onerror = (e) => {
        e.preventDefault();
        reject(new Error(e.message || "Python failed to load"));
      };
    });
  }

  run(msg: object): Promise<{ stdout: string; error: string | null }> {
    const id = this.nextId++;
    return new Promise((resolve) => {
      this.pending.set(id, { resolve });
      this.worker.postMessage({ ...msg, id });
    });
  }

  terminate() {
    this.worker.terminate();
  }
}

let current: PythonWorker | null = null;

function worker(): PythonWorker {
  current ??= new PythonWorker();
  return current;
}

/** Start loading Python ahead of the first run (a few MB, cached by the browser after). */
export function preloadPython(): Promise<void> {
  return worker().ready.catch(() => {});
}

/**
 * Run the visible tests. ``timeoutMs`` counts from when Python is ready, so loading
 * Pyodide the first time doesn't count as the learner's code being slow.
 */
export async function runPythonTests(req: RunRequest, timeoutMs = 3000, loadTimeoutMs = 60_000): Promise<RunResult> {
  const total = req.tests.length;
  const w = worker();
  try {
    await Promise.race([
      w.ready,
      new Promise((_, reject) => setTimeout(() => reject(new Error("Python took too long to load")), loadTimeoutMs)),
    ]);
  } catch (e) {
    w.terminate();
    if (current === w) current = null;
    return { passed: 0, total, outcomes: [], fatal: `Could not start Python: ${(e as Error).message}`, errorKind: "runtime" };
  }
  const marker = `__ALT_RESULT_${Math.random().toString(16).slice(2)}__`;
  const kind = req.kind === "function" ? "function" : "class";
  const timeout = new Promise<null>((resolve) => setTimeout(() => resolve(null), timeoutMs));
  const res = await Promise.race([w.run({ code: req.code, entry: req.entry, kind, tests: req.tests, marker }), timeout]);
  if (res === null) {
    w.terminate();
    if (current === w) current = null;
    void preloadPython(); // warm a fresh one for the next run
    return { passed: 0, total, outcomes: [], fatal: "Timeout: code took too long (possible infinite loop)", errorKind: "timeout" };
  }
  return interpretRun(res.stdout, res.error, marker, total);
}
