"""Интерпретатор Hyrdon."""

import math
import operator
import sys

from .errors import (
    BreakSignal,
    ContinueSignal,
    HyrdonRuntimeError,
    HyrdonSyntaxError,
    ReturnSignal,
)
from .parser import (
    Assign,
    Attr,
    Binary,
    Break,
    Call,
    Continue,
    DictLit,
    ExprStmt,
    FnDecl,
    For,
    Ident,
    If,
    Index,
    Lambda,
    Let,
    ListLit,
    Literal,
    Logical,
    Program,
    Return,
    Ternary,
    Throw,
    Try,
    Unary,
    While,
    parse,
)
from .runtime import (
    BoundBuiltin,
    BuiltinFunction,
    Environment,
    HyrdonFunction,
    NativeFunction,
    _MISSING,
    equals,
    hashable_key,
    repr_value,
    to_str,
    truthy,
    type_name,
)

from . import builtins as library


# --- быстрый путь: таблицы обработчиков по конкретному классу узла ---------

_NUMERIC = frozenset((int, float))
_FAST_BIN = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "<": operator.lt,
    "<=": operator.le,
    ">": operator.gt,
    ">=": operator.ge,
    "==": operator.eq,
    "!=": operator.ne,
}


def _eval_literal(interp, node, env):
    return node.value


def _eval_ident(interp, node, env):
    return env.get(node.name, node.line)


def _eval_list(interp, node, env):
    return [interp.eval(item, env) for item in node.items]


def _eval_dict(interp, node, env):
    result = {}
    for key_node, value_node in node.pairs:
        key = interp.eval(key_node, env)
        result[hashable_key(key)] = interp.eval(value_node, env)
    return result


def _eval_unary(interp, node, env):
    operand = interp.eval(node.operand, env)
    op = node.op
    if op == "-":
        interp.require_number(op, operand, node.line)
        return -operand
    if op == "+":
        interp.require_number(op, operand, node.line)
        return +operand
    if op in ("!", "not"):
        return not truthy(operand)
    if op == "~":
        if isinstance(operand, bool) or not isinstance(operand, int):
            raise HyrdonRuntimeError("операция ~ требует целое число", node.line)
        return ~operand
    raise HyrdonRuntimeError("неизвестная унарная операция %r" % op, node.line)


def _eval_logical(interp, node, env):
    left = interp.eval(node.left, env)
    if node.op == "and":
        if not truthy(left):
            return left
        return interp.eval(node.right, env)
    if truthy(left):
        return left
    return interp.eval(node.right, env)


def _eval_binary(interp, node, env):
    left = interp.eval(node.left, env)
    right = interp.eval(node.right, env)
    return interp.binop(node.op, left, right, node.line)


def _eval_ternary(interp, node, env):
    if truthy(interp.eval(node.cond, env)):
        return interp.eval(node.then, env)
    return interp.eval(node.otherwise, env)


def _eval_call(interp, node, env):
    callee = interp.eval(node.callee, env)
    args = [interp.eval(arg, env) for arg in node.args]
    return interp.call_value(callee, args, node.line)


def _eval_attr(interp, node, env):
    obj = interp.eval(node.obj, env)
    name = node.name
    if isinstance(obj, dict) and name in obj:
        return obj[name]
    if name in library.BUILTINS:
        return BoundBuiltin(name, obj)
    if isinstance(obj, dict):
        raise HyrdonRuntimeError("поле '%s' отсутствует в словаре" % name, node.line)
    raise HyrdonRuntimeError(
        "у типа %s нет поля '%s'" % (type_name(obj), name), node.line
    )


def _eval_index(interp, node, env):
    obj = interp.eval(node.obj, env)
    index = interp.eval(node.index, env)
    return interp.index_get(obj, index, node.line)


def _eval_lambda(interp, node, env):
    return HyrdonFunction(None, node.params, node.body, env, node.line)


_EVAL_DISPATCH = {
    Literal: _eval_literal,
    Ident: _eval_ident,
    ListLit: _eval_list,
    DictLit: _eval_dict,
    Unary: _eval_unary,
    Logical: _eval_logical,
    Binary: _eval_binary,
    Ternary: _eval_ternary,
    Call: _eval_call,
    Attr: _eval_attr,
    Index: _eval_index,
    Lambda: _eval_lambda,
}


