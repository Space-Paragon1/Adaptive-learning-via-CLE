// Puts the Pyodide runtime (Python compiled to WebAssembly) in public/pyodide so the
// app serves it itself: no CDN at runtime, and the version is the one in package-lock.
// Runs before `dev` and `build`. Python items run in the browser with it
// (public/python/worker.mjs); the server re-grades every submission in its own sandbox.
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const src = join(root, "node_modules", "pyodide");
const out = join(root, "public", "pyodide");
mkdirSync(out, { recursive: true });
for (const f of ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]) {
  copyFileSync(join(src, f), join(out, f));
}
console.log("pyodide: copied to public/pyodide");
