"""Turns tokens into a syntax tree (a Pratt parser for expressions).

Statements end at a newline or a `;`. Inside (), [] and map literals,
newlines are ignored, so long expressions can be split across lines there.
"""

from . import nodes as n
from .errors import DeltaSyntaxError
from .lexer import Interpolation, Lexer

ASSIGN_OPS = {"=", "+=", "-=", "*=", "/=", "%=", "**="}

PREC_ASSIGN = 1
PREC_TERNARY = 2
PREC_OR = 3
PREC_AND = 4
PREC_EQUALITY = 5
PREC_COMPARE = 6
PREC_RANGE = 7
PREC_ADD = 8
PREC_MUL = 9
PREC_UNARY = 10
PREC_POWER = 11
PREC_POSTFIX = 12

INFIX_PREC = {
    **{op: PREC_ASSIGN for op in ASSIGN_OPS},
    "?": PREC_TERNARY,
    "or": PREC_OR,
    "and": PREC_AND,
    "==": PREC_EQUALITY, "!=": PREC_EQUALITY,
    "<": PREC_COMPARE, "<=": PREC_COMPARE, ">": PREC_COMPARE, ">=": PREC_COMPARE,
    "in": PREC_COMPARE,
    "..": PREC_RANGE, "..=": PREC_RANGE,
    "+": PREC_ADD, "-": PREC_ADD,
    "*": PREC_MUL, "/": PREC_MUL, "%": PREC_MUL,
    "**": PREC_POWER,
    "(": PREC_POSTFIX, "[": PREC_POSTFIX, ".": PREC_POSTFIX,
}

RIGHT_ASSOC = ASSIGN_OPS | {"**"}