def _stmt_expr(interp, node, env):
    return interp.eval(node.expr, env)


def _stmt_let(interp, node, env):
    value = interp.eval(node.expr, env)
    env.define(node.name, value, node.const)
    return None


def _stmt_assign(interp, node, env):
    return interp.exec_assign(node, env)


def _stmt_fn(interp, node, env):
    fn = HyrdonFunction(node.name, node.params, node.body, env, node.line)
    env.define(node.name, fn)
    return None


def _stmt_if(interp, node, env):
    for cond, body in node.branches:
        if truthy(interp.eval(cond, env)):
            interp.exec_block(body, Environment(env))
            return None
    if node.else_body is not None:
        interp.exec_block(node.else_body, Environment(env))
    return None


def _stmt_while(interp, node, env):
    while truthy(interp.eval(node.cond, env)):
        try:
            interp.exec_block(node.body, Environment(env))
        except ContinueSignal:
            continue
        except BreakSignal:
            break
    return None


def _stmt_for(interp, node, env):
    iterable = interp.eval(node.iterable, env)
    name = node.name
    for item in interp.iterate(node, iterable):
        scope = Environment(env)
        scope.define(name, item)
        try:
            interp.exec_block(node.body, scope)
        except ContinueSignal:
            continue
        except BreakSignal:
            break
    return None


def _stmt_return(interp, node, env):
    value = interp.eval(node.expr, env) if node.expr is not None else None
    raise ReturnSignal(value)


def _stmt_break(interp, node, env):
    raise BreakSignal()


def _stmt_continue(interp, node, env):
    raise ContinueSignal()


def _stmt_throw(interp, node, env):
    message = to_str(interp.eval(node.expr, env))
    raise HyrdonRuntimeError(message, node.line)


_STMT_DISPATCH = {
    ExprStmt: _stmt_expr,
    Let: _stmt_let,
    Assign: _stmt_assign,
    FnDecl: _stmt_fn,
    If: _stmt_if,
    While: _stmt_while,
    For: _stmt_for,
    Return: _stmt_return,
    Break: _stmt_break,
    Continue: _stmt_continue,
    Throw: _stmt_throw,
}


