// Puts the MediaPipe wasm runtime and the Face Landmarker model in
// public/mediapipe so the app serves them itself (no CDN at runtime).
// The model is pinned by SHA-256. Runs before `dev` and `build`.
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const out = join(root, "public", "mediapipe");
const MODEL_URL =
  "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task";
const MODEL_SHA256 = "64184e229b263107bc2b804c6625db1341ff2bb731874b0bcc2fe6544e0bc9ff";

const sha256 = (buf) => createHash("sha256").update(buf).digest("hex");

mkdirSync(join(out, "wasm"), { recursive: true });
const wasmSrc = join(root, "node_modules", "@mediapipe", "tasks-vision", "wasm");
for (const f of ["vision_wasm_internal.js", "vision_wasm_internal.wasm"]) {
  copyFileSync(join(wasmSrc, f), join(out, "wasm", f));
}

const modelPath = join(out, "face_landmarker.task");
if (existsSync(modelPath) && sha256(readFileSync(modelPath)) === MODEL_SHA256) {
  console.log("face model: present");
} else {
  console.log(`face model: downloading ${MODEL_URL}`);
  const res = await fetch(MODEL_URL);
  if (!res.ok) throw new Error(`face model download failed: HTTP ${res.status}`);
  const buf = Buffer.from(await res.arrayBuffer());
  const got = sha256(buf);
  if (got !== MODEL_SHA256) throw new Error(`face model checksum mismatch: ${got}`);
  writeFileSync(modelPath, buf);
  console.log("face model: ok");
}
