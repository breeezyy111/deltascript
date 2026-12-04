"""Built-in functions, the `math` module, and methods on lists, strings and maps."""

import functools
import math
import random as _random
import time as _time
from decimal import ROUND_HALF_UP, Decimal

from .errors import DeltaRuntimeError
from .values import (
    Builtin, DSSet, EnumValue, StructInstance, check_key, contains, ds_cmp, ds_equal,
    format_number, is_callable, is_num, repr_value, to_int, to_str, truthy, type_name,
)

# -- registration helpers ------------------------------------------------

GLOBALS = {}
LIST_METHODS = {}
STRING_METHODS = {}
MAP_METHODS = {}
SET_METHODS = {}


def _register(table, name, min_args, max_args):
    def deco(func):
        table[name] = (func, min_args, max_args)
        return func
    return deco


def builtin(name, min_args=0, max_args=-1):
    """max_args=-1 means "same as min_args"; None means unlimited."""
    return _register(GLOBALS, name, min_args, min_args if max_args == -1 else max_args)


def method(table, name, min_args=0, max_args=-1):
    return _register(table, name, min_args, min_args if max_args == -1 else max_args)


def want(fname, value, kind):
    ok = {
        "number": is_num(value),
        "string": type(value) is str,
        "list": type(value) is list,
        "map": type(value) is dict,
        "function": is_callable(value),
        "whole number": type(value) is int or (type(value) is float and value.is_integer()),
    }[kind]
    if not ok:
        article = "an" if kind[0] in "aeiou" else "a"
        raise DeltaRuntimeError(f"{fname}() expects {article} {kind}, got {type_name(value)}")
    return int(value) if kind == "whole number" else value


def install(interp, argv):
    for name, (func, lo, hi) in GLOBALS.items():
        interp.builtins.define(name, Builtin(name, func, lo, hi), const=True)
    interp.builtins.define("math", _math_module(), const=True)
    for name, make in MODULES.items():
        interp.builtins.define(name, make(), const=True)
    interp.globals.define("args", list(argv))


MODULES = {}   # name -> function building the module map (json, file, folder, http)

_TABLES = {list: LIST_METHODS, str: STRING_METHODS, dict: MAP_METHODS, range: LIST_METHODS,
           DSSet: SET_METHODS}


def bind_method(obj, name):
    table = _TABLES.get(type(obj))
    if table is None or name not in table:
        return None
    if type(obj) is range:
        obj = list(obj)
    func, lo, hi = table[name]
    return Builtin(f"{type_name(obj)}.{name}", lambda interp, *args: func(interp, obj, *args), lo, hi)


# -- core functions ------------------------------------------------------

@builtin("print", 0, None)
def _print(interp, *args):
    interp.out.write(" ".join(to_str(a) for a in args) + "\n")


@builtin("help", 0, 1)
def _help(interp, *args):
    from .help import help_text
    interp.out.write(help_text(*args) + "\n")


@builtin("input", 0, 1)
def _input(interp, prompt=""):
    try:
        return interp.input_func(to_str(prompt))
    except EOFError:
        return None


@builtin("len", 1)
def _len(interp, v):
    if type(v) in (str, list, dict, range, DSSet):
        return len(v)
    raise DeltaRuntimeError(f"len() expects a string, list, map or range, got {type_name(v)}")


@builtin("type", 1)
def _type(interp, v):
    return type_name(v)


@builtin("str", 1)
def _str(interp, v):
    return to_str(v)


@builtin("repr", 1)
def _repr(interp, v):
    return repr_value(v)


def _parse_number(text):
    s = text.strip().replace("_", "")
    try:
        return int(s)
    except ValueError:
        pass
    try:
        f = float(s)
    except ValueError:
        return None
    return f


