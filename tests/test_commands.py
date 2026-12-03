import io
import os
import tempfile
import unittest

from deltascript import crypto
from deltascript.commands import EXIT, RESET, CommandError, Shell
from deltascript.system import SystemActionError


class FakeSystem:
    def __init__(self, fail=False):
        self.calls = []
        self.fail = fail

    def clear_screen(self, out):
        self.calls.append("clear")

    def sleep_computer(self):
        self.calls.append("sleep")
        if self.fail:
            raise SystemActionError("no permission")

    def close_terminal(self):
        self.calls.append("term")
        return True


def make_shell(answers=(), passwords=(), fail=False):
    out = io.StringIO()
    answers, passwords = list(answers), list(passwords)
    shell = Shell(
        out=out,
        ask=lambda prompt: answers.pop(0),
        ask_password=lambda prompt: passwords.pop(0),
        system=FakeSystem(fail),
    )
    return shell, out


class TestRecognisingCommands(unittest.TestCase):
    def test_commands(self):
        shell, _ = make_shell()
        for line in ("help", "help split", "advhelp", "add 1 2", "add -3 4", "color red",
                     "term", "sleep", "clear", "encrypt a.txt", "decrypt a.txt",
                     "-z erase a.txt", "?"):
            with self.subTest(line=line):
                self.assertTrue(shell.is_command(line))

    def test_code_is_not_a_command(self):
        shell, _ = make_shell()
        for line in ('help("split")', "sleep(2)", "add = 5", "add(1, 2)", "add.len()",
                     "add + 1", "add - 1", "add -= 1", "color == 1", "-z", "-z 5", "-5", "print(1)"):
            with self.subTest(line=line):
                self.assertFalse(shell.is_command(line))


class TestSimpleCommands(unittest.TestCase):
    def test_add(self):
        shell, out = make_shell()
        shell.run("add 2 3.5 10")
        shell.run("add -3 1_000")
        shell.run("add 0.1 0.2")
        self.assertEqual(out.getvalue(), "15.5\n997\n0.30000000000000004\n")

    def test_add_errors(self):
        shell, _ = make_shell()
        with self.assertRaisesRegex(CommandError, "usage"):
            shell.run("add")
        with self.assertRaisesRegex(CommandError, "'x' isn't a number"):
            shell.run("add 1 x")

    def test_help(self):
        shell, out = make_shell()
        shell.run("help")
        self.assertIn("Prompt commands", out.getvalue())
        shell.run("help split")
        self.assertIn("string.split", out.getvalue())

    def test_advhelp_covers_everything(self):
        shell, out = make_shell()
        shell.run("advhelp")
        text = out.getvalue()
        for word in ("encrypt <file>", "-z erase <file>", "list.push(x)", "string.upper()",
                     "map.keys()", "print(a, b, ...)", "py -m deltascript", "Operators"):
            self.assertIn(word, text)

    def test_color(self):
        shell, out = make_shell()
        self.assertEqual(shell.prompt("δ> "), "δ> ")
        shell.run("color red")
        self.assertEqual(shell.color, "red")
        self.assertEqual(shell.prompt("δ> "), RESET + "δ> \033[31m")
        shell.run("color Light-Blue")
        self.assertEqual(shell.color, "light_blue")
        shell.run("color reset")
        self.assertIsNone(shell.color)
        self.assertIn(RESET, out.getvalue())
        with self.assertRaisesRegex(CommandError, "unknown color"):
            shell.run("color plaid")
        shell.run("color")
        self.assertIn("colors:", out.getvalue())

    def test_clear(self):
        shell, _ = make_shell()
        shell.run("clear")
        self.assertEqual(shell.system.calls, ["clear"])

    def test_sleep(self):
        shell, out = make_shell()
        shell.run("sleep")
        self.assertEqual(shell.system.calls, ["sleep"])
        self.assertIn("sleep", out.getvalue())

    def test_sleep_failure_and_args(self):
        shell, _ = make_shell(fail=True)
        with self.assertRaisesRegex(CommandError, "no permission"):
            shell.run("sleep")
        with self.assertRaisesRegex(CommandError, "sleep\\(seconds\\)"):
            shell.run("sleep 5")

    def test_term(self):
        shell, _ = make_shell()
        self.assertIs(shell.run("term"), EXIT)
        self.assertEqual(shell.system.calls, ["term"])


class FileTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old_cwd = os.getcwd()
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, self.old_cwd)

    def write(self, name, content):
        with open(name, "wb") as f:
            f.write(content)

    def read(self, name):
        with open(name, "rb") as f:
            return f.read()


