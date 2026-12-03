import unittest

from tests.helpers import DeltaTestCase


class TestLiteralsAndOperators(DeltaTestCase):
    def test_numbers(self):
        self.assertEvals("1 + 2 * 3", "7")
        self.assertEvals("(1 + 2) * 3", "9")
        self.assertEvals("7 / 2", "3.5")
        self.assertEvals("6 / 2", "3")
        self.assertEvals("7 % 3", "1")
        self.assertEvals("2 ** 3 ** 2", "512")
        self.assertEvals("-2 ** 2", "-4")
        self.assertEvals("1_000_000", "1000000")
        self.assertEvals("1.5e3", "1500")
        self.assertEvals("0.1 + 0.2", "0.30000000000000004")

    def test_strings(self):
        self.assertEvals('"a" + "b"', "ab")
        self.assertEvals('"ab" * 3', "ababab")
        self.assertEvals("'single {no} interp'", "single {no} interp")
        self.assertEvals('"tab\\tnew\\\\"', "tab\tnew\\")
        self.assertEvals('"literal \\{brace}"', "literal {brace}")

    def test_interpolation(self):
        self.assertPrints('let x = 4\nprint("x={x}, x*2={x * 2}")', "x=4, x*2=8\n")
        self.assertPrints('let m = {k: "v"}\nprint("{m["k"]}!")', "v!\n")
        self.assertPrints('print("{[1, "a"]}")', '[1, "a"]\n')

    def test_comparison_and_equality(self):
        self.assertEvals("1 < 2", "true")
        self.assertEvals('"a" < "b"', "true")
        self.assertEvals("1 == 1.0", "true")
        self.assertEvals("[1, [2]] == [1, [2]]", "true")
        self.assertEvals("{a: 1} == {a: 1}", "true")
        self.assertEvals("1 == true", "false")
        self.assertEvals('1 == "1"', "false")
        self.assertEvals("nil == nil", "true")

    def test_logic_and_truthiness(self):
        self.assertEvals("nil or 5", "5")
        self.assertEvals("0 or 5", "0")
        self.assertEvals('"" and "yes"', "yes")
        self.assertEvals("false and crash()", "false")
        self.assertEvals("not true", "false")
        self.assertEvals("not 1 == 2", "true")
        self.assertEvals("!false", "true")
        self.assertEvals("true && false || true", "true")

    def test_ternary(self):
        self.assertEvals('1 > 2 ? "a" : "b"', "b")
        self.assertEvals('false ? 1 : true ? 2 : 3', "2")

    def test_in(self):
        self.assertEvals("2 in [1, 2, 3]", "true")
        self.assertEvals('"ell" in "hello"', "true")
        self.assertEvals('"k" in {k: 1}', "true")
        self.assertEvals("5 in 0..5", "false")
        self.assertEvals("5 in 0..=5", "true")

    def test_list_repetition(self):
        self.assertEvals("[0] * 3", "[0, 0, 0]")


class TestVariables(DeltaTestCase):
    def test_let_and_assign(self):
        self.assertPrints("let x = 1\nx = x + 1\nx += 10\nprint(x)", "12\n")

    def test_let_without_value(self):
        self.assertPrints("let x\nprint(x)", "nil\n")

    def test_block_scope(self):
        self.assertPrints("let x = 1\n{ let x = 2\n print(x) }\nprint(x)", "2\n1\n")

    def test_assign_outer(self):
        self.assertPrints("let x = 1\n{ x = 2 }\nprint(x)", "2\n")

    def test_const(self):
        self.assertRuntimeError("const x = 1\nx = 2", "cannot reassign constant 'x'", line=2)

    def test_undefined(self):
        self.assertRuntimeError("print(y)", "undefined variable 'y'")
        self.assertRuntimeError("y = 1", "declare it first")

    def test_semicolons(self):
        self.assertPrints("let a = 1; let b = 2; print(a + b)", "3\n")


