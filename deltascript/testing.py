"""Runs the `test "name" { ... }` blocks in a DeltaScript file."""

import os

from .errors import DeltaError, format_error
from .interpreter import ExitSignal, Interpreter

GREEN, RED, RESET = "\033[32m", "\033[31m", "\033[0m"


def run_tests(path, out, color=True):
    """Run a file's tests and print a report. Returns the number of failures (or -1 on error)."""
    paint = (lambda code, text: f"{code}{text}{RESET}") if color else (lambda code, text: text)
    try:
        with open(path, encoding="utf-8") as f:
            source = f.read()
    except OSError as err:
        out.write(f"can't open '{path}': {err.strerror}\n")
        return -1
    interp = Interpreter(out=out, base_dir=os.path.dirname(os.path.abspath(path)))
    interp.test_mode = "collect"
    interp.loading.append(os.path.realpath(path))
    try:
        interp.run(source)
    except DeltaError as err:
        out.write(format_error(err, source, path) + "\n")
        out.write("(the file stopped with an error before its tests could run)\n")
        return -1
    except ExitSignal:
        pass
    if not interp.tests:
        out.write(f"No tests in {path}. Add one like:  test \"it works\" {{ assert_eq(1 + 1, 2) }}\n")
        return 0
    failures = 0
    for decl, env in interp.tests:
        ok, message = interp.run_test(decl, env)
        if ok:
            out.write(f"  {paint(GREEN, 'PASS')}  {decl.name}\n")
        else:
            failures += 1
            out.write(f"  {paint(RED, 'FAIL')}  {decl.name}\n        {message}\n")
    total = len(interp.tests)
    summary = f"{total} test{'s' if total != 1 else ''}, {total - failures} passed"
    if failures:
        summary += f", {failures} failed"
    out.write("\n" + paint(RED if failures else GREEN, summary) + "\n")
    return failures
