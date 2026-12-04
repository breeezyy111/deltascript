"""Runtime values and the operations defined on them.

DeltaScript values map onto Python values:
    nil -> None, bool -> bool, number -> int/float, string -> str,
    list -> list, map -> dict, range -> range,
    function -> DSFunction (user-defined) or Builtin (native).
"""

import math

from .errors import DeltaRuntimeError


class DSFunction:
    __slots__ = ("name", "params", "body", "is_expr", "closure", "defaults", "rest", "required")

    def __init__(self, name, params, body, is_expr, closure, defaults=None, rest=None):
        self.name = name
        self.params = params
        self.body = body
        self.is_expr = is_expr
        self.closure = closure
        self.defaults = defaults or [None] * len(params)
        self.rest = rest
        self.required = next((i for i, d in enumerate(self.defaults) if d is not None), len(params))

    def display(self):
        return f"{self.name}()" if self.name else "anonymous function"

    def signature(self):
        parts = [p if d is None else f"{p} = ..." for p, d in zip(self.params, self.defaults)]
        if self.rest:
            parts.append("..." + self.rest)
        return f"{self.name or 'fn'}({', '.join(parts)})"


class BoundMethod:
    """A struct's method attached to one instance (`self`)."""
    __slots__ = ("fn", "obj")

    def __init__(self, fn, obj):
        self.fn = fn
        self.obj = obj

    def display(self):
        return f"{self.obj.type.name}.{self.fn.name}()"


class StructType:
    __slots__ = ("name", "fields", "defaults", "methods", "env")

    def __init__(self, name, fields, defaults, methods, env):
        self.name = name
        self.fields = fields
        self.defaults = defaults
        self.methods = methods
        self.env = env

    def display(self):
        return f"{self.name}()"


class StructInstance:
    __slots__ = ("type", "fields")

    def __init__(self, struct_type, fields):
        self.type = struct_type
        self.fields = fields


class EnumType:
    __slots__ = ("name", "members")

    def __init__(self, name, member_names):
        self.name = name
        self.members = {m: EnumValue(self, m, i) for i, m in enumerate(member_names)}


class EnumValue:
    __slots__ = ("enum", "name", "index")

    def __init__(self, enum, name, index):
        self.enum = enum
        self.name = name
        self.index = index


class DSSet:
    """A set that remembers insertion order (so printing is predictable)."""
    __slots__ = ("items",)

    def __init__(self, values=()):
        self.items = {}
        for v in values:
            self.items[check_key(v, "set items")] = None

    def __iter__(self):
        return iter(list(self.items))

    def __len__(self):
        return len(self.items)


class Builtin:
    __slots__ = ("name", "func", "min_args", "max_args")

    def __init__(self, name, func, min_args, max_args):
        self.name = name
        self.func = func          # func(interpreter, *args)
        self.min_args = min_args
        self.max_args = max_args  # None means unlimited

    def display(self):
        return f"{self.name}()"


def is_num(v):
    t = type(v)
    return t is int or t is float


def is_callable(v):
    return isinstance(v, (DSFunction, Builtin, BoundMethod, StructType))


def type_name(v):
    if v is None:
        return "nil"
    t = type(v)
    if t is bool:
        return "bool"
    if t is int or t is float:
        return "number"
    if t is str:
        return "string"
    if t is list:
        return "list"
    if t is dict:
        return "map"
    if t is range:
        return "range"
    if t is StructInstance:
        return v.type.name
    if t is EnumValue:
        return v.enum.name
    if t is StructType:
        return "struct"
    if t is EnumType:
        return "enum"
    if t is DSSet:
        return "set"
    if is_callable(v):
        return "function"
    return t.__name__


def truthy(v):
    """Only `nil` and `false` are falsy."""
    return not (v is None or v is False)


def to_int(v, what="value"):
    """Accept an integer, or a float with no fractional part."""
    if type(v) is int:
        return v
    if type(v) is float and v.is_integer():
        return int(v)
    raise DeltaRuntimeError(f"{what} must be a whole number, got {repr_value(v)}")


# -- formatting ----------------------------------------------------------

def format_number(x):
    if type(x) is int:
        return str(x)
    if math.isnan(x):
        return "nan"
    if math.isinf(x):
        return "inf" if x > 0 else "-inf"
    if x.is_integer() and abs(x) < 1e16:
        return str(int(x))
    return repr(x)


def quote_string(s):
    s = (s.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
          .replace("\t", "\\t").replace("\r", "\\r").replace("{", "\\{"))
    return f'"{s}"'


def _is_identifier(s):
    return s.isidentifier()


