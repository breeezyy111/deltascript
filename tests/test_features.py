"""Tests for match, struct, enum, defer, import, test blocks, sets, json, file/folder and http."""

import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from deltascript import Interpreter, stdlib
from deltascript.testing import run_tests
from tests.helpers import DeltaTestCase, run

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestParameters(DeltaTestCase):
    def test_defaults(self):
        self.assertPrints('fn hi(name, greeting = "Hi") => "{greeting}, {name}"\nprint(hi("A"), hi("B", "Yo"))',
                          "Hi, A Yo, B\n")

    def test_default_uses_earlier_param(self):
        self.assertPrints("fn box(w, h = w) => w * h\nprint(box(3), box(3, 2))", "9 6\n")

    def test_rest(self):
        self.assertPrints("fn total(first, ...more) => first + more.sum()\nprint(total(1), total(1, 2, 3))", "1 6\n")

    def test_arity_messages(self):
        self.assertRuntimeError("fn f(a, b = 1) {}\nf()", "f() expects 1 to 2 arguments but got 0")
        self.assertRuntimeError("fn f(a, ...r) {}\nf()", "f() expects at least 1 argument but got 0")

    def test_syntax_rules(self):
        self.assertSyntaxError("fn f(a = 1, b) {}", "needs a default value")
        self.assertSyntaxError("fn f(...r, a) {}", "must be the last")

    def test_callbacks_with_rest(self):
        self.assertEvals("[1, 2].map(fn(...all) => all.len())", "[2, 2]")


class TestMatch(DeltaTestCase):
    def test_values_ranges_alternatives(self):
        src = ('fn f(x) => match x {\n  100 => "top"\n  90..100 => "high"\n  1 | 2 | 3 => "low"\n'
               '  "a" => "letter"\n  _ => "other"\n}\nprint(f(100), f(95), f(2), f("a"), f(50), f(nil))')
        self.assertPrints(src, "top high low letter other other\n")

    def test_without_subject(self):
        self.assertPrints('let n = 7\nprint(match { n > 10 => "big", n > 5 => "mid", _ => "small" })', "mid\n")

    def test_no_match_gives_nil(self):
        self.assertEvals("match 5 { 1 => 2 }", "nil")

    def test_block_arms(self):
        self.assertPrints('match 2 {\n  2 => {\n    print("two")\n    print("!")\n  }\n  _ => print("no")\n}', "two\n!\n")

    def test_enum_and_set_patterns(self):
        src = 'enum C { red, green }\nlet c = C.green\nprint(match c { C.red => 1, C.green => 2 })\nprint(match "x" { set(["x", "y"]) => "in", _ => "out" })'
        self.assertPrints(src, "2\nin\n")

    def test_strings_dont_match_ranges(self):
        self.assertEvals('match "a" { 0..10 => 1, _ => 2 }', "2")


class TestStructs(DeltaTestCase):
    SRC = ("struct Player {\n  name\n  health = 100\n  fn heal(n) { self.health += n }\n"
           "  fn alive() => self.health > 0\n}\n")

    def test_create_and_use(self):
        self.assertPrints(self.SRC + 'let p = Player("Max")\np.health -= 120\nprint(p.alive())\np.heal(50)\nprint(p, p.alive())',
                          'false\nPlayer { name: "Max", health: 30 } true\n')

    def test_type_and_equality(self):
        self.assertPrints(self.SRC + 'print(type(Player("a")), type(Player), Player("a") == Player("a"), Player("a") == Player("b"))',
                          "Player struct true false\n")

    def test_errors(self):
        self.assertRuntimeError(self.SRC + "Player()", "needs a value for 'name'")
        self.assertRuntimeError(self.SRC + 'Player("a", 1, 2)', "takes at most 2 values")
        self.assertRuntimeError(self.SRC + 'let p = Player("a")\np.helth = 1', "has no field 'helth'")
        self.assertRuntimeError(self.SRC + 'Player("a").fly()', "has no field or method 'fly'")
        self.assertRuntimeError(self.SRC + "Player.name", "use Player(...)")
        self.assertSyntaxError("struct A { x\n x }", "already has a field")
        self.assertSyntaxError("struct A { x\n fn x() => 1 }", "both a field and a method")

    def test_methods_as_values(self):
        self.assertPrints(self.SRC + 'let p = Player("a", 1)\nlet f = p.alive\nprint(f(), [p].map(fn(x) => x.name))', 'true ["a"]\n')

    def test_defaults_evaluated_each_time(self):
        self.assertPrints("struct Bag { items = [] }\nlet a = Bag()\nlet b = Bag()\na.items.push(1)\nprint(b.items)", "[]\n")