class TestErase(FileTestCase):
    def test_erase_confirmed(self):
        self.write("notes.txt", b"secret stuff")
        shell, out = make_shell(answers=["y"])
        shell.run("-z erase notes.txt")
        self.assertEqual(self.read("notes.txt"), b"")
        self.assertIn("Erased", out.getvalue())

    def test_erase_cancelled(self):
        self.write("notes.txt", b"keep me")
        shell, out = make_shell(answers=["n"])
        shell.run("-z erase notes.txt")
        self.assertEqual(self.read("notes.txt"), b"keep me")
        self.assertIn("Cancelled", out.getvalue())

    def test_erase_errors(self):
        shell, _ = make_shell()
        with self.assertRaisesRegex(CommandError, "no file called"):
            shell.run("-z erase missing.txt")
        os.mkdir("folder")
        with self.assertRaisesRegex(CommandError, "is a folder"):
            shell.run("-z erase folder")
        with self.assertRaisesRegex(CommandError, "usage"):
            shell.run("-z erase")

    def test_quoted_path_with_spaces(self):
        self.write("my notes.txt", b"x")
        shell, _ = make_shell(answers=["y"])
        shell.run('-z erase "my notes.txt"')
        self.assertEqual(self.read("my notes.txt"), b"")


class TestEncryption(FileTestCase):
    def test_round_trip(self):
        original = "héllo wörld\n".encode() * 500 + bytes(range(256))
        self.write("notes.txt", original)

        shell, out = make_shell(answers=["y"], passwords=["hunter2", "hunter2"])
        shell.run("encrypt notes.txt")
        self.assertFalse(os.path.exists("notes.txt"))
        blob = self.read("notes.txt.dsenc")
        self.assertTrue(blob.startswith(crypto.MAGIC))
        self.assertNotIn(b"hello", blob)

        shell, out = make_shell(passwords=["hunter2"])
        shell.run("decrypt notes.txt")          # finds notes.txt.dsenc by itself
        self.assertEqual(self.read("notes.txt"), original)
        self.assertIn("Decrypted", out.getvalue())

    def test_keep_original(self):
        self.write("a.txt", b"data")
        shell, out = make_shell(answers=["n"], passwords=["pw", "pw"])
        shell.run("encrypt a.txt")
        self.assertEqual(self.read("a.txt"), b"data")
        self.assertTrue(os.path.exists("a.txt.dsenc"))

    def test_wrong_password(self):
        self.write("a.txt", b"data")
        shell, _ = make_shell(answers=["y"], passwords=["right", "right"])
        shell.run("encrypt a.txt")
        shell, _ = make_shell(passwords=["wrong"])
        with self.assertRaisesRegex(CommandError, "wrong password"):
            shell.run("decrypt a.txt.dsenc")
        self.assertFalse(os.path.exists("a.txt"))

    def test_tampering_detected(self):
        blob = bytearray(crypto.encrypt(b"pay alice 10", "pw"))
        blob[len(crypto.MAGIC) + 40] ^= 1
        with self.assertRaises(crypto.DecryptionError):
            crypto.decrypt(bytes(blob), "pw")

    def test_same_input_gives_different_output(self):
        self.assertNotEqual(crypto.encrypt(b"x", "pw"), crypto.encrypt(b"x", "pw"))

    def test_empty_file(self):
        self.assertEqual(crypto.decrypt(crypto.encrypt(b"", "pw"), "pw"), b"")

    def test_password_mismatch(self):
        self.write("a.txt", b"data")
        shell, _ = make_shell(passwords=["one", "two"])
        with self.assertRaisesRegex(CommandError, "didn't match"):
            shell.run("encrypt a.txt")
        self.assertFalse(os.path.exists("a.txt.dsenc"))

    def test_empty_password(self):
        self.write("a.txt", b"data")
        shell, _ = make_shell(passwords=[""])
        with self.assertRaisesRegex(CommandError, "can't be empty"):
            shell.run("encrypt a.txt")

    def test_already_encrypted(self):
        self.write("a.txt.dsenc", crypto.encrypt(b"x", "pw"))
        shell, _ = make_shell()
        with self.assertRaisesRegex(CommandError, "already encrypted"):
            shell.run("encrypt a.txt.dsenc")

    def test_decrypt_plain_file(self):
        self.write("plain.txt", b"just text")
        shell, _ = make_shell()
        with self.assertRaisesRegex(CommandError, "isn't a file encrypted"):
            shell.run("decrypt plain.txt")

    def test_decrypt_asks_before_overwriting(self):
        self.write("a.txt", b"data")
        shell, _ = make_shell(answers=["n"], passwords=["pw", "pw"])
        shell.run("encrypt a.txt")
        self.write("a.txt", b"newer data")
        shell, out = make_shell(answers=["n"])
        shell.run("decrypt a.txt.dsenc")
        self.assertEqual(self.read("a.txt"), b"newer data")
        self.assertIn("Cancelled", out.getvalue())


