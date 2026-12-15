// Runs a Python item's visible tests in the learner's browser with Pyodide, for instant
// feedback only: the server re-grades every submission in its own sandbox.
//
// The tests run through harness.py, the same file the server uses (a copy of
// runner/harness.py; a test checks they match), so both sides judge answers alike.
// The page kills this worker on a timeout; Pyodide can't interrupt a running loop.
//
// Messages in:  {id, code, entry, kind, tests, marker}
// Messages out: {type: "ready"} | {type: "load_error", error} | {id, stdout, error}
import { loadPyodide } from "/pyodide/pyodide.mjs";

let pyodide;
let harness;
let out = "";

const ready = (async () => {
  try {
    pyodide = await loadPyodide({ indexURL: "/pyodide/", stdout: (s) => { out += s + "\n"; } });
    harness = await (await fetch("/python/harness.py")).text();
    self.postMessage({ type: "ready" });
  } catch (e) {
    self.postMessage({ type: "load_error", error: String(e && e.message ? e.message : e) });
  }
})();

self.onmessage = async (e) => {
  await ready;
  const { id, code, entry, kind, tests, marker } = e.data;
  // JSON string literals are valid Python string literals.
  const script = `${code}\n\n${harness
    // replaceAll, as Python's str.replace does; a function so "$" in the data stays literal.
    .replaceAll("__ALT_TESTS__", () => JSON.stringify(JSON.stringify(tests)))
    .replaceAll("__ALT_MARKER__", () => JSON.stringify(marker))
    .replaceAll("__ALT_KIND__", () => JSON.stringify(kind))
    .replaceAll("__ALT_ENTRY__", () => JSON.stringify(entry))}`;
  out = "";
  const ns = pyodide.globals.get("dict")();
  let error = null;
  try {
    pyodide.runPython(script, { globals: ns });
  } catch (err) {
    error = String(err && err.message ? err.message : err);
  } finally {
    ns.destroy();
  }
  self.postMessage({ id, stdout: out, error });
};