class TestEnums(DeltaTestCase):
    def test_basics(self):
        src = ("enum Dir { north, south, east }\nlet d = Dir.south\n"
               "print(d, d.name, d.index, type(d), d == Dir.south, d == Dir.north)\n"
               "print(Dir.values())\nfor x in Dir { print(x.name) }\nlet m = {}\nm[Dir.east] = 1\nprint(m[Dir.east])")
        self.assertPrints(src, "Dir.south south 1 Dir true false\n[Dir.north, Dir.south, Dir.east]\nnorth\nsouth\neast\n1\n")

    def test_errors(self):
        self.assertRuntimeError("enum D { a }\nD.b", "has no member 'b'")
        self.assertSyntaxError("enum D { a, a }", "already has a member")
        self.assertSyntaxError("enum D { }", "at least one member")


class TestDefer(DeltaTestCase):
    def test_order_and_errors(self):
        src = ('fn work() {\n  defer print("one")\n  defer { print("two") }\n  print("body")\n  throw "boom"\n}\n'
               'try { work() } catch e { print("caught", e) }')
        self.assertPrints(src, "body\ntwo\none\ncaught boom\n")

    def test_runs_after_return_value_computed(self):
        src = "let log = []\nfn f() {\n  defer log.push(\"deferred\")\n  log.push(\"body\")\n  return log.len()\n}\nprint(f(), log)"
        self.assertPrints(src, '1 ["body", "deferred"]\n')

    def test_top_level_defer_runs_at_end(self):
        self.assertPrints('defer print("last")\nprint("first")', "first\nlast\n")


class TestSets(DeltaTestCase):
    def test_sets(self):
        src = ('let s = set([3, 1, 3, 2])\ns.add(4)\nprint(s, s.len(), 2 in s, 9 in s, s.remove(3), s.remove(3))\n'
               'print(s.union([9]), s.intersection([1, 4, 7]), s.difference([1]), s == set([1, 2, 4]))\n'
               'for x in set("aab") { print(x) }\nprint(type(s), set(), list(s), len(s))')
        # print() works out all its values first, so s already lost 3 when it's shown
        self.assertPrints(src, "set(1, 2, 4) 4 true false true false\n"
                               "set(1, 2, 4, 9) set(1, 4) set(2, 4) true\na\nb\nset set() [1, 2, 4] 3\n")

    def test_unhashable(self):
        self.assertRuntimeError("set([[1]])", "set items must be")


class TestJson(DeltaTestCase):
    def test_round_trip(self):
        src = ('let data = {name: "Ada", tags: ["a", "b"], n: 1.5, ok: true, none: nil}\n'
               'let text = json.stringify(data)\nprint(text)\nprint(json.parse(text) == data)')
        self.assertPrints(src, '{"name": "Ada", "tags": ["a", "b"], "n": 1.5, "ok": true, "none": null}\ntrue\n')

    def test_structs_sets_enums(self):
        src = 'struct P { x, y }\nenum E { a }\nprint(json.stringify({p: P(1, 2), s: set([1]), e: E.a, k: {[1]: 2}}))'
        self.assertPrints(src, '{"p": {"x": 1, "y": 2}, "s": [1], "e": "a", "k": {"1": 2}}\n')

    def test_errors(self):
        self.assertRuntimeError("json.parse('{bad')", "json.parse(): Expecting property name")
        self.assertRuntimeError("json.stringify(print)", "json can't store a function")
        self.assertRuntimeError("json.stringify(1 / 0.0)", "")


