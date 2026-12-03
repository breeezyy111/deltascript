"""A tree-walking interpreter for DeltaScript."""

import sys

from . import nodes as n
from .errors import DeltaRuntimeError
from .parser import parse
from .values import (
    Builtin, DSFunction, binary_op, check_key, repr_value, to_int, to_str,
    truthy, type_name, is_num,
)

sys.setrecursionlimit(max(sys.getrecursionlimit(), 200_000))


# -- control-flow signals (not errors) -----------------------------------

class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class ThrowSignal(Exception):
    """A value thrown with `throw`, travelling up to the nearest `catch`."""

    def __init__(self, value, line):
        self.value = value
        self.line = line


class ExitSignal(Exception):
    def __init__(self, code):
        self.code = code


# -- scopes --------------------------------------------------------------

class Environment:
    __slots__ = ("vars", "consts", "parent")

    def __init__(self, parent=None):
        self.vars = {}
        self.consts = None
        self.parent = parent

    def define(self, name, value, const=False):
        self.vars[name] = value
        if const:
            if self.consts is None:
                self.consts = set()
            self.consts.add(name)
        elif self.consts and name in self.consts:
            self.consts.discard(name)

    def get(self, name):
        env = self
        while env is not None:
            if name in env.vars:
                return env.vars[name]
            env = env.parent
        raise DeltaRuntimeError(f"undefined variable '{name}'")

    def assign(self, name, value):
        env = self
        while env is not None:
            if name in env.vars:
                if env.consts and name in env.consts:
                    raise DeltaRuntimeError(f"cannot reassign constant '{name}'")
                env.vars[name] = value
                return
            env = env.parent
        raise DeltaRuntimeError(f"undefined variable '{name}' (declare it first with 'let {name} = ...')")


_NOTHING = object()