@builtin("num", 1)
def _num(interp, v):
    if is_num(v):
        return v
    if type(v) is str:
        result = _parse_number(v)
        if result is not None:
            return result
        raise DeltaRuntimeError(f"cannot convert {repr_value(v)} to a number")
    raise DeltaRuntimeError(f"cannot convert a {type_name(v)} to a number")


@builtin("int", 1)
def _int(interp, v):
    n = _num(interp, v)
    if math.isinf(n) or math.isnan(n):
        raise DeltaRuntimeError(f"cannot convert {format_number(n)} to a whole number")
    return int(n)


@builtin("bool", 1)
def _bool(interp, v):
    return truthy(v)


@builtin("list", 1)
def _list(interp, v):
    if type(v) in (list, str, range, DSSet):
        return list(v)
    if type(v) is dict:
        return list(v.keys())
    raise DeltaRuntimeError(f"cannot convert a {type_name(v)} to a list")


@builtin("set", 0, 1)
def _set(interp, items=None):
    if items is None:
        return DSSet()
    if type(items) in (list, str, range, DSSet):
        return DSSet(items)
    if type(items) is dict:
        return DSSet(items.keys())
    raise DeltaRuntimeError(f"set() expects a list, string, range or set, got {type_name(items)}")


@builtin("assert_eq", 2, 3)
def _assert_eq(interp, actual, expected, message=None):
    if not ds_equal(actual, expected):
        detail = f"expected {repr_value(expected)}, got {repr_value(actual)}"
        raise DeltaRuntimeError(f"{to_str(message)}: {detail}" if message is not None else detail)


@builtin("range", 1, 3)
def _range(interp, *args):
    ints = [to_int(a, "range() argument") for a in args]
    if len(ints) == 3 and ints[2] == 0:
        raise DeltaRuntimeError("range() step cannot be zero")
    return range(*ints)


@builtin("assert", 1, 2)
def _assert(interp, cond, message="assertion failed"):
    if not truthy(cond):
        raise DeltaRuntimeError(to_str(message))


@builtin("exit", 0, 1)
def _exit(interp, code=0):
    from .interpreter import ExitSignal
    raise ExitSignal(to_int(code, "exit code"))


@builtin("time", 0)
def _time_now(interp):
    return _time.time()


@builtin("sleep", 1)
def _sleep(interp, seconds):
    _time.sleep(want("sleep", seconds, "number"))


@builtin("random", 0)
def _rand(interp):
    return _random.random()


@builtin("random_int", 2)
def _rand_int(interp, lo, hi):
    return _random.randint(want("random_int", lo, "whole number"), want("random_int", hi, "whole number"))


@builtin("choice", 1)
def _choice(interp, items):
    want("choice", items, "list")
    if not items:
        raise DeltaRuntimeError("choice() called on an empty list")
    return _random.choice(items)


@builtin("chr", 1)
def _chr(interp, code):
    return chr(want("chr", code, "whole number"))


@builtin("ord", 1)
def _ord(interp, s):
    want("ord", s, "string")
    if len(s) != 1:
        raise DeltaRuntimeError("ord() expects a single character")
    return ord(s)


@builtin("read_file", 1)
def _read_file(interp, path):
    with open(want("read_file", path, "string"), encoding="utf-8") as f:
        return f.read()


@builtin("write_file", 2)
def _write_file(interp, path, text):
    with open(want("write_file", path, "string"), "w", encoding="utf-8") as f:
        f.write(to_str(text))


# -- numbers -------------------------------------------------------------

def _numbers(fname, args):
    if len(args) == 1 and type(args[0]) in (list, range):
        args = list(args[0])
    if not args:
        raise DeltaRuntimeError(f"{fname}() needs at least one value")
    for a in args:
        want(fname, a, "number")
    return args


@builtin("min", 1, None)
def _min(interp, *args):
    return min(_numbers("min", args))


@builtin("max", 1, None)
def _max(interp, *args):
    return max(_numbers("max", args))


