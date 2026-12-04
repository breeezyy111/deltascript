"""Commands typed at the δ> prompt, like `add 2 3` or `encrypt notes.txt`.

These aren't part of the DeltaScript language: they only work at the
interactive prompt, written as words separated by spaces (no brackets).
"""

import getpass
import json
import os
import re
import shlex
import sys
import time

from . import crypto
from .errors import DeltaError, DeltaSyntaxError, format_error
from .help import PROMPT_COMMAND_DOCS, advanced_help, explain_text, help_text, topic_help
from .lexer import KEYWORDS
from .parser import parse
from .system import SystemActionError, SystemActions
from .values import format_number, repr_value

RESET = "\033[0m"
COLORS = {
    "black": "30", "red": "31", "green": "32", "yellow": "33", "blue": "34",
    "magenta": "35", "purple": "35", "cyan": "36", "white": "37", "gray": "90",
    "grey": "90", "orange": "38;5;208", "pink": "38;5;213",
    "light_red": "91", "light_green": "92", "light_yellow": "93",
    "light_blue": "94", "light_magenta": "95", "light_cyan": "96",
}

EXIT = object()   # returned by a command that should end the prompt


class CommandError(Exception):
    pass


# Commands that take the rest of the line as-is (code or symbols), not as words.
RAW_COMMANDS = {"define", "undefine", "explain"}


def default_store_path():
    base = os.environ.get("DELTASCRIPT_HOME") or os.path.join(os.path.expanduser("~"), ".deltascript")
    return os.path.join(base, "commands.json")