class TestDefine(FileTestCase):
    def shell(self, store=True):
        out = io.StringIO()
        return Shell(out=out, system=FakeSystem(),
                     store_path=os.path.join(self.tmp.name, "home", "commands.json") if store else None), out

    def test_define_and_run(self):
        shell, out = self.shell()
        shell.run('define hi print("Hi {args.join(" ")}!")')
        self.assertTrue(shell.is_command("hi Max"))
        shell.run("hi Max and Sam")
        self.assertIn("Hi Max and Sam!", out.getvalue())

    def test_expression_result_is_shown(self):
        shell, out = self.shell()
        shell.run("define double num(args[0]) * 2")
        shell.run("double 21")
        self.assertTrue(out.getvalue().endswith("42\n"))

    def test_multiline_and_no_leaking_variables(self):
        shell, out = self.shell()
        shell.run("define countdown {\n  let n = num(args[0])\n  while n > 0 {\n    print(n)\n    n -= 1\n  }\n}")
        shell.run("countdown 2")
        self.assertIn("2\n1\n", out.getvalue())
        self.assertNotIn("n", shell.interp.globals.vars)
        self.assertEqual(shell.interp.globals.vars["args"], [])

    def test_saved_between_sessions(self):
        shell, _ = self.shell()
        shell.run("define shout args.join(\" \").upper()")
        again, out = self.shell()
        again.run("shout hey you")
        self.assertIn('"HEY YOU"', out.getvalue())
        again.run("undefine shout")
        third, _ = self.shell()
        self.assertFalse(third.is_command("shout"))

    def test_list_show_and_replace(self):
        shell, out = self.shell()
        shell.run("define")
        self.assertIn("haven't made any", out.getvalue())
        shell.run("define a 1")
        shell.run("define a 2")
        self.assertIn("Updated", out.getvalue())
        shell.run("define")
        self.assertIn("a            2", out.getvalue())
        shell.run("define a")
        self.assertIn("a runs:", out.getvalue())

    def test_define_errors(self):
        shell, _ = self.shell()
        cases = [
            ("define add 1", "built-in command"),
            ("define exit 1", "built-in command"),
            ("define for 1", "keyword"),
            ("define 9lives 1", "letters, numbers and _"),
            ("define my-cmd 1", "letters, numbers and _"),
            ("define nope", "usage"),
            ("define broken let = 1", "has a mistake"),
            ("undefine ghost", "haven't made a command"),
            ("undefine", "usage"),
        ]
        for line, message in cases:
            with self.subTest(line=line):
                with self.assertRaisesRegex(CommandError, message):
                    shell.run(line)
        self.assertEqual(shell.user_commands, {})

    def test_runtime_error_in_command(self):
        shell, out = self.shell()
        shell.run("define boom 1 + nil")
        shell.run("boom")
        self.assertIn("runtime error", out.getvalue())
        self.assertIn("<command boom>", out.getvalue())

    def test_code_using_the_name_is_still_code(self):
        shell, _ = self.shell()
        shell.run("define hi 1")
        self.assertFalse(shell.is_command("hi = 5"))
        self.assertFalse(shell.is_command("hi(1)"))

    def test_corrupt_store(self):
        path = os.path.join(self.tmp.name, "home", "commands.json")
        os.makedirs(os.path.dirname(path))
        self.write(path, b"not json")
        out = io.StringIO()
        shell = Shell(out=out, store_path=path)
        self.assertEqual(shell.user_commands, {})
        self.assertIn("warning", out.getvalue())

    def test_explain(self):
        shell, out = self.shell()
        shell.run("explain +")
        shell.run("explain split")
        shell.run("explain define")
        text = out.getvalue()
        self.assertIn("operator", text)
        self.assertIn("string method", text)
        self.assertIn("prompt command", text)
        self.assertTrue(shell.is_command("explain {}"))
        self.assertTrue(shell.is_command("explain ="))


class TestPbkdf2Fallback(unittest.TestCase):
    def test_pure_python_matches_hashlib(self):
        import hashlib
        for pw, salt, n, dk in [(b"pw", b"salt", 1, 32), (b"password", b"NaCl" * 4, 50, 64),
                                (b"x" * 100, b"s", 3, 20)]:
            self.assertEqual(crypto.pbkdf2_sha256_pure(pw, salt, n, dk),
                             hashlib.pbkdf2_hmac("sha256", pw, salt, n, dklen=dk))

    def test_replaceable(self):
        original = crypto.pbkdf2
        try:
            crypto.pbkdf2 = lambda pw, salt, n, dk: b"k" * dk
            blob = crypto.encrypt(b"hi", "pw")
            self.assertEqual(crypto.decrypt(blob, "anything"), b"hi")
        finally:
            crypto.pbkdf2 = original


if __name__ == "__main__":
    unittest.main()
