"""DeltaScript: a small, friendly scripting language."""

from .errors import DeltaError, DeltaRuntimeError, DeltaSyntaxError, format_error
from .interpreter import Interpreter
from .parser import parse

__version__ = "0.1.0"

__all__ = [
    "DeltaError", "DeltaRuntimeError", "DeltaSyntaxError", "Interpreter",
    "format_error", "parse", "run", "__version__",
]


def run(source, out=None):
    """Run DeltaScript source code and return the interpreter (for inspecting globals)."""
    interp = Interpreter(out=out)
    interp.run(source)
    return interp