@builtin("sum", 1)
def _sum(interp, items):
    if type(items) not in (list, range):
        raise DeltaRuntimeError(f"sum() expects a list, got {type_name(items)}")
    return sum(want("sum", x, "number") for x in items)


@builtin("abs", 1)
def _abs(interp, x):
    return abs(want("abs", x, "number"))


@builtin("floor", 1)
def _floor(interp, x):
    return math.floor(want("floor", x, "number"))


@builtin("ceil", 1)
def _ceil(interp, x):
    return math.ceil(want("ceil", x, "number"))


@builtin("sqrt", 1)
def _sqrt(interp, x):
    if want("sqrt", x, "number") < 0:
        raise DeltaRuntimeError("sqrt() of a negative number")
    return math.sqrt(x)


@builtin("round", 1, 2)
def _round(interp, x, digits=0):
    """Rounds halves away from zero (round(2.5) == 3), unlike Python."""
    want("round", x, "number")
    digits = want("round", digits, "whole number")
    if math.isinf(x) or math.isnan(x):
        return x
    result = Decimal(repr(x)).quantize(Decimal(1).scaleb(-digits), rounding=ROUND_HALF_UP)
    return int(result) if digits <= 0 else float(result)


def _math_module():
    def wrap(name, fn, nargs=1):
        def call(interp, *args):
            for a in args:
                want(name, a, "number")
            try:
                return fn(*args)
            except ValueError:
                raise DeltaRuntimeError(f"math.{name}() argument out of range")
        return Builtin(f"math.{name}", call, nargs, nargs)

    module = {"pi": math.pi, "e": math.e, "tau": math.tau, "inf": math.inf}

    def clamp(x, lo, hi):
        if lo > hi:
            raise DeltaRuntimeError("math.clamp(): the low limit is bigger than the high limit")
        return max(lo, min(hi, x))

    module["clamp"] = wrap("clamp", clamp, 3)
    module["lerp"] = wrap("lerp", lambda a, b, t: a + (b - a) * t, 3)
    module["sign"] = wrap("sign", lambda x: (x > 0) - (x < 0), 1)
    for name in ("sin", "cos", "tan", "asin", "acos", "atan", "exp", "log10", "log2"):
        module[name] = wrap(name, getattr(math, name))
    module["log"] = wrap("log", math.log)
    module["atan2"] = wrap("atan2", math.atan2, 2)
    module["hypot"] = wrap("hypot", math.hypot, 2)
    for name in ("abs", "floor", "ceil", "sqrt", "round", "min", "max"):
        func, lo, hi = GLOBALS[name]
        module[name] = Builtin(f"math.{name}", func, lo, hi)
    return module


# -- list methods --------------------------------------------------------

L = LIST_METHODS


def _slice(seq, start, end):
    start = to_int(start, "slice start")
    end = len(seq) if end is None else to_int(end, "slice end")
    return seq[start:end]


@method(L, "len")
def _l_len(interp, xs):
    return len(xs)


@method(L, "is_empty")
def _l_is_empty(interp, xs):
    return not xs


@method(L, "push", 1)
def _l_push(interp, xs, item):
    xs.append(item)
    return xs


@method(L, "pop")
def _l_pop(interp, xs):
    if not xs:
        raise DeltaRuntimeError("pop() from an empty list")
    return xs.pop()


@method(L, "insert", 2)
def _l_insert(interp, xs, index, item):
    xs.insert(to_int(index, "index"), item)
    return xs


@method(L, "remove_at", 1)
def _l_remove_at(interp, xs, index):
    i = to_int(index, "index")
    if not -len(xs) <= i < len(xs):
        raise DeltaRuntimeError(f"index {i} out of range for list of length {len(xs)}")
    return xs.pop(i)


@method(L, "remove", 1)
def _l_remove(interp, xs, item):
    for i, x in enumerate(xs):
        if ds_equal(x, item):
            del xs[i]
            return True
    return False


