"""Turns DeltaScript source text into a list of tokens."""

from dataclasses import dataclass

from .errors import DeltaSyntaxError

KEYWORDS = {
    "let", "const", "fn", "return", "if", "else", "while", "for", "in",
    "break", "continue", "true", "false", "nil", "and", "or", "not",
    "try", "catch", "throw", "match", "struct", "enum", "defer", "import",
}

# Longest operators first so that "**=" wins over "**" and "*".
OPERATORS = [
    "**=", "...", "..=",
    "==", "!=", "<=", ">=", "+=", "-=", "*=", "/=", "%=", "**", "..", "=>",
    "&&", "||", "??",
    "+", "-", "*", "/", "%", "<", ">", "=", "!", "(", ")", "{", "}", "[",
    "]", ",", ".", ":", ";", "?", "|",
]

OPERATOR_ALIASES = {"&&": "and", "||": "or"}

ESCAPES = {
    "n": "\n", "t": "\t", "r": "\r", "0": "\0", "\\": "\\",
    '"': '"', "'": "'", "{": "{", "}": "}",
}

DIGITS = "0123456789"


def _is_digit(c):
    return c != "" and c in DIGITS


@dataclass
class Token:
    type: str          # "NUMBER", "STRING", "TEMPLATE", "IDENT", "EOF", a keyword or an operator
    value: object
    line: int
    col: int
    nl_before: bool = False   # was there a line break between this token and the previous one?


@dataclass
class Interpolation:
    """The source of one `{expr}` inside a double-quoted string."""
    source: str
    line: int
    col: int


class Lexer:
    def __init__(self, source, line=1, col=1):
        self.src = source
        self.i = 0
        self.line = line
        self.col = col

    # -- helpers ---------------------------------------------------------

    def error(self, message, line=None):
        return DeltaSyntaxError(message, self.line if line is None else line)

    def at_end(self):
        return self.i >= len(self.src)

    def peek(self, k=0):
        j = self.i + k
        return self.src[j] if j < len(self.src) else ""

    def advance(self):
        c = self.src[self.i]
        self.i += 1
        if c == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return c

    # -- main loop -------------------------------------------------------

    def tokenize(self):
        tokens = []
        if self.src.startswith("#!"):  # allow a shebang line
            while not self.at_end() and self.peek() != "\n":
                self.advance()
        while True:
            nl = self.skip_trivia()
            line, col = self.line, self.col
            if self.at_end():
                tokens.append(Token("EOF", None, line, col, True))
                return tokens
            c = self.peek()
            if _is_digit(c):
                typ, value = self.number()
            elif c.isalpha() or c == "_":
                typ, value = self.identifier()
            elif c in "\"'":
                typ, value = self.string(c)
            else:
                typ, value = self.operator()
            tokens.append(Token(typ, value, line, col, nl))

    def skip_trivia(self):
        """Skip whitespace and comments. Returns True if a newline was crossed."""
        saw_newline = False
        while not self.at_end():
            c = self.peek()
            if c == "\n":
                saw_newline = True
                self.advance()
            elif c in " \t\r":
                self.advance()
            elif c == "/" and self.peek(1) == "/":
                while not self.at_end() and self.peek() != "\n":
                    self.advance()
            elif c == "/" and self.peek(1) == "*":
                start = self.line
                self.advance()
                self.advance()
                while not (self.peek() == "*" and self.peek(1) == "/"):
                    if self.at_end():
                        raise self.error("unterminated block comment", start)
                    if self.advance() == "\n":
                        saw_newline = True
                self.advance()
                self.advance()
            else:
                break
        return saw_newline

    # -- token kinds -----------------------------------------------------

    def number(self):
        start = self.i
        while _is_digit(self.peek()) or self.peek() == "_":
            self.advance()
        is_float = False
        if self.peek() == "." and _is_digit(self.peek(1)):
            is_float = True
            self.advance()
            while _is_digit(self.peek()) or self.peek() == "_":
                self.advance()
        if self.peek() in ("e", "E") and (
            _is_digit(self.peek(1))
            or (self.peek(1) in ("+", "-") and _is_digit(self.peek(2)))
        ):
            is_float = True
            self.advance()
            if self.peek() in ("+", "-"):
                self.advance()
            while _is_digit(self.peek()):
                self.advance()
        text = self.src[start:self.i]
        if self.peek().isalpha() or self.peek() == "_" or text.endswith("_"):
            raise self.error(f"invalid number '{text}{self.peek()}'")
        text = text.replace("_", "")
        return "NUMBER", float(text) if is_float else int(text)

    def identifier(self):
        start = self.i
        while self.peek().isalnum() or self.peek() == "_":
            self.advance()
        text = self.src[start:self.i]
        return (text if text in KEYWORDS else "IDENT"), text

    def string(self, quote):
        start_line = self.line
        self.advance()
        parts, buf = [], []
        while True:
            if self.at_end():
                raise self.error("unterminated string", start_line)
            c = self.advance()
            if c == quote:
                break
            if c == "\\":
                if self.at_end():
                    raise self.error("unterminated string", start_line)
                e = self.advance()
                if e not in ESCAPES:
                    raise self.error(f"unknown escape sequence '\\{e}'")
                buf.append(ESCAPES[e])
            elif c == "{" and quote == '"':
                if buf:
                    parts.append("".join(buf))
                    buf = []
                line, col = self.line, self.col
                source = self.interpolation_source()
                if not source.strip():
                    raise self.error("empty '{}' in string (use \\{ for a literal brace)", line)
                parts.append(Interpolation(source, line, col))
            else:
                buf.append(c)
        if buf or not parts:
            parts.append("".join(buf))
        if all(isinstance(p, str) for p in parts):
            return "STRING", "".join(parts)
        return "TEMPLATE", parts

    def interpolation_source(self):
        """Read up to the `}` that closes an interpolation, skipping nested strings."""
        start, start_line, depth = self.i, self.line, 0
        while True:
            if self.at_end():
                raise self.error("unterminated '{' in string", start_line)
            c = self.peek()
            if c in "\"'":
                quote = self.advance()
                while True:
                    if self.at_end():
                        raise self.error("unterminated string", start_line)
                    d = self.advance()
                    if d == "\\" and not self.at_end():
                        self.advance()
                    elif d == quote:
                        break
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                if depth == 0:
                    source = self.src[start:self.i]
                    self.advance()
                    return source
                depth -= 1
            self.advance()

    def operator(self):
        for op in OPERATORS:
            if self.src.startswith(op, self.i):
                for _ in op:
                    self.advance()
                return OPERATOR_ALIASES.get(op, op), op
        raise self.error(f"unexpected character '{self.peek()}'")


def tokenize(source):
    return Lexer(source).tokenize()
