import io
import unittest

from deltascript import Interpreter

from deltascript.help import DOCS, help_text
from deltascript.stdlib import GLOBALS, LIST_METHODS, MAP_METHODS, SET_METHODS, STRING_METHODS
from tests.helpers import DeltaTestCase, run


class TestHelpCoverage(unittest.TestCase):
    def test_every_builtin_is_documented(self):
        for name in GLOBALS:
            self.assertIn(name, DOCS, f"help() has no entry for {name}()")
        for name in ("args", "math"):
            self.assertIn(name, DOCS)

    def test_every_method_is_documented(self):
        for prefix, table in (("list", LIST_METHODS), ("string", STRING_METHODS), ("map", MAP_METHODS),
                              ("set", SET_METHODS)):
            for name in table:
                self.assertIn(f"{prefix}.{name}", DOCS, f"help() has no entry for {prefix}.{name}()")

    def test_every_keyword_is_documented(self):
        from deltascript.lexer import KEYWORDS
        for kw in KEYWORDS:
            self.assertIn(kw, DOCS)

    def test_every_module_function_is_documented(self):
        from deltascript import Interpreter
        from deltascript.help import MODULE_DOCS
        interp = Interpreter(out=io.StringIO())
        for mod in ("json", "file", "folder", "http"):
            for name in interp.builtins.vars[mod]:
                self.assertIn(f"{mod}.{name}", MODULE_DOCS)
        for key in MODULE_DOCS:
            mod, name = key.split(".", 1)
            self.assertIn(name, interp.builtins.vars[mod], f"stale help entry {key}")

    def test_no_stale_entries(self):
        tables = {"list": LIST_METHODS, "string": STRING_METHODS, "map": MAP_METHODS, "set": SET_METHODS}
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


class TestExplain(unittest.TestCase):
    def test_every_word_has_an_example(self):
        from deltascript.help import EXAMPLES, OPERATOR_DOCS
        for key in list(DOCS) + list(OPERATOR_DOCS):
            self.assertIn(key, EXAMPLES, f"explain has no example for {key}")
        for key in EXAMPLES:
            from deltascript.help import MODULE_DOCS
            self.assertTrue(key in DOCS or key in OPERATOR_DOCS or key in MODULE_DOCS, f"stale example {key}")

    def test_examples_run_without_errors(self):
        from deltascript.help import EXAMPLES, NO_RUN, run_example
        for key, code in EXAMPLES.items():
            if key in NO_RUN:
                continue
            with self.subTest(key=key):
                lines = run_example(code)
                self.assertTrue(lines, f"example for {key} produced nothing")
                self.assertFalse(lines[0].startswith("error:"), f"{key}: {lines}")

    def test_examples_parse(self):
        from deltascript import parse
        from deltascript.help import EXAMPLES
        for key, code in EXAMPLES.items():
            with self.subTest(key=key):
                parse(code)

    def test_explain_output(self):
        from deltascript.help import explain_text
        out = explain_text("split")
        self.assertIn("string method", out)
        self.assertIn('["a", "b", "c"]', out)
        self.assertIn("list method", explain_text("slice"))
        self.assertIn("string method", explain_text("slice"))
        self.assertIn("[1, 2, 3]", explain_text(".."))
        self.assertIn("keyword", explain_text("for"))
        self.assertIn("keyword", explain_text("&&"))
        self.assertIn("Did you mean 'split'", explain_text("splt"))
        self.assertIn("usage", explain_text(""))
        self.assertNotIn("Result", explain_text("input"))   # not run: it would wait for typing

    def test_explain_user_things(self):
        from deltascript.help import explain_text
        interp = Interpreter(out=io.StringIO())
        interp.run("let scores = [1, 2]\nfn greet(name) => name")
        self.assertIn("your variable", explain_text("scores", interp))
        self.assertIn("[1, 2]", explain_text("scores", interp))
        self.assertIn("greet(name)", explain_text("greet", interp))
        self.assertIn("your command", explain_text("hi", interp, {"hi": "print(1)"}))
        # A built-in isn't reported as "your variable"
        self.assertIn("built-in function", explain_text("print", interp))


if __name__ == "__main__":
    unittest.main()