@method(L, "extend", 1)
def _l_extend(interp, xs, other):
    xs.extend(want("extend", other, "list"))
    return xs


@method(L, "clear")
def _l_clear(interp, xs):
    xs.clear()
    return xs


@method(L, "contains", 1)
def _l_contains(interp, xs, item):
    return contains(xs, item)


@method(L, "index_of", 1)
def _l_index_of(interp, xs, item):
    for i, x in enumerate(xs):
        if ds_equal(x, item):
            return i
    return None


@method(L, "first")
def _l_first(interp, xs):
    return xs[0] if xs else None


@method(L, "last")
def _l_last(interp, xs):
    return xs[-1] if xs else None


@method(L, "slice", 1, 2)
def _l_slice(interp, xs, start, end=None):
    return _slice(xs, start, end)


@method(L, "copy")
def _l_copy(interp, xs):
    return list(xs)


@method(L, "reverse")
def _l_reverse(interp, xs):
    return xs[::-1]


@method(L, "sort", 0, 1)
def _l_sort(interp, xs, key=None):
    if key is None:
        return sorted(xs, key=functools.cmp_to_key(ds_cmp))
    want("sort", key, "function")
    keyed = [(interp.call_flex(key, [x]), x) for x in xs]
    keyed.sort(key=functools.cmp_to_key(lambda a, b: ds_cmp(a[0], b[0])))
    return [x for _, x in keyed]


@method(L, "join", 0, 1)
def _l_join(interp, xs, sep=""):
    return want("join", sep, "string").join(to_str(x) for x in xs)


@method(L, "sum")
def _l_sum(interp, xs):
    return _sum(interp, xs)


@method(L, "map", 1)
def _l_map(interp, xs, fn):
    want("map", fn, "function")
    return [interp.call_flex(fn, [x, i]) for i, x in enumerate(list(xs))]


@method(L, "filter", 1)
def _l_filter(interp, xs, fn):
    want("filter", fn, "function")
    return [x for i, x in enumerate(list(xs)) if truthy(interp.call_flex(fn, [x, i]))]


@method(L, "each", 1)
def _l_each(interp, xs, fn):
    want("each", fn, "function")
    for i, x in enumerate(list(xs)):
        interp.call_flex(fn, [x, i])


@method(L, "reduce", 1, 2)
def _l_reduce(interp, xs, fn, *init):
    want("reduce", fn, "function")
    items = list(xs)
    if init:
        acc = init[0]
    elif items:
        acc = items.pop(0)
    else:
        raise DeltaRuntimeError("reduce() of an empty list with no starting value")
    for x in items:
        acc = interp.call(fn, [acc, x])
    return acc


@method(L, "find", 1)
def _l_find(interp, xs, fn):
    want("find", fn, "function")
    for i, x in enumerate(list(xs)):
        if truthy(interp.call_flex(fn, [x, i])):
            return x
    return None


@method(L, "any", 1)
def _l_any(interp, xs, fn):
    want("any", fn, "function")
    return any(truthy(interp.call_flex(fn, [x, i])) for i, x in enumerate(list(xs)))


@method(L, "all", 1)
def _l_all(interp, xs, fn):
    want("all", fn, "function")
    return all(truthy(interp.call_flex(fn, [x, i])) for i, x in enumerate(list(xs)))


# -- string methods ------------------------------------------------------

S = STRING_METHODS


@method(S, "len")
def _s_len(interp, s):
    return len(s)


@method(S, "is_empty")
def _s_is_empty(interp, s):
    return not s


@method(S, "upper")
def _s_upper(interp, s):
    return s.upper()


@method(S, "lower")
def _s_lower(interp, s):
    return s.lower()


@method(S, "trim")
def _s_trim(interp, s):
    return s.strip()


@method(S, "split", 0, 1)
def _s_split(interp, s, sep=None):
    if sep is None:
        return s.split()
    if want("split", sep, "string") == "":
        return list(s)
    return s.split(sep)


