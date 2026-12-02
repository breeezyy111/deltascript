"""Error types and error formatting for DeltaScript."""


class DeltaError(Exception):
    """Base class for every error DeltaScript reports to the user."""

    kind = "error"

    def __init__(self, message, line=None):
        super().__init__(message)
        self.message = message
        self.line = line


class DeltaSyntaxError(DeltaError):
    kind = "syntax error"


class DeltaRuntimeError(DeltaError):
    kind = "runtime error"


def format_error(err, source=None, filename="<input>"):
    """Render an error with its location and the offending source line."""
    out = f"{err.kind}: {err.message}"
    if err.line is not None:
        out += f"\n  --> {filename}:{err.line}"
        if source is not None:
            lines = source.splitlines()
            if 1 <= err.line <= len(lines):
                width = len(str(err.line))
                out += f"\n {' ' * width} |"
                out += f"\n {err.line} | {lines[err.line - 1]}"
    return out
