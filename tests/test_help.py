import unittest

from deltascript import Interpreter
from deltascript.help import DOCS, help_text
from deltascript.stdlib import GLOBALS, LIST_METHODS, MAP_METHODS, STRING_METHODS
from tests.helpers import DeltaTestCase, run


class TestHelpCoverage(unittest.TestCase):
    def test_every_builtin_is_documented(self):
        for name in GLOBALS:
            self.assertIn(name, DOCS, f"help() has no entry for {name}()")
        for name in ("args", "math"):
            self.assertIn(name, DOCS)

    def test_every_method_is_documented(self):
        for prefix, table in (("list", LIST_METHODS), ("string", STRING_METHODS), ("map", MAP_METHODS)):
            for name in table:
                self.assertIn(f"{prefix}.{name}", DOCS, f"help() has no entry for {prefix}.{name}()")

    def test_every_keyword_is_documented(self):
        from deltascript.lexer import KEYWORDS
        for kw in KEYWORDS:
            self.assertIn(kw, DOCS)

    def test_no_stale_entries(self):
        tables = {"list": LIST_METHODS, "string": STRING_METHODS, "map": MAP_METHODS}
        for key in DOCS:
            if "." in key:
                prefix, name = key.split(".", 1)
                self.assertIn(name, tables[prefix], f"help entry {key} has no matching method")


class TestHelpOutput(DeltaTestCase):
    def test_overview(self):
        self.assertIn("DeltaScript help", run("help()"))

    def test_topics(self):
        self.assertIn('"a,b".split(",")', run('help("split")'))
        self.assertIn("for i, x in list", run('help("for")'))
        self.assertIn("push", run('help("list")'))
        self.assertIn("upper", run('help("strings")'))
        self.assertIn("random_int", run('help("functions")'))
        self.assertIn("Operators", run('help("operators")'))

    def test_shared_method_name_shows_every_type(self):
        out = run('help("slice")')
        self.assertIn("list.slice", out)
        self.assertIn("string.slice", out)

    def test_values(self):
        self.assertIn("print(a, b, ...)", run("help(print)"))
        self.assertIn("list.push(x)", run("help([].push)"))
        self.assertIn("sort", run("help([1, 2])"))
        self.assertIn("keys", run("help({a: 1})"))
        self.assertIn("add(a, b)", run("fn add(a, b) => a + b\nhelp(add)"))
        self.assertIn("Maths module", run("help(math.sin)"))
        self.assertIn("This is a number", run("help(5)"))

    def test_unknown_topic_suggests(self):
        self.assertIn("Did you mean 'split'", run('help("splt")'))
        self.assertIn("No help for 'zzzzz'", run('help("zzzzz")'))

    def test_help_text_direct(self):
        self.assertEqual(help_text(), help_text(""))


if __name__ == "__main__":
    unittest.main()
