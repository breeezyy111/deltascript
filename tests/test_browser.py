"""Checks for the browser version that can run without a browser."""

import io
import pathlib
import unittest

from deltascript import browser, diagnostics
from deltascript.commands import CommandError, Shell

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestBrowserPieces(unittest.TestCase):
    def test_unavailable_names_are_real_commands(self):
        for name in browser.BROWSER_UNAVAILABLE:
            self.assertIn(name, diagnostics.DIAGNOSTICS)

    def test_unavailable_commands_explain_themselves(self):
        saved = dict(diagnostics.UNAVAILABLE)
        try:
            diagnostics.UNAVAILABLE.update(browser.BROWSER_UNAVAILABLE)
            shell = Shell(out=io.StringIO(), system=browser.BrowserSystem())
            with self.assertRaisesRegex(CommandError, "isn't available here"):
                shell.run("mem")
            with self.assertRaisesRegex(CommandError, "can't put your computer to sleep"):
                shell.run("sleep")
            with self.assertRaisesRegex(CommandError, "can't close their own tab"):
                shell.run("term")
            listing = diagnostics.run_diagnostic("diag", [])
            self.assertIn("(not available here)", listing)
            report = diagnostics.run_diagnostic("diag", ["all"])
            self.assertNotIn("== Memory ==", report)
            self.assertIn("DeltaScript self-test", report)
        finally:
            diagnostics.UNAVAILABLE.clear()
            diagnostics.UNAVAILABLE.update(saved)

    def test_writer(self):
        got = []
        w = browser.JSWriter(got.append)
        print("hi", file=w)
        self.assertEqual("".join(got), "hi\n")


class TestWebBuild(unittest.TestCase):
    def test_built_page_is_up_to_date(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("web_build", ROOT / "web" / "build.py")
        build = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(build)
        built = (ROOT / "web" / "deltascript.html").read_text(encoding="utf-8")
        original = built
        try:
            build.build()
            fresh = (ROOT / "web" / "deltascript.html").read_text(encoding="utf-8")
        finally:
            (ROOT / "web" / "deltascript.html").write_text(original, encoding="utf-8")
        self.assertEqual(original, fresh, "web/deltascript.html is stale: run  python web/build.py")
        for name in ("interpreter.py", "browser.py", "commands.py"):
            self.assertIn(f'"{name}"', fresh)
        self.assertNotIn("</script>\\n", fresh.split("DS_FILES = ")[1].split(";\n")[0])


if __name__ == "__main__":
    unittest.main()
