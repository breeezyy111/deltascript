"""A tree-walking interpreter for DeltaScript."""

import os
import sys

from . import nodes as n
from .errors import DeltaRuntimeError
from .parser import parse
from .errors import DeltaError
from .values import (
    BoundMethod, Builtin, DSFunction, DSSet, EnumType, EnumValue, StructInstance, StructType,
    binary_op, check_key, contains, ds_equal, repr_value, to_int, to_str, truthy, type_name, is_num,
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

    def __init__(self, out=None, argv=None, input_func=None, base_dir=None):
        self.out = out if out is not None else sys.stdout
        self.input_func = input_func or input
        self.builtins = Environment()          # print, len, math ...
        self.globals = Environment(self.builtins)
        self.base_dir = base_dir                # where `import` looks (None: current folder)
        self.modules = {}                       # real path -> module map
        self.loading = []                       # imports in progress (to catch cycles)
        self.test_mode = "skip"                 # "skip", "now" (REPL) or "collect" (test runner)
        self.tests = []
        self.defer_frames = []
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
        """Run source; return the value of a trailing expression statement (or _NOTHING).

        Tests written at the prompt run straight away.
        """
        env = env or self.globals
        saved, self.test_mode = self.test_mode, "now"
        try:
            stmts = parse(source)
            if stmts and isinstance(stmts[-1], n.ExprStmt):
                return self._with_defers(lambda: (self.exec_block(stmts[:-1], env),
                                                  self.eval(stmts[-1].expr, env))[1])
            self._with_defers(lambda: self.exec_block(stmts, env))
            return _NOTHING
        finally:
            self.test_mode = saved

    def execute_program(self, stmts, env=None):
        env = env or self.globals
        self._with_defers(lambda: self.exec_block(stmts, env))

    def _with_defers(self, thunk):
        self.defer_frames.append(None)
        try:
            return self._guard(thunk)
        finally:
            frame = self.defer_frames.pop()
            if frame:
                self._guard(lambda: self.run_defers(frame))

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
        if t is DSSet:
            items = list(v)
            return list(enumerate(items)) if pairs else items
        if t is EnumType:
            members = list(v.members.values())
            return list(enumerate(members)) if pairs else members
        raise DeltaRuntimeError(f"cannot loop over a {type_name(v)}")

    def exec_StructDecl(self, s, env):
        methods = {m.name: DSFunction(m.name, m.params, m.body, m.is_expr, env, m.defaults, m.rest)
                   for m in s.methods}
        env.define(s.name, StructType(s.name, s.fields, s.defaults, methods, env))

    def exec_EnumDecl(self, s, env):
        env.define(s.name, EnumType(s.name, s.members))

    def exec_Defer(self, s, env):
        if not self.defer_frames:
            self.defer_frames.append(None)
        if self.defer_frames[-1] is None:
            self.defer_frames[-1] = []
        self.defer_frames[-1].append((s.stmt, env))

    def run_defers(self, frame):
        """Run deferred statements, last first. Every one runs even if another fails."""
        error = None
        for stmt, env in reversed(frame):
            try:
                self.exec(stmt, env)
            except (DeltaRuntimeError, ThrowSignal) as err:
                error = error or err
        if error is not None:
            raise error

    # -- tests -------------------------------------------------------------

    def exec_TestDecl(self, s, env):
        if self.test_mode == "collect":
            self.tests.append((s, env))
        elif self.test_mode == "now":
            ok, message = self.run_test(s, env)
            mark = "\033[32mPASS\033[0m" if ok else "\033[31mFAIL\033[0m"
            self.out.write(f"{mark} {s.name}" + ("" if ok else f": {message}") + "\n")

    def run_test(self, s, env):
        """Run one test block. Returns (passed, failure message)."""
        def body():
            try:
                self.exec_block(s.body.stmts, Environment(env))
            except ReturnSignal:
                pass
        try:
            self._with_defers(body)
        except DeltaRuntimeError as err:
            where = f" (line {err.line})" if err.line else ""
            return False, err.message + where
        except (BreakSignal, ContinueSignal):
            return True, ""
        return True, ""

    # -- import ------------------------------------------------------------

    def exec_Import(self, s, env):
        base = self.base_dir or os.getcwd()
        path = os.path.join(base, s.path)
        if not os.path.isfile(path) and os.path.isfile(path + ".ds"):
            path += ".ds"
        if not os.path.isfile(path):
            raise DeltaRuntimeError(f"can't find \"{s.path}\" to import (looked in {base})")
        key = os.path.realpath(path)
        if key in self.loading:
            chain = " -> ".join(os.path.basename(p) for p in self.loading[self.loading.index(key):])
            raise DeltaRuntimeError(f"circular import: {chain} -> {os.path.basename(key)}")
        if key not in self.modules:
            self.modules[key] = self._load_module(key, s.path)
        env.define(s.alias, self.modules[key])

    def _load_module(self, path, shown):
        with open(path, encoding="utf-8") as f:
            source = f.read()
        module_env = Environment(self.builtins)
        saved = (self.base_dir, self.test_mode)
        self.base_dir, self.test_mode = os.path.dirname(path), "skip"
        self.loading.append(path)
        try:
            self.execute_program(parse(source), module_env)
        except DeltaError as err:
            where = f" line {err.line}" if err.line else ""
            raise DeltaRuntimeError(f"in {shown}{where}: {err.message}")
        finally:
            self.loading.pop()
            self.base_dir, self.test_mode = saved
        return {name: value for name, value in module_env.vars.items() if not name.startswith("_")}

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
        if e.op == "??":
            return self.eval(e.right, env) if left is None else left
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
        if isinstance(target, n.Attr) and type(obj) is StructInstance:
            if key not in obj.fields:
                raise DeltaRuntimeError(f"{obj.type.name} has no field '{key}'"
                                        f" (fields: {', '.join(obj.type.fields) or 'none'})")
            value = self.eval(e.value, env)
            if compound:
                value = binary_op(op, obj.fields[key], value)
            obj.fields[key] = value
            return value
        if isinstance(target, n.Attr) and type(obj) is not dict:
            raise DeltaRuntimeError(f"cannot set field '{key}' on a {type_name(obj)}")
        value = self.eval(e.value, env)
        if compound:
            value = binary_op(op, self.get_index(obj, key), value)
        self.set_index(obj, key, value)
        return value

    def eval_items(self, nodes, env):
        """Evaluate call arguments / list items, expanding `...spread`."""
        out = []
        for node in nodes:
            if type(node) is n.Spread:
                value = self.eval(node.expr, env)
                if type(value) not in (list, range, str, DSSet):
                    raise DeltaRuntimeError(f"can only spread a list, range, string or set, not a {type_name(value)}")
                out.extend(value)
            else:
                out.append(self.eval(node, env))
        return out

    def eval_Call(self, e, env):
        callee = self.eval(e.callee, env)
        return self.call(callee, self.eval_items(e.args, env))

    def eval_Index(self, e, env):
        return self.get_index(self.eval(e.obj, env), self.eval(e.index, env))

    def eval_Attr(self, e, env):
        return self.get_attr(self.eval(e.obj, env), e.name)

    def eval_ListLit(self, e, env):
        return self.eval_items(e.items, env)

    def eval_MapLit(self, e, env):
        result = {}
        for k, v in e.entries:
            result[check_key(self.eval(k, env))] = self.eval(v, env)
        return result

    def eval_FnExpr(self, e, env):
        return DSFunction(e.name, e.params, e.body, e.is_expr, env, e.defaults, e.rest)

    def eval_Match(self, e, env):
        has_subject = e.subject is not None
        subject = self.eval(e.subject, env) if has_subject else None
        for arm in e.arms:
            if arm.patterns is None:
                hit = True
            else:
                hit = False
                for pattern in arm.patterns:
                    value = self.eval(pattern, env)
                    if not has_subject:
                        hit = truthy(value)
                    elif type(value) in (range, DSSet) and type(subject) not in (range, DSSet):
                        hit = contains(value, subject) if is_num(subject) or type(value) is DSSet else False
                    else:
                        hit = ds_equal(value, subject)
                    if hit:
                        break
            if hit:
                if arm.is_block:
                    self.exec_block(arm.body, Environment(env))
                    return None
                return self.eval(arm.body, env)
        return None

    def eval_RangeExpr(self, e, env):
        start = to_int(self.eval(e.start, env), "range start")
        end = to_int(self.eval(e.end, env), "range end")
        return range(start, end + 1 if e.inclusive else end)

    # -- helpers ---------------------------------------------------------

    def call(self, fn, args, self_obj=None):
        if isinstance(fn, DSFunction):
            count, most = len(args), len(fn.params)
            if count < fn.required or (fn.rest is None and count > most):
                if fn.rest is not None:
                    expected = f"at least {_count(fn.required, 'argument')}"
                elif fn.required == most:
                    expected = _count(most, "argument")
                else:
                    expected = f"{fn.required} to {most} arguments"
                raise DeltaRuntimeError(f"{fn.display()} expects {expected} but got {count}")
            self.tick()
            env = Environment(fn.closure)
            if self_obj is not None:
                env.vars["self"] = self_obj
            env.vars.update(zip(fn.params, args))
            self.defer_frames.append(None)
            try:
                for i in range(count, most):
                    env.vars[fn.params[i]] = self.eval(fn.defaults[i], env)
                if fn.rest is not None:
                    env.vars[fn.rest] = list(args[most:])
                if fn.is_expr:
                    return self.eval(fn.body, env)
                self.exec_block(fn.body, env)
            except ReturnSignal as r:
                return r.value
            except RecursionError:
                raise DeltaRuntimeError("stack overflow (too much recursion)")
            finally:
                frame = self.defer_frames.pop()
                if frame:
                    self.run_defers(frame)
            return None
        if type(fn) is BoundMethod:
            return self.call(fn.fn, args, fn.obj)
        if type(fn) is StructType:
            return self.construct(fn, args)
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

    def construct(self, struct, args):
        if len(args) > len(struct.fields):
            raise DeltaRuntimeError(f"{struct.name}() takes at most "
                                    f"{_count(len(struct.fields), 'value')} but got {len(args)}")
        fields = dict(zip(struct.fields, args))
        for name, default in zip(struct.fields[len(args):], struct.defaults[len(args):]):
            if default is None:
                missing = [f for f, d in zip(struct.fields[len(args):], struct.defaults[len(args):]) if d is None]
                raise DeltaRuntimeError(f"{struct.name}() needs a value for "
                                        + ", ".join(f"'{m}'" for m in missing))
            fields[name] = self.eval(default, struct.env)
        return StructInstance(struct, fields)

    def call_flex(self, fn, args):
        """Call a callback, passing only as many arguments as it accepts."""
        if type(fn) is BoundMethod:
            fn_ = fn.fn
            return self.call(fn, args if fn_.rest else args[:len(fn_.params)])
        if isinstance(fn, DSFunction) and fn.rest is not None:
            return self.call(fn, args)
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
        t = type(obj)
        if t is StructInstance:
            if name in obj.fields:
                return obj.fields[name]
            if name in obj.type.methods:
                return BoundMethod(obj.type.methods[name], obj)
            raise DeltaRuntimeError(f"{obj.type.name} has no field or method '{name}'"
                                    f" (fields: {', '.join(obj.type.fields) or 'none'})")
        if t is EnumType:
            if name in obj.members:
                return obj.members[name]
            if name == "values":
                members = list(obj.members.values())
                return Builtin(f"{obj.name}.values", lambda interp: list(members), 0, 0)
            raise DeltaRuntimeError(f"{obj.name} has no member '{name}' "
                                    f"(members: {', '.join(obj.members)})")
        if t is EnumValue:
            if name == "name":
                return obj.name
            if name == "index":
                return obj.index
            raise DeltaRuntimeError(f"enum values only have .name and .index, not '{name}'")
        if t is StructType:
            raise DeltaRuntimeError(f"use {obj.name}(...) to make a {obj.name}; "
                                    f"'{name}' belongs to each {obj.name}, not the struct itself")
        method = bind_method(obj, name)
        if method is not None:
            return method
        if type(obj) is dict:
            return None
        raise DeltaRuntimeError(f"{type_name(obj)} has no method or field '{name}'")


def _count(k, word):
    return f"{k} {word}" if k == 1 else f"{k} {word}s"