@method(S, "lines")
def _s_lines(interp, s):
    return s.splitlines()


@method(S, "chars")
def _s_chars(interp, s):
    return list(s)


@method(S, "contains", 1)
def _s_contains(interp, s, sub):
    return want("contains", sub, "string") in s


@method(S, "starts_with", 1)
def _s_starts_with(interp, s, prefix):
    return s.startswith(want("starts_with", prefix, "string"))


@method(S, "ends_with", 1)
def _s_ends_with(interp, s, suffix):
    return s.endswith(want("ends_with", suffix, "string"))


@method(S, "index_of", 1)
def _s_index_of(interp, s, sub):
    i = s.find(want("index_of", sub, "string"))
    return None if i < 0 else i


@method(S, "replace", 2)
def _s_replace(interp, s, old, new):
    return s.replace(want("replace", old, "string"), to_str(new))


@method(S, "slice", 1, 2)
def _s_slice(interp, s, start, end=None):
    return _slice(s, start, end)


@method(S, "repeat", 1)
def _s_repeat(interp, s, count):
    return s * want("repeat", count, "whole number")


@method(S, "reverse")
def _s_reverse(interp, s):
    return s[::-1]


@method(S, "pad_left", 1, 2)
def _s_pad_left(interp, s, width, fill=" "):
    return s.rjust(want("pad_left", width, "whole number"), want("pad_left", fill, "string")[:1] or " ")


@method(S, "pad_right", 1, 2)
def _s_pad_right(interp, s, width, fill=" "):
    return s.ljust(want("pad_right", width, "whole number"), want("pad_right", fill, "string")[:1] or " ")


# -- map methods ---------------------------------------------------------

M = MAP_METHODS


@method(M, "len")
def _m_len(interp, m):
    return len(m)


@method(M, "is_empty")
def _m_is_empty(interp, m):
    return not m


@method(M, "keys")
def _m_keys(interp, m):
    return list(m.keys())


@method(M, "values")
def _m_values(interp, m):
    return list(m.values())


@method(M, "items")
def _m_items(interp, m):
    return [[k, v] for k, v in m.items()]


@method(M, "has", 1)
def _m_has(interp, m, key):
    return check_key(key) in m


@method(M, "get", 1, 2)
def _m_get(interp, m, key, default=None):
    return m.get(check_key(key), default)


@method(M, "remove", 1)
def _m_remove(interp, m, key):
    return m.pop(check_key(key), None)


@method(M, "copy")
def _m_copy(interp, m):
    return dict(m)


@method(M, "merge", 1)
def _m_merge(interp, m, other):
    return {**m, **want("merge", other, "map")}


@method(M, "clear")
def _m_clear(interp, m):
    m.clear()
    return m


# -- set methods ---------------------------------------------------------

T = SET_METHODS


def _other_set(fname, other):
    if type(other) is DSSet:
        return other
    if type(other) in (list, range, str):
        return DSSet(other)
    raise DeltaRuntimeError(f"{fname}() expects a set or list, got {type_name(other)}")


@method(T, "len")
def _t_len(interp, st):
    return len(st)


@method(T, "is_empty")
def _t_is_empty(interp, st):
    return not st.items


@method(T, "add", 1)
def _t_add(interp, st, item):
    st.items[check_key(item, "set items")] = None
    return st


@method(T, "remove", 1)
def _t_remove(interp, st, item):
    return st.items.pop(check_key(item, "set items"), 0) is None


@method(T, "has", 1)
def _t_has(interp, st, item):
    return contains(st, item)


@method(T, "union", 1)
def _t_union(interp, st, other):
    return DSSet(list(st) + list(_other_set("union", other)))


@method(T, "intersection", 1)
def _t_intersection(interp, st, other):
    o = _other_set("intersection", other).items
    return DSSet(x for x in st if x in o)


