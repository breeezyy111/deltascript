import io
import os
import socket
import tempfile
import unittest
from unittest import mock

from deltascript import diagnostics as d
from deltascript.commands import CommandError, Shell


class TestEveryCommandRuns(unittest.TestCase):
    def test_count(self):
        self.assertEqual(len(d.DIAGNOSTICS), 35)

    def test_no_argument_commands(self):
        offline = mock.patch.object(d, "tcp_ping", return_value=None)
        with offline, mock.patch.object(socket, "getaddrinfo", side_effect=OSError("offline")):
            for name, (func, usage, _, _) in d.DIAGNOSTICS.items():
                if "<" in usage or name == "bench":
                    continue
                with self.subTest(command=name):
                    text = d.run_diagnostic(name, [])
                    self.assertTrue(text.strip())

    def test_diag_all(self):
        with mock.patch.object(d, "tcp_ping", return_value=12.0):
            text = d.run_diagnostic("diag", ["all"])
        for title in ("System summary", "Memory", "DeltaScript self-test", "Internet connection"):
            self.assertIn(title, text)

    def test_selftest_passes(self):
        results = d.run_self_tests()
        failed = [(name, got, exp) for name, ok, got, exp in results if not ok]
        self.assertEqual(failed, [])
        n = len(d.SELF_TESTS)
        self.assertIn(f"{n}/{n} passed", d.d_selftest([]))

    def test_bench(self):
        self.assertIn("Score", d.d_bench([]))


class TestArguments(unittest.TestCase):
    def test_fileinfo(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.txt")
            with open(path, "w") as f:
                f.write("one\ntwo\nthree\n")
            text = d.d_fileinfo([path])
            self.assertIn("Lines      3", text)
            self.assertIn("text", text)
            with open(path, "wb") as f:
                f.write(b"\0\1\2")
            self.assertIn("binary", d.d_fileinfo([path]))
        with self.assertRaises(d.DiagError):
            d.d_fileinfo([])
        with self.assertRaises(d.DiagError):
            d.d_fileinfo(["/no/such/file"])

    def test_dirsize(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "sub"))
            with open(os.path.join(tmp, "sub", "big.bin"), "wb") as f:
                f.write(b"x" * 5000)
            with open(os.path.join(tmp, "small.txt"), "wb") as f:
                f.write(b"x" * 10)
            text = d.d_dirsize([tmp])
            self.assertIn("4.9 KB", text)
            self.assertIn("Files         2", text)
            self.assertIn("big.bin", text)

    def test_disk_and_env(self):
        self.assertIn("Free", d.d_disk([]))
        with self.assertRaises(d.DiagError):
            d.d_disk(["/no/such/place"])
        with mock.patch.dict(os.environ, {"MY_API_KEY": "s3cret", "COLOR": "blue"}):
            listing = d.d_env([])
            self.assertNotIn("s3cret", listing)
            self.assertIn("hidden", listing)
            self.assertIn("blue", listing)
            self.assertIn("s3cret", d.d_env(["MY_API_KEY"]))

    def test_ping_and_dns(self):
        with mock.patch.object(d, "tcp_ping", side_effect=[10.0, None, 20.0, 30.0]):
            text = d.d_ping(["example.com"])
        self.assertIn("avg 20.0", text)
        self.assertIn("1 lost", text)
        self.assertIn("127.0.0.1", d.d_dns(["localhost"]))
        with self.assertRaises(d.DiagError):
            d.d_ping([])

    def test_net_offline_and_online(self):
        with mock.patch.object(d, "tcp_ping", return_value=None), \
                mock.patch.object(socket, "getaddrinfo", side_effect=OSError):
            self.assertIn("OFFLINE", d.d_net([]))
        with mock.patch.object(d, "tcp_ping", return_value=5.0), \
                mock.patch.object(socket, "getaddrinfo", return_value=[]):
            self.assertIn("ONLINE", d.d_net([]))


class TestParsers(unittest.TestCase):
    """Parsers for Windows/macOS command output, testable on any system."""

    def test_tasklist(self):
        text = ('"System Idle Process","0","Services","0","8 K"\n'
                '"chrome.exe","4242","Console","1","312.456 K"\n'
                '"python.exe","99","Console","1","20,480 K"\n')
        self.assertEqual(d.parse_tasklist(text), [
            (0, 8192, "System Idle Process"), (4242, 312456 * 1024, "chrome.exe"), (99, 20480 * 1024, "python.exe")])

    def test_windows_netstat_any_language(self):
        text = ("  Proto  Local Address          Foreign Address        State\n"
                "  TCP    0.0.0.0:135            0.0.0.0:0              ABHÖREN\n"
                "  TCP    127.0.0.1:5000         0.0.0.0:0              LISTENING\n"
                "  TCP    192.168.1.5:50000      52.1.1.1:443           ESTABLISHED\n")
        self.assertEqual(d.parse_netstat(text), [("TCP", "0.0.0.0", 135), ("TCP", "127.0.0.1", 5000)])

    def test_meminfo(self):
        text = "MemTotal:       16000000 kB\nMemFree:  1000 kB\nMemAvailable:   8000000 kB\n"
        self.assertEqual(d.parse_meminfo(text), (16000000 * 1024, 8000000 * 1024))

    def test_vm_stat(self):
        text = ("Mach Virtual Memory Statistics: (page size of 16384 bytes)\n"
                "Pages free:  1000.\nPages inactive:  500.\nPages speculative:  100.\n")
        self.assertEqual(d.parse_vm_stat(text), 1600 * 16384)

    def test_boottime(self):
        self.assertEqual(d.parse_boottime("{ sec = 1700000000, usec = 5 } Tue Nov 14"), 1700000000)

    def test_pmset(self):
        text = "Now drawing from 'Battery Power'\n -InternalBattery-0 (id=1)\t76%; discharging; 3:12 remaining present: true"
        self.assertEqual(d.parse_pmset(text), {"percent": 76, "plugged": False, "seconds_left": 3 * 3600 + 12 * 60})
        text = "Now drawing from 'AC Power'\n -InternalBattery-0 (id=1)\t100%; charged; 0:00 remaining"
        self.assertTrue(d.parse_pmset(text)["plugged"])

    def test_formatting(self):
        self.assertEqual(d.fmt_bytes(1536), "1.5 KB")
        self.assertEqual(d.fmt_duration(90061), "1d 1h 1m 1s")
        self.assertEqual(d.bar(0.5, 10), "[#####-----] 50%")


class TestShellIntegration(unittest.TestCase):
    def test_commands_and_variables(self):
        out = io.StringIO()
        shell = Shell(out=out)
        for name in ("mem", "cpu", "diag", "disk", "fileinfo README.md"):
            self.assertTrue(shell.is_command(name), name)
        shell.run("mem")
        self.assertIn("Memory", out.getvalue())
        with self.assertRaisesRegex(CommandError, "usage"):
            shell.run("ping")

        from deltascript import Interpreter
        shell.interp = Interpreter(out=io.StringIO())
        shell.interp.run("let path = [1]")
        self.assertFalse(shell.is_command("path"))     # your variable wins
        self.assertTrue(shell.is_command("cpu"))

    def test_explain_and_help_know_them(self):
        from deltascript.help import PROMPT_COMMAND_DOCS, advanced_help, explain_text
        for name in d.DIAGNOSTICS:
            self.assertIn(name, PROMPT_COMMAND_DOCS)
        self.assertIn("Diagnostic commands", advanced_help())
        self.assertIn("prompt command", explain_text("battery"))


if __name__ == "__main__":
    unittest.main()
