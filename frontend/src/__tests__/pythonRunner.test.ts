import { readFileSync } from "node:fs";
import path from "node:path";
import { interpretRun, lastErrorLine } from "../lib/pythonRunner";

const M = "__ALT_RESULT_abc__";

describe("python runner", () => {
  it("serves the same harness the server grades with", () => {
    const root = path.join(__dirname, "..", "..", "..");
    const served = readFileSync(path.join(root, "frontend", "public", "python", "harness.py"), "utf8");
    const server = readFileSync(path.join(root, "runner", "harness.py"), "utf8");
    expect(served).toBe(server); // copy runner/harness.py to frontend/public/python/ after editing it
  });

  it("reads the last line of a traceback", () => {
    const tb = 'Traceback (most recent call last):\n  File "<exec>", line 2, in <module>\n    x\nNameError: name \'x\' is not defined\n';
    expect(lastErrorLine(tb)).toBe("NameError: name 'x' is not defined");
  });

  it("interprets passing, failing and erroring tests", () => {
    const out = `hello\n${M}[{"pass": true, "got": "3"}, {"pass": false, "got": "1"}, {"pass": false, "error": "TypeError: bad", "error_name": "TypeError"}]`;
    const r = interpretRun(out, null, M, 3);
    expect(r.passed).toBe(1);
    expect(r.outcomes[1]).toEqual({ pass: false, got: "1" });
    expect(r.outcomes[2].error).toBe("TypeError: bad");
    expect(r.errorKind).toBe("runtime");
    expect(interpretRun(`${M}[{"pass": true}, {"pass": false, "got": "0"}]`, null, M, 2).errorKind).toBe("wrong");
    expect(interpretRun(`${M}[{"pass": true}]`, null, M, 1).errorKind).toBeNull();
  });

  it("classifies code that never reached the tests", () => {
    const syntax = interpretRun("", '  File "<exec>", line 1\n    def f(\nSyntaxError: invalid syntax', M, 2);
    expect(syntax).toMatchObject({ passed: 0, errorKind: "compile", fatal: "SyntaxError: invalid syntax" });
    expect(interpretRun("", "IndentationError: expected an indented block", M, 2).errorKind).toBe("compile");
    expect(interpretRun("", "ZeroDivisionError: division by zero", M, 2).errorKind).toBe("runtime");
  });

  it("can't be fooled by output without the run's marker", () => {
    const forged = interpretRun('__ALT_RESULT_other__[{"pass": true}]', null, M, 1);
    expect(forged.passed).toBe(0);
  });
});