@method(T, "difference", 1)
def _t_difference(interp, st, other):
    o = _other_set("difference", other).items
    return DSSet(x for x in st if x not in o)


@method(T, "to_list")
def _t_to_list(interp, st):
    return list(st)


@method(T, "copy")
def _t_copy(interp, st):
    return DSSet(st)


@method(T, "clear")
def _t_clear(interp, st):
    st.items.clear()
    return st


# -- modules: json, file, folder, http -----------------------------------

def _module(name, funcs):
    """funcs: {name: (func, min_args, max_args)} -> a map of builtins."""
    return {key: Builtin(f"{name}.{key}", f, lo, hi) for key, (f, lo, hi) in funcs.items()}


def to_plain(value, path="value"):
    """DeltaScript value -> something json can write."""
    if value is None or type(value) in (bool, str, int):
        return value
    if type(value) is float:
        if math.isinf(value) or math.isnan(value):
            raise DeltaRuntimeError(f"json can't store {format_number(value)} ({path})")
        return value
    if type(value) in (list, range, DSSet):
        return [to_plain(v, f"{path}[{i}]") for i, v in enumerate(value)]
    if type(value) in (dict, StructInstance):
        fields = value if type(value) is dict else value.fields
        return {(k if type(k) is str else to_str(k)): to_plain(v, f"{path}.{k}") for k, v in fields.items()}
    if type(value) is EnumValue:
        return value.name
    raise DeltaRuntimeError(f"json can't store a {type_name(value)} ({path})")


def _json_module():
    import json

    def parse(interp, text):
        try:
            return json.loads(want("json.parse", text, "string"))
        except json.JSONDecodeError as err:
            raise DeltaRuntimeError(f"json.parse(): {err.msg} at line {err.lineno}, column {err.colno}")

    def stringify(interp, value, indent=None):
        if indent is not None:
            indent = want("json.stringify", indent, "whole number")
        return json.dumps(to_plain(value), indent=indent, ensure_ascii=False)

    return _module("json", {"parse": (parse, 1, 1), "stringify": (stringify, 1, 2)})


def _os_error(action, path, err):
    reason = err.strerror or str(err)
    return DeltaRuntimeError(f"can't {action} '{path}': {reason}")


def _file_module():
    import os
    import shutil

    def path_arg(fname, p):
        return want(fname, p, "string")

    def read(interp, path):
        try:
            with open(path_arg("file.read", path), encoding="utf-8") as f:
                return f.read()
        except OSError as err:
            raise _os_error("read", path, err)

    def write(interp, path, text):
        try:
            with open(path_arg("file.write", path), "w", encoding="utf-8") as f:
                f.write(to_str(text))
        except OSError as err:
            raise _os_error("write", path, err)

    def append(interp, path, text):
        try:
            with open(path_arg("file.append", path), "a", encoding="utf-8") as f:
                f.write(to_str(text))
        except OSError as err:
            raise _os_error("add to", path, err)

    def lines(interp, path):
        return read(interp, path).splitlines()

    def exists(interp, path):
        return os.path.isfile(path_arg("file.exists", path))

    def size(interp, path):
        try:
            return os.path.getsize(path_arg("file.size", path))
        except OSError as err:
            raise _os_error("check", path, err)

    def delete(interp, path):
        if os.path.isdir(path_arg("file.delete", path)):
            raise DeltaRuntimeError(f"'{path}' is a folder; use folder.delete")
        try:
            os.remove(path)
        except OSError as err:
            raise _os_error("delete", path, err)

    def copy(interp, src, dst):
        try:
            shutil.copyfile(path_arg("file.copy", src), path_arg("file.copy", dst))
        except OSError as err:
            raise _os_error("copy", src, err)

    def move(interp, src, dst):
        try:
            shutil.move(path_arg("file.move", src), path_arg("file.move", dst))
        except OSError as err:
            raise _os_error("move", src, err)

    return _module("file", {
        "read": (read, 1, 1), "write": (write, 2, 2), "append": (append, 2, 2),
        "lines": (lines, 1, 1), "exists": (exists, 1, 1), "size": (size, 1, 1),
        "delete": (delete, 1, 1), "copy": (copy, 2, 2), "move": (move, 2, 2),
    })