def describe(tok):
    if tok.type == "EOF":
        return "end of input"
    if tok.type == "IDENT":
        return f"'{tok.value}'"
    if tok.type in ("STRING", "TEMPLATE"):
        return "a string"
    if tok.type == "NUMBER":
        return f"number {tok.value}"
    return f"'{tok.value}'"


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0
        # Top of stack: do newlines end expressions here? (True in blocks, False in brackets)
        self.newline_ends = [True]
        self.loop_depth = 0
        self.fn_depth = 0

    # -- token helpers ---------------------------------------------------

    def peek(self, k=0):
        return self.tokens[min(self.pos + k, len(self.tokens) - 1)]

    def advance(self):
        tok = self.tokens[self.pos]
        if tok.type != "EOF":
            self.pos += 1
        return tok

    def check(self, typ):
        return self.peek().type == typ

    def match(self, typ):
        if self.check(typ):
            return self.advance()
        return None

    def expect(self, typ, what=None):
        tok = self.peek()
        if tok.type != typ:
            raise self.error(tok, f"expected {what or repr(typ)} but found {describe(tok)}")
        return self.advance()

    def error(self, tok, message):
        return DeltaSyntaxError(message, tok.line)

    # -- program & statements -------------------------------------------

    def parse_program(self):
        stmts = []
        while not self.check("EOF"):
            stmts.append(self.statement())
        return stmts

    def statement(self):
        tok = self.peek()
        t = tok.type
        if t in ("let", "const"):
            stmt = self.let_stmt()
        elif t == "fn" and self.peek(1).type == "IDENT":
            return self.fn_decl()
        elif t == "if":
            return self.if_stmt()
        elif t == "while":
            return self.while_stmt()
        elif t == "for":
            return self.for_stmt()
        elif t == "try":
            return self.try_stmt()
        elif t == "{":
            stmts = self.block()
            self.match(";")
            return n.Block(stmts, tok.line)
        elif t == "return":
            stmt = self.return_stmt()
        elif t in ("break", "continue"):
            self.advance()
            if self.loop_depth == 0:
                raise self.error(tok, f"'{t}' outside of a loop")
            stmt = n.Break(tok.line) if t == "break" else n.Continue(tok.line)
        elif t == "throw":
            self.advance()
            stmt = n.Throw(self.expression(), tok.line)
        else:
            stmt = n.ExprStmt(self.expression(), tok.line)
        self.end_statement()
        return stmt

    def end_statement(self):
        if self.match(";"):
            return
        tok = self.peek()
        if tok.type in ("}", "EOF") or tok.nl_before:
            return
        raise self.error(tok, f"expected a newline or ';' before {describe(tok)}")

    def block(self):
        self.expect("{", "'{'")
        self.newline_ends.append(True)
        stmts = []
        while not self.check("}"):
            if self.check("EOF"):
                raise self.error(self.peek(), "expected '}' but reached end of input")
            stmts.append(self.statement())
        self.advance()
        self.newline_ends.pop()
        return stmts

    def let_stmt(self):
        kw = self.advance()
        name = self.expect("IDENT", "a variable name").value
        value = None
        if self.match("="):
            value = self.expression()
            if isinstance(value, n.FnExpr) and value.name is None:
                value.name = name
        elif kw.type == "const":
            raise self.error(self.peek(), f"const '{name}' needs a value")
        return n.Let(name, value, kw.type == "const", kw.line)

    def fn_decl(self):
        kw = self.advance()
        name = self.advance().value
        fn = self.fn_rest(name, kw.line)
        self.match(";")
        return n.Let(name, fn, False, kw.line)

    def fn_rest(self, name, line):
        """Parse `(params) { body }` or `(params) => expr` after `fn [name]`."""
        self.expect("(", "'(' after fn")
        self.newline_ends.append(False)
        params = []
        while not self.check(")"):
            p = self.expect("IDENT", "a parameter name")
            if p.value in params:
                raise self.error(p, f"duplicate parameter '{p.value}'")
            params.append(p.value)
            if not self.match(","):
                break
        self.expect(")", "')'")
        self.newline_ends.pop()

        saved_loop = self.loop_depth
        self.loop_depth = 0
        self.fn_depth += 1
        try:
            if self.match("=>"):
                self.newline_ends.append(True)
                body = self.expression()
                self.newline_ends.pop()
                return n.FnExpr(name, params, body, True, line)
            if not self.check("{"):
                raise self.error(self.peek(), f"expected '{{' or '=>' but found {describe(self.peek())}")
            return n.FnExpr(name, params, self.block(), False, line)
        finally:
            self.loop_depth = saved_loop
            self.fn_depth -= 1

    def if_stmt(self):
        kw = self.advance()
        cond = self.expression()
        then_tok = self.peek()
        then = n.Block(self.block(), then_tok.line)
        else_ = None
        if self.match("else"):
            if self.check("if"):
                else_ = self.if_stmt()
                return n.If(cond, then, else_, kw.line)
            else_tok = self.peek()
            else_ = n.Block(self.block(), else_tok.line)
        self.match(";")
        return n.If(cond, then, else_, kw.line)

    def loop_body(self):
        tok = self.peek()
        self.loop_depth += 1
        try:
            return n.Block(self.block(), tok.line)
        finally:
            self.loop_depth -= 1

    def while_stmt(self):
        kw = self.advance()
        cond = self.expression()
        body = self.loop_body()
        self.match(";")
        return n.While(cond, body, kw.line)

    def for_stmt(self):
        kw = self.advance()
        first = self.expect("IDENT", "a loop variable name").value
        second = None
        if self.match(","):
            second = self.expect("IDENT", "a second loop variable name").value
        self.expect("in", "'in'")
        iterable = self.expression()
        body = self.loop_body()
        self.match(";")
        return n.For(first, second, iterable, body, kw.line)

    def try_stmt(self):
        kw = self.advance()
        body_tok = self.peek()
        body = n.Block(self.block(), body_tok.line)
        self.expect("catch", "'catch' after try block")
        name = None
        if self.check("IDENT"):
            name = self.advance().value
        handler_tok = self.peek()
        handler = n.Block(self.block(), handler_tok.line)
        self.match(";")
        return n.Try(body, name, handler, kw.line)

    def return_stmt(self):
        kw = self.advance()
        if self.fn_depth == 0:
            raise self.error(kw, "'return' outside of a function")
        nxt = self.peek()
        if nxt.type in (";", "}", "EOF") or nxt.nl_before:
            return n.Return(None, kw.line)
        return n.Return(self.expression(), kw.line)

    # -- expressions -----------------------------------------------------

    def expression(self, min_prec=0):
        tok = self.advance()
        left = self.prefix(tok)
        while True:
            tok = self.peek()
            prec = INFIX_PREC.get(tok.type)
            if prec is None or prec <= min_prec:
                break
            # A newline ends the expression, except before `.` (method chains).
            if tok.nl_before and self.newline_ends[-1] and tok.type != ".":
                break
            self.advance()
            left = self.infix(tok, left, prec)
        return left

    def prefix(self, tok):
        t = tok.type
        if t == "NUMBER" or t == "STRING":
            return n.Literal(tok.value, tok.line)
        if t == "TEMPLATE":
            return self.template(tok)
        if t == "true":
            return n.Literal(True, tok.line)
        if t == "false":
            return n.Literal(False, tok.line)
        if t == "nil":
            return n.Literal(None, tok.line)
        if t == "IDENT":
            return n.Var(tok.value, tok.line)
        if t == "(":
            self.newline_ends.append(False)
            expr = self.expression()
            self.expect(")", "')'")
            self.newline_ends.pop()
            return expr
        if t == "[":
            return n.ListLit(self.sequence("]"), tok.line)
        if t == "{":
            return self.map_literal(tok)
        if t == "fn":
            name = None
            if self.check("IDENT"):
                name = self.advance().value
            return self.fn_rest(name, tok.line)
        if t == "-":
            return n.Unary("-", self.expression(PREC_UNARY), tok.line)
        if t == "!":
            return n.Unary("not", self.expression(PREC_UNARY), tok.line)
        if t == "not":
            return n.Unary("not", self.expression(PREC_AND), tok.line)
        raise self.error(tok, f"expected an expression but found {describe(tok)}")

    def infix(self, tok, left, prec):
        t = tok.type
        if t in ASSIGN_OPS:
            if not isinstance(left, (n.Var, n.Index, n.Attr)):
                raise self.error(tok, "can only assign to a variable, index or field")
            value = self.expression(prec - 1)
            if t == "=" and isinstance(left, n.Var) and isinstance(value, n.FnExpr) and value.name is None:
                value.name = left.name
            return n.Assign(left, t, value, tok.line)
        if t == "?":
            self.newline_ends.append(False)
            then = self.expression()
            self.expect(":", "':' in ternary expression")
            self.newline_ends.pop()
            else_ = self.expression(PREC_TERNARY - 1)
            return n.Ternary(left, then, else_, tok.line)
        if t in ("and", "or"):
            return n.Logical(t, left, self.expression(prec), tok.line)
        if t in ("..", "..="):
            return n.RangeExpr(left, self.expression(prec), t == "..=", tok.line)
        if t == "(":
            return n.Call(left, self.sequence(")"), tok.line)
        if t == "[":
            self.newline_ends.append(False)
            index = self.expression()
            self.expect("]", "']'")
            self.newline_ends.pop()
            return n.Index(left, index, tok.line)
        if t == ".":
            name = self.expect("IDENT", "a field or method name after '.'")
            return n.Attr(left, name.value, tok.line)
        right = self.expression(prec - 1 if t in RIGHT_ASSOC else prec)
        return n.Binary(t, left, right, tok.line)

    def sequence(self, close):
        """Comma-separated expressions up to `close` (the opener is already consumed)."""
        self.newline_ends.append(False)
        items = []
        while not self.check(close):
            items.append(self.expression())
            if not self.match(","):
                break
        self.expect(close, f"',' or '{close}'")
        self.newline_ends.pop()
        return items

    def map_literal(self, open_tok):
        self.newline_ends.append(False)
        entries = []
        while not self.check("}"):
            key_tok = self.peek()
            if key_tok.type in ("IDENT", "STRING", "NUMBER"):
                self.advance()
                key = n.Literal(key_tok.value, key_tok.line)
            elif key_tok.type == "[":
                self.advance()
                key = self.expression()
                self.expect("]", "']'")
            else:
                raise self.error(key_tok, f"expected a map key but found {describe(key_tok)}")
            self.expect(":", "':' after map key")
            entries.append((key, self.expression()))
            if not self.match(","):
                break
        self.expect("}", "',' or '}'")
        self.newline_ends.pop()
        return n.MapLit(entries, open_tok.line)

    def template(self, tok):
        parts = []
        for part in tok.value:
            if isinstance(part, Interpolation):
                sub = Parser(Lexer(part.source, part.line, part.col).tokenize())
                sub.newline_ends = [False]
                expr = sub.expression()
                if not sub.check("EOF"):
                    raise sub.error(sub.peek(), f"unexpected {describe(sub.peek())} in string interpolation")
                parts.append(expr)
            else:
                parts.append(part)
        return n.Template(parts, tok.line)


def parse(source):
    return Parser(Lexer(source).tokenize()).parse_program()
