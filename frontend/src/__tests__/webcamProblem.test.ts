import { FaceModelError, webcamProblem, type WebcamContext } from "../lib/webcamProblem";

const ok: WebcamContext = { secure: true, origin: "http://localhost:3000", mac: false, dev: false };
const dom = (name: string) => new DOMException("x", name);

describe("webcamProblem", () => {
  it("explains that the camera needs localhost or https, with the right port", () => {
    const p = webcamProblem(dom("SecurityError"), { ...ok, secure: false, origin: "http://192.168.4.150:3000" });
    expect(p.kind).toBe("insecure");
    expect(p.text).toContain("http://192.168.4.150:3000");
    expect(p.text).toContain("Open it at http://localhost:3000");
  });

  it("says the camera is blocked, with the macOS setting only on a Mac", () => {
    expect(webcamProblem(dom("NotAllowedError"), ok)).toMatchObject({ kind: "blocked", word: "Permission denied" });
    expect(webcamProblem(dom("NotAllowedError"), ok).text).not.toContain("System Settings");
    expect(webcamProblem(dom("NotAllowedError"), { ...ok, mac: true }).text).toContain("Privacy & Security → Camera");
  });

  it("tells a missing camera from one another app is using", () => {
    expect(webcamProblem(dom("NotFoundError"), ok).kind).toBe("no_camera");
    expect(webcamProblem(dom("NotReadableError"), ok).kind).toBe("in_use");
    expect(webcamProblem(dom("NotReadableError"), ok).text).toContain("Zoom");
  });

  it("blames the face-tracking files when they fail to load, with a dev-only fix", () => {
    const err = new FaceModelError(new Error("404"));
    expect(webcamProblem(err, ok).kind).toBe("model");
    expect(webcamProblem(err, ok).text).not.toContain("npm");
    expect(webcamProblem(err, { ...ok, dev: true }).text).toContain("npm run dev");
  });

  it("falls back to a general message and always says the tutor still works", () => {
    const p = webcamProblem(new Error("weird"), ok);
    expect(p.kind).toBe("other");
    for (const e of [dom("NotAllowedError"), dom("NotFoundError"), new Error("x")]) {
      expect(webcamProblem(e, ok).text).toContain("The tutor works without it.");
    }
  });
});
