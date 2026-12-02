import unittest

from tests.helpers import DeltaTestCase


class TestBuiltins(DeltaTestCase):
    def test_print(self):
        self.assertPrints("print()", "\n")
        self.assertPrints('print("a", 1, nil, true, [1, "b"])', 'a 1 nil true [1, "b"]\n')

    def test_conversions(self):
        self.assertEvals('num("42") + num("0.5")', "42.5")
        self.assertEvals('int("7.9")', "7")
        self.assertEvals('str(12) + "!"', "12!")
        self.assertEvals('repr("q")', '"q"')
        self.assertEvals('bool(0)', "true")
        self.assertEvals('list("ab")', '["a", "b"]')
        self.assertEvals("list(0..3)", "[0, 1, 2]")
        self.assertRuntimeError('num("abc")', "cannot convert")

    def test_type(self):
        self.assertEvals('[type(1), type("s"), type(nil), type([]), type({}), type(print), type(0..1)]',
                         '["number", "string", "nil", "list", "map", "function", "range"]')

    def test_len(self):
        self.assertEvals('len("abc") + len([1]) + len({a: 1}) + len(0..10)', "15")
        self.assertRuntimeError("len(5)", "len() expects")

    def test_math(self):
        self.assertEvals("abs(-3)", "3")
        self.assertEvals("min(3, 1, 2)", "1")
        self.assertEvals("max([3, 9, 2])", "9")
        self.assertEvals("sum([1, 2, 3])", "6")
        self.assertEvals("floor(2.7) + ceil(2.1)", "5")
        self.assertEvals("sqrt(16)", "4")
        self.assertEvals("round(2.5)", "3")
        self.assertEvals("round(-2.5)", "-3")
        self.assertEvals("round(3.14159, 2)", "3.14")
        self.assertEvals("math.floor(math.pi)", "3")
        self.assertEvals("math.max(1, 2)", "2")
        self.assertRuntimeError("sqrt(-1)", "negative")

    def test_range(self):
        self.assertEvals("range(3)", "0..3")
        self.assertEvals("list(range(10, 0, -3))", "[10, 7, 4, 1]")
        self.assertRuntimeError("range(1, 2, 0)", "step cannot be zero")

    def test_arity_errors(self):
        self.assertRuntimeError("len()", "len() expects 1 argument but got 0")
        self.assertRuntimeError("range()", "range() expects 1 to 3 arguments")

    def test_builtins_are_constant(self):
        self.assertRuntimeError("print = 1", "cannot reassign constant 'print'")

    def test_shadow_builtin(self):
        self.assertPrints("fn f() { let print = 5\n return print }\nprint(f())", "5\n")

    def test_assert(self):
        self.assertRuntimeError("assert(1 == 2, 'math is broken')", "math is broken")
        self.assertPrints("assert(true)\nprint('ok')", "ok\n")


