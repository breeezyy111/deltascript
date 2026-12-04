"""Runs the DeltaScript prompt inside a web page (Pyodide in a Web Worker).

The page's worker provides these JavaScript functions on its global object:
  dsWrite(text)              show text in the terminal
  dsReadLine(prompt, secret) Promise of the next line typed ("\\x03" = Ctrl-C, "\\x04" = Ctrl-D)
  dsSleep(ms)                Promise that resolves after ms; true if Ctrl-C was pressed
  dsOpenFiles()              open the file manager
  dsTermCols, dsTermRows     the terminal's size
Blocking calls use pyodide.ffi.run_sync, which needs a browser with JavaScript
Promise Integration (JSPI): current Chrome, Edge and Firefox.
"""

import builtins
import getpass
import os
import shutil
import sys
import time

FILES_DIR = "/home/pyodide/files"
RECURSION_LIMIT = 4000

_HIDDEN = "web pages aren't allowed to see"
BROWSER_UNAVAILABLE = {
    "sysinfo": f"{_HIDDEN} your computer's details",
    "os": "it would only describe the browser's sandbox, not your computer",
    "cpu": f"{_HIDDEN} your processor",
    "cpuload": f"{_HIDDEN} how busy your processor is",
    "mem": f"{_HIDDEN} your computer's memory",
    "disk": f"{_HIDDEN} your disks",
    "drives": f"{_HIDDEN} your drives",
    "uptime": f"{_HIDDEN} when your computer started",
    "battery": f"{_HIDDEN} your battery from inside DeltaScript",
    "hostname": f"{_HIDDEN} your computer's name",
    "whoami": f"{_HIDDEN} your user account",
    "ip": f"{_HIDDEN} your IP address",
    "net": "web pages can't open raw network connections",
    "ping": "web pages can't open raw network connections",
    "dns": "web pages can't do name lookups",
    "ports": f"{_HIDDEN} your network ports",
    "procs": f"{_HIDDEN} other programs",
    "selfmem": f"{_HIDDEN} memory use",
    "tools": f"{_HIDDEN} which programs you have installed",
    "path": f"{_HIDDEN} your computer's settings",
    "screen": "use your browser's own settings to see this",
}
DESKTOP_HINT = "Use the desktop version (py -m deltascript) for this."


class JSWriter:
    """A text stream that sends everything straight to the terminal."""

    encoding = "utf-8"
    errors = "replace"

    def __init__(self, write):
        self._write = write

    def write(self, text):
        if text:
            self._write(str(text))
        return len(text)

    def flush(self):
        pass

    def isatty(self):
        return True

    def writable(self):
        return True


class BrowserSystem:
    def clear_screen(self, out):
        out.write("\033[H\033[2J\033[3J")

    def sleep_computer(self):
        from .system import SystemActionError
        raise SystemActionError(f"web pages can't put your computer to sleep. {DESKTOP_HINT}")

    def close_terminal(self):
        from .system import SystemActionError
        raise SystemActionError("web pages can't close their own tab. Close it yourself, or type 'exit'.")


def install(js, run_sync):
    """Hook Python's input, output, sleep and terminal size up to the page."""

    def read_line(prompt="", secret=False):
        text = run_sync(js.dsReadLine(str(prompt), bool(secret)))
        if text == "\x03":
            raise KeyboardInterrupt
        if text == "\x04":
            raise EOFError
        return text

    def sleep(seconds):
        if run_sync(js.dsSleep(max(0.0, float(seconds)) * 1000)):
            raise KeyboardInterrupt

    def terminal_size(fallback=(80, 24)):
        cols = int(getattr(js, "dsTermCols", 0) or fallback[0])
        rows = int(getattr(js, "dsTermRows", 0) or fallback[1])
        return os.terminal_size((cols, rows))

    def browser_pbkdf2(password, salt, iterations, dklen):
        from pyodide.ffi import to_js
        result = run_sync(js.dsPbkdf2(to_js(password), to_js(salt), iterations, dklen))
        return bytes(result.to_bytes())

    from . import crypto
    if getattr(js, "dsHasWebCrypto", False):
        crypto.pbkdf2 = browser_pbkdf2

    from . import stdlib
    stdlib.http_backend = browser_http

    last_poll = [time.monotonic()]

    def poll_for_ctrl_c():
        # Let the page deliver Ctrl-C about 20 times a second while code runs.
        now = time.monotonic()
        if now - last_poll[0] >= 0.05:
            last_poll[0] = now
            if run_sync(js.dsPoll()):
                raise KeyboardInterrupt

    from .interpreter import Interpreter
    Interpreter.tick_hook = staticmethod(poll_for_ctrl_c)

    # The browser's stack is much smaller than a desktop's: keep Python's limit low
    # enough that deep recursion becomes a normal "stack overflow" error.
    sys.setrecursionlimit(int(getattr(js, "dsRecursionLimit", 0) or RECURSION_LIMIT))

    sys.stdout = sys.stderr = JSWriter(js.dsWrite)
    builtins.input = lambda prompt="": read_line(prompt)
    getpass.getpass = lambda prompt="Password: ", stream=None: read_line(prompt, secret=True)
    time.sleep = sleep
    shutil.get_terminal_size = terminal_size


def browser_http(method, url, body, headers):
    """http.get/post in the browser: a synchronous request (allowed inside a Web Worker)."""
    from js import XMLHttpRequest
    from pyodide.ffi import JsException, to_js
    from .errors import DeltaRuntimeError

    xhr = XMLHttpRequest.new()
    xhr.open(method, url, False)
    for name, value in headers.items():
        if name.lower() != "user-agent":      # browsers don't let pages change this
            xhr.setRequestHeader(name, value)
    try:
        xhr.send(to_js(body) if body is not None else None)
    except JsException:
        raise DeltaRuntimeError(
            f"couldn't reach {url}. Many websites block requests from other web pages (CORS); "
            "the desktop version doesn't have this limit")
    resp_headers = {}
    for line in str(xhr.getAllResponseHeaders() or "").splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            resp_headers[k.strip().lower()] = v.strip()
    return int(xhr.status), str(xhr.responseText or ""), resp_headers


def make_shell(js):
    from . import diagnostics
    from .commands import Shell, default_store_path

    diagnostics.UNAVAILABLE.update(BROWSER_UNAVAILABLE)
    shell = Shell(system=BrowserSystem(), store_path=default_store_path())

    def open_files(args):
        js.dsOpenFiles()
        shell.say("Opened the file manager (Ctrl+O also opens it).")

    shell.commands["files"] = open_files
    return shell


def main():
    import js
    from pyodide.ffi import run_sync

    os.makedirs(FILES_DIR, exist_ok=True)
    os.chdir(FILES_DIR)
    os.environ["DELTASCRIPT_HOME"] = os.path.join(FILES_DIR, ".deltascript")
    install(js, run_sync)

    from .cli import repl
    while True:
        try:
            repl(shell=make_shell(js))
        except Exception as err:   # never leave the page with a dead terminal
            print(f"\n\033[31mDeltaScript hit an unexpected problem: {err!r}\033[0m")
        print("\n[DeltaScript stopped. Press Enter to start again.]")
        try:
            input("")
        except (EOFError, KeyboardInterrupt):
            pass
