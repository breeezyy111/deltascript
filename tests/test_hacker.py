import io
import random
import re
import unittest

from deltascript import hacker
from deltascript.commands import CommandError, Shell


def plain(text):
    return re.sub(r"\x1b\[[0-9;?]*[a-zA-Z]", "", text)


class FakeSystem:
    def __init__(self):
        self.cleared = 0

    def clear_screen(self, out):
        self.cleared += 1


class TestHackerDisplay(unittest.TestCase):
    def play(self, seconds, seed=1, width=100):
        out = io.StringIO()
        slept = []
        hacker.run(out, seconds, sleep=slept.append, rng=random.Random(seed), width=width)
        return out.getvalue(), slept

    def test_runs_for_about_the_requested_time(self):
        for seconds in (1, 5, 20):
            _, slept = self.play(seconds)
            self.assertGreaterEqual(sum(slept), seconds)
            self.assertLess(sum(slept), seconds + 4)

    def test_ends_with_banner_and_restores_terminal(self):
        text, _ = self.play(3)
        self.assertIn("Initializing DeltaScript intrusion suite", text)
        self.assertIn("/_/   \\_\\", text)          # ACCESS GRANTED banner
        self.assertTrue(text.endswith(hacker.RESET + hacker.SHOW_CURSOR))

    def test_narrow_terminal_uses_short_banner(self):
        text, _ = self.play(2, width=50)
        self.assertIn("ACCESS GRANTED", plain(text))
        self.assertTrue(all(len(line) <= 120 for line in plain(text).replace("\r", "\n").splitlines()))

    def test_all_effects_appear(self):
        text = plain(self.play(60, seed=4)[0])
        self.assertRegex(text, r"0x[0-9a-f]{12}  ")        # hex dump
        self.assertRegex(text, r"\[[#-]+\] +\d+%")         # progress bar
        self.assertIn("Cracking password:", text)
        self.assertRegex(text, r"10\.\d+\.\d+\.\d+:\d+")   # fake scan

    def test_ctrl_c_stops_cleanly(self):
        out = io.StringIO()
        calls = []

        def sleep(seconds):
            calls.append(seconds)
            if len(calls) > 20:
                raise KeyboardInterrupt

        hacker.run(out, 30, sleep=sleep, rng=random.Random(2), width=80)
        self.assertIn("[connection terminated]", out.getvalue())
        self.assertTrue(out.getvalue().endswith(hacker.SHOW_CURSOR))


class TestHdisplayCommand(unittest.TestCase):
    def test_command(self):
        out = io.StringIO()
        shell = Shell(out=out, system=FakeSystem())
        shell.sleep_func = lambda s: None
        self.assertTrue(shell.is_command("hdisplay"))
        self.assertTrue(shell.is_command("hdisplay 5"))
        shell.run("hdisplay 2")
        self.assertEqual(shell.system.cleared, 1)
        self.assertIn("intrusion suite", out.getvalue())

    def test_keeps_chosen_color(self):
        out = io.StringIO()
        shell = Shell(out=out, system=FakeSystem())
        shell.sleep_func = lambda s: None
        shell.run("color cyan")
        shell.run("hdisplay 1")
        self.assertTrue(out.getvalue().endswith("\033[36m"))

    def test_bad_seconds(self):
        shell = Shell(out=io.StringIO(), system=FakeSystem())
        for line in ("hdisplay abc", "hdisplay 0", "hdisplay -3"):
            with self.subTest(line=line):
                with self.assertRaisesRegex(CommandError, "usage"):
                    shell.run(line)


if __name__ == "__main__":
    unittest.main()