class TestListMethods(DeltaTestCase):
    def test_mutation(self):
        src = """
        let xs = [3, 1]
        xs.push(2)
        xs.insert(0, 9)
        let popped = xs.pop()
        let removed = xs.remove_at(0)
        xs.extend([5, 5])
        xs.remove(5)
        print(xs, popped, removed)
        """
        self.assertPrints(src, "[3, 1, 5] 2 9\n")

    def test_query(self):
        self.assertEvals("[1, 2, 3].contains(2)", "true")
        self.assertEvals("[1, 2, 3].index_of(3)", "2")
        self.assertEvals("[1, 2, 3].index_of(7)", "nil")
        self.assertEvals("[1, 2, 3].first() + [1, 2, 3].last()", "4")
        self.assertEvals("[].first()", "nil")
        self.assertEvals("[].is_empty()", "true")
        self.assertEvals("[1, 2, 3, 4].slice(1, 3)", "[2, 3]")
        self.assertEvals("[1, 2, 3, 4].slice(-2)", "[3, 4]")

    def test_non_mutating(self):
        self.assertPrints("let xs = [3, 1, 2]\nlet s = xs.sort()\nlet r = xs.reverse()\nprint(xs, s, r)",
                          "[3, 1, 2] [1, 2, 3] [2, 1, 3]\n")

    def test_sort_with_key(self):
        self.assertEvals('["ccc", "a", "bb"].sort(fn(s) => s.len())', '["a", "bb", "ccc"]')
        self.assertRuntimeError('[1, "a"].sort()', "cannot compare")

    def test_higher_order(self):
        self.assertEvals("[1, 2, 3].map(fn(x) => x * 10)", "[10, 20, 30]")
        self.assertEvals("[5, 6].map(fn(x, i) => i)", "[0, 1]")
        self.assertEvals("[1, 2, 3, 4].filter(fn(x) => x % 2 == 0)", "[2, 4]")
        self.assertEvals("[1, 2, 3].reduce(fn(a, b) => a + b)", "6")
        self.assertEvals("[1, 2, 3].reduce(fn(a, b) => a + b, 10)", "16")
        self.assertEvals("[1, 2, 3].find(fn(x) => x > 1)", "2")
        self.assertEvals("[1, 2, 3].any(fn(x) => x > 2)", "true")
        self.assertEvals("[1, 2, 3].all(fn(x) => x > 2)", "false")
        self.assertEvals('[1, 2, 3].map(str).join("-")', "1-2-3")
        self.assertPrints("[1, 2].each(fn(x) { print(x) })", "1\n2\n")
        self.assertRuntimeError("[].reduce(fn(a, b) => a)", "empty list")
        self.assertRuntimeError("[1].map(5)", "map() expects a function")

    def test_range_methods(self):
        self.assertEvals("(1..=4).map(fn(x) => x * x)", "[1, 4, 9, 16]")
        self.assertEvals("(0..10).filter(fn(x) => x % 3 == 0)", "[0, 3, 6, 9]")

    def test_method_chain_over_lines(self):
        src = "let r = [1, 2, 3]\n    .map(fn(x) => x + 1)\n    .sum()\nprint(r)"
        self.assertPrints(src, "9\n")

    def test_unknown_method(self):
        self.assertRuntimeError("[1].nope()", "list has no method or field 'nope'")


class TestStringMethods(DeltaTestCase):
    def test_basic(self):
        self.assertEvals('"Hi".upper() + "Hi".lower()', "HIhi")
        self.assertEvals('"  x  ".trim()', "x")
        self.assertEvals('"a,b,c".split(",")', '["a", "b", "c"]')
        self.assertEvals('"a  b\\tc".split()', '["a", "b", "c"]')
        self.assertEvals('"abc".split("")', '["a", "b", "c"]')
        self.assertEvals('"a\\nb".lines()', '["a", "b"]')
        self.assertEvals('"hello".contains("ell")', "true")
        self.assertEvals('"hello".starts_with("he") and "hello".ends_with("lo")', "true")
        self.assertEvals('"hello".index_of("l")', "2")
        self.assertEvals('"hello".index_of("z")', "nil")
        self.assertEvals('"hello".replace("l", "L")', "heLLo")
        self.assertEvals('"hello".slice(1, 3)', "el")
        self.assertEvals('"ab".repeat(2)', "abab")
        self.assertEvals('"abc".reverse()', "cba")
        self.assertEvals('"7".pad_left(3, "0")', "007")
        self.assertEvals('"hi".pad_right(4) + "|"', "hi  |")
        self.assertEvals('"hey"[1]', "e")
        self.assertEvals('"hey".len()', "3")

    def test_strings_immutable(self):
        self.assertRuntimeError('let s = "abc"\ns[0] = "x"', "cannot be changed")


class TestMapMethods(DeltaTestCase):
    def test_methods(self):
        src = """
        let m = {a: 1, b: 2}
        print(m.keys(), m.values(), m.items())
        print(m.has("a"), m.has("z"), m.get("z", 0), m.len())
        print(m.remove("a"), m)
        print(m.merge({c: 3}), m)
        """
        self.assertPrints(src, '["a", "b"] [1, 2] [["a", 1], ["b", 2]]\n'
                               'true false 0 2\n'
                               '1 { b: 2 }\n'
                               '{ b: 2, c: 3 } { b: 2 }\n')


if __name__ == "__main__":
    unittest.main()