class TestControlFlow(DeltaTestCase):
    def test_if_else_chain(self):
        src = """
        fn grade(n) {
            if n >= 90 { return "A" } else if n >= 80 { return "B" } else { return "C" }
        }
        print(grade(95), grade(85), grade(10))
        """
        self.assertPrints(src, "A B C\n")

    def test_else_on_new_line(self):
        self.assertPrints("if false {\n print(1)\n}\nelse {\n print(2)\n}", "2\n")

    def test_while_break_continue(self):
        src = """
        let i = 0
        let seen = []
        while true {
            i += 1
            if i % 2 == 0 { continue }
            if i > 7 { break }
            seen.push(i)
        }
        print(seen)
        """
        self.assertPrints(src, "[1, 3, 5, 7]\n")

    def test_for_loops(self):
        self.assertPrints("for x in [1, 2] { print(x) }", "1\n2\n")
        self.assertPrints("for i, x in ['a', 'b'] { print(i, x) }", "0 a\n1 b\n")
        self.assertPrints("for c in 'hi' { print(c) }", "h\ni\n")
        self.assertPrints("for k, v in {a: 1, b: 2} { print(k, v) }", "a 1\nb 2\n")
        self.assertPrints("for k in {a: 1} { print(k) }", "a\n")
        self.assertPrints("for i in 0..3 { print(i) }", "0\n1\n2\n")

    def test_break_outside_loop(self):
        self.assertSyntaxError("break", "outside of a loop")
        self.assertSyntaxError("while true { fn f() { break } }", "outside of a loop")

    def test_return_outside_function(self):
        self.assertSyntaxError("return 1", "outside of a function")


class TestFunctions(DeltaTestCase):
    def test_named_and_recursive(self):
        self.assertPrints("fn fact(n) { if n <= 1 { return 1 }\n return n * fact(n - 1) }\nprint(fact(10))",
                          "3628800\n")

    def test_arrow(self):
        self.assertPrints("let add = fn(a, b) => a + b\nprint(add(2, 3))", "5\n")
        self.assertPrints("fn sq(x) => x * x\nprint(sq(7))", "49\n")

    def test_implicit_nil_return(self):
        self.assertPrints("fn f() { }\nprint(f())", "nil\n")
        self.assertPrints("fn f() { return }\nprint(f())", "nil\n")

    def test_closures(self):
        src = """
        fn counter() {
            let n = 0
            return fn() { n += 1
                return n }
        }
        let a = counter()
        let b = counter()
        a(); a()
        print(a(), b())
        """
        self.assertPrints(src, "3 1\n")

    def test_loop_closures_capture_each_iteration(self):
        src = """
        let fns = []
        for i in 0..3 { fns.push(fn() => i) }
        print(fns.map(fn(f) => f()))
        """
        self.assertPrints(src, "[0, 1, 2]\n")

    def test_wrong_arg_count(self):
        self.assertRuntimeError("fn f(a) {}\nf(1, 2)", "f() expects 1 argument but got 2", line=2)

    def test_function_names_in_output(self):
        self.assertEvals("fn(x) => x", "<fn>")
        self.assertPrints("let double = fn(x) => x * 2\nprint(double)", "<fn double>\n")
        self.assertEvals("len", "<builtin len>")

    def test_deep_recursion(self):
        src = "fn count(n) { if n == 0 { return 0 }\n return 1 + count(n - 1) }\nprint(count(5000))"
        self.assertPrints(src, "5000\n")

    def test_stack_overflow(self):
        self.assertRuntimeError("fn f() { return f() }\nf()", "stack overflow")