class Interpreter:
    # Called every so often from loops and function calls when set (the browser
    # version uses it to notice Ctrl-C). A staticmethod taking no arguments.
    tick_hook = None
    TICK_EVERY = 500

    def __init__(self, out=None, argv=None, input_func=None):
        self.out = out if out is not None else sys.stdout
        self.input_func = input_func or input
        self.globals = Environment()
        self._ticks = 0
        self._exec = {}
        self._eval = {}
        for name in dir(self):
            prefix, _, node_name = name.partition("_")
            if prefix in ("exec", "eval") and node_name[:1].isupper():
                table = self._exec if prefix == "exec" else self._eval
                table[getattr(n, node_name)] = getattr(self, name)
        from . import stdlib
        stdlib.install(self, list(argv or []))

    # -- entry points ----------------------------------------------------

    def run(self, source):
        """Parse and run a whole program in the global scope."""
        self.execute_program(parse(source))

    def run_repl(self, source, env=None):
        """Run source; return the value of a trailing expression statement (or _NOTHING)."""
        env = env or self.globals
        stmts = parse(source)
        if stmts and isinstance(stmts[-1], n.ExprStmt):
            self.execute_program(stmts[:-1], env)
            return self._guard(lambda: self.eval(stmts[-1].expr, env))
        self.execute_program(stmts, env)
        return _NOTHING

    def execute_program(self, stmts, env=None):
        env = env or self.globals
        self._guard(lambda: self.exec_block(stmts, env))

    def _guard(self, thunk):
        try:
            return thunk()
        except ThrowSignal as t:
            raise DeltaRuntimeError(f"uncaught exception: {to_str(t.value)}", t.line)

    # -- dispatch --------------------------------------------------------

    def exec(self, stmt, env):
        try:
            self._exec[type(stmt)](stmt, env)
        except DeltaRuntimeError as e:
            if e.line is None:
                e.line = stmt.line
            raise

    def eval(self, expr, env):
        try:
            return self._eval[type(expr)](expr, env)
        except DeltaRuntimeError as e:
            if e.line is None:
                e.line = expr.line
            raise

    def exec_block(self, stmts, env):
        for stmt in stmts:
            self.exec(stmt, env)

    def tick(self):
        if self.tick_hook is not None:
            self._ticks += 1
            if self._ticks >= self.TICK_EVERY:
                self._ticks = 0
                self.tick_hook()

    # -- statements ------------------------------------------------------

    def exec_Let(self, s, env):
        value = None if s.value is None else self.eval(s.value, env)
        env.define(s.name, value, s.is_const)

    def exec_ExprStmt(self, s, env):
        self.eval(s.expr, env)

    def exec_Block(self, s, env):
        self.exec_block(s.stmts, Environment(env))

    def exec_If(self, s, env):
        if truthy(self.eval(s.cond, env)):
            self.exec_block(s.then.stmts, Environment(env))
        elif s.else_ is not None:
            self.exec(s.else_, env)

    def exec_While(self, s, env):
        body = s.body.stmts
        while truthy(self.eval(s.cond, env)):
            self.tick()
            try:
                self.exec_block(body, Environment(env))
            except BreakSignal:
                break
            except ContinueSignal:
                continue

    def exec_For(self, s, env):
        iterable = self.eval(s.iterable, env)
        items = self.iterate(iterable, s.second is not None)
        body = s.body.stmts
        for item in items:
            self.tick()
            loop_env = Environment(env)
            if s.second is None:
                loop_env.vars[s.first] = item
            else:
                loop_env.vars[s.first], loop_env.vars[s.second] = item
            try:
                self.exec_block(body, loop_env)
            except BreakSignal:
                break
            except ContinueSignal:
                continue

    def iterate(self, v, pairs):
        t = type(v)
        if t is list:
            items = list(v)
            return list(enumerate(items)) if pairs else items
        if t is range:
            return enumerate(v) if pairs else v
        if t is str:
            return list(enumerate(v)) if pairs else list(v)
        if t is dict:
            return list(v.items()) if pairs else list(v.keys())
        raise DeltaRuntimeError(f"cannot loop over a {type_name(v)}")

    def exec_Return(self, s, env):
        raise ReturnSignal(None if s.value is None else self.eval(s.value, env))

    def exec_Break(self, s, env):
        raise BreakSignal()

    def exec_Continue(self, s, env):
        raise ContinueSignal()

    def exec_Throw(self, s, env):
        raise ThrowSignal(self.eval(s.value, env), s.line)

    def exec_Try(self, s, env):
        try:
            self.exec_block(s.body.stmts, Environment(env))
            return
        except ThrowSignal as t:
            caught = t.value
        except DeltaRuntimeError as e:
            caught = e.message
        handler_env = Environment(env)
        if s.name is not None:
            handler_env.vars[s.name] = caught
        self.exec_block(s.handler.stmts, handler_env)

    # -- expressions -----------------------------------------------------

    def eval_Literal(self, e, env):
        return e.value

    def eval_Template(self, e, env):
        return "".join(p if type(p) is str else to_str(self.eval(p, env)) for p in e.parts)

    def eval_Var(self, e, env):
        return env.get(e.name)

    def eval_Unary(self, e, env):
        value = self.eval(e.operand, env)
        if e.op == "not":
            return not truthy(value)
        if not is_num(value):
            raise DeltaRuntimeError(f"cannot negate a {type_name(value)}")
        return -value

    def eval_Binary(self, e, env):
        return binary_op(e.op, self.eval(e.left, env), self.eval(e.right, env))

    def eval_Logical(self, e, env):
        left = self.eval(e.left, env)
        if e.op == "and":
            return self.eval(e.right, env) if truthy(left) else left
        return left if truthy(left) else self.eval(e.right, env)

    def eval_Ternary(self, e, env):
        return self.eval(e.then if truthy(self.eval(e.cond, env)) else e.else_, env)

    def eval_Assign(self, e, env):
        target = e.target
        compound = e.op != "="
        op = e.op[:-1]
        if isinstance(target, n.Var):
            value = self.eval(e.value, env)
            if compound:
                value = binary_op(op, env.get(target.name), value)
            env.assign(target.name, value)
            return value
        obj = self.eval(target.obj, env)
        key = self.eval(target.index, env) if isinstance(target, n.Index) else target.name
        if isinstance(target, n.Attr) and type(obj) is not dict:
            raise DeltaRuntimeError(f"cannot set field '{key}' on a {type_name(obj)}")
        value = self.eval(e.value, env)
        if compound:
            value = binary_op(op, self.get_index(obj, key), value)
        self.set_index(obj, key, value)
        return value

    def eval_Call(self, e, env):
        callee = self.eval(e.callee, env)
        args = [self.eval(a, env) for a in e.args]
        return self.call(callee, args)

    def eval_Index(self, e, env):
        return self.get_index(self.eval(e.obj, env), self.eval(e.index, env))

    def eval_Attr(self, e, env):
        return self.get_attr(self.eval(e.obj, env), e.name)

    def eval_ListLit(self, e, env):
        return [self.eval(item, env) for item in e.items]

    def eval_MapLit(self, e, env):
        result = {}
        for k, v in e.entries:
            result[check_key(self.eval(k, env))] = self.eval(v, env)
        return result

    def eval_FnExpr(self, e, env):
        return DSFunction(e.name, e.params, e.body, e.is_expr, env)

    def eval_RangeExpr(self, e, env):
        start = to_int(self.eval(e.start, env), "range start")
        end = to_int(self.eval(e.end, env), "range end")
        return range(start, end + 1 if e.inclusive else end)

    # -- helpers ---------------------------------------------------------

    def call(self, fn, args):
        if isinstance(fn, DSFunction):
            if len(args) != len(fn.params):
                raise DeltaRuntimeError(
                    f"{fn.display()} expects {_count(len(fn.params), 'argument')} "
                    f"but got {len(args)}")
            self.tick()
            env = Environment(fn.closure)
            env.vars.update(zip(fn.params, args))
            try:
                if fn.is_expr:
                    return self.eval(fn.body, env)
                self.exec_block(fn.body, env)
            except ReturnSignal as r:
                return r.value
            except RecursionError:
                raise DeltaRuntimeError("stack overflow (too much recursion)")
            return None
        if isinstance(fn, Builtin):
            lo, hi = fn.min_args, fn.max_args
            if len(args) < lo or (hi is not None and len(args) > hi):
                if hi == lo:
                    expected = _count(lo, "argument")
                elif hi is None:
                    expected = f"at least {_count(lo, 'argument')}"
                else:
                    expected = f"{lo} to {hi} arguments"
                raise DeltaRuntimeError(f"{fn.display()} expects {expected} but got {len(args)}")
            try:
                return fn.func(self, *args)
            except (ReturnSignal, ThrowSignal, ExitSignal, DeltaRuntimeError):
                raise
            except RecursionError:
                raise DeltaRuntimeError("stack overflow (too much recursion)")
            except (ValueError, TypeError, OSError, OverflowError, ArithmeticError) as err:
                raise DeltaRuntimeError(f"{fn.display()}: {err}")
        raise DeltaRuntimeError(f"cannot call a {type_name(fn)} (value: {repr_value(fn)})")

    def call_flex(self, fn, args):
        """Call a callback, passing only as many arguments as it accepts."""
        if isinstance(fn, DSFunction):
            args = args[:len(fn.params)]
        elif isinstance(fn, Builtin) and fn.max_args is not None:
            args = args[:fn.max_args]
        return self.call(fn, args)

    def get_index(self, obj, key):
        t = type(obj)
        if t is dict:
            return obj.get(check_key(key))
        if t in (list, str, range):
            i = to_int(key, "index")
            size = len(obj)
            if not -size <= i < size:
                raise DeltaRuntimeError(f"index {i} out of range for {type_name(obj)} of length {size}")
            return obj[i]
        raise DeltaRuntimeError(f"cannot index into a {type_name(obj)}")

    def set_index(self, obj, key, value):
        t = type(obj)
        if t is dict:
            obj[check_key(key)] = value
        elif t is list:
            i = to_int(key, "index")
            if not -len(obj) <= i < len(obj):
                raise DeltaRuntimeError(f"index {i} out of range for list of length {len(obj)}")
            obj[i] = value
        elif t is str:
            raise DeltaRuntimeError("strings cannot be changed; build a new one instead")
        else:
            raise DeltaRuntimeError(f"cannot set an index on a {type_name(obj)}")

    def get_attr(self, obj, name):
        from .stdlib import bind_method
        if type(obj) is dict and name in obj:
            return obj[name]
        method = bind_method(obj, name)
        if method is not None:
            return method
        if type(obj) is dict:
            return None
        raise DeltaRuntimeError(f"{type_name(obj)} has no method or field '{name}'")


def _count(k, word):
    return f"{k} {word}" if k == 1 else f"{k} {word}s"
