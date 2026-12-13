/**
 * Runs a problem's visible tests in the learner's browser, inside a Web Worker
 * with a timeout. This is for instant feedback only; the server re-grades every
 * submission in its own sandbox, so nothing here is trusted.
 */

export type ErrorKind = "compile" | "runtime" | "timeout" | "wrong" | null;

export interface TestCase {
  input: unknown[];
  expected: unknown;
}

export interface TestOutcome {
  pass: boolean;
  got?: string;
  error?: string;
}

export interface RunResult {
  passed: number;
  total: number;
  outcomes: TestOutcome[];
  /** Set when the code failed before any test could run. */
  fatal?: string;
  errorKind: ErrorKind;
}

export interface RunRequest {
  code: string;
  entry: string;
  kind: "function" | "stack";
  tests: TestCase[];
}

/**
 * Runs the tests. Must stay self-contained (no imports or outer references):
 * its source text is shipped into the Web Worker.
 */
export function runTests(req: RunRequest): RunResult {
  const { code, entry, kind, tests } = req;
  const total = tests.length;
  const describe = (e: unknown) =>
    e && typeof e === "object" && "name" in e && "message" in e
      ? `${(e as Error).name}: ${(e as Error).message}`
      : String(e);

  if (!/^[A-Za-z_$][A-Za-z0-9_$]*$/.test(entry)) {
    return { passed: 0, total, outcomes: [], fatal: "Invalid entry name", errorKind: "runtime" };
  }

  let target: unknown;
  try {
    target = new Function(`${code}\n;return (typeof ${entry} !== "undefined" ? ${entry} : undefined);`)();
  } catch (e) {
    const isSyntax = e instanceof SyntaxError;
    return { passed: 0, total, outcomes: [], fatal: describe(e), errorKind: isSyntax ? "compile" : "runtime" };
  }

  const outcomes: TestOutcome[] = [];
  let threw = false;
  for (const tc of tests) {
    try {
      if (typeof target !== "function") {
        throw new ReferenceError(`${entry} is not defined (define ${kind === "stack" ? "class" : "function"} ${entry})`);
      }
      const input = JSON.parse(JSON.stringify(tc.input));
      let got: unknown;
      if (kind === "stack") {
        const Cls = target as new () => { push(v: unknown): unknown; pop(): unknown; peek(): unknown };
        const s = new Cls();
        const out: unknown[] = [];
        for (const cmd of input as string[]) {
          if (cmd.startsWith("push:")) out.push(s.push(JSON.parse(cmd.slice(5))));
          else if (cmd === "pop") out.push(s.pop());
          else if (cmd === "peek") out.push(s.peek());
        }
        got = out;
      } else {
        got = (target as (...a: unknown[]) => unknown)(...(input as unknown[]));
      }
      const gotJson = JSON.stringify(got === undefined ? null : got);
      outcomes.push({ pass: gotJson === JSON.stringify(tc.expected), got: gotJson ?? "undefined" });
    } catch (e) {
      threw = true;
      outcomes.push({ pass: false, error: describe(e) });
    }
  }
  const passed = outcomes.filter((o) => o.pass).length;
  const errorKind: ErrorKind = passed === total ? null : threw ? "runtime" : "wrong";
  return { passed, total, outcomes, errorKind };
}

const WORKER_SOURCE = `
const runTests = ${runTests.toString()};
self.onmessage = (e) => { self.postMessage(runTests(e.data)); };
`;

/** Run the tests in a fresh Web Worker; kill it after `timeoutMs`. */
export function runTestsInWorker(req: RunRequest, timeoutMs = 3000): Promise<RunResult> {
  const total = req.tests.length;
  return new Promise((resolve) => {
    const url = URL.createObjectURL(new Blob([WORKER_SOURCE], { type: "text/javascript" }));
    const worker = new Worker(url);
    const done = (r: RunResult) => {
      clearTimeout(timer);
      worker.terminate();
      URL.revokeObjectURL(url);
      resolve(r);
    };
    const timer = setTimeout(
      () => done({ passed: 0, total, outcomes: [], fatal: "Timeout: code took too long (possible infinite loop)", errorKind: "timeout" }),
      timeoutMs
    );
    worker.onmessage = (e: MessageEvent<RunResult>) => done(e.data);
    worker.onerror = (e) => {
      e.preventDefault();
      done({ passed: 0, total, outcomes: [], fatal: e.message || "Worker error", errorKind: "runtime" });
    };
    worker.postMessage(req);
  });
}