def repr_value(v, _seen=None):
    """How a value looks inside a list/map, or when the REPL echoes it."""
    if v is None:
        return "nil"
    if v is True:
        return "true"
    if v is False:
        return "false"
    if is_num(v):
        return format_number(v)
    if type(v) is str:
        return quote_string(v)
    if type(v) is range:
        if v.step == 1:
            return f"{v.start}..{v.stop}"
        return f"range({v.start}, {v.stop}, {v.step})"
    if isinstance(v, DSFunction):
        return f"<fn {v.name}>" if v.name else "<fn>"
    if isinstance(v, Builtin):
        return f"<builtin {v.name}>"
    if type(v) is BoundMethod:
        return f"<method {v.obj.type.name}.{v.fn.name}>"
    if type(v) is StructType:
        return f"<struct {v.name}>"
    if type(v) is EnumType:
        return f"<enum {v.name}>"
    if type(v) is EnumValue:
        return f"{v.enum.name}.{v.name}"
    _seen = _seen or set()
    if id(v) in _seen:
        return "[...]" if type(v) is list else "{...}"
    _seen = _seen | {id(v)}
    if type(v) is list:
        return "[" + ", ".join(repr_value(x, _seen) for x in v) + "]"
    if type(v) is DSSet:
        return "set(" + ", ".join(repr_value(x, _seen) for x in v.items) + ")"
    if type(v) in (dict, StructInstance):
        fields = v if type(v) is dict else v.fields
        prefix = "" if type(v) is dict else v.type.name + " "
        if not fields:
            return prefix + "{}"
        items = []
        for k, val in fields.items():
            key = k if type(k) is str and _is_identifier(k) else repr_value(k)
            items.append(f"{key}: {repr_value(val, _seen)}")
        return prefix + "{ " + ", ".join(items) + " }"
    return str(v)


def to_str(v):
    """How a value looks when printed or interpolated into a string."""
    return v if type(v) is str else repr_value(v)


# -- equality & comparison -----------------------------------------------

def ds_equal(a, b):
    if is_num(a) and is_num(b):
        return a == b
    if type(a) is not type(b):
        return False
    if type(a) is list:
        return len(a) == len(b) and all(ds_equal(x, y) for x, y in zip(a, b))
    if type(a) is dict:
        return a.keys() == b.keys() and all(ds_equal(a[k], b[k]) for k in a)
    if type(a) is StructInstance:
        return a.type is b.type and ds_equal(a.fields, b.fields)
    if type(a) is DSSet:
        return a.items.keys() == b.items.keys()
    if type(a) is BoundMethod:
        return a.fn is b.fn and a.obj is b.obj
    if isinstance(a, (DSFunction, Builtin, StructType, EnumType, EnumValue)):
        return a is b
    return a == b


def compare(op, a, b):
    if not ((is_num(a) and is_num(b)) or (type(a) is str and type(b) is str)):
        raise DeltaRuntimeError(
            f"cannot compare {type_name(a)} and {type_name(b)} with '{op}'")
    if op == "<":
        return a < b
    if op == "<=":
        return a <= b
    if op == ">":
        return a > b
    return a >= b


def ds_cmp(a, b):
    """Three-way comparison used for sorting."""
    if compare("<", a, b):
        return -1
    if compare(">", a, b):
        return 1
    return 0


def check_key(k, what="map keys"):
    if k is not None and type(k) not in (str, int, float, bool, EnumValue):
        raise DeltaRuntimeError(f"{what} must be strings, numbers, bools, enum values or nil, "
                                f"not {type_name(k)}")
    return k


def contains(container, item):
    if type(container) is str:
        if type(item) is not str:
            raise DeltaRuntimeError(f"cannot check for a {type_name(item)} in a string")
        return item in container
    if type(container) is list:
        return any(ds_equal(item, x) for x in container)
    if type(container) is dict:
        return check_key(item) in container
    if type(container) is range:
        return is_num(item) and item in container
    if type(container) is DSSet:
        return check_key(item, "set items") in container.items
    raise DeltaRuntimeError(f"cannot use 'in' with a {type_name(container)}")


# -- arithmetic ----------------------------------------------------------

def _num_error(op, a, b):
    return DeltaRuntimeError(f"cannot use '{op}' on {type_name(a)} and {type_name(b)}")


def binary_op(op, a, b):
    if op == "+":
        if is_num(a) and is_num(b):
            return a + b
        if type(a) is str and type(b) is str:
            return a + b
        if type(a) is list and type(b) is list:
            return a + b
        if type(a) is str or type(b) is str:
            raise DeltaRuntimeError(
                f"cannot add {type_name(a)} and {type_name(b)} "
                f"(use str() or \"{{...}}\" interpolation to build strings)")
        raise _num_error(op, a, b)
    if op == "*":
        if is_num(a) and is_num(b):
            return a * b
        if type(a) in (str, list) and type(b) is int:
            return a * b
        if type(a) is int and type(b) in (str, list):
            return a * b
        raise _num_error(op, a, b)
    if op in ("==", "!="):
        eq = ds_equal(a, b)
        return eq if op == "==" else not eq
    if op in ("<", "<=", ">", ">="):
        return compare(op, a, b)
    if op == "in":
        return contains(b, a)

    if not (is_num(a) and is_num(b)):
        raise _num_error(op, a, b)
    if op == "-":
        return a - b
    if op == "/":
        if b == 0:
            raise DeltaRuntimeError("division by zero")
        result = a / b
        if type(a) is int and type(b) is int and result.is_integer():
            return a // b
        return result
    if op == "%":
        if b == 0:
            raise DeltaRuntimeError("modulo by zero")
        return a % b
    if op == "**":
        try:
            result = a ** b
        except ZeroDivisionError:
            raise DeltaRuntimeError("cannot raise zero to a negative power")
        except OverflowError:
            raise DeltaRuntimeError("number too large")
        if type(result) is complex:
            raise DeltaRuntimeError("result is not a real number")
        return result
    raise DeltaRuntimeError(f"unknown operator '{op}'")
