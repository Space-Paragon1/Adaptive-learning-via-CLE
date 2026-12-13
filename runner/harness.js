// Grading harness. Appended after the learner's code and run as one script.
//
// The grader substitutes the placeholders below before running:
//   __ALT_TESTS__     JSON array of {input, expected}
//   __ALT_MARKER__    JSON string; random per run so learner output can't forge results
//   __ALT_KIND__      JSON string: "function" | "stack"
//   __ALT_ENTRY__     JSON string: the function/class name (for messages)
//   __ALT_ENTRY_REF__ an expression evaluating to the learner's function/class, or undefined
//
// Prints, after the marker, a JSON array with one result per test:
//   {pass: true, got} | {pass: false, got} | {pass: false, error, error_name}
;(function (__tests, __marker, __kind, __entry, __target) {
  var __results = [];
  for (var __i = 0; __i < __tests.length; __i++) {
    var __tc = __tests[__i];
    try {
      if (typeof __target !== "function") {
        throw new ReferenceError(__entry + " is not defined (define " +
          (__kind === "stack" ? "class " : "function ") + __entry + ")");
      }
      var __got;
      var __input = JSON.parse(JSON.stringify(__tc.input));
      if (__kind === "stack") {
        var __s = new __target();
        __got = [];
        for (var __j = 0; __j < __input.length; __j++) {
          var __cmd = __input[__j];
          if (__cmd.indexOf("push:") === 0) __got.push(__s.push(JSON.parse(__cmd.slice(5))));
          else if (__cmd === "pop") __got.push(__s.pop());
          else if (__cmd === "peek") __got.push(__s.peek());
        }
      } else {
        __got = __target.apply(null, __input);
      }
      var __gotJson = JSON.stringify(__got === undefined ? null : __got);
      __results.push({ pass: __gotJson === JSON.stringify(__tc.expected), got: __gotJson === undefined ? "undefined" : __gotJson });
    } catch (e) {
      __results.push({
        pass: false,
        error_name: (e && e.name) || "Error",
        error: ((e && e.name) ? e.name + ": " : "") + ((e && e.message) ? e.message : String(e)),
      });
    }
  }
  process.stdout.write("\n" + __marker + JSON.stringify(__results));
})(__ALT_TESTS__, __ALT_MARKER__, __ALT_KIND__, __ALT_ENTRY__, __ALT_ENTRY_REF__);
