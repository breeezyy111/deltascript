"""Command-line entry point: run a .ds file, or start the REPL."""

import os
import sys

from . import __version__
from .commands import EXIT, RESET, CommandError, Shell, default_store_path
from .errors import DeltaError, DeltaSyntaxError, format_error
from .interpreter import _NOTHING, ExitSignal, Interpreter
from .lexer import Lexer
from .values import repr_value

USAGE = """usage: delta [file.ds [args...]]
       delta test file.ds     run the file's test blocks
       delta -e "code"
       delta --version

With no file, starts an interactive prompt."""


def run_source(source, filename, argv):
    base = os.path.dirname(os.path.abspath(filename)) if not filename.startswith("<") else None
    interp = Interpreter(argv=argv, base_dir=base)
    if base:
        interp.loading.append(os.path.realpath(filename))
    try:
        interp.run(source)
    except DeltaError as err:
        sys.stdout.flush()
        print(format_error(err, source, filename), file=sys.stderr)
        return 1
    except ExitSignal as sig:
        return sig.code
    except KeyboardInterrupt:
        print("\ninterrupted", file=sys.stderr)
        return 130
    return 0


def needs_more_input(source):
    """True if the REPL should keep reading lines (unclosed brackets or strings)."""
    try:
        tokens = Lexer(source).tokenize()
    except DeltaSyntaxError as err:
        return err.message.startswith("unterminated")
    depth = 0
    for tok in tokens:
        if tok.type in ("(", "[", "{"):
            depth += 1
        elif tok.type in (")", "]", "}"):
            depth -= 1
    return depth > 0


SHELL_WORDS = ("py", "python", "python3", "delta", "pip", "cd", "dir", "ls", "git")


def looks_like_shell_command(line):
    """Spot terminal commands typed into the REPL by mistake."""
    words = line.split()
    if not words or words[0].lower() not in SHELL_WORDS:
        return False
    if len(words) < 2:
        return False
    arg = words[1][0]
    return arg.isalnum() or arg in "-\\/~"


def repl(shell=None):
    if sys.platform == "win32":
        os.system("")  # turns on color support in older Windows consoles
    quit_key = "Ctrl-Z then Enter" if sys.platform == "win32" else "Ctrl-D"
    print(f"DeltaScript {__version__}. Type 'help' for help, 'exit' or {quit_key} to quit.")
    interp = Interpreter()
    shell = shell or Shell(store_path=default_store_path())
    shell.interp = interp
    buffer = []
    command_buffer = []
    try:
        while True:
            try:
                line = input(shell.prompt("... " if buffer or command_buffer else "δ> "))
            except EOFError:
                print()
                return 0
            except KeyboardInterrupt:
                print()
                buffer = []
                continue
            if command_buffer:
                # A multi-line command, e.g. `define name {` ... `}`
                command_buffer.append(line)
                joined = "\n".join(command_buffer)
                if needs_more_input(joined):
                    continue
                command_buffer = []
                line = joined
            elif not buffer and shell.is_command(line.strip()) and needs_more_input(line):
                command_buffer = [line]
                continue
            stripped = line.strip()
            if not buffer:
                if stripped in ("exit", "quit"):
                    return 0
                if stripped == "help()":
                    stripped = line = "help"
                if shell.is_command(stripped):
                    try:
                        if shell.run(stripped) is EXIT:
                            return 0
                    except ExitSignal as sig:
                        return sig.code
                    except CommandError as err:
                        print(f"error: {err}")
                    except OSError as err:
                        print(f"error: {err.strerror or err}")
                    except KeyboardInterrupt:
                        print("\ncancelled")
                    except EOFError:
                        print("\ncancelled")
                    except Exception as err:
                        print(f"error: something went wrong inside '{stripped.split()[0]}': {err!r}")
                    continue
                if looks_like_shell_command(line):
                    print("That looks like a terminal command, but you're inside DeltaScript.\n"
                          "Type 'exit' to go back to your terminal, then run it there.")
                    continue
            buffer.append(line)
            source = "\n".join(buffer)
            if needs_more_input(source):
                continue
            buffer = []
            if not source.strip():
                continue
            try:
                result = interp.run_repl(source)
            except DeltaError as err:
                print(format_error(err, source, "<repl>"))
                continue
            except ExitSignal as sig:
                return sig.code
            except KeyboardInterrupt:
                print("\ninterrupted")
                continue
            except Exception as err:
                print(f"error: something went wrong inside DeltaScript: {err!r}")
                continue
            if result is not _NOTHING and result is not None:
                print(repr_value(result))
    finally:
        if shell.color:
            sys.stdout.write(RESET)
            sys.stdout.flush()


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        return repl()
    first = argv[0]
    if first in ("-h", "--help"):
        print(USAGE)
        return 0
    if first in ("-v", "--version"):
        print(f"DeltaScript {__version__}")
        return 0
    if first == "test":
        if len(argv) != 2:
            print("usage: delta test file.ds", file=sys.stderr)
            return 2
        from .testing import run_tests
        if sys.platform == "win32":
            os.system("")
        failures = run_tests(argv[1], sys.stdout, color=sys.stdout.isatty())
        return 1 if failures else 0
    if first == "-e":
        if len(argv) < 2:
            print(USAGE, file=sys.stderr)
            return 2
        return run_source(argv[1], "<-e>", argv[2:])
    try:
        with open(first, encoding="utf-8") as f:
            source = f.read()
    except OSError as err:
        print(f"delta: cannot open '{first}': {err.strerror}", file=sys.stderr)
        return 2
    return run_source(source, first, argv[1:])
