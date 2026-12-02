"""Commands typed at the δ> prompt, like `add 2 3` or `encrypt notes.txt`.

These aren't part of the DeltaScript language: they only work at the
interactive prompt, written as words separated by spaces (no brackets).
"""

import getpass
import os
import shlex
import sys

from . import crypto
from .help import advanced_help, help_text, topic_help
from .system import SystemActionError, SystemActions
from .values import format_number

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


class Shell:
    def __init__(self, out=None, ask=None, ask_password=None, system=None):
        self.out = out or sys.stdout
        self.ask = ask or input
        self.ask_password = ask_password or getpass.getpass
        self.system = system or SystemActions()
        self.color = None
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
        }

    # -- recognising commands --------------------------------------------

    def is_command(self, line):
        words = line.split(maxsplit=1)
        if not words or words[0] not in self.commands:
            return False
        if words[0] == "-z":
            return len(words) == 2 and words[1].split()[0] == "erase"
        if len(words) == 1:
            return True
        rest = words[1]
        # `add = 5`, `help("x")`, `add.len`... are DeltaScript code, not commands.
        if rest[0] in "=(.[,:?*/%<>!+)" or rest.startswith(("-=", "- ")):
            return False
        return True

    def run(self, line):
        name, _, rest = line.strip().partition(" ")
        try:
            args = [a.strip("\"'") for a in shlex.split(rest, posix=False)]
        except ValueError:
            raise CommandError("unmatched quote")
        return self.commands[name](args)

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
