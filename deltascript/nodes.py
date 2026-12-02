"""Syntax tree node definitions."""

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass(eq=False)
class Node:
    pass


# -- expressions ---------------------------------------------------------

@dataclass(eq=False)
class Literal(Node):
    value: Any
    line: int = 0


@dataclass(eq=False)
class Template(Node):
    parts: list          # str or expression nodes
    line: int = 0


@dataclass(eq=False)
class Var(Node):
    name: str
    line: int = 0


@dataclass(eq=False)
class Unary(Node):
    op: str
    operand: Node
    line: int = 0


@dataclass(eq=False)
class Binary(Node):
    op: str
    left: Node
    right: Node
    line: int = 0


@dataclass(eq=False)
class Logical(Node):
    op: str              # "and" / "or"
    left: Node
    right: Node
    line: int = 0


@dataclass(eq=False)
class Ternary(Node):
    cond: Node
    then: Node
    else_: Node
    line: int = 0


@dataclass(eq=False)
class Assign(Node):
    target: Node         # Var, Index or Attr
    op: str              # "=", "+=", ...
    value: Node
    line: int = 0


@dataclass(eq=False)
class Call(Node):
    callee: Node
    args: list
    line: int = 0


@dataclass(eq=False)
class Index(Node):
    obj: Node
    index: Node
    line: int = 0


@dataclass(eq=False)
class Attr(Node):
    obj: Node
    name: str
    line: int = 0


@dataclass(eq=False)
class ListLit(Node):
    items: list
    line: int = 0


@dataclass(eq=False)
class MapLit(Node):
    entries: list        # (key node, value node) pairs
    line: int = 0


@dataclass(eq=False)
class FnExpr(Node):
    name: Optional[str]
    params: list
    body: Any            # list of statements, or one expression if is_expr
    is_expr: bool
    line: int = 0


@dataclass(eq=False)
class RangeExpr(Node):
    start: Node
    end: Node
    inclusive: bool
    line: int = 0


# -- statements ----------------------------------------------------------

@dataclass(eq=False)
class Let(Node):
    name: str
    value: Optional[Node]
    is_const: bool
    line: int = 0


@dataclass(eq=False)
class ExprStmt(Node):
    expr: Node
    line: int = 0


@dataclass(eq=False)
class Block(Node):
    stmts: list
    line: int = 0


@dataclass(eq=False)
class If(Node):
    cond: Node
    then: Block
    else_: Optional[Node]   # Block, If or None
    line: int = 0


@dataclass(eq=False)
class While(Node):
    cond: Node
    body: Block
    line: int = 0


@dataclass(eq=False)
class For(Node):
    first: str
    second: Optional[str]
    iterable: Node
    body: Block
    line: int = 0


@dataclass(eq=False)
class Return(Node):
    value: Optional[Node]
    line: int = 0


@dataclass(eq=False)
class Break(Node):
    line: int = 0


@dataclass(eq=False)
class Continue(Node):
    line: int = 0


@dataclass(eq=False)
class Throw(Node):
    value: Node
    line: int = 0


@dataclass(eq=False)
class Try(Node):
    body: Block
    name: Optional[str]
    handler: Block
    line: int = 0
