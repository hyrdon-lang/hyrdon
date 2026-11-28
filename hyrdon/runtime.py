"""Среда выполнения Hyrdon: значения, области видимости, преобразования."""

import json

from .errors import HyrdonRuntimeError

_MISSING = object()
_SIMPLE = frozenset((int, float, str, bool))


class Environment:
    """Область видимости с поддержкой констант."""

    __slots__ = ("vars", "consts", "parent")

    def __init__(self, parent=None):
        self.vars = {}
        self.consts = set()
        self.parent = parent

    def define(self, name, value, const=False):
        self.vars[name] = value
        if const:
            self.consts.add(name)
        elif self.consts:
            self.consts.discard(name)

    def get(self, name, line=None):
        env = self
        while env is not None:
            variables = env.vars
            value = variables.get(name, _MISSING)
            if value is not _MISSING:
                return value
            env = env.parent
        raise HyrdonRuntimeError("переменная '%s' не определена" % name, line)

    def contains(self, name):
        env = self
        while env is not None:
            if name in env.vars:
                return True
            env = env.parent
        return False

    def assign(self, name, value, line=None):
        env = self
        while env is not None:
            if name in env.vars:
                if name in env.consts:
                    raise HyrdonRuntimeError(
                        "нельзя изменить константу '%s'" % name, line
                    )
                env.vars[name] = value
                return value
            env = env.parent
        raise HyrdonRuntimeError("переменная '%s' не определена" % name, line)


class HyrdonFunction:
    """Пользовательская функция Hyrdon."""

    __slots__ = ("name", "params", "body", "closure", "line", "required")

    def __init__(self, name, params, body, closure, line=0):
        self.name = name
        self.params = params
        self.body = body
        self.closure = closure
        self.line = line
        self.required = sum(1 for param in params if param.default is None)

    def __repr__(self):
        return "<function %s>" % (self.name or "lambda")


class BuiltinFunction:
    """Встроенная функция, зарегистрированная в BUILTINS."""

    __slots__ = ("name",)

    def __init__(self, name):
        self.name = name

    def __repr__(self):
        return "<builtin %s>" % self.name


class BoundBuiltin:
    """Встроенная функция, привязанная к получателю: значение.метод(args)."""

    __slots__ = ("name", "receiver")

    def __init__(self, name, receiver):
        self.name = name
        self.receiver = receiver

    def __repr__(self):
        return "<bound %s>" % self.name


class NativeFunction:
    """Функция, созданная стандартной библиотекой (compose, partial, memoize)."""

    __slots__ = ("name", "fn")

    def __init__(self, name, fn):
        self.name = name
        self.fn = fn

    def __repr__(self):
        return "<function %s>" % self.name


def type_name(value):
    if value is None:
        return "null"
    if value is True or value is False:
        return "bool"
    if isinstance(value, str):
        return "string"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    if isinstance(value, (HyrdonFunction, BuiltinFunction, BoundBuiltin)):
        return "function"
    return "unknown"


def repr_value(value):
    """Представление значения в исходном коде."""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, float):
        if value != value:
            return "nan"
        if value == float("inf"):
            return "inf"
        if value == float("-inf"):
            return "-inf"
        return repr(value)
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(repr_value(item) for item in value) + "]"
    if isinstance(value, dict):
        parts = []
        for key, item in value.items():
            parts.append("%s: %s" % (repr_value(key), repr_value(item)))
        return "{" + ", ".join(parts) + "}"
    if isinstance(value, HyrdonFunction):
        return "<function %s>" % (value.name or "lambda")
    if isinstance(value, BuiltinFunction):
        return "<builtin %s>" % value.name
    if isinstance(value, BoundBuiltin):
        return "<builtin %s>" % value.name
    return str(value)


def to_str(value):
    """Строковое представление для print/str: строки без кавычек."""
    if isinstance(value, str):
        return value
    return repr_value(value)


def truthy(value):
    if value is None:
        return False
    if value is True:
        return True
    if value is False:
        return False
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (str, list, dict)):
        return len(value) > 0
    return True


def equals(a, b):
    kind = a.__class__
    if kind is b.__class__ and kind in _SIMPLE:
        return a == b
    if a is None or b is None:
        return a is b
    if isinstance(a, (HyrdonFunction, BuiltinFunction, BoundBuiltin)):
        return a is b
    if isinstance(b, (HyrdonFunction, BuiltinFunction, BoundBuiltin)):
        return a is b
    if isinstance(a, bool) != isinstance(b, bool):
        if isinstance(a, bool) or isinstance(b, bool):
            return False
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            return False
        return all(equals(x, y) for x, y in zip(a, b))
    if isinstance(a, dict) and isinstance(b, dict):
        if len(a) != len(b):
            return False
        for key, value in a.items():
            if key not in b:
                return False
            if not equals(value, b[key]):
                return False
        return True
    return type(a) is type(b) and a == b


def hashable_key(value):
    """Приводит ключ словаря к хешируемому виду."""
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return to_str(value)
