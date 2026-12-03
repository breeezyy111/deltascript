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


class StopAfter:
    """A fake sleep that presses Ctrl-C after `limit` pauses, recording each pause."""

    def __init__(self, limit):
        self.limit = limit
        self.pauses = []

    def __call__(self, seconds):
        self.pauses.append(seconds)
        if len(self.pauses) >= self.limit:
            raise KeyboardInterrupt


class TestHckDisplay(unittest.TestCase):
    def play(self, limit=3000, seed=7, width=80):
        out = io.StringIO()
        sleep = StopAfter(limit)
        hacker.run_forever(out, sleep=sleep, rng=random.Random(seed), width=width)
        return out.getvalue(), sleep

    def test_runs_until_ctrl_c(self):
        text, sleep = self.play(limit=5000)
        self.assertEqual(len(sleep.pauses), 5000)       # never stopped on its own
        self.assertIn("[connection terminated]", text)
        self.assertNotIn("/_/   \\_\\", text)            # no ending banner: it's endless
        self.assertTrue(text.endswith(hacker.RESET + hacker.SHOW_CURSOR))

    def test_mostly_green_with_red_alerts(self):
        text, _ = self.play()
        self.assertGreater(text.count(hacker.GREEN), text.count(hacker.RED) * 5)
        self.assertIn(hacker.RED_FLASH, text)
        self.assertTrue(any(alert in text for alert in hacker.ALERTS))
        self.assertIn("Trace lost", text)
        self.assertIn("NO LIMITS", text)

    def test_alert_flashes_in_place(self):
        out = io.StringIO()
        screen = hacker.Screen(out, float("inf"), lambda s: None, random.Random(1), 80, speed=0.5)
        screen.red_alert()
        text = out.getvalue()
        self.assertEqual(text.count(hacker.UP.format(3)), 7)   # redrawn over itself 7 times

    def test_flash_rate_is_photosensitivity_safe(self):
        out = io.StringIO()
        sleep = StopAfter(10**9)
        screen = hacker.Screen(out, float("inf"), sleep, random.Random(1), 80, speed=0.5)
        screen.red_alert()
        # The first 8 pauses are the flash toggles: never faster than 4 changes a second.
        self.assertTrue(all(p >= 0.25 for p in sleep.pauses[:8]))

    def test_command(self):
        out = io.StringIO()
        shell = Shell(out=out, system=FakeSystem())
        shell.sleep_func = StopAfter(200)
        self.assertTrue(shell.is_command("hckdisplay"))
        shell.run("hckdisplay")
        self.assertIn("[connection terminated]", out.getvalue())
        with self.assertRaisesRegex(CommandError, "no arguments"):
            shell.run("hckdisplay 5")


if __name__ == "__main__":
    unittest.main()