class Shell:
    def __init__(self, out=None, ask=None, ask_password=None, system=None, interp=None, store_path=None):
        """store_path: where `define`d commands are saved (None keeps them in memory only)."""
        self.out = out or sys.stdout
        self.ask = ask or input
        self.ask_password = ask_password or getpass.getpass
        self.system = system or SystemActions()
        self.interp = interp
        self.store_path = store_path
        self.color = None
        self.sleep_func = time.sleep
        self.user_commands = self.load_user_commands()
        self.commands = {
            "help": self.cmd_help,
            "advhelp": self.cmd_advhelp,
            "color": self.cmd_color,
            "term": self.cmd_term,
            "add": self.cmd_add,
            "sleep": self.cmd_sleep,
            "encrypt": self.cmd_encrypt,
            "decrypt": self.cmd_decrypt,
            "clear": self.cmd_clear,
            "-z": self.cmd_z,
            "?": self.cmd_help,
            "define": self.cmd_define,
            "undefine": self.cmd_undefine,
            "explain": self.cmd_explain,
            "hdisplay": self.cmd_hdisplay,
            "hckdisplay": self.cmd_hckdisplay,
            "run": self.cmd_run,
            "test": self.cmd_test,
            "files": self.cmd_files,
        }
        from .diagnostics import DIAGNOSTICS
        for name in DIAGNOSTICS:
            self.commands[name] = lambda args, name=name: self.cmd_diagnostic(name, args)

    # -- recognising commands --------------------------------------------

    def is_command(self, line):
        words = line.split(maxsplit=1)
        if not words or (words[0] not in self.commands and words[0] not in self.user_commands):
            return False
        if words[0] == "test" and len(words) == 2 and words[1][:1] in "\"'":
            return False
        if words[0] in RAW_COMMANDS:
            return len(words) == 1 or not words[1].startswith("(")
        if words[0] == "-z":
            return len(words) == 2 and words[1].split()[0] == "erase"
        if len(words) == 1:
            # If you made a variable with this name, typing it alone shows the variable.
            return not self._is_user_variable(words[0])
        return self._looks_like_command_args(words[1])

    def _is_user_variable(self, name):
        if self.interp is None:
            return False
        from .values import Builtin
        value = self.interp.globals.vars.get(name, Builtin)
        return value is not Builtin and not isinstance(value, Builtin) and name not in ("args", "math")

    def _looks_like_command_args(self, rest):
        # `add = 5`, `help("x")`, `add.len`... are DeltaScript code, not commands.
        if rest[0] == "/" and len(rest) > 1 and rest[1] not in " =/*":
            return True          # an absolute path like /home/me/file.ds
        if rest[0] in "=(.[,:?*/%<>!+)" or rest.startswith(("-=", "- ")):
            return False
        return True

    def run(self, line):
        parts = line.strip().split(maxsplit=1)
        name, rest = parts[0], (parts[1] if len(parts) > 1 else "")
        if name in RAW_COMMANDS:
            return self.commands[name](rest)
        try:
            args = [a.strip("\"'") for a in shlex.split(rest, posix=False)]
        except ValueError:
            raise CommandError("unmatched quote")
        if name in self.commands:
            return self.commands[name](args)
        return self.run_user_command(name, args)

    def say(self, text):
        self.out.write(text + "\n")

    def confirm(self, question):
        answer = self.ask(f"{question} (y/n) ").strip().lower()
        return answer in ("y", "yes")

    # -- color -----------------------------------------------------------

    def color_code(self):
        return f"\033[{COLORS[self.color]}m" if self.color else ""

    def prompt(self, text):
        """Prompt text: the prompt itself in the normal color, what you type in the chosen one."""
        if not self.color:
            return text
        return RESET + text + self.color_code()

    # -- commands --------------------------------------------------------

    # -- commands you make with `define` --------------------------------

    def load_user_commands(self):
        if not self.store_path or not os.path.exists(self.store_path):
            return {}
        try:
            with open(self.store_path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as err:
            self.say(f"warning: couldn't read your saved commands from {self.store_path}: {err}")
            return {}
        if not isinstance(data, dict):
            return {}
        return {k: v for k, v in data.items() if isinstance(k, str) and isinstance(v, str)}

    def save_user_commands(self):
        if not self.store_path:
            return
        os.makedirs(os.path.dirname(self.store_path), exist_ok=True)
        tmp = self.store_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.user_commands, f, indent=2, sort_keys=True)
        os.replace(tmp, self.store_path)

    def run_user_command(self, name, args):
        from .interpreter import _NOTHING, Environment, Interpreter
        if self.interp is None:
            self.interp = Interpreter(out=self.out)
        code = self.user_commands[name]
        env = Environment(self.interp.globals)
        env.vars["args"] = args
        try:
            result = self.interp.run_repl(code, env)
        except DeltaError as err:
            self.say(format_error(err, code, f"<command {name}>"))
            return
        if result is not _NOTHING and result is not None:
            self.say(repr_value(result))

    def cmd_define(self, rest):
        rest = rest.strip()
        if not rest:
            if not self.user_commands:
                self.say("You haven't made any commands yet. Try:\n"
                         '  define hi print("Hi {args.join(" ")}!")\n'
                         "  hi Max")
                return
            self.say("Your commands:")
            for name in sorted(self.user_commands):
                lines = [ln.strip() for ln in self.user_commands[name].splitlines()]
                lines = [ln for ln in lines if ln not in ("{", "}", "")]
                summary = lines[0] if lines else ""
                if len(lines) > 1:
                    summary += f"   ...({len(lines)} lines)"
                self.say(f"  {name.ljust(12)} {summary}")
            return
        parts = rest.split(maxsplit=1)
        name, code = parts[0], (parts[1].strip() if len(parts) > 1 else "")
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
            raise CommandError("command names can only use letters, numbers and _, and can't start with a number")
        if name in self.commands or name in ("exit", "quit"):
            raise CommandError(f"'{name}' is a built-in command and can't be replaced")
        if name in KEYWORDS:
            raise CommandError(f"'{name}' is a DeltaScript keyword and can't be a command name")
        if not code:
            if name in self.user_commands:
                self.say(f"{name} runs:")
                self.say("\n".join("  " + line for line in self.user_commands[name].splitlines()))
                return
            raise CommandError("usage: define <name> <code>   e.g.  define hi print(\"Hi {args[0]}\")")
        try:
            parse(code)
        except DeltaSyntaxError as err:
            raise CommandError("that code has a mistake, so nothing was saved:\n"
                               + format_error(err, code, f"<command {name}>"))
        replaced = name in self.user_commands
        self.user_commands[name] = code
        self.save_user_commands()
        self.say(f"{'Updated' if replaced else 'Made'} the command '{name}'. "
                 f"Type '{name}' to run it; words after it go into 'args'.")

    def cmd_undefine(self, rest):
        name = rest.strip()
        if not name:
            raise CommandError("usage: undefine <name>")
        if name not in self.user_commands:
            raise CommandError(f"you haven't made a command called '{name}'. Type 'define' to list yours.")
        del self.user_commands[name]
        self.save_user_commands()
        self.say(f"Deleted the command '{name}'.")

    def cmd_explain(self, rest):
        self.say(explain_text(rest, self.interp, self.user_commands, PROMPT_COMMAND_DOCS))

    # -- built-in commands -----------------------------------------------

    def cmd_help(self, args):
        self.say(topic_help(" ".join(args)) if args else help_text())

    def cmd_advhelp(self, args):
        self.say(advanced_help())

    def cmd_color(self, args):
        if not args:
            names = ", ".join(sorted(COLORS))
            self.say(f"usage: color <name>    or    color reset\ncolors: {names}")
            return
        name = args[0].lower().replace("-", "_")
        if name in ("reset", "default", "normal", "off", "none"):
            self.color = None
            self.out.write(RESET)
            self.say("Color reset.")
            return
        if name not in COLORS:
            raise CommandError(f"unknown color '{args[0]}'. Type 'color' to see the list.")
        self.color = name
        self.say(f"{self.color_code()}Color set to {name}.")

    def cmd_term(self, args):
        self.out.write(RESET)
        self.out.flush()
        try:
            self.system.close_terminal()
        except SystemActionError as err:
            raise CommandError(str(err))
        return EXIT

    def cmd_hdisplay(self, args):
        from . import hacker
        seconds = 15
        if args:
            seconds = _parse_number(args[0])
            if seconds is None or seconds <= 0:
                raise CommandError("usage: hdisplay [seconds]   e.g. hdisplay 30")
        hacker.run(self.out, seconds, sleep=self.sleep_func,
                   clear=lambda: self.system.clear_screen(self.out))
        self.out.write(self.color_code())

    def cmd_hckdisplay(self, args):
        from . import hacker
        if args:
            raise CommandError("'hckdisplay' takes no arguments. It runs until you press Ctrl-C.")
        hacker.run_forever(self.out, sleep=self.sleep_func,
                           clear=lambda: self.system.clear_screen(self.out))
        self.out.write(self.color_code())

    def cmd_run(self, args):
        from .interpreter import ExitSignal, Interpreter
        if not args:
            raise CommandError("usage: run <file.ds> [args...]")
        path = args[0]
        if not os.path.exists(path) and os.path.isfile(path + ".ds"):
            path += ".ds"
        _require_file(path)
        with open(path, encoding="utf-8") as f:
            source = f.read()
        interp = Interpreter(out=self.out, argv=args[1:], base_dir=os.path.dirname(os.path.abspath(path)))
        interp.loading.append(os.path.realpath(path))
        try:
            interp.run(source)
        except DeltaError as err:
            self.say(format_error(err, source, path))
        except ExitSignal as sig:
            if sig.code:
                self.say(f"({path} stopped with exit code {sig.code})")

    def cmd_test(self, args):
        from .testing import run_tests
        if len(args) != 1:
            raise CommandError("usage: test <file.ds>   (runs the test blocks in that file)")
        path = args[0]
        if not os.path.exists(path) and os.path.isfile(path + ".ds"):
            path += ".ds"
        run_tests(path, self.out)
        self.out.write(self.color_code())

    def cmd_files(self, args):
        folder = args[0] if args else "."
        if not os.path.isdir(folder):
            raise CommandError(f"'{folder}' isn't a folder")
        entries = sorted(os.scandir(folder), key=lambda e: (not e.is_dir(), e.name.lower()))
        entries = [e for e in entries if not e.name.startswith(".")]
        if not entries:
            self.say(f"No files in {os.path.abspath(folder)} yet.")
            return
        self.say(f"Files in {os.path.abspath(folder)}:")
        for e in entries:
            if e.is_dir():
                self.say(f"  {e.name}/")
            else:
                self.say(f"  {e.name.ljust(30)} {format_size(e.stat().st_size):>9}")

    def cmd_diagnostic(self, name, args):
        from .diagnostics import DiagError, run_diagnostic
        try:
            self.say(run_diagnostic(name, args, self))
        except DiagError as err:
            raise CommandError(str(err))

    def cmd_add(self, args):
        if not args:
            raise CommandError("usage: add <number> <number> ...   e.g. add 2 3.5 10")
        total = 0
        for a in args:
            n = _parse_number(a)
            if n is None:
                raise CommandError(f"'{a}' isn't a number")
            total += n
        self.say(format_number(total))

    def cmd_sleep(self, args):
        if args:
            raise CommandError("'sleep' takes no arguments. To pause a script, use sleep(seconds) in code.")
        self.say("Putting the computer to sleep...")
        self.out.flush()
        try:
            self.system.sleep_computer()
        except SystemActionError as err:
            raise CommandError(str(err))

    def cmd_clear(self, args):
        self.system.clear_screen(self.out)

    def cmd_z(self, args):
        if not args or args[0] != "erase":
            raise CommandError("usage: -z erase <file>")
        if len(args) != 2:
            raise CommandError("usage: -z erase <file>")
        path = args[1]
        _require_file(path)
        if not self.confirm(f"Erase everything in '{path}'? This can't be undone."):
            self.say("Cancelled.")
            return
        open(path, "w").close()
        self.say(f"Erased the contents of '{path}'.")

    def cmd_encrypt(self, args):
        if len(args) != 1:
            raise CommandError("usage: encrypt <file>")
        path = args[0]
        _require_file(path)
        with open(path, "rb") as f:
            data = f.read()
        if crypto.is_encrypted(data):
            raise CommandError(f"'{path}' is already encrypted")
        out_path = path + crypto.EXTENSION
        if os.path.exists(out_path) and not self.confirm(f"'{out_path}' already exists. Replace it?"):
            self.say("Cancelled.")
            return
        password = self.ask_password("Choose a password: ")
        if not password:
            raise CommandError("the password can't be empty")
        if self.ask_password("Type it again: ") != password:
            raise CommandError("the passwords didn't match. Nothing was encrypted.")
        self.say("Encrypting...")
        with open(out_path, "wb") as f:
            f.write(crypto.encrypt(data, password))
        self.say(f"Encrypted '{path}' -> '{out_path}'.\n"
                 "Remember the password: without it the file can't be recovered.")
        if self.confirm(f"Delete the unencrypted original '{path}'?"):
            os.remove(path)
            self.say(f"Deleted '{path}'.")
        else:
            self.say(f"Kept '{path}'.")

    def cmd_decrypt(self, args):
        if len(args) != 1:
            raise CommandError("usage: decrypt <file>")
        path = args[0]
        if not os.path.exists(path) and os.path.isfile(path + crypto.EXTENSION):
            path += crypto.EXTENSION
        _require_file(path)
        with open(path, "rb") as f:
            blob = f.read()
        if not crypto.is_encrypted(blob):
            raise CommandError(f"'{path}' isn't a file encrypted by DeltaScript")
        if path.endswith(crypto.EXTENSION):
            out_path = path[:-len(crypto.EXTENSION)]
        else:
            out_path = path + ".decrypted"
        if os.path.exists(out_path) and not self.confirm(f"'{out_path}' already exists. Replace it?"):
            self.say("Cancelled.")
            return
        password = self.ask_password("Password: ")
        self.say("Decrypting...")
        try:
            data = crypto.decrypt(blob, password)
        except crypto.DecryptionError as err:
            raise CommandError(str(err))
        with open(out_path, "wb") as f:
            f.write(data)
        self.say(f"Decrypted '{path}' -> '{out_path}'.")


def format_size(n):
    from .diagnostics import fmt_bytes
    return fmt_bytes(n)


def _parse_number(text):
    text = text.replace("_", "")
    for convert in (int, float):
        try:
            return convert(text)
        except ValueError:
            pass
    return None


def _require_file(path):
    if os.path.isdir(path):
        raise CommandError(f"'{path}' is a folder, not a file")
    if not os.path.isfile(path):
        raise CommandError(f"there's no file called '{path}' (in {os.getcwd()})")