class TestFilesAndFolders(DeltaTestCase):
    def test_file_and_folder_module(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            os.chdir(tmp)
            try:
                src = """
folder.create("a/b")
file.write("a/b/n.txt", "one")
file.append("a/b/n.txt", "\\ntwo")
print(file.read("a/b/n.txt").len(), file.lines("a/b/n.txt"), file.size("a/b/n.txt"))
print(file.exists("a/b/n.txt"), file.exists("nope"), folder.exists("a"), folder.list("a"))
file.copy("a/b/n.txt", "copy.txt")
file.move("copy.txt", "moved.txt")
print(folder.list())
try { folder.delete("a") } catch e { print("refused") }
folder.delete("a", true)
file.delete("moved.txt")
print(folder.list(), folder.current().len() > 0)
try { file.read("missing.txt") } catch e { print(e) }
"""
                self.assertPrints(src, '7 ["one", "two"] 7\ntrue false true ["b"]\n["a", "moved.txt"]\n'
                                       "refused\n[] true\ncan't read 'missing.txt': No such file or directory\n")
            finally:
                os.chdir(old)


class TestHttp(DeltaTestCase):
    def test_get_and_post_with_fake_backend(self):
        calls = []

        def fake(method, url, body, headers):
            calls.append((method, url, body, headers))
            return 200, '{"hello": "world"}', {"content-type": "application/json"}

        with mock.patch.object(stdlib, "http_backend", fake):
            out = run('let r = http.get("https://api.example.com/x")\nprint(r.status, r.ok, r.json().hello)\n'
                      'http.post("https://api.example.com/y", {a: 1})')
        self.assertEqual(out, "200 true world\n")
        self.assertEqual(calls[1][0], "POST")
        self.assertEqual(json.loads(calls[1][2]), {"a": 1})
        self.assertEqual(calls[1][3]["Content-Type"], "application/json")

    def test_bad_url(self):
        self.assertRuntimeError('http.get("ftp://x")', "must start with http")


class TestImport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def write(self, name, text):
        path = os.path.join(self.tmp.name, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        return path

    def run_file(self, path):
        out = io.StringIO()
        with open(path) as f:
            Interpreter(out=out, base_dir=os.path.dirname(path)).run(f.read())
        return out.getvalue()

    def test_import_and_alias(self):
        self.write("lib/shapes.ds", 'print("loading")\nlet _hidden = 1\nfn area(r) => r * r\nstruct Pt { x }')
        self.write("lib/helper.ds", 'import "shapes.ds"\nfn twice(r) => shapes.area(r) * 2')
        main = self.write("main.ds", 'import "lib/shapes.ds"\nimport "lib/shapes" as s\nimport "lib/helper.ds"\n'
                                     'print(shapes.area(3), s.Pt(1).x, helper.twice(2), shapes._hidden)')
        self.assertEqual(self.run_file(main), "loading\n9 1 8 nil\n")    # loaded once

    def test_missing_and_errors(self):
        main = self.write("m.ds", 'import "nope.ds"')
        with self.assertRaisesRegex(Exception, "can't find"):
            self.run_file(main)
        self.write("bad.ds", "let x = 1\nprint(x + nil)")
        main = self.write("m2.ds", 'import "bad.ds"')
        with self.assertRaisesRegex(Exception, "in bad.ds line 2: cannot use"):
            self.run_file(main)
        with self.assertRaisesRegex(Exception, "add one"):
            Interpreter(out=io.StringIO()).run('import "my-lib.ds"')

    def test_cycle(self):
        self.write("a.ds", 'import "b.ds"')
        self.write("b.ds", 'import "a.ds"')
        result = subprocess.run([sys.executable, "-m", "deltascript", os.path.join(self.tmp.name, "a.ds")],
                                cwd=ROOT, capture_output=True, text=True)
        self.assertIn("circular import: a.ds -> b.ds -> a.ds", result.stderr)


class TestTestBlocks(unittest.TestCase):
    def test_runner(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "t.ds")
            with open(path, "w") as f:
                f.write('fn add(a, b) => a + b\nprint("setup")\n'
                        'test "works" { assert_eq(add(1, 2), 3) }\n'
                        'test "fails" { assert_eq(add(1, 1), 3, "1+1") }\n'
                        'test "throws" { throw "nope" }\n'
                        'test "early return" { return\n assert(false) }\n')
            out = io.StringIO()
            self.assertEqual(run_tests(path, out, color=False), 2)
            text = out.getvalue()
            self.assertIn("PASS  works", text)
            self.assertIn("FAIL  fails\n        1+1: expected 3, got 2", text)
            self.assertIn("uncaught exception: nope", text)
            self.assertIn("PASS  early return", text)
            self.assertIn("4 tests, 2 passed, 2 failed", text)
            cli = subprocess.run([sys.executable, "-m", "deltascript", "test", path],
                                 cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(cli.returncode, 1)

    def test_skipped_in_normal_runs_and_run_at_prompt(self):
        self.assertEqual(run('test "x" { print("ran") }\nprint("done")'), "done\n")
        out = io.StringIO()
        Interpreter(out=out).run_repl('test "x" { assert(true) }')
        self.assertIn("PASS", out.getvalue())

    def test_test_is_still_a_variable_name(self):
        self.assertEqual(run("let test = 5\nprint(test)"), "5\n")

    def test_prompt_command_vs_code(self):
        from deltascript.commands import Shell
        shell = Shell(out=io.StringIO())
        self.assertTrue(shell.is_command("test calc.ds"))
        self.assertFalse(shell.is_command('test "adds" { assert(true) }'))


class TestSpreadAndNilDefault(DeltaTestCase):
    def test_spread(self):
        self.assertPrints("fn f(a, b, c) => a + b + c\nlet xs = [1, 2]\nprint(f(...xs, 3), [0, ...xs, ...1..3])",
                          "6 [0, 1, 2, 1, 2]\n")
        self.assertRuntimeError("print(...5)", "can only spread")

    def test_nil_default(self):
        self.assertEvals('nil ?? "x"', "x")
        self.assertEvals("false ?? 1", "false")
        self.assertEvals("0 ?? 1", "0")
        self.assertEvals("nil ?? nil ?? 3", "3")
        self.assertEvals('{a: 1}.b ?? "missing"', "missing")


if __name__ == "__main__":
    unittest.main()