class Interpreter:
    """Выполняет дерево разбора Hyrdon."""

    def __init__(self, output=None, error_output=None):
        self.out = output if output is not None else sys.stdout
        self.err = error_output if error_output is not None else self.out
        self.globals = Environment()
        self.last_value = None
        self._exprs = {}
        self._stmts = {}
        self._blocks = {}
        self._install_library()
        self.globals.define("argv", [])
        self.globals.define("PI", math.pi, const=True)
        self.globals.define("E", math.e, const=True)
        self.globals.define("TAU", math.tau, const=True)
        self.globals.define("INF", float("inf"), const=True)
        self.globals.define("NAN", float("nan"), const=True)

    def _install_library(self):
        for name in library.BUILTINS:
            self.globals.define(name, BuiltinFunction(name), const=True)

    # -- запуск ------------------------------------------------------------

    def run_source(self, source, source_name="<hyrdon>"):
        program = parse(source, source_name)
        return self.run_program(program)

    def run_program(self, program):
        self.last_value = None
        steps = self._block_fn(program.statements)
        for statement, step in zip(program.statements, steps):
            value = step(self.globals)
            if statement.__class__ is ExprStmt:
                self.last_value = value
        return self.last_value

    # -- инструкции --------------------------------------------------------

    def exec_statement(self, node, env):
        handler = _STMT_DISPATCH.get(node.__class__)
        if handler is not None:
            return handler(self, node, env)
        return self._exec_slow(node, env)

    def _exec_slow(self, node, env):
        if isinstance(node, ExprStmt):
            return self.eval(node.expr, env)

        if isinstance(node, Let):
            value = self.eval(node.expr, env)
            env.define(node.name, value, node.const)
            return None

        if isinstance(node, Assign):
            return self.exec_assign(node, env)

        if isinstance(node, FnDecl):
            fn = HyrdonFunction(node.name, node.params, node.body, env, node.line)
            env.define(node.name, fn)
            return None

        if isinstance(node, If):
            for cond, body in node.branches:
                if truthy(self.eval(cond, env)):
                    self.exec_block(body, Environment(env))
                    return None
            if node.else_body is not None:
                self.exec_block(node.else_body, Environment(env))
            return None

        if isinstance(node, While):
            while truthy(self.eval(node.cond, env)):
                try:
                    self.exec_block(node.body, Environment(env))
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
            return None

        if isinstance(node, For):
            iterable = self.eval(node.iterable, env)
            for item in self.iterate(node, iterable):
                scope = Environment(env)
                scope.define(node.name, item)
                try:
                    self.exec_block(node.body, scope)
                except ContinueSignal:
                    continue
                except BreakSignal:
                    break
            return None

        if isinstance(node, Return):
            value = self.eval(node.expr, env) if node.expr is not None else None
            raise ReturnSignal(value)

        if isinstance(node, Break):
            raise BreakSignal()

        if isinstance(node, Continue):
            raise ContinueSignal()

        if isinstance(node, Throw):
            message = to_str(self.eval(node.expr, env))
            raise HyrdonRuntimeError(message, node.line)

        if isinstance(node, Try):
            return self.exec_try(node, env)

        raise HyrdonRuntimeError("неизвестная инструкция %r" % (node,), getattr(node, "line", 0))

    def exec_block(self, body, env):
        for step in self._block_fn(body):
            step(env)

    # -- компиляция дерева в замыкания --------------------------------------
    # Горячий путь: каждый узел один раз превращается в функцию(env), поэтому
    # в цикле нет ни isinstance-цепочек, ни поиска обработчика по словарю.

    def _block_fn(self, body):
        key = id(body)
        cached = self._blocks.get(key)
        if cached is not None:
            return cached[1]
        steps = tuple(self._stmt_fn(statement) for statement in body)
        self._blocks[key] = (body, steps)
        return steps

    def _stmt_fn(self, node):
        key = id(node)
        cached = self._stmts.get(key)
        if cached is not None:
            return cached[1]
        step = self._compile_stmt(node)
        self._stmts[key] = (node, step)  # держим узел: id не переиспользуется
        return step

    def _expr_fn(self, node):
        key = id(node)
        cached = self._exprs.get(key)
        if cached is not None:
            return cached[1]
        step = self._compile_expr(node)
        self._exprs[key] = (node, step)
        return step

    def _compile_stmt(self, node):
        cls = node.__class__

        if cls is ExprStmt:
            return self._expr_fn(node.expr)

        if cls is Let:
            expr = self._expr_fn(node.expr)
            name = node.name
            const = node.const

            def run_let(env):
                env.define(name, expr(env), const)
                return None

            return run_let

        if cls is Assign:
            return self._compile_assign(node)

        if cls is If:
            branches = [
                (self._expr_fn(cond), self._block_fn(body))
                for cond, body in node.branches
            ]
            else_steps = (
                self._block_fn(node.else_body) if node.else_body is not None else None
            )

            def run_if(env):
                for cond, steps in branches:
                    if truthy(cond(env)):
                        scope = Environment(env)
                        for step in steps:
                            step(scope)
                        return None
                if else_steps is not None:
                    scope = Environment(env)
                    for step in else_steps:
                        step(scope)
                return None

            return run_if

        if cls is While:
            cond = self._expr_fn(node.cond)
            steps = self._block_fn(node.body)

            def run_while(env):
                while truthy(cond(env)):
                    scope = Environment(env)
                    try:
                        for step in steps:
                            step(scope)
                    except ContinueSignal:
                        continue
                    except BreakSignal:
                        break
                return None

            return run_while

        if cls is For:
            iterable_fn = self._expr_fn(node.iterable)
            name = node.name
            steps = self._block_fn(node.body)
            iterate = self.iterate

            def run_for(env):
                iterable = iterable_fn(env)
                for item in iterate(node, iterable):
                    scope = Environment(env)
                    scope.define(name, item)
                    try:
                        for step in steps:
                            step(scope)
                    except ContinueSignal:
                        continue
                    except BreakSignal:
                        break
                return None

            return run_for

        if cls is FnDecl:
            name = node.name
            params = node.params
            body = node.body
            line = node.line

            def run_decl(env):
                env.define(name, HyrdonFunction(name, params, body, env, line))
                return None

            return run_decl

        if cls is Return:
            expr = self._expr_fn(node.expr) if node.expr is not None else None

            def run_return(env):
                raise ReturnSignal(expr(env) if expr is not None else None)

            return run_return

        if cls is Break:

            def run_break(env):
                raise BreakSignal()

            return run_break

        if cls is Continue:

            def run_continue(env):
                raise ContinueSignal()

            return run_continue

        if cls is Throw:
            expr = self._expr_fn(node.expr)
            line = node.line

            def run_throw(env):
                raise HyrdonRuntimeError(to_str(expr(env)), line)

            return run_throw

        return lambda env: self.exec_try(node, env)

    def _compile_assign(self, node):
        target = node.target
        op = node.op
        line = node.line
        value_fn = self._expr_fn(node.expr)
        tcls = target.__class__

        if tcls is Ident:
            name = target.name
            if op == "=":

                def run_assign(env):
                    value = value_fn(env)
                    scope = env
                    while scope is not None:
                        variables = scope.vars
                        if name in variables:
                            if name in scope.consts:
                                raise HyrdonRuntimeError(
                                    "нельзя изменить константу '%s'" % name, line
                                )
                            variables[name] = value
                            return value
                        scope = scope.parent
                    raise HyrdonRuntimeError(
                        "переменная '%s' не определена" % name, line
                    )

                return run_assign

            bin_op = op[:-1]
            binop = self.binop

            def run_assign_op(env):
                value = value_fn(env)
                scope = env
                while scope is not None:
                    variables = scope.vars
                    if name in variables:
                        if name in scope.consts:
                            raise HyrdonRuntimeError(
                                "нельзя изменить константу '%s'" % name, line
                            )
                        value = binop(bin_op, variables[name], value, line)
                        variables[name] = value
                        return value
                    scope = scope.parent
                raise HyrdonRuntimeError(
                    "переменная '%s' не определена" % name, line
                )

            return run_assign_op

        if tcls is Index:
            obj_fn = self._expr_fn(target.obj)
            key_fn = self._expr_fn(target.index)
            index_get = self.index_get
            index_set = self.index_set

            if op == "=":

                def run_index_set(env):
                    container = obj_fn(env)
                    key = key_fn(env)
                    value = value_fn(env)
                    index_set(container, key, value, line)
                    return value

                return run_index_set

            bin_op = op[:-1]
            binop = self.binop

            def run_index_op(env):
                container = obj_fn(env)
                key = key_fn(env)
                value = value_fn(env)
                current = index_get(container, key, line)
                value = binop(bin_op, current, value, line)
                index_set(container, key, value, line)
                return value

            return run_index_op

        if tcls is Attr:
            obj_fn = self._expr_fn(target.obj)
            name = target.name

            if op == "=":

                def run_attr_set(env):
                    obj = obj_fn(env)
                    value = value_fn(env)
                    if not isinstance(obj, dict):
                        raise HyrdonRuntimeError("поле можно задать только у словаря", line)
                    obj[name] = value
                    return value

                return run_attr_set

            bin_op = op[:-1]
            binop = self.binop

            def run_attr_op(env):
                obj = obj_fn(env)
                value = value_fn(env)
                if not isinstance(obj, dict):
                    raise HyrdonRuntimeError("поле можно задать только у словаря", line)
                if name not in obj:
                    raise HyrdonRuntimeError(
                        "поле '%s' отсутствует в словаре" % name, line
                    )
                value = binop(bin_op, obj[name], value, line)
                obj[name] = value
                return value

            return run_attr_op

        return lambda env: self.exec_assign(node, env)

    def _compile_expr(self, node):
        cls = node.__class__

        if cls is Literal:
            value = node.value
            return lambda env: value

        if cls is Ident:
            name = node.name
            line = node.line
            get = Environment.get

            def run_ident(env):
                value = env.vars.get(name, _MISSING)
                if value is not _MISSING:
                    return value
                scope = env.parent
                while scope is not None:
                    value = scope.vars.get(name, _MISSING)
                    if value is not _MISSING:
                        return value
                    scope = scope.parent
                return get(env, name, line)

            return run_ident

        if cls is Binary:
            left = self._expr_fn(node.left)
            right = self._expr_fn(node.right)
            op = node.op
            line = node.line
            fast = _FAST_BIN.get(op)
            binop = self.binop

            if fast is not None:
                numeric = _NUMERIC

                def run_fast(env):
                    a = left(env)
                    b = right(env)
                    if a.__class__ in numeric and b.__class__ in numeric:
                        return fast(a, b)
                    return binop(op, a, b, line)

                return run_fast

            def run_binop(env):
                return binop(op, left(env), right(env), line)

            return run_binop

        if cls is Call:
            callee = self._expr_fn(node.callee)
            args = tuple(self._expr_fn(arg) for arg in node.args)
            line = node.line
            call = self.call_value

            def run_call(env):
                return call(callee(env), [arg(env) for arg in args], line)

            return run_call

        if cls is ListLit:
            items = tuple(self._expr_fn(item) for item in node.items)

            def run_list(env):
                return [item(env) for item in items]

            return run_list

        if cls is DictLit:
            pairs = tuple(
                (self._expr_fn(key), self._expr_fn(value)) for key, value in node.pairs
            )

            def run_dict(env):
                result = {}
                for key_fn, value_fn in pairs:
                    result[hashable_key(key_fn(env))] = value_fn(env)
                return result

            return run_dict

        if cls is Unary:
            operand_fn = self._expr_fn(node.operand)
            op = node.op
            line = node.line
            require_number = self.require_number

            def run_unary(env):
                operand = operand_fn(env)
                if op == "-":
                    require_number(op, operand, line)
                    return -operand
                if op == "+":
                    require_number(op, operand, line)
                    return +operand
                if op in ("!", "not"):
                    return not truthy(operand)
                if isinstance(operand, bool) or not isinstance(operand, int):
                    raise HyrdonRuntimeError("операция ~ требует целое число", line)
                return ~operand

            return run_unary

        if cls is Logical:
            left = self._expr_fn(node.left)
            right = self._expr_fn(node.right)
            is_and = node.op == "and"

            def run_logical(env):
                value = left(env)
                if is_and:
                    if not truthy(value):
                        return value
                    return right(env)
                if truthy(value):
                    return value
                return right(env)

            return run_logical

        if cls is Ternary:
            cond = self._expr_fn(node.cond)
            then = self._expr_fn(node.then)
            otherwise = self._expr_fn(node.otherwise)

            def run_ternary(env):
                if truthy(cond(env)):
                    return then(env)
                return otherwise(env)

            return run_ternary

        if cls is Attr:
            obj_fn = self._expr_fn(node.obj)
            name = node.name
            line = node.line
            registry = library.BUILTINS

            def run_attr(env):
                obj = obj_fn(env)
                if isinstance(obj, dict):
                    try:
                        return obj[name]
                    except KeyError:
                        pass
                if name in registry:
                    return BoundBuiltin(name, obj)
                if isinstance(obj, dict):
                    raise HyrdonRuntimeError(
                        "поле '%s' отсутствует в словаре" % name, line
                    )
                raise HyrdonRuntimeError(
                    "у типа %s нет поля '%s'" % (type_name(obj), name), line
                )

            return run_attr

        if cls is Index:
            obj_fn = self._expr_fn(node.obj)
            index_fn = self._expr_fn(node.index)
            line = node.line
            index_get = self.index_get

            def run_index(env):
                return index_get(obj_fn(env), index_fn(env), line)

            return run_index

        if cls is Lambda:
            params = node.params
            body = node.body
            line = node.line

            def run_lambda(env):
                return HyrdonFunction(None, params, body, env, line)

            return run_lambda

        return lambda env: self._eval_slow(node, env)

    def exec_try(self, node, env):
        try:
            try:
                self.exec_block(node.body, env)
            except HyrdonRuntimeError as error:
                scope = Environment(env)
                scope.define(node.err_name, error.message)
                self.exec_block(node.handler, scope)
        finally:
            if node.final:
                self.exec_block(node.final, Environment(env))
        return None

    def exec_assign(self, node, env):
        value = self.eval(node.expr, env)
        target = node.target
        op = node.op

        if isinstance(target, Ident):
            if op != "=":
                current = env.get(target.name, node.line)
                value = self.binop(op[:-1], current, value, node.line)
            env.assign(target.name, value, node.line)
            return value

        if isinstance(target, Index):
            container = self.eval(target.obj, env)
            key = self.eval(target.index, env)
            if op != "=":
                current = self.index_get(container, key, node.line)
                value = self.binop(op[:-1], current, value, node.line)
            self.index_set(container, key, value, node.line)
            return value

        if isinstance(target, Attr):
            obj = self.eval(target.obj, env)
            if not isinstance(obj, dict):
                raise HyrdonRuntimeError("поле можно задать только у словаря", node.line)
            if op != "=":
                if target.name not in obj:
                    raise HyrdonRuntimeError(
                        "поле '%s' отсутствует в словаре" % target.name, node.line
                    )
                value = self.binop(op[:-1], obj[target.name], value, node.line)
            obj[target.name] = value
            return value

        raise HyrdonRuntimeError("недопустимая цель присваивания", node.line)

    def iterate(self, node, iterable):
        if isinstance(iterable, list):
            return list(iterable)
        if isinstance(iterable, str):
            return list(iterable)
        if isinstance(iterable, dict):
            return list(iterable.keys())
        if isinstance(iterable, int) and not isinstance(iterable, bool):
            return list(range(iterable))
        raise HyrdonRuntimeError(
            "нельзя перебирать значение типа %s" % type_name(iterable), node.line
        )

    # -- выражения ---------------------------------------------------------

    def eval(self, node, env):
        handler = _EVAL_DISPATCH.get(node.__class__)
        if handler is not None:
            return handler(self, node, env)
        return self._eval_slow(node, env)

    def _eval_slow(self, node, env):
        if isinstance(node, Literal):
            return node.value

        if isinstance(node, Ident):
            return env.get(node.name, node.line)

        if isinstance(node, ListLit):
            return [self.eval(item, env) for item in node.items]

        if isinstance(node, DictLit):
            result = {}
            for key_node, value_node in node.pairs:
                key = self.eval(key_node, env)
                result[hashable_key(key)] = self.eval(value_node, env)
            return result

        if isinstance(node, Unary):
            operand = self.eval(node.operand, env)
            if node.op == "-":
                self.require_number(node.op, operand, node.line)
                return -operand
            if node.op == "+":
                self.require_number(node.op, operand, node.line)
                return +operand
            if node.op in ("!", "not"):
                return not truthy(operand)
            if node.op == "~":
                if isinstance(operand, bool) or not isinstance(operand, int):
                    raise HyrdonRuntimeError("операция ~ требует целое число", node.line)
                return ~operand
            raise HyrdonRuntimeError("неизвестная унарная операция %r" % node.op, node.line)

        if isinstance(node, Logical):
            left = self.eval(node.left, env)
            if node.op == "and":
                if not truthy(left):
                    return left
                return self.eval(node.right, env)
            if truthy(left):
                return left
            return self.eval(node.right, env)

        if isinstance(node, Binary):
            left = self.eval(node.left, env)
            right = self.eval(node.right, env)
            return self.binop(node.op, left, right, node.line)

        if isinstance(node, Ternary):
            if truthy(self.eval(node.cond, env)):
                return self.eval(node.then, env)
            return self.eval(node.otherwise, env)

        if isinstance(node, Call):
            callee = self.eval(node.callee, env)
            args = [self.eval(arg, env) for arg in node.args]
            return self.call_value(callee, args, node.line)

        if isinstance(node, Attr):
            obj = self.eval(node.obj, env)
            if isinstance(obj, dict) and node.name in obj:
                return obj[node.name]
            if node.name in library.BUILTINS:
                return BoundBuiltin(node.name, obj)
            if isinstance(obj, dict):
                raise HyrdonRuntimeError(
                    "поле '%s' отсутствует в словаре" % node.name, node.line
                )
            raise HyrdonRuntimeError(
                "у типа %s нет поля '%s'" % (type_name(obj), node.name), node.line
            )

        if isinstance(node, Index):
            obj = self.eval(node.obj, env)
            index = self.eval(node.index, env)
            return self.index_get(obj, index, node.line)

        if isinstance(node, Lambda):
            return HyrdonFunction(None, node.params, node.body, env, node.line)

        raise HyrdonRuntimeError("неизвестное выражение %r" % (node,), getattr(node, "line", 0))

    # -- доступ к элементам ------------------------------------------------

    def index_get(self, obj, index, line):
        if isinstance(obj, list):
            return self.list_item(obj, index, line)
        if isinstance(obj, str):
            return self.list_item(obj, index, line)
        if isinstance(obj, dict):
            key = hashable_key(index)
            if key not in obj:
                raise HyrdonRuntimeError("ключ %s отсутствует в словаре" % repr_value(index), line)
            return obj[key]
        raise HyrdonRuntimeError(
            "индексация недоступна для типа %s" % type_name(obj), line
        )

    def list_item(self, seq, index, line):
        if isinstance(index, bool) or not isinstance(index, int):
            raise HyrdonRuntimeError("индекс должен быть целым числом", line)
        length = len(seq)
        position = index + length if index < 0 else index
        if position < 0 or position >= length:
            raise HyrdonRuntimeError(
                "индекс %d вне диапазона (длина %d)" % (index, length), line
            )
        return seq[position]

    def index_set(self, obj, index, value, line):
        if isinstance(obj, list):
            if isinstance(index, bool) or not isinstance(index, int):
                raise HyrdonRuntimeError("индекс должен быть целым числом", line)
            position = index + len(obj) if index < 0 else index
            if position < 0 or position >= len(obj):
                raise HyrdonRuntimeError("индекс %d вне диапазона" % index, line)
            obj[position] = value
            return value
        if isinstance(obj, dict):
            obj[hashable_key(index)] = value
            return value
        raise HyrdonRuntimeError("нельзя изменить элемент типа %s" % type_name(obj), line)

    # -- вызовы ------------------------------------------------------------

    def call_value(self, callee, args, line=0):
        if isinstance(callee, HyrdonFunction):
            return self.call_hyrdon(callee, args, line)
        if isinstance(callee, BoundBuiltin):
            implementation = library.BUILTINS.get(callee.name)
            if implementation is None:
                raise HyrdonRuntimeError("неизвестная функция '%s'" % callee.name, line)
            return self.call_builtin(callee.name, implementation, [callee.receiver] + args, line)
        if isinstance(callee, BuiltinFunction):
            implementation = library.BUILTINS.get(callee.name)
            if implementation is None:
                raise HyrdonRuntimeError("неизвестная функция '%s'" % callee.name, line)
            return self.call_builtin(callee.name, implementation, args, line)
        if isinstance(callee, NativeFunction):
            return self.call_builtin(callee.name, callee.fn, args, line)
        raise HyrdonRuntimeError(
            "значение типа %s нельзя вызвать" % type_name(callee), line
        )

    def call_builtin(self, name, implementation, args, line):
        try:
            return implementation(self, args)
        except HyrdonRuntimeError as error:
            if error.line is None:
                error.line = line
            raise
        except ZeroDivisionError:
            raise HyrdonRuntimeError("деление на ноль", line)
        except (ValueError, TypeError, OverflowError) as error:
            raise HyrdonRuntimeError("%s: %s" % (name, error), line)
        except RecursionError:
            raise HyrdonRuntimeError("слишком глубокая рекурсия", line)

    def call_hyrdon(self, fn, args, line):
        params = fn.params
        count = len(args)
        if count > len(params):
            raise HyrdonRuntimeError(
                "функция %s ожидает не более %d аргументов, передано %d"
                % (fn.name or "lambda", len(params), count),
                line,
            )
        required = fn.required
        if count < required:
            raise HyrdonRuntimeError(
                "функция %s ожидает минимум %d аргументов, передано %d"
                % (fn.name or "lambda", required, count),
                line,
            )

        scope = Environment(fn.closure)
        define = scope.define
        for index, param in enumerate(params):
            if index < count:
                define(param.name, args[index])
            else:
                define(param.name, self.eval(param.default, scope))

        exec_statement = self.exec_statement
        try:
            for step in self._block_fn(fn.body):
                step(scope)
        except ReturnSignal as signal:
            return signal.value
        except HyrdonRuntimeError as error:
            error.frames.append((fn.name or "lambda", line))
            raise
        return None

    # -- операции ----------------------------------------------------------

    def require_number(self, op, value, line):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise HyrdonRuntimeError(
                "операция %s требует число, получено %s" % (op, type_name(value)), line
            )

    def require_int(self, op, value, line):
        if isinstance(value, bool) or not isinstance(value, int):
            raise HyrdonRuntimeError(
                "операция %s требует целое число, получено %s" % (op, type_name(value)), line
            )

    def binop(self, op, left, right, line):
        if left.__class__ in _NUMERIC and right.__class__ in _NUMERIC:
            fast = _FAST_BIN.get(op)
            if fast is not None:
                return fast(left, right)

        if op == "==":
            return equals(left, right)
        if op == "!=":
            return not equals(left, right)

        if op == "in":
            return self.contains(right, left, line)
        if op == "not in":
            return not self.contains(right, left, line)

        if op == "+":
            if isinstance(left, str) and isinstance(right, str):
                return left + right
            if isinstance(left, list) and isinstance(right, list):
                return left + right
            if isinstance(left, dict) and isinstance(right, dict):
                merged = dict(left)
                merged.update(right)
                return merged
            if self.is_number(left) and self.is_number(right):
                return left + right
            raise HyrdonRuntimeError(
                "нельзя сложить %s и %s" % (type_name(left), type_name(right)), line
            )

        if op == "*":
            if self.is_number(left) and self.is_number(right):
                return left * right
            if isinstance(left, str) and isinstance(right, int) and not isinstance(right, bool):
                return left * right
            if isinstance(right, str) and isinstance(left, int) and not isinstance(left, bool):
                return right * left
            if isinstance(left, list) and isinstance(right, int) and not isinstance(right, bool):
                return left * right
            if isinstance(right, list) and isinstance(left, int) and not isinstance(left, bool):
                return right * left
            raise HyrdonRuntimeError(
                "нельзя умножить %s на %s" % (type_name(left), type_name(right)), line
            )

        if op in ("-", "/", "//", "%", "**"):
            self.require_number(op, left, line)
            self.require_number(op, right, line)
            if op == "-":
                return left - right
            if op == "/":
                if right == 0:
                    raise HyrdonRuntimeError("деление на ноль", line)
                return left / right
            if op == "//":
                if right == 0:
                    raise HyrdonRuntimeError("деление на ноль", line)
                return left // right
            if op == "%":
                if right == 0:
                    raise HyrdonRuntimeError("остаток от деления на ноль", line)
                return left % right
            try:
                result = left ** right
            except OverflowError:
                raise HyrdonRuntimeError("слишком большое число при возведении в степень", line)
            if isinstance(result, complex):
                raise HyrdonRuntimeError("комплексные числа не поддерживаются", line)
            return result

        if op in ("<", "<=", ">", ">="):
            if self.is_number(left) and self.is_number(right):
                return self.compare_numbers(op, left, right)
            if isinstance(left, str) and isinstance(right, str):
                return self.compare_strings(op, left, right)
            raise HyrdonRuntimeError(
                "нельзя сравнить %s и %s" % (type_name(left), type_name(right)), line
            )

        if op in ("&", "|", "^", "<<", ">>"):
            self.require_int(op, left, line)
            self.require_int(op, right, line)
            if op == "&":
                return left & right
            if op == "|":
                return left | right
            if op == "^":
                return left ^ right
            if op == "<<":
                return left << right
            return left >> right

        raise HyrdonRuntimeError("неизвестная операция %r" % op, line)

    def compare_numbers(self, op, left, right):
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        if op == ">":
            return left > right
        return left >= right

    def compare_strings(self, op, left, right):
        if op == "<":
            return left < right
        if op == "<=":
            return left <= right
        if op == ">":
            return left > right
        return left >= right

    def is_number(self, value):
        return isinstance(value, (int, float)) and not isinstance(value, bool)

    def contains(self, container, item, line):
        if isinstance(container, list):
            return any(equals(element, item) for element in container)
        if isinstance(container, str):
            if not isinstance(item, str):
                raise HyrdonRuntimeError("в строке можно искать только строку", line)
            return item in container
        if isinstance(container, dict):
            return hashable_key(item) in container
        raise HyrdonRuntimeError(
            "операция 'in' не работает с типом %s" % type_name(container), line
        )
