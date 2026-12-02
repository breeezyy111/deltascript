import io
import unittest

from deltascript import DeltaRuntimeError, DeltaSyntaxError, Interpreter


def run(source):
    """Run source and return everything it printed."""
    out = io.StringIO()
    Interpreter(out=out).run(source)
    return out.getvalue()


class DeltaTestCase(unittest.TestCase):
    def assertPrints(self, source, expected):
        self.assertEqual(run(source), expected)

    def assertEvals(self, expr, expected):
        """Check what `print(expr)` outputs."""
        self.assertEqual(run(f"print({expr})"), expected + "\n")

    def assertRuntimeError(self, source, fragment, line=None):
        with self.assertRaises(DeltaRuntimeError) as ctx:
            run(source)
        self.assertIn(fragment, ctx.exception.message)
        if line is not None:
            self.assertEqual(ctx.exception.line, line)

    def assertSyntaxError(self, source, fragment, line=None):
        with self.assertRaises(DeltaSyntaxError) as ctx:
            run(source)
        self.assertIn(fragment, ctx.exception.message)
        if line is not None:
            self.assertEqual(ctx.exception.line, line)