def _folder_module():
    import os
    import shutil

    def create(interp, path):
        try:
            os.makedirs(want("folder.create", path, "string"), exist_ok=True)
        except OSError as err:
            raise _os_error("create", path, err)

    def list_(interp, path="."):
        try:
            names = os.listdir(want("folder.list", path, "string"))
        except OSError as err:
            raise _os_error("list", path, err)
        return sorted((n for n in names if not n.startswith(".")), key=str.lower)

    def exists(interp, path):
        return os.path.isdir(want("folder.exists", path, "string"))

    def delete(interp, path, everything=False):
        want("folder.delete", path, "string")
        if not os.path.isdir(path):
            raise DeltaRuntimeError(f"there's no folder called '{path}'")
        try:
            if truthy(everything):
                shutil.rmtree(path)
            elif os.listdir(path):
                raise DeltaRuntimeError(f"'{path}' isn't empty. Use folder.delete(\"{path}\", true) "
                                        "to delete it and everything in it")
            else:
                os.rmdir(path)
        except OSError as err:
            raise _os_error("delete", path, err)

    def current(interp):
        return os.getcwd()

    return _module("folder", {
        "create": (create, 1, 1), "list": (list_, 0, 1), "exists": (exists, 1, 1),
        "delete": (delete, 1, 2), "current": (current, 0, 0),
    })


def _urllib_request(method, url, body, headers):
    """Desktop HTTP. Returns (status, text, headers dict)."""
    import urllib.error
    import urllib.request
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw, status, hdrs = resp.read(), resp.status, resp.headers
    except urllib.error.HTTPError as err:
        raw, status, hdrs = err.read(), err.code, err.headers
    except urllib.error.URLError as err:
        raise DeltaRuntimeError(f"couldn't reach {url}: {err.reason}")
    except TimeoutError:
        raise DeltaRuntimeError(f"{url} took too long to answer")
    charset = hdrs.get_content_charset() or "utf-8"
    return status, raw.decode(charset, errors="replace"), {k.lower(): v for k, v in hdrs.items()}


# Replaceable: the browser version sends requests through the browser instead.
http_backend = _urllib_request


def _http_module():
    import json

    def request(method, url, body=None, headers=None):
        want(f"http.{method.lower()}", url, "string")
        if not url.startswith(("http://", "https://")):
            raise DeltaRuntimeError("web addresses must start with http:// or https://")
        hdrs = {"User-Agent": "DeltaScript/0.1"}
        if headers is not None:
            for k, v in want(f"http.{method.lower()}", headers, "map").items():
                hdrs[to_str(k)] = to_str(v)
        data = None
        if body is not None:
            if type(body) in (dict, list, StructInstance):
                data = json.dumps(to_plain(body)).encode()
                hdrs.setdefault("Content-Type", "application/json")
            else:
                data = to_str(body).encode()
        status, text, resp_headers = http_backend(method, url, data, hdrs)

        def as_json(interp):
            try:
                return json.loads(text)
            except json.JSONDecodeError as err:
                raise DeltaRuntimeError(f"the response isn't JSON: {err.msg}")

        return {"status": status, "ok": 200 <= status < 300, "text": text,
                "headers": resp_headers, "json": Builtin("response.json", as_json, 0, 0)}

    def get(interp, url, headers=None):
        return request("GET", url, None, headers)

    def post(interp, url, body=None, headers=None):
        return request("POST", url, body, headers)

    return _module("http", {"get": (get, 1, 2), "post": (post, 1, 3)})


MODULES.update(json=_json_module, file=_file_module, folder=_folder_module, http=_http_module)
