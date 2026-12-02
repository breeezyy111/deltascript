import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EXAMPLES = os.path.join(ROOT, "examples")


def delta(*args, stdin=None, home=None):
    env = dict(os.environ)
    env["DELTASCRIPT_HOME"] = home or os.path.join(ROOT, "build", "test-home")
    return subprocess.run(
        [sys.executable, "-m", "deltascript", *args],
        cwd=ROOT, capture_output=True, text=True, input=stdin, timeout=60, env=env,
    )


class TestCLI(unittest.TestCase):
    def test_examples_run_cleanly(self):
        for name in sorted(os.listdir(EXAMPLES)):
            if name.endswith(".ds"):
                with self.subTest(example=name):
                    result = delta(os.path.join("examples", name))
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stderr, "")

    def test_eval_flag_and_args(self):
        result = delta("-e", "print(args)", "one", "two")
        self.assertEqual(result.stdout, '["one", "two"]\n')

    def test_error_output(self):
        result = delta("-e", "let x = 1\nprint(x + nil)")
        self.assertEqual(result.returncode, 1)
        self.assertIn("runtime error: cannot use '+' on number and nil", result.stderr)
        self.assertIn("<-e>:2", result.stderr)
        self.assertIn("print(x + nil)", result.stderr)

    def test_exit_code(self):
        self.assertEqual(delta("-e", "exit(3)").returncode, 3)

    def test_missing_file(self):
        result = delta("no_such_file.ds")
        self.assertEqual(result.returncode, 2)
        self.assertIn("cannot open", result.stderr)

    def test_repl(self):
        session = "let a = 6\na * 7\nfn f(x) {\n  return x + 1\n}\nf(1)\nnil\nbad +\nprint('still alive')\n"
        result = delta(stdin=session)
        self.assertEqual(result.returncode, 0)
        self.assertIn("42", result.stdout)
        self.assertIn("2", result.stdout)
        self.assertIn("syntax error", result.stdout)
        self.assertIn("still alive", result.stdout)


class TestShellCommandHint(unittest.TestCase):
    def test_hint(self):
        result = delta(stdin="py -m deltascript --help\nlet py = 2\npy * 3\n")
        self.assertIn("looks like a terminal command", result.stdout)
        self.assertIn("6", result.stdout)
        self.assertNotIn("syntax error", result.stdout)

    def test_multiline_define_in_repl(self):
        import tempfile
        with tempfile.TemporaryDirectory() as home:
            session = "define twice {\n  print(args[0])\n  print(args[0])\n}\ntwice yo\n"
            result = delta(stdin=session, home=home)
            self.assertIn("yo\nyo", result.stdout)
            result = delta(stdin="define\n", home=home)
            self.assertIn("twice", result.stdout)

    def test_bare_help_in_repl(self):
        result = delta(stdin="help\n")
        self.assertIn("DeltaScript help", result.stdout)


if __name__ == "__main__":
    unittest.main()