class TestCollections(DeltaTestCase):
    def test_list_index_and_assign(self):
        self.assertPrints("let xs = [1, 2, 3]\nxs[0] = 10\nxs[-1] += 1\nprint(xs, xs[1])", "[10, 2, 4] 2\n")

    def test_index_errors(self):
        self.assertRuntimeError("[1][5]", "index 5 out of range for list of length 1")
        self.assertRuntimeError("[1][0.5]", "must be a whole number")
        self.assertRuntimeError("5[0]", "cannot index into a number")

    def test_maps(self):
        src = """
        let m = {name: "Ada", "with space": 1, [1 + 1]: "two"}
        m.age = 36
        m["age"] += 1
        print(m.name, m["with space"], m[2], m.age, m.nope)
        """
        self.assertPrints(src, "Ada 1 two 37 nil\n")

    def test_map_printing(self):
        self.assertEvals('{a: 1, "b c": [true, nil]}', '{ a: 1, "b c": [true, nil] }')
        self.assertEvals("{}", "{}")

    def test_map_fields_shadow_methods(self):
        self.assertPrints("let m = {len: 99}\nprint(m.len)", "99\n")

    def test_bad_map_key(self):
        self.assertRuntimeError("let m = {}\nm[[1]] = 2", "map keys must be")

    def test_trailing_commas_and_multiline(self):
        src = """
        let xs = [
            1,
            2,
        ]
        let m = {
            a: 1,
            b: 2,
        }
        print(xs, m)
        """
        self.assertPrints(src, "[1, 2] { a: 1, b: 2 }\n")

    def test_self_referencing_list(self):
        self.assertPrints("let xs = [1]\nxs.push(xs)\nprint(xs)", "[1, [...]]\n")


class TestErrors(DeltaTestCase):
    def test_throw_catch_value(self):
        self.assertPrints("try { throw {code: 7} } catch e { print(e.code) }", "7\n")

    def test_catch_runtime_error(self):
        self.assertPrints("try { 1 / 0 } catch e { print(e) }", "division by zero\n")

    def test_catch_without_name(self):
        self.assertPrints("try { throw 1 } catch { print('handled') }", "handled\n")

    def test_throw_through_functions(self):
        src = """
        fn inner() { throw "deep" }
        fn outer() { inner() }
        try { outer() } catch e { print("got {e}") }
        """
        self.assertPrints(src, "got deep\n")

    def test_uncaught_throw(self):
        self.assertRuntimeError("let x = 1\nthrow \"boom\"", "uncaught exception: boom", line=2)

    def test_type_errors(self):
        self.assertRuntimeError('1 + "a"', "cannot add number and string")
        self.assertRuntimeError("-\"a\"", "cannot negate a string")
        self.assertRuntimeError("1 < \"a\"", "cannot compare number and string")
        self.assertRuntimeError("nil()", "cannot call a nil")

    def test_error_lines(self):
        self.assertRuntimeError("let a = 1\nlet b = 2\nprint(a + nil)", "cannot use", line=3)

    def test_syntax_errors(self):
        self.assertSyntaxError("let x = 1 2", "expected a newline or ';'", line=1)
        self.assertSyntaxError("let = 1", "expected a variable name")
        self.assertSyntaxError("print(1", "')'")
        self.assertSyntaxError('"open', "unterminated string")
        self.assertSyntaxError("1 = 2", "can only assign")
        self.assertSyntaxError("if x { ", "expected '}'")
        self.assertSyntaxError("let x = @", "unexpected character '@'")
        self.assertSyntaxError('"{}"', "empty")

    def test_newline_ends_expression(self):
        # Without the newline rule this would parse as `5 - 1`.
        self.assertPrints("let x = 5\n-1\nprint(x)", "5\n")


class TestComments(DeltaTestCase):
    def test_comments(self):
        src = "// line\nlet x = 1 // trailing\n/* block\n comment */ print(x)\n#!not a shebang here"
        self.assertSyntaxError(src, "unexpected character '#'")
        self.assertPrints("#!/usr/bin/env delta\n// hi\n/* a */ print(1)", "1\n")


class TestTickHook(unittest.TestCase):
    def test_hook_runs_and_can_interrupt(self):
        import io
        from deltascript import Interpreter
        calls = []

        def hook():
            calls.append(1)
            if len(calls) == 3:
                raise KeyboardInterrupt

        try:
            Interpreter.tick_hook = staticmethod(hook)
            with self.assertRaises(KeyboardInterrupt):
                Interpreter(out=io.StringIO()).run("while true { }")
            self.assertEqual(len(calls), 3)
        finally:
            Interpreter.tick_hook = None


if __name__ == "__main__":
    unittest.main()
