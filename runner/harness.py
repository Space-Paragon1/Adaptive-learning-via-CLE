# Grading harness for Python items: appended after the learner's code and run as one script.
# The Python twin of harness.js; the grader substitutes the same placeholders:
#   __ALT_TESTS__     a Python string literal holding the JSON array of {input, expected}
#   __ALT_MARKER__    a Python string literal; random per run so learner output can't forge results
#   __ALT_KIND__      a Python string literal: "function" | "class"
#   __ALT_ENTRY__     a Python string literal: the function/class name
#
# Prints, after the marker, a JSON array with one result per test:
#   {pass, got} | {pass: false, error, error_name}
#
# Results are compared as canonical JSON, as in JavaScript: True is not 1, a tuple is a
# list, and a whole float equals the integer (2.0 == 2, as JSON.stringify(2.0) is "2").


def __alt_run(__tests, __marker, __kind, __entry, __ns):
    import json as __json
    import sys as __sys

    def __norm(v):
        if isinstance(v, bool) or v is None or isinstance(v, str):
            return v
        if isinstance(v, float) and v.is_integer() and abs(v) < 2**53:
            return int(v)
        if isinstance(v, (list, tuple)):
            return [__norm(x) for x in v]
        if isinstance(v, dict):
            return {str(k): __norm(x) for k, x in v.items()}
        return v

    def __canon(v):
        return __json.dumps(__norm(v), sort_keys=True, separators=(",", ":"), allow_nan=False)

    __tests = __json.loads(__tests)
    __target = __ns.get(__entry)
    __results = []
    for __tc in __tests:
        try:
            if __target is None or not callable(__target):
                raise NameError(f"{__entry} is not defined (define "
                                f"{'def' if __kind == 'function' else 'class'} {__entry})")
            __input = __json.loads(__json.dumps(__tc["input"]))
            if __kind == "class":
                # Commands "method" or "method:<JSON argument>" on one new instance.
                __s = __target()
                __got = []
                for __cmd in __input:
                    __name, __sep, __arg = __cmd.partition(":")
                    __m = getattr(__s, __name, None)
                    if not callable(__m):
                        raise AttributeError(f"{__entry} has no method {__name}()")
                    __got.append(__m(__json.loads(__arg)) if __sep else __m())
            else:
                __got = __target(*__input)
            try:
                __got_json = __canon(__got)
            except (TypeError, ValueError):
                __got_json = repr(__got)
            __results.append({"pass": __got_json == __canon(__tc["expected"]), "got": __got_json})
        except Exception as e:  # noqa: BLE001 - every learner error is a test result
            __results.append({"pass": False, "error_name": type(e).__name__,
                              "error": f"{type(e).__name__}: {e}"})
    __sys.stdout.write("\n" + __marker + __json.dumps(__results) + "\n")
    __sys.stdout.flush()


__alt_run(__ALT_TESTS__, __ALT_MARKER__, __ALT_KIND__, __ALT_ENTRY__, globals())
