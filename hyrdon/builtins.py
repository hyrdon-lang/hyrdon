"""Стандартная библиотека Hyrdon.

Каждая встроенная функция имеет сигнатуру ``fn(interp, args)`` и
зарегистрирована в словаре BUILTINS под своим именем. Метаданные
(категория, сигнатура, описание) хранятся в INFO и используются
командой ``hyrdon --builtins`` и функцией ``help``.
"""

import base64
import datetime as _dt
import hashlib
import itertools
import json
import math
import os
import random as _random
import re as _re
import time as _time
import urllib.parse as _url
import uuid as _uuid
import zlib

from .errors import HyrdonRuntimeError
from .runtime import (
    BoundBuiltin,
    BuiltinFunction,
    HyrdonFunction,
    NativeFunction,
    equals,
    hashable_key,
    repr_value,
    to_str,
    truthy,
    type_name,
)

BUILTINS = {}
INFO = {}
CATEGORIES = []

_MISSING = object()


def _reg(name, category, signature, description, *aliases):
    if category not in CATEGORIES:
        CATEGORIES.append(category)

    def decorator(fn):
        for alias in (name,) + aliases:
            BUILTINS[alias] = fn
            INFO[alias] = (category, signature, description)
        return fn

    return decorator


# --------------------------------------------------------------------------
# Помощники
# --------------------------------------------------------------------------


def _a(name, args, index, default=_MISSING):
    if index < len(args):
        return args[index]
    if default is _MISSING:
        raise HyrdonRuntimeError(
            "%s: не хватает аргументов (нужно минимум %d, передано %d)"
            % (name, index + 1, len(args))
        )
    return default


def _need(name, args, low, high=None):
    count = len(args)
    if count < low:
        raise HyrdonRuntimeError(
            "%s: нужно минимум %d аргумент(ов), передано %d" % (name, low, count)
        )
    if high is not None and count > high:
        raise HyrdonRuntimeError(
            "%s: нужно не более %d аргумент(ов), передано %d" % (name, high, count)
        )


def _str(name, value):
    if not isinstance(value, str):
        raise HyrdonRuntimeError(
            "%s: ожидается строка, получено %s" % (name, type_name(value))
        )
    return value


def _list(name, value):
    if not isinstance(value, list):
        raise HyrdonRuntimeError(
            "%s: ожидается список, получено %s" % (name, type_name(value))
        )
    return value


def _dict(name, value):
    if not isinstance(value, dict):
        raise HyrdonRuntimeError(
            "%s: ожидается словарь, получено %s" % (name, type_name(value))
        )
    return value


def _num(name, value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return value
    raise HyrdonRuntimeError(
        "%s: ожидается число, получено %s" % (name, type_name(value))
    )


def _int(name, value):
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    raise HyrdonRuntimeError(
        "%s: ожидается целое число, получено %s" % (name, type_name(value))
    )


def _callable(name, value):
    if isinstance(
        value, (HyrdonFunction, BuiltinFunction, BoundBuiltin, NativeFunction)
    ):
        return value
    raise HyrdonRuntimeError(
        "%s: ожидается функция, получено %s" % (name, type_name(value))
    )


def _count(name, args, index, default):
    value = _a(name, args, index, default)
    return _int(name, value)


# --------------------------------------------------------------------------
# Математика
# --------------------------------------------------------------------------


@_reg("abs", "математика", "abs(x)", "Модуль числа.")
def b_abs(interp, args):
    return abs(_num("abs", _a("abs", args, 0)))


@_reg("sign", "математика", "sign(x)", "Знак числа: -1, 0 или 1.")
def b_sign(interp, args):
    value = _num("sign", _a("sign", args, 0))
    return (value > 0) - (value < 0)


@_reg("floor", "математика", "floor(x)", "Округление вниз до целого.")
def b_floor(interp, args):
    return math.floor(_num("floor", _a("floor", args, 0)))


@_reg("ceil", "математика", "ceil(x)", "Округление вверх до целого.")
def b_ceil(interp, args):
    return math.ceil(_num("ceil", _a("ceil", args, 0)))


@_reg("round", "математика", "round(x, digits=0)", "Округление до digits знаков.")
def b_round(interp, args):
    value = _num("round", _a("round", args, 0))
    digits = _int("round", _a("round", args, 1, 0))
    return round(value, digits)


@_reg("trunc", "математика", "trunc(x)", "Отбрасывание дробной части.")
def b_trunc(interp, args):
    return math.trunc(_num("trunc", _a("trunc", args, 0)))


@_reg("sqrt", "математика", "sqrt(x)", "Квадратный корень.")
def b_sqrt(interp, args):
    value = _num("sqrt", _a("sqrt", args, 0))
    if value < 0:
        raise HyrdonRuntimeError("sqrt: отрицательное число")
    return math.sqrt(value)


@_reg("cbrt", "математика", "cbrt(x)", "Кубический корень.")
def b_cbrt(interp, args):
    value = _num("cbrt", _a("cbrt", args, 0))
    return math.copysign(abs(value) ** (1.0 / 3.0), value)


@_reg("pow", "математика", "pow(base, exponent)", "Возведение в степень.")
def b_pow(interp, args):
    base = _num("pow", _a("pow", args, 0))
    exponent = _num("pow", _a("pow", args, 1))
    result = base ** exponent
    if isinstance(result, complex):
        raise HyrdonRuntimeError("pow: результат не является действительным числом")
    return result


@_reg("exp", "математика", "exp(x)", "Экспонента.")
def b_exp(interp, args):
    return math.exp(_num("exp", _a("exp", args, 0)))


@_reg("log", "математика", "log(x, base=e)", "Логарифм.")
def b_log(interp, args):
    value = _num("log", _a("log", args, 0))
    if value <= 0:
        raise HyrdonRuntimeError("log: аргумент должен быть больше нуля")
    if len(args) > 1:
        base = _num("log", args[1])
        if base <= 0 or base == 1:
            raise HyrdonRuntimeError("log: недопустимое основание")
        return math.log(value, base)
    return math.log(value)


@_reg("log2", "математика", "log2(x)", "Логарифм по основанию 2.")
def b_log2(interp, args):
    value = _num("log2", _a("log2", args, 0))
    if value <= 0:
        raise HyrdonRuntimeError("log2: аргумент должен быть больше нуля")
    return math.log2(value)


@_reg("log10", "математика", "log10(x)", "Десятичный логарифм.")
def b_log10(interp, args):
    value = _num("log10", _a("log10", args, 0))
    if value <= 0:
        raise HyrdonRuntimeError("log10: аргумент должен быть больше нуля")
    return math.log10(value)


@_reg("sin", "математика", "sin(x)", "Синус (радианы).")
def b_sin(interp, args):
    return math.sin(_num("sin", _a("sin", args, 0)))


@_reg("cos", "математика", "cos(x)", "Косинус (радианы).")
def b_cos(interp, args):
    return math.cos(_num("cos", _a("cos", args, 0)))


@_reg("tan", "математика", "tan(x)", "Тангенс (радианы).")
def b_tan(interp, args):
    return math.tan(_num("tan", _a("tan", args, 0)))


@_reg("asin", "математика", "asin(x)", "Арксинус.")
def b_asin(interp, args):
    return math.asin(_num("asin", _a("asin", args, 0)))


@_reg("acos", "математика", "acos(x)", "Арккосинус.")
def b_acos(interp, args):
    return math.acos(_num("acos", _a("acos", args, 0)))


@_reg("atan", "математика", "atan(x)", "Арктангенс.")
def b_atan(interp, args):
    return math.atan(_num("atan", _a("atan", args, 0)))


@_reg("atan2", "математика", "atan2(y, x)", "Арктангенс отношения y/x.")
def b_atan2(interp, args):
    return math.atan2(_num("atan2", _a("atan2", args, 0)), _num("atan2", _a("atan2", args, 1)))


@_reg("sinh", "математика", "sinh(x)", "Гиперболический синус.")
def b_sinh(interp, args):
    return math.sinh(_num("sinh", _a("sinh", args, 0)))


@_reg("cosh", "математика", "cosh(x)", "Гиперболический косинус.")
def b_cosh(interp, args):
    return math.cosh(_num("cosh", _a("cosh", args, 0)))


@_reg("tanh", "математика", "tanh(x)", "Гиперболический тангенс.")
def b_tanh(interp, args):
    return math.tanh(_num("tanh", _a("tanh", args, 0)))


@_reg("degrees", "математика", "degrees(radians)", "Радианы в градусы.")
def b_degrees(interp, args):
    return math.degrees(_num("degrees", _a("degrees", args, 0)))


@_reg("radians", "математика", "radians(degrees)", "Градусы в радианы.")
def b_radians(interp, args):
    return math.radians(_num("radians", _a("radians", args, 0)))


@_reg("hypot", "математика", "hypot(a, b)", "Длина гипотенузы.")
def b_hypot(interp, args):
    return math.hypot(_num("hypot", _a("hypot", args, 0)), _num("hypot", _a("hypot", args, 1)))


@_reg("gcd", "математика", "gcd(a, b)", "Наибольший общий делитель.")
def b_gcd(interp, args):
    return math.gcd(_int("gcd", _a("gcd", args, 0)), _int("gcd", _a("gcd", args, 1)))


@_reg("lcm", "математика", "lcm(a, b)", "Наименьшее общее кратное.")
def b_lcm(interp, args):
    return math.lcm(_int("lcm", _a("lcm", args, 0)), _int("lcm", _a("lcm", args, 1)))


@_reg("factorial", "математика", "factorial(n)", "Факториал.")
def b_factorial(interp, args):
    value = _int("factorial", _a("factorial", args, 0))
    if value < 0:
        raise HyrdonRuntimeError("factorial: нужно неотрицательное число")
    return math.factorial(value)


@_reg("is_prime", "математика", "is_prime(n)", "Проверка числа на простоту.")
def b_is_prime(interp, args):
    value = _int("is_prime", _a("is_prime", args, 0))
    if value < 2:
        return False
    if value % 2 == 0:
        return value == 2
    divisor = 3
    while divisor * divisor <= value:
        if value % divisor == 0:
            return False
        divisor += 2
    return True


@_reg("mod", "математика", "mod(a, b)", "Остаток от деления.")
def b_mod(interp, args):
    left = _num("mod", _a("mod", args, 0))
    right = _num("mod", _a("mod", args, 1))
    if right == 0:
        raise HyrdonRuntimeError("mod: деление на ноль")
    return left % right


@_reg("divmod", "математика", "divmod(a, b)", "Частное и остаток списком [q, r].")
def b_divmod(interp, args):
    left = _num("divmod", _a("divmod", args, 0))
    right = _num("divmod", _a("divmod", args, 1))
    if right == 0:
        raise HyrdonRuntimeError("divmod: деление на ноль")
    quotient, remainder = divmod(left, right)
    return [quotient, remainder]


@_reg("clamp", "математика", "clamp(x, low, high)", "Ограничение значения диапазоном.")
def b_clamp(interp, args):
    value = _num("clamp", _a("clamp", args, 0))
    low = _num("clamp", _a("clamp", args, 1))
    high = _num("clamp", _a("clamp", args, 2))
    if low > high:
        raise HyrdonRuntimeError("clamp: нижняя граница больше верхней")
    return low if value < low else high if value > high else value


@_reg("lerp", "математика", "lerp(a, b, t)", "Линейная интерполяция между a и b.")
def b_lerp(interp, args):
    start = _num("lerp", _a("lerp", args, 0))
    end = _num("lerp", _a("lerp", args, 1))
    t = _num("lerp", _a("lerp", args, 2))
    return start + (end - start) * t


@_reg("sum", "математика", "sum(values, start=0)", "Сумма элементов списка.")
def b_sum(interp, args):
    values = _a("sum", args, 0)
    if not isinstance(values, list):
        raise HyrdonRuntimeError("sum: ожидается список")
    total = _a("sum", args, 1, 0)
    for value in values:
        total = total + _num("sum", value)
    return total


@_reg("product", "математика", "product(values)", "Произведение элементов списка.")
def b_product(interp, args):
    values = _list("product", _a("product", args, 0))
    total = 1
    for value in values:
        total = total * _num("product", value)
    return total


@_reg("min", "математика", "min(values) | min(a, b, ...)", "Минимальное значение.")
def b_min(interp, args):
    _need("min", args, 1)
    values = args[0] if len(args) == 1 and isinstance(args[0], list) else list(args)
    if not values:
        raise HyrdonRuntimeError("min: пустой список")
    try:
        return min(values)
    except TypeError:
        raise HyrdonRuntimeError("min: значения несравнимы")


@_reg("max", "математика", "max(values) | max(a, b, ...)", "Максимальное значение.")
def b_max(interp, args):
    _need("max", args, 1)
    values = args[0] if len(args) == 1 and isinstance(args[0], list) else list(args)
    if not values:
        raise HyrdonRuntimeError("max: пустой список")
    try:
        return max(values)
    except TypeError:
        raise HyrdonRuntimeError("max: значения несравнимы")


@_reg("isnan", "математика", "isnan(x)", "Является ли значение NaN.")
def b_isnan(interp, args):
    return math.isnan(_num("isnan", _a("isnan", args, 0)))


@_reg("isinf", "математика", "isinf(x)", "Является ли значение бесконечностью.")
def b_isinf(interp, args):
    return math.isinf(_num("isinf", _a("isinf", args, 0)))


@_reg("random", "математика", "random()", "Случайное число от 0 до 1.")
def b_random(interp, args):
    return _random.random()


@_reg("randint", "математика", "randint(a, b)", "Случайное целое от a до b включительно.")
def b_randint(interp, args):
    low = _int("randint", _a("randint", args, 0))
    high = _int("randint", _a("randint", args, 1))
    if low > high:
        raise HyrdonRuntimeError("randint: нижняя граница больше верхней")
    return _random.randint(low, high)


@_reg("randrange", "математика", "randrange(stop) | randrange(start, stop, step=1)", "Случайное целое из диапазона.")
def b_randrange(interp, args):
    _need("randrange", args, 1, 3)
    values = [_int("randrange", value) for value in args]
    try:
        return _random.randrange(*values)
    except ValueError as error:
        raise HyrdonRuntimeError("randrange: %s" % error)


@_reg("uniform", "математика", "uniform(a, b)", "Случайное дробное число от a до b.")
def b_uniform(interp, args):
    return _random.uniform(_num("uniform", _a("uniform", args, 0)), _num("uniform", _a("uniform", args, 1)))


@_reg("gauss", "математика", "gauss(mu=0, sigma=1)", "Случайное число из нормального распределения.")
def b_gauss(interp, args):
    mean = _num("gauss", _a("gauss", args, 0, 0))
    sigma = _num("gauss", _a("gauss", args, 1, 1))
    return _random.gauss(mean, sigma)


@_reg("choice", "математика", "choice(values)", "Случайный элемент списка или строки.")
def b_choice(interp, args):
    values = _a("choice", args, 0)
    if not isinstance(values, (list, str)):
        raise HyrdonRuntimeError("choice: ожидается список или строка")
    if not values:
        raise HyrdonRuntimeError("choice: пустая последовательность")
    return _random.choice(values)


@_reg("shuffle", "математика", "shuffle(values)", "Перемешивает список на месте и возвращает его.")
def b_shuffle(interp, args):
    values = _list("shuffle", _a("shuffle", args, 0))
    _random.shuffle(values)
    return values


@_reg("sample", "математика", "sample(values, k)", "Случайная выборка k элементов.")
def b_sample(interp, args):
    values = _list("sample", _a("sample", args, 0))
    count = _int("sample", _a("sample", args, 1))
    if count < 0 or count > len(values):
        raise HyrdonRuntimeError("sample: недопустимый размер выборки")
    return _random.sample(values, count)


@_reg("seed", "математика", "seed(value)", "Инициализирует генератор случайных чисел.")
def b_seed(interp, args):
    _random.seed(_a("seed", args, 0))
    return None


# --------------------------------------------------------------------------
# Строки
# --------------------------------------------------------------------------


@_reg("len", "строки", "len(value)", "Длина строки, списка или словаря.")
def b_len(interp, args):
    value = _a("len", args, 0)
    if isinstance(value, (str, list, dict)):
        return len(value)
    raise HyrdonRuntimeError("len: не поддерживается для типа %s" % type_name(value))


@_reg("str", "строки", "str(value)", "Строковое представление значения.")
def b_str(interp, args):
    return to_str(_a("str", args, 0))


@_reg("upper", "строки", "upper(s)", "Верхний регистр.")
def b_upper(interp, args):
    return _str("upper", _a("upper", args, 0)).upper()


@_reg("lower", "строки", "lower(s)", "Нижний регистр.")
def b_lower(interp, args):
    return _str("lower", _a("lower", args, 0)).lower()


@_reg("capitalize", "строки", "capitalize(s)", "Первый символ — заглавный.")
def b_capitalize(interp, args):
    return _str("capitalize", _a("capitalize", args, 0)).capitalize()


@_reg("title", "строки", "title(s)", "Каждое слово с заглавной буквы.")
def b_title(interp, args):
    return _str("title", _a("title", args, 0)).title()


@_reg("swapcase", "строки", "swapcase(s)", "Меняет регистр каждого символа.")
def b_swapcase(interp, args):
    return _str("swapcase", _a("swapcase", args, 0)).swapcase()


@_reg("strip", "строки", "strip(s, chars=null)", "Убирает пробелы по краям.", "trim")
def b_strip(interp, args):
    text = _str("strip", _a("strip", args, 0))
    chars = _a("strip", args, 1, None)
    return text.strip(None if chars is None else _str("strip", chars))


@_reg("lstrip", "строки", "lstrip(s, chars=null)", "Убирает пробелы слева.")
def b_lstrip(interp, args):
    text = _str("lstrip", _a("lstrip", args, 0))
    chars = _a("lstrip", args, 1, None)
    return text.lstrip(None if chars is None else _str("lstrip", chars))


@_reg("rstrip", "строки", "rstrip(s, chars=null)", "Убирает пробелы справа.")
def b_rstrip(interp, args):
    text = _str("rstrip", _a("rstrip", args, 0))
    chars = _a("rstrip", args, 1, None)
    return text.rstrip(None if chars is None else _str("rstrip", chars))


@_reg("split", "строки", "split(s, sep=null, maxsplit=-1)", "Разбивает строку в список.")
def b_split(interp, args):
    text = _str("split", _a("split", args, 0))
    sep = _a("split", args, 1, None)
    limit = _count("split", args, 2, -1)
    return text.split(None if sep is None else _str("split", sep), limit)


@_reg("rsplit", "строки", "rsplit(s, sep=null, maxsplit=-1)", "Разбивает строку с конца.")
def b_rsplit(interp, args):
    text = _str("rsplit", _a("rsplit", args, 0))
    sep = _a("rsplit", args, 1, None)
    limit = _count("rsplit", args, 2, -1)
    return text.rsplit(None if sep is None else _str("rsplit", sep), limit)


@_reg("split_lines", "строки", "split_lines(s)", "Разбивает текст на строки.", "lines")
def b_split_lines(interp, args):
    return _str("split_lines", _a("split_lines", args, 0)).splitlines()


@_reg("words", "строки", "words(s)", "Список слов строки.")
def b_words(interp, args):
    return _re.findall(r"\w+", _str("words", _a("words", args, 0)), _re.UNICODE)


@_reg("join", "строки", "join(values, sep='')", "Склеивает элементы списка в строку.")
def b_join(interp, args):
    values = _a("join", args, 0)
    sep = _str("join", _a("join", args, 1, ""))
    if not isinstance(values, list):
        raise HyrdonRuntimeError("join: ожидается список")
    return sep.join(to_str(value) for value in values)


@_reg("replace", "строки", "replace(s, old, new, count=-1)", "Заменяет подстроки.")
def b_replace(interp, args):
    text = _str("replace", _a("replace", args, 0))
    old = _str("replace", _a("replace", args, 1))
    new = _str("replace", _a("replace", args, 2))
    count = _count("replace", args, 3, -1)
    return text.replace(old, new, count)


@_reg("contains", "строки", "contains(container, value)", "Проверяет наличие элемента.")
def b_contains(interp, args):
    container = _a("contains", args, 0)
    value = _a("contains", args, 1)
    if isinstance(container, str):
        return _str("contains", value) in container
    if isinstance(container, list):
        return any(equals(item, value) for item in container)
    if isinstance(container, dict):
        return hashable_key(value) in container
    raise HyrdonRuntimeError("contains: не поддерживается для типа %s" % type_name(container))


@_reg("starts_with", "строки", "starts_with(s, prefix)", "Начинается ли строка с prefix.")
def b_starts_with(interp, args):
    return _str("starts_with", _a("starts_with", args, 0)).startswith(
        _str("starts_with", _a("starts_with", args, 1))
    )


@_reg("ends_with", "строки", "ends_with(s, suffix)", "Заканчивается ли строка на suffix.")
def b_ends_with(interp, args):
    return _str("ends_with", _a("ends_with", args, 0)).endswith(
        _str("ends_with", _a("ends_with", args, 1))
    )


@_reg("find", "строки", "find(s, sub, start=0)", "Позиция подстроки или -1.")
def b_find(interp, args):
    text = _str("find", _a("find", args, 0))
    sub = _str("find", _a("find", args, 1))
    start = _count("find", args, 2, 0)
    return text.find(sub, start)


@_reg("rfind", "строки", "rfind(s, sub)", "Последняя позиция подстроки или -1.")
def b_rfind(interp, args):
    return _str("rfind", _a("rfind", args, 0)).rfind(
        _str("rfind", _a("rfind", args, 1))
    )


@_reg("count", "строки", "count(container, value)", "Сколько раз значение встречается.")
def b_count(interp, args):
    container = _a("count", args, 0)
    value = _a("count", args, 1)
    if isinstance(container, str):
        return container.count(_str("count", value))
    if isinstance(container, list):
        return sum(1 for item in container if equals(item, value))
    if isinstance(container, dict):
        return 1 if hashable_key(value) in container else 0
    raise HyrdonRuntimeError("count: не поддерживается для типа %s" % type_name(container))


@_reg("repeat", "строки", "repeat(value, times)", "Повторяет строку или список.")
def b_repeat(interp, args):
    value = _a("repeat", args, 0)
    times = _int("repeat", _a("repeat", args, 1))
    if times < 0:
        raise HyrdonRuntimeError("repeat: число повторов не может быть отрицательным")
    if isinstance(value, (str, list)):
        return value * times
    raise HyrdonRuntimeError("repeat: ожидается строка или список")


@_reg("reverse", "строки", "reverse(value)", "Обратный порядок строки или списка.")
def b_reverse(interp, args):
    value = _a("reverse", args, 0)
    if isinstance(value, str):
        return value[::-1]
    if isinstance(value, list):
        return list(reversed(value))
    raise HyrdonRuntimeError("reverse: ожидается строка или список")


@_reg("char_at", "строки", "char_at(s, index)", "Символ по индексу.")
def b_char_at(interp, args):
    text = _str("char_at", _a("char_at", args, 0))
    index = _int("char_at", _a("char_at", args, 1))
    try:
        return text[index]
    except IndexError:
        raise HyrdonRuntimeError("char_at: индекс вне диапазона")


@_reg("ord", "строки", "ord(char)", "Код символа.")
def b_ord(interp, args):
    text = _str("ord", _a("ord", args, 0))
    if len(text) != 1:
        raise HyrdonRuntimeError("ord: нужен ровно один символ")
    return ord(text)


@_reg("chr", "строки", "chr(code)", "Символ по коду.")
def b_chr(interp, args):
    code = _int("chr", _a("chr", args, 0))
    try:
        return chr(code)
    except ValueError:
        raise HyrdonRuntimeError("chr: недопустимый код символа")


@_reg("is_digit", "строки", "is_digit(s)", "Состоит ли строка из цифр.")
def b_is_digit(interp, args):
    return _str("is_digit", _a("is_digit", args, 0)).isdigit()


@_reg("is_alpha", "строки", "is_alpha(s)", "Состоит ли строка из букв.")
def b_is_alpha(interp, args):
    return _str("is_alpha", _a("is_alpha", args, 0)).isalpha()


@_reg("is_alnum", "строки", "is_alnum(s)", "Состоит ли строка из букв и цифр.")
def b_is_alnum(interp, args):
    return _str("is_alnum", _a("is_alnum", args, 0)).isalnum()


@_reg("is_space", "строки", "is_space(s)", "Состоит ли строка из пробельных символов.")
def b_is_space(interp, args):
    return _str("is_space", _a("is_space", args, 0)).isspace()


@_reg("is_upper", "строки", "is_upper(s)", "Все буквы в верхнем регистре.")
def b_is_upper(interp, args):
    return _str("is_upper", _a("is_upper", args, 0)).isupper()


@_reg("is_lower", "строки", "is_lower(s)", "Все буквы в нижнем регистре.")
def b_is_lower(interp, args):
    return _str("is_lower", _a("is_lower", args, 0)).islower()


@_reg("pad_left", "строки", "pad_left(s, width, char=' ')", "Дополняет строку слева.")
def b_pad_left(interp, args):
    text = _str("pad_left", _a("pad_left", args, 0))
    width = _int("pad_left", _a("pad_left", args, 1))
    fill = _str("pad_left", _a("pad_left", args, 2, " "))
    return text.rjust(width, fill)


@_reg("pad_right", "строки", "pad_right(s, width, char=' ')", "Дополняет строку справа.")
def b_pad_right(interp, args):
    text = _str("pad_right", _a("pad_right", args, 0))
    width = _int("pad_right", _a("pad_right", args, 1))
    fill = _str("pad_right", _a("pad_right", args, 2, " "))
    return text.ljust(width, fill)


@_reg("center", "строки", "center(s, width, char=' ')", "Центрирует строку.")
def b_center(interp, args):
    text = _str("center", _a("center", args, 0))
    width = _int("center", _a("center", args, 1))
    fill = _str("center", _a("center", args, 2, " "))
    return text.center(width, fill)


@_reg("zfill", "строки", "zfill(s, width)", "Дополняет нулями слева.")
def b_zfill(interp, args):
    return _str("zfill", _a("zfill", args, 0)).zfill(
        _int("zfill", _a("zfill", args, 1))
    )


@_reg("fmt", "строки", "fmt(template, ...)", "Подставляет аргументы вместо {}.", "format")
def b_fmt(interp, args):
    template = _str("fmt", _a("fmt", args, 0))
    values = args[1:]
    result = []
    index = 0
    counter = 0
    total = len(template)
    while index < total:
        if template.startswith("{{", index):
            result.append("{")
            index += 2
        elif template.startswith("}}", index):
            result.append("}")
            index += 2
        elif template.startswith("{}", index):
            if counter >= len(values):
                raise HyrdonRuntimeError("fmt: недостаточно аргументов для {}")
            result.append(to_str(values[counter]))
            counter += 1
            index += 2
        else:
            result.append(template[index])
            index += 1
    return "".join(result)


@_reg("substr", "строки", "substr(s, start, length=null)", "Подстрока с позиции start.")
def b_substr(interp, args):
    text = _str("substr", _a("substr", args, 0))
    start = _int("substr", _a("substr", args, 1))
    length = _a("substr", args, 2, None)
    if length is None:
        return text[start:]
    return text[start : start + _int("substr", length)]


@_reg("slice", "строки", "slice(value, start, end=null)", "Срез строки или списка.")
def b_slice(interp, args):
    value = _a("slice", args, 0)
    start = _int("slice", _a("slice", args, 1, 0))
    end = _a("slice", args, 2, None)
    end = None if end is None else _int("slice", end)
    if isinstance(value, (str, list)):
        return value[start:end]
    raise HyrdonRuntimeError("slice: ожидается строка или список")


@_reg("camel_case", "строки", "camel_case(s)", "Превращает текст в camelCase.")
def b_camel_case(interp, args):
    parts = _re.split(r"[^0-9A-Za-zА-Яа-я]+", _str("camel_case", _a("camel_case", args, 0)))
    parts = [part for part in parts if part]
    if not parts:
        return ""
    first = parts[0][0].lower() + parts[0][1:]
    return first + "".join(part[0].upper() + part[1:] for part in parts[1:])


@_reg("snake_case", "строки", "snake_case(s)", "Превращает текст в snake_case.")
def b_snake_case(interp, args):
    text = _str("snake_case", _a("snake_case", args, 0))
    text = _re.sub(r"([a-zа-я0-9])([A-ZА-Я])", r"\1_\2", text)
    parts = _re.split(r"[^0-9A-Za-zА-Яа-я]+", text)
    return "_".join(part.lower() for part in parts if part)


@_reg("kebab_case", "строки", "kebab_case(s)", "Превращает текст в kebab-case.")
def b_kebab_case(interp, args):
    return b_snake_case(interp, args).replace("_", "-")


@_reg("pascal_case", "строки", "pascal_case(s)", "Превращает текст в PascalCase.")
def b_pascal_case(interp, args):
    camel = b_camel_case(interp, args)
    if not camel:
        return ""
    return camel[0].upper() + camel[1:]


@_reg("escape", "строки", "escape(s)", "Экранирует спецсимволы строки.")
def b_escape(interp, args):
    text = _str("escape", _a("escape", args, 0))
    return (
        text.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\t", "\\t")
        .replace("\r", "\\r")
        .replace('"', '\\"')
    )


@_reg("unescape", "строки", "unescape(s)", "Раскрывает escape-последовательности.")
def b_unescape(interp, args):
    text = _str("unescape", _a("unescape", args, 0))
    result = []
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            nxt = text[index + 1]
            result.append({"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"'}.get(nxt, nxt))
            index += 2
            continue
        result.append(char)
        index += 1
    return "".join(result)


# --------------------------------------------------------------------------
# Списки
# --------------------------------------------------------------------------


@_reg("push", "списки", "push(list, ...)", "Добавляет элементы в конец списка.", "append")
def b_push(interp, args):
    values = _list("push", _a("push", args, 0))
    for value in args[1:]:
        values.append(value)
    return values


@_reg("pop", "списки", "pop(list, index=-1)", "Удаляет и возвращает элемент.")
def b_pop(interp, args):
    values = _list("pop", _a("pop", args, 0))
    index = _count("pop", args, 1, -1)
    if not values:
        raise HyrdonRuntimeError("pop: список пуст")
    try:
        return values.pop(index)
    except IndexError:
        raise HyrdonRuntimeError("pop: индекс вне диапазона")


@_reg("insert", "списки", "insert(list, index, value)", "Вставляет элемент по индексу.")
def b_insert(interp, args):
    values = _list("insert", _a("insert", args, 0))
    index = _int("insert", _a("insert", args, 1))
    value = _a("insert", args, 2)
    values.insert(index, value)
    return values


@_reg("remove", "списки", "remove(list, value)", "Удаляет первое вхождение значения.")
def b_remove(interp, args):
    values = _list("remove", _a("remove", args, 0))
    target = _a("remove", args, 1)
    for index, item in enumerate(values):
        if equals(item, target):
            values.pop(index)
            return True
    return False


@_reg("remove_at", "списки", "remove_at(list, index)", "Удаляет элемент по индексу и возвращает его.")
def b_remove_at(interp, args):
    values = _list("remove_at", _a("remove_at", args, 0))
    index = _int("remove_at", _a("remove_at", args, 1))
    try:
        return values.pop(index)
    except IndexError:
        raise HyrdonRuntimeError("remove_at: индекс вне диапазона")


@_reg("index_of", "списки", "index_of(seq, value)", "Индекс первого вхождения или -1.")
def b_index_of(interp, args):
    seq = _a("index_of", args, 0)
    target = _a("index_of", args, 1)
    if isinstance(seq, str):
        return seq.find(_str("index_of", target))
    if isinstance(seq, list):
        for index, item in enumerate(seq):
            if equals(item, target):
                return index
        return -1
    raise HyrdonRuntimeError("index_of: ожидается строка или список")


@_reg("sort", "списки", "sort(values, desc=false)", "Сортирует список и возвращает новый список.")
def b_sort(interp, args):
    values = _list("sort", _a("sort", args, 0))
    desc = truthy(_a("sort", args, 1, False))
    try:
        return sorted(values, reverse=desc)
    except TypeError:
        raise HyrdonRuntimeError("sort: элементы несравнимы")


@_reg("sort_by", "списки", "sort_by(values, key_fn, desc=false)", "Сортирует по ключу-функции.")
def b_sort_by(interp, args):
    values = _list("sort_by", _a("sort_by", args, 0))
    key_fn = _callable("sort_by", _a("sort_by", args, 1))
    desc = truthy(_a("sort_by", args, 2, False))
    decorated = []
    for item in values:
        decorated.append((interp.call_value(key_fn, [item]), item))
    try:
        decorated.sort(key=lambda pair: pair[0], reverse=desc)
    except TypeError:
        raise HyrdonRuntimeError("sort_by: ключи несравнимы")
    return [pair[1] for pair in decorated]


@_reg("map", "списки", "map(values, fn)", "Применяет функцию к каждому элементу.")
def b_map(interp, args):
    values = _a("map", args, 0)
    fn = _callable("map", _a("map", args, 1))
    if isinstance(values, list):
        return [interp.call_value(fn, [item]) for item in values]
    if isinstance(values, str):
        return [interp.call_value(fn, [char]) for char in values]
    if isinstance(values, dict):
        return {key: interp.call_value(fn, [value]) for key, value in values.items()}
    raise HyrdonRuntimeError("map: ожидается список, строка или словарь")


@_reg("filter", "списки", "filter(values, predicate)", "Оставляет элементы, для которых предикат истинен.")
def b_filter(interp, args):
    values = _a("filter", args, 0)
    predicate = _callable("filter", _a("filter", args, 1))
    if isinstance(values, list):
        return [
            item
            for item in values
            if truthy(interp.call_value(predicate, [item]))
        ]
    if isinstance(values, str):
        return "".join(
            char for char in values if truthy(interp.call_value(predicate, [char]))
        )
    if isinstance(values, dict):
        return {
            key: value
            for key, value in values.items()
            if truthy(interp.call_value(predicate, [value]))
        }
    raise HyrdonRuntimeError("filter: ожидается список, строка или словарь")


@_reg("reduce", "списки", "reduce(values, fn, initial=null)", "Свёртка списка слева направо.", "fold")
def b_reduce(interp, args):
    values = _list("reduce", _a("reduce", args, 0))
    fn = _callable("reduce", _a("reduce", args, 1))
    if len(args) > 2:
        accumulator = args[2]
        start = 0
    else:
        if not values:
            raise HyrdonRuntimeError("reduce: пустой список без начального значения")
        accumulator = values[0]
        start = 1
    for item in values[start:]:
        accumulator = interp.call_value(fn, [accumulator, item])
    return accumulator


@_reg("zip", "списки", "zip(...lists)", "Объединяет списки в список пар.")
def b_zip(interp, args):
    for arg in args:
        if not isinstance(arg, list):
            raise HyrdonRuntimeError("zip: все аргументы должны быть списками")
    return [list(group) for group in zip(*args)]


@_reg("enumerate", "списки", "enumerate(values, start=0)", "Пары [индекс, значение].")
def b_enumerate(interp, args):
    values = _a("enumerate", args, 0)
    start = _count("enumerate", args, 1, 0)
    if isinstance(values, str):
        values = list(values)
    if not isinstance(values, list):
        raise HyrdonRuntimeError("enumerate: ожидается список или строка")
    return [[start + index, item] for index, item in enumerate(values)]


@_reg("range", "списки", "range(stop) | range(start, stop, step=1)", "Список чисел.")
def b_range(interp, args):
    _need("range", args, 1, 3)
    numbers = [_int("range", value) for value in args]
    if len(numbers) == 1:
        return list(range(numbers[0]))
    if len(numbers) == 2:
        return list(range(numbers[0], numbers[1]))
    if numbers[2] == 0:
        raise HyrdonRuntimeError("range: шаг не может быть нулём")
    return list(range(numbers[0], numbers[1], numbers[2]))


@_reg("flatten", "списки", "flatten(values, depth=1)", "Разворачивает вложенные списки.", "flat")
def b_flatten(interp, args):
    values = _a("flatten", args, 0)
    if not isinstance(values, (list, tuple)):
        raise HyrdonRuntimeError("flatten: ожидается список")
    depth = _count("flatten", args, 1, 1)

    def walk(items, level):
        result = []
        for item in items:
            if isinstance(item, list) and level > 0:
                result.extend(walk(item, level - 1))
            else:
                result.append(item)
        return result

    return walk(values, depth)


@_reg("flat_map", "списки", "flat_map(values, fn)", "map с последующим разворотом на один уровень.")
def b_flat_map(interp, args):
    mapped = b_map(interp, args)
    if not isinstance(mapped, list):
        raise HyrdonRuntimeError("flat_map: функция должна вернуть список")
    result = []
    for item in mapped:
        if isinstance(item, list):
            result.extend(item)
        else:
            result.append(item)
    return result


@_reg("chunk", "списки", "chunk(values, size)", "Делит список на куски заданного размера.")
def b_chunk(interp, args):
    values = _list("chunk", _a("chunk", args, 0))
    size = _int("chunk", _a("chunk", args, 1))
    if size <= 0:
        raise HyrdonRuntimeError("chunk: размер должен быть положительным")
    return [values[index : index + size] for index in range(0, len(values), size)]


@_reg("unique", "списки", "unique(values)", "Убирает повторы, сохраняя порядок.")
def b_unique(interp, args):
    values = _list("unique", _a("unique", args, 0))
    result = []
    for item in values:
        if not any(equals(item, seen) for seen in result):
            result.append(item)
    return result


@_reg("union", "списки", "union(a, b)", "Объединение списков без повторов.")
def b_union(interp, args):
    left = _list("union", _a("union", args, 0))
    right = _list("union", _a("union", args, 1))
    return b_unique(interp, [left + right])


@_reg("intersection", "списки", "intersection(a, b)", "Общие элементы двух списков.")
def b_intersection(interp, args):
    left = _list("intersection", _a("intersection", args, 0))
    right = _list("intersection", _a("intersection", args, 1))
    result = []
    for item in left:
        if any(equals(item, other) for other in right) and not any(
            equals(item, seen) for seen in result
        ):
            result.append(item)
    return result


@_reg("difference", "списки", "difference(a, b)", "Элементы a, которых нет в b.")
def b_difference(interp, args):
    left = _list("difference", _a("difference", args, 0))
    right = _list("difference", _a("difference", args, 1))
    return [item for item in left if not any(equals(item, other) for other in right)]


@_reg("take", "списки", "take(values, n)", "Первые n элементов.")
def b_take(interp, args):
    values = _a("take", args, 0)
    count = _int("take", _a("take", args, 1))
    if isinstance(values, (list, str)):
        return values[: max(0, count)]
    raise HyrdonRuntimeError("take: ожидается список или строка")


@_reg("drop", "списки", "drop(values, n)", "Все элементы, кроме первых n.")
def b_drop(interp, args):
    values = _a("drop", args, 0)
    count = _int("drop", _a("drop", args, 1))
    if isinstance(values, (list, str)):
        return values[max(0, count) :]
    raise HyrdonRuntimeError("drop: ожидается список или строка")


@_reg("head", "списки", "head(values)", "Первый элемент.")
def b_head(interp, args):
    values = _a("head", args, 0)
    if not isinstance(values, (list, str)):
        raise HyrdonRuntimeError("head: ожидается список или строка")
    if not values:
        raise HyrdonRuntimeError("head: пустая последовательность")
    return values[0]


@_reg("tail", "списки", "tail(values)", "Все элементы, кроме первого.")
def b_tail(interp, args):
    values = _a("tail", args, 0)
    if not isinstance(values, (list, str)):
        raise HyrdonRuntimeError("tail: ожидается список или строка")
    return values[1:]


@_reg("last", "списки", "last(values)", "Последний элемент.")
def b_last(interp, args):
    values = _a("last", args, 0)
    if not isinstance(values, (list, str)):
        raise HyrdonRuntimeError("last: ожидается список или строка")
    if not values:
        raise HyrdonRuntimeError("last: пустая последовательность")
    return values[-1]


@_reg("init", "списки", "init(values)", "Все элементы, кроме последнего.")
def b_init(interp, args):
    values = _a("init", args, 0)
    if not isinstance(values, (list, str)):
        raise HyrdonRuntimeError("init: ожидается список или строка")
    return values[:-1]


@_reg("any", "списки", "any(values, predicate=null)", "Есть ли хотя бы один подходящий элемент.")
def b_any(interp, args):
    values = _list("any", _a("any", args, 0))
    predicate = _a("any", args, 1, None)
    if predicate is None:
        return any(truthy(item) for item in values)
    predicate = _callable("any", predicate)
    return any(truthy(interp.call_value(predicate, [item])) for item in values)


@_reg("all", "списки", "all(values, predicate=null)", "Все ли элементы подходят.")
def b_all(interp, args):
    values = _list("all", _a("all", args, 0))
    predicate = _a("all", args, 1, None)
    if predicate is None:
        return all(truthy(item) for item in values)
    predicate = _callable("all", predicate)
    return all(truthy(interp.call_value(predicate, [item])) for item in values)


@_reg("none", "списки", "none(values, predicate=null)", "Ни один элемент не подходит.")
def b_none(interp, args):
    return not b_any(interp, args)


@_reg("count_if", "списки", "count_if(values, predicate)", "Сколько элементов подходят под условие.")
def b_count_if(interp, args):
    values = _list("count_if", _a("count_if", args, 0))
    predicate = _callable("count_if", _a("count_if", args, 1))
    return sum(1 for item in values if truthy(interp.call_value(predicate, [item])))


@_reg("min_by", "списки", "min_by(values, key_fn)", "Элемент с минимальным ключом.")
def b_min_by(interp, args):
    values = _list("min_by", _a("min_by", args, 0))
    key_fn = _callable("min_by", _a("min_by", args, 1))
    if not values:
        raise HyrdonRuntimeError("min_by: пустой список")
    try:
        return min(values, key=lambda item: interp.call_value(key_fn, [item]))
    except TypeError:
        raise HyrdonRuntimeError("min_by: ключи несравнимы")


@_reg("max_by", "списки", "max_by(values, key_fn)", "Элемент с максимальным ключом.")
def b_max_by(interp, args):
    values = _list("max_by", _a("max_by", args, 0))
    key_fn = _callable("max_by", _a("max_by", args, 1))
    if not values:
        raise HyrdonRuntimeError("max_by: пустой список")
    try:
        return max(values, key=lambda item: interp.call_value(key_fn, [item]))
    except TypeError:
        raise HyrdonRuntimeError("max_by: ключи несравнимы")


@_reg("group_by", "списки", "group_by(values, key_fn)", "Группирует элементы по ключу.")
def b_group_by(interp, args):
    values = _list("group_by", _a("group_by", args, 0))
    key_fn = _callable("group_by", _a("group_by", args, 1))
    result = {}
    for item in values:
        key = hashable_key(interp.call_value(key_fn, [item]))
        result.setdefault(key, []).append(item)
    return result


@_reg("partition", "списки", "partition(values, predicate)", "Делит на [подходящие, остальные].")
def b_partition(interp, args):
    values = _list("partition", _a("partition", args, 0))
    predicate = _callable("partition", _a("partition", args, 1))
    yes = []
    no = []
    for item in values:
        if truthy(interp.call_value(predicate, [item])):
            yes.append(item)
        else:
            no.append(item)
    return [yes, no]


@_reg("find_first", "списки", "find_first(values, predicate)", "Первый подходящий элемент или null.", "find_where")
def b_find(interp, args):
    values = _list("find", _a("find", args, 0))
    predicate = _callable("find", _a("find", args, 1))
    for item in values:
        if truthy(interp.call_value(predicate, [item])):
            return item
    return None


@_reg("find_index", "списки", "find_index(values, predicate)", "Индекс первого подходящего элемента или -1.")
def b_find_index(interp, args):
    values = _list("find_index", _a("find_index", args, 0))
    predicate = _callable("find_index", _a("find_index", args, 1))
    for index, item in enumerate(values):
        if truthy(interp.call_value(predicate, [item])):
            return index
    return -1


@_reg("for_each", "списки", "for_each(values, fn)", "Вызывает функцию для каждого элемента.")
def b_for_each(interp, args):
    values = _list("for_each", _a("for_each", args, 0))
    fn = _callable("for_each", _a("for_each", args, 1))
    for item in values:
        interp.call_value(fn, [item])
    return None


@_reg("concat", "списки", "concat(...lists)", "Склеивает списки в один.")
def b_concat(interp, args):
    result = []
    for arg in args:
        result.extend(_list("concat", arg))
    return result


@_reg("copy", "списки", "copy(value)", "Поверхностная копия списка или словаря.")
def b_copy(interp, args):
    value = _a("copy", args, 0)
    if isinstance(value, list):
        return list(value)
    if isinstance(value, dict):
        return dict(value)
    return value


@_reg("rotate", "списки", "rotate(values, n)", "Сдвигает список по кругу.")
def b_rotate(interp, args):
    values = _list("rotate", _a("rotate", args, 0))
    shift = _int("rotate", _a("rotate", args, 1))
    if not values:
        return []
    shift %= len(values)
    return values[-shift:] + values[:-shift] if shift else list(values)


@_reg("permutations", "списки", "permutations(values)", "Все перестановки элементов.")
def b_permutations(interp, args):
    values = _list("permutations", _a("permutations", args, 0))
    return [list(item) for item in itertools.permutations(values)]


@_reg("combinations", "списки", "combinations(values, k)", "Все сочетания по k элементов.")
def b_combinations(interp, args):
    values = _list("combinations", _a("combinations", args, 0))
    count = _int("combinations", _a("combinations", args, 1))
    return [list(item) for item in itertools.combinations(values, count)]


@_reg("transpose", "списки", "transpose(matrix)", "Транспонирует матрицу (список списков).")
def b_transpose(interp, args):
    matrix = _list("transpose", _a("transpose", args, 0))
    for row in matrix:
        if not isinstance(row, list):
            raise HyrdonRuntimeError("transpose: строки матрицы должны быть списками")
    if not matrix:
        return []
    width = len(matrix[0])
    if any(len(row) != width for row in matrix):
        raise HyrdonRuntimeError("transpose: строки разной длины")
    return [list(column) for column in zip(*matrix)]


@_reg("fill", "списки", "fill(n, value)", "Список из n одинаковых значений.")
def b_fill(interp, args):
    count = _int("fill", _a("fill", args, 0))
    if count < 0:
        raise HyrdonRuntimeError("fill: отрицательная длина")
    return [_a("fill", args, 1)] * count


@_reg("zeros", "списки", "zeros(n)", "Список из n нулей.")
def b_zeros(interp, args):
    count = _int("zeros", _a("zeros", args, 0))
    return [0] * max(0, count)


@_reg("ones", "списки", "ones(n)", "Список из n единиц.")
def b_ones(interp, args):
    count = _int("ones", _a("ones", args, 0))
    return [1] * max(0, count)


@_reg("iota", "списки", "iota(n, start=0, step=1)", "Список из n чисел с шагом.")
def b_iota(interp, args):
    count = _int("iota", _a("iota", args, 0))
    start = _num("iota", _a("iota", args, 1, 0))
    step = _num("iota", _a("iota", args, 2, 1))
    return [start + step * index for index in range(max(0, count))]


# --------------------------------------------------------------------------
# Словари
# --------------------------------------------------------------------------


@_reg("keys", "словари", "keys(dict)", "Список ключей словаря.")
def b_keys(interp, args):
    return list(_dict("keys", _a("keys", args, 0)).keys())


@_reg("values", "словари", "values(dict)", "Список значений словаря.")
def b_values(interp, args):
    return list(_dict("values", _a("values", args, 0)).values())


@_reg("items", "словари", "items(dict)", "Пары [ключ, значение].")
def b_items(interp, args):
    return [[key, value] for key, value in _dict("items", _a("items", args, 0)).items()]


@_reg("get", "словари", "get(dict, key, default=null)", "Значение по ключу или default.")
def b_get(interp, args):
    data = _dict("get", _a("get", args, 0))
    key = hashable_key(_a("get", args, 1))
    default = _a("get", args, 2, None)
    return data.get(key, default)


@_reg("set", "словари", "set(dict, key, value)", "Записывает значение в словарь.")
def b_set(interp, args):
    data = _dict("set", _a("set", args, 0))
    data[hashable_key(_a("set", args, 1))] = _a("set", args, 2)
    return data


@_reg("has_key", "словари", "has_key(dict, key)", "Есть ли ключ в словаре.")
def b_has_key(interp, args):
    return hashable_key(_a("has_key", args, 1)) in _dict(
        "has_key", _a("has_key", args, 0)
    )


@_reg("delete", "словари", "delete(dict, key)", "Удаляет ключ, возвращает true/false.")
def b_delete(interp, args):
    data = _dict("delete", _a("delete", args, 0))
    key = hashable_key(_a("delete", args, 1))
    if key in data:
        del data[key]
        return True
    return False


@_reg("merge", "словари", "merge(a, b)", "Новый словарь из двух; значения из b важнее.")
def b_merge(interp, args):
    left = _dict("merge", _a("merge", args, 0))
    right = _dict("merge", _a("merge", args, 1))
    result = dict(left)
    result.update(right)
    return result


@_reg("update", "словари", "update(dict, other)", "Дополняет словарь и возвращает его.")
def b_update(interp, args):
    data = _dict("update", _a("update", args, 0))
    other = _dict("update", _a("update", args, 1))
    data.update(other)
    return data


@_reg("to_entries", "словари", "to_entries(dict)", "Список пар [ключ, значение].")
def b_to_entries(interp, args):
    return b_items(interp, args)


@_reg("from_entries", "словари", "from_entries(pairs)", "Строит словарь из пар [ключ, значение].")
def b_from_entries(interp, args):
    pairs = _list("from_entries", _a("from_entries", args, 0))
    result = {}
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            raise HyrdonRuntimeError("from_entries: каждая пара должна быть списком из 2 элементов")
        result[hashable_key(pair[0])] = pair[1]
    return result


@_reg("invert", "словари", "invert(dict)", "Меняет местами ключи и значения.")
def b_invert(interp, args):
    data = _dict("invert", _a("invert", args, 0))
    return {hashable_key(value): key for key, value in data.items()}


@_reg("pick", "словари", "pick(dict, keys)", "Оставляет только указанные ключи.")
def b_pick(interp, args):
    data = _dict("pick", _a("pick", args, 0))
    wanted = _list("pick", _a("pick", args, 1))
    result = {}
    for key in wanted:
        key = hashable_key(key)
        if key in data:
            result[key] = data[key]
    return result


@_reg("omit", "словари", "omit(dict, keys)", "Убирает указанные ключи.")
def b_omit(interp, args):
    data = _dict("omit", _a("omit", args, 0))
    unwanted = {hashable_key(key) for key in _list("omit", _a("omit", args, 1))}
    return {key: value for key, value in data.items() if key not in unwanted}


@_reg("map_values", "словари", "map_values(dict, fn)", "Применяет функцию к значениям.")
def b_map_values(interp, args):
    data = _dict("map_values", _a("map_values", args, 0))
    fn = _callable("map_values", _a("map_values", args, 1))
    return {key: interp.call_value(fn, [value]) for key, value in data.items()}


@_reg("map_keys", "словари", "map_keys(dict, fn)", "Применяет функцию к ключам.")
def b_map_keys(interp, args):
    data = _dict("map_keys", _a("map_keys", args, 0))
    fn = _callable("map_keys", _a("map_keys", args, 1))
    result = {}
    for key, value in data.items():
        result[hashable_key(interp.call_value(fn, [key]))] = value
    return result


@_reg("filter_dict", "словари", "filter_dict(dict, fn)", "Оставляет пары, где fn(key, value) истинна.")
def b_filter_dict(interp, args):
    data = _dict("filter_dict", _a("filter_dict", args, 0))
    fn = _callable("filter_dict", _a("filter_dict", args, 1))
    return {
        key: value
        for key, value in data.items()
        if truthy(interp.call_value(fn, [key, value]))
    }


@_reg("sorted_keys", "словари", "sorted_keys(dict, desc=false)", "Отсортированные ключи.")
def b_sorted_keys(interp, args):
    data = _dict("sorted_keys", _a("sorted_keys", args, 0))
    desc = truthy(_a("sorted_keys", args, 1, False))
    try:
        return sorted(data.keys(), reverse=desc)
    except TypeError:
        raise HyrdonRuntimeError("sorted_keys: ключи несравнимы")


# --------------------------------------------------------------------------
# Функциональные инструменты
# --------------------------------------------------------------------------


@_reg("identity", "функции", "identity(x)", "Возвращает аргумент без изменений.")
def b_identity(interp, args):
    return _a("identity", args, 0)


@_reg("constant", "функции", "constant(x)", "Функция, которая всегда возвращает x.")
def b_constant(interp, args):
    value = _a("constant", args, 0)
    return NativeFunction("constant", lambda _interp, _args: value)


@_reg("compose", "функции", "compose(f, g, ...)", "Композиция функций справа налево.")
def b_compose(interp, args):
    functions = [_callable("compose", arg) for arg in args]
    if not functions:
        raise HyrdonRuntimeError("compose: нужна хотя бы одна функция")

    def run(_interp, values):
        if not values:
            raise HyrdonRuntimeError("compose: нужен хотя бы один аргумент")
        result = _interp.call_value(functions[-1], values)
        for fn in reversed(functions[:-1]):
            result = _interp.call_value(fn, [result])
        return result

    return NativeFunction("compose", run)


@_reg("pipe", "функции", "pipe(f, g, ...)", "Передаёт значение через цепочку функций слева направо.")
def b_pipe(interp, args):
    functions = [_callable("pipe", arg) for arg in args]

    def run(_interp, values):
        if not values:
            raise HyrdonRuntimeError("pipe: нужен хотя бы один аргумент")
        result = _interp.call_value(functions[0], values)
        for fn in functions[1:]:
            result = _interp.call_value(fn, [result])
        return result

    return NativeFunction("pipe", run)


@_reg("apply", "функции", "apply(fn, arguments)", "Вызывает функцию со списком аргументов.")
def b_apply(interp, args):
    fn = _callable("apply", _a("apply", args, 0))
    values = _list("apply", _a("apply", args, 1))
    return interp.call_value(fn, values)


@_reg("partial", "функции", "partial(fn, ...args)", "Фиксирует первые аргументы функции.")
def b_partial(interp, args):
    fn = _callable("partial", _a("partial", args, 0))
    bound = list(args[1:])
    return NativeFunction(
        "partial", lambda _interp, values: _interp.call_value(fn, bound + values)
    )


@_reg("memoize", "функции", "memoize(fn)", "Кэширует результаты функции по аргументам.")
def b_memoize(interp, args):
    fn = _callable("memoize", _a("memoize", args, 0))
    cache = {}

    def run(_interp, values):
        key = repr_value(values)
        if key not in cache:
            cache[key] = _interp.call_value(fn, values)
        return cache[key]

    return NativeFunction("memoize", run)


@_reg("times", "функции", "times(n, fn)", "Вызывает fn(i) n раз и собирает результаты.")
def b_times(interp, args):
    count = _int("times", _a("times", args, 0))
    fn = _callable("times", _a("times", args, 1))
    return [interp.call_value(fn, [index]) for index in range(max(0, count))]


@_reg("iterate", "функции", "iterate(fn, start, n)", "n раз применяет fn к значению.")
def b_iterate(interp, args):
    fn = _callable("iterate", _a("iterate", args, 0))
    value = _a("iterate", args, 1)
    count = _int("iterate", _a("iterate", args, 2))
    result = [value]
    for _ in range(max(0, count)):
        value = interp.call_value(fn, [value])
        result.append(value)
    return result


# --------------------------------------------------------------------------
# Типы и преобразования
# --------------------------------------------------------------------------


@_reg("type", "типы", "type(value)", "Имя типа значения.")
def b_type(interp, args):
    return type_name(_a("type", args, 0))


@_reg("is_int", "типы", "is_int(value)", "Проверка на целое число.")
def b_is_int(interp, args):
    value = _a("is_int", args, 0)
    return isinstance(value, int) and not isinstance(value, bool)


@_reg("is_float", "типы", "is_float(value)", "Проверка на дробное число.")
def b_is_float(interp, args):
    return isinstance(_a("is_float", args, 0), float)


@_reg("is_number", "типы", "is_number(value)", "Проверка на число.")
def b_is_number(interp, args):
    value = _a("is_number", args, 0)
    return isinstance(value, (int, float)) and not isinstance(value, bool)


@_reg("is_str", "типы", "is_str(value)", "Проверка на строку.")
def b_is_str(interp, args):
    return isinstance(_a("is_str", args, 0), str)


@_reg("is_list", "типы", "is_list(value)", "Проверка на список.")
def b_is_list(interp, args):
    return isinstance(_a("is_list", args, 0), list)


@_reg("is_dict", "типы", "is_dict(value)", "Проверка на словарь.")
def b_is_dict(interp, args):
    return isinstance(_a("is_dict", args, 0), dict)


@_reg("is_bool", "типы", "is_bool(value)", "Проверка на логическое значение.")
def b_is_bool(interp, args):
    return isinstance(_a("is_bool", args, 0), bool)


@_reg("is_null", "типы", "is_null(value)", "Проверка на null.")
def b_is_null(interp, args):
    return _a("is_null", args, 0) is None


@_reg("is_function", "типы", "is_function(value)", "Проверка на функцию.")
def b_is_function(interp, args):
    return isinstance(
        _a("is_function", args, 0),
        (HyrdonFunction, BuiltinFunction, BoundBuiltin, NativeFunction),
    )


@_reg("to_int", "типы", "to_int(value)", "Приводит значение к целому числу.")
def b_to_int(interp, args):
    value = _a("to_int", args, 0)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        try:
            return int(text)
        except ValueError:
            try:
                return int(float(text))
            except ValueError:
                raise HyrdonRuntimeError("to_int: строка %r не является числом" % value)
    raise HyrdonRuntimeError("to_int: нельзя преобразовать %s" % type_name(value))


@_reg("to_float", "типы", "to_float(value)", "Приводит значение к дробному числу.")
def b_to_float(interp, args):
    value = _a("to_float", args, 0)
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.strip())
        except ValueError:
            raise HyrdonRuntimeError("to_float: строка %r не является числом" % value)
    raise HyrdonRuntimeError("to_float: нельзя преобразовать %s" % type_name(value))


@_reg("to_str", "типы", "to_str(value)", "Приводит значение к строке.")
def b_to_str(interp, args):
    return to_str(_a("to_str", args, 0))


@_reg("to_bool", "типы", "to_bool(value)", "Приводит значение к true/false.")
def b_to_bool(interp, args):
    return truthy(_a("to_bool", args, 0))


@_reg("to_list", "типы", "to_list(value)", "Приводит значение к списку.")
def b_to_list(interp, args):
    value = _a("to_list", args, 0)
    if isinstance(value, list):
        return list(value)
    if isinstance(value, str):
        return list(value)
    if isinstance(value, dict):
        return [[key, item] for key, item in value.items()]
    if value is None:
        return []
    raise HyrdonRuntimeError("to_list: нельзя преобразовать %s" % type_name(value))


@_reg("to_dict", "типы", "to_dict(value)", "Приводит пары к словарю.")
def b_to_dict(interp, args):
    value = _a("to_dict", args, 0)
    if isinstance(value, dict):
        return dict(value)
    if isinstance(value, list):
        return b_from_entries(interp, [value])
    raise HyrdonRuntimeError("to_dict: нельзя преобразовать %s" % type_name(value))


@_reg("parse_int", "типы", "parse_int(s, base=10)", "Разбирает целое число из строки.")
def b_parse_int(interp, args):
    text = _str("parse_int", _a("parse_int", args, 0)).strip()
    base = _int("parse_int", _a("parse_int", args, 1, 10))
    try:
        return int(text, base)
    except ValueError:
        raise HyrdonRuntimeError("parse_int: %r не является целым числом" % text)


@_reg("parse_float", "типы", "parse_float(s)", "Разбирает дробное число из строки.")
def b_parse_float(interp, args):
    text = _str("parse_float", _a("parse_float", args, 0)).strip()
    try:
        return float(text)
    except ValueError:
        raise HyrdonRuntimeError("parse_float: %r не является числом" % text)


@_reg("assert", "типы", "assert(condition, message=null)", "Ошибка, если условие ложно.")
def b_assert(interp, args):
    condition = truthy(_a("assert", args, 0))
    message = _a("assert", args, 1, None)
    if not condition:
        raise HyrdonRuntimeError(
            to_str(message) if message is not None else "утверждение не выполнено"
        )
    return True


@_reg("assert_eq", "типы", "assert_eq(a, b, message=null)", "Проверяет равенство значений.")
def b_assert_eq(interp, args):
    left = _a("assert_eq", args, 0)
    right = _a("assert_eq", args, 1)
    if not equals(left, right):
        message = _a("assert_eq", args, 2, None)
        if message is None:
            message = "ожидалось %s, получено %s" % (repr_value(right), repr_value(left))
        raise HyrdonRuntimeError(to_str(message))
    return True


# --------------------------------------------------------------------------
# Ввод-вывод и файлы
# --------------------------------------------------------------------------


@_reg("print", "файлы", "print(...values)", "Печатает значения через пробел.", "println")
def b_print(interp, args):
    interp.out.write(" ".join(to_str(value) for value in args) + "\n")
    return None


@_reg("write", "файлы", "write(...values)", "Печатает значения без перевода строки.")
def b_write(interp, args):
    interp.out.write(" ".join(to_str(value) for value in args))
    return None


@_reg("read_line", "файлы", "read_line(prompt='')", "Читает строку из стандартного ввода.")
def b_read_line(interp, args):
    import sys

    prompt = _str("read_line", _a("read_line", args, 0, ""))
    if prompt:
        interp.out.write(prompt)
        interp.out.flush()
    line = sys.stdin.readline()
    if not line:
        return None
    return line.rstrip("\r\n")


@_reg("read_file", "файлы", "read_file(path)", "Читает текстовый файл целиком.")
def b_read_file(interp, args):
    path = _str("read_file", _a("read_file", args, 0))
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as handle:
            return handle.read()
    except OSError as error:
        raise HyrdonRuntimeError("read_file: %s" % error)


@_reg("read_lines", "файлы", "read_lines(path)", "Читает файл построчно в список.")
def b_read_lines(interp, args):
    text = b_read_file(interp, args)
    return text.splitlines()


@_reg("write_file", "файлы", "write_file(path, content)", "Записывает текст в файл.")
def b_write_file(interp, args):
    path = _str("write_file", _a("write_file", args, 0))
    content = to_str(_a("write_file", args, 1))
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(content)
        return True
    except OSError as error:
        raise HyrdonRuntimeError("write_file: %s" % error)


@_reg("append_file", "файлы", "append_file(path, content)", "Дописывает текст в конец файла.")
def b_append_file(interp, args):
    path = _str("append_file", _a("append_file", args, 0))
    content = to_str(_a("append_file", args, 1))
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(content)
        return True
    except OSError as error:
        raise HyrdonRuntimeError("append_file: %s" % error)


@_reg("file_exists", "файлы", "file_exists(path)", "Существует ли файл или папка.")
def b_file_exists(interp, args):
    return os.path.exists(_str("file_exists", _a("file_exists", args, 0)))


@_reg("list_dir", "файлы", "list_dir(path='.')", "Список файлов в папке.")
def b_list_dir(interp, args):
    path = _str("list_dir", _a("list_dir", args, 0, "."))
    try:
        return sorted(os.listdir(path))
    except OSError as error:
        raise HyrdonRuntimeError("list_dir: %s" % error)


@_reg("path_join", "файлы", "path_join(...parts)", "Склеивает части пути.")
def b_path_join(interp, args):
    parts = [_str("path_join", arg) for arg in args]
    if not parts:
        raise HyrdonRuntimeError("path_join: нужен хотя бы один аргумент")
    return os.path.join(*parts)


@_reg("basename", "файлы", "basename(path)", "Имя файла без папки.")
def b_basename(interp, args):
    return os.path.basename(_str("basename", _a("basename", args, 0)))


@_reg("dirname", "файлы", "dirname(path)", "Папка, в которой лежит файл.")
def b_dirname(interp, args):
    return os.path.dirname(_str("dirname", _a("dirname", args, 0)))


@_reg("file_ext", "файлы", "file_ext(path)", "Расширение файла.")
def b_file_ext(interp, args):
    return os.path.splitext(_str("file_ext", _a("file_ext", args, 0)))[1]


@_reg("print_table", "файлы", "print_table(rows)", "Печатает таблицу из списка словарей.")
def b_print_table(interp, args):
    rows = _list("print_table", _a("print_table", args, 0))
    if not rows:
        interp.out.write("\n")
        return None
    if not isinstance(rows[0], dict):
        raise HyrdonRuntimeError("print_table: строки должны быть словарями")
    columns = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    widths = {}
    for column in columns:
        widths[column] = len(to_str(column))
    for row in rows:
        for column in columns:
            widths[column] = max(widths[column], len(to_str(row.get(column, ""))))

    header = "  ".join(to_str(column).ljust(widths[column]) for column in columns)
    interp.out.write(header + "\n")
    interp.out.write("  ".join("-" * widths[column] for column in columns) + "\n")
    for row in rows:
        line = "  ".join(
            to_str(row.get(column, "")).ljust(widths[column]) for column in columns
        )
        interp.out.write(line.rstrip() + "\n")
    return None


# --------------------------------------------------------------------------
# JSON, регулярные выражения, кодирование
# --------------------------------------------------------------------------


@_reg("json_parse", "json", "json_parse(text)", "Разбирает JSON в значения Hyrdon.", "from_json")
def b_json_parse(interp, args):
    text = _str("json_parse", _a("json_parse", args, 0))
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        raise HyrdonRuntimeError("json_parse: %s" % error)


@_reg("json_stringify", "json", "json_stringify(value, indent=0)", "Сериализует значение в JSON.", "to_json")
def b_json_stringify(interp, args):
    value = _a("json_stringify", args, 0)
    indent = _count("json_stringify", args, 1, 0)
    try:
        if indent > 0:
            return json.dumps(value, ensure_ascii=False, indent=indent)
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError) as error:
        raise HyrdonRuntimeError("json_stringify: %s" % error)


def _regex(name, pattern):
    try:
        return _re.compile(_str(name, pattern))
    except _re.error as error:
        raise HyrdonRuntimeError("%s: ошибка в шаблоне: %s" % (name, error))


@_reg("re_match", "regex", "re_match(pattern, text)", "Проверяет полное совпадение с шаблоном.")
def b_re_match(interp, args):
    pattern = _regex("re_match", _a("re_match", args, 0))
    text = _str("re_match", _a("re_match", args, 1))
    return pattern.fullmatch(text) is not None


@_reg("re_search", "regex", "re_search(pattern, text)", "Ищет первое совпадение; словарь или null.")
def b_re_search(interp, args):
    pattern = _regex("re_search", _a("re_search", args, 0))
    text = _str("re_search", _a("re_search", args, 1))
    match = pattern.search(text)
    if match is None:
        return None
    return {
        "match": match.group(0),
        "start": match.start(),
        "end": match.end(),
        "groups": list(match.groups()),
    }


@_reg("re_find_all", "regex", "re_find_all(pattern, text)", "Все совпадения с шаблоном.")
def b_re_find_all(interp, args):
    pattern = _regex("re_find_all", _a("re_find_all", args, 0))
    text = _str("re_find_all", _a("re_find_all", args, 1))
    return pattern.findall(text)


@_reg("re_replace", "regex", "re_replace(pattern, replacement, text)", "Заменяет совпадения по шаблону.")
def b_re_replace(interp, args):
    pattern = _regex("re_replace", _a("re_replace", args, 0))
    replacement = _str("re_replace", _a("re_replace", args, 1))
    text = _str("re_replace", _a("re_replace", args, 2))
    return pattern.sub(replacement, text)


@_reg("re_split", "regex", "re_split(pattern, text)", "Разбивает строку по шаблону.")
def b_re_split(interp, args):
    pattern = _regex("re_split", _a("re_split", args, 0))
    text = _str("re_split", _a("re_split", args, 1))
    return pattern.split(text)


@_reg("base64_encode", "кодирование", "base64_encode(text)", "Кодирует строку в base64.")
def b_base64_encode(interp, args):
    text = _str("base64_encode", _a("base64_encode", args, 0))
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


@_reg("base64_decode", "кодирование", "base64_decode(text)", "Раскодирует строку из base64.")
def b_base64_decode(interp, args):
    text = _str("base64_decode", _a("base64_decode", args, 0))
    try:
        return base64.b64decode(text.encode("ascii")).decode("utf-8", "replace")
    except Exception:
        raise HyrdonRuntimeError("base64_decode: некорректная строка base64")


@_reg("hex_encode", "кодирование", "hex_encode(value)", "Переводит строку или число в hex.")
def b_hex_encode(interp, args):
    value = _a("hex_encode", args, 0)
    if isinstance(value, str):
        return value.encode("utf-8").hex()
    if isinstance(value, int) and not isinstance(value, bool):
        return format(value, "x")
    if isinstance(value, list):
        try:
            return bytes(_int("hex_encode", item) for item in value).hex()
        except ValueError:
            raise HyrdonRuntimeError("hex_encode: элементы списка должны быть от 0 до 255")
    raise HyrdonRuntimeError("hex_encode: ожидается строка, число или список байтов")


@_reg("hex_decode", "кодирование", "hex_decode(text)", "Раскодирует hex в строку.")
def b_hex_decode(interp, args):
    text = _str("hex_decode", _a("hex_decode", args, 0))
    try:
        data = bytes.fromhex(text)
    except ValueError:
        raise HyrdonRuntimeError("hex_decode: некорректная hex-строка")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return list(data)


@_reg("url_encode", "кодирование", "url_encode(text)", "Кодирует строку для URL.")
def b_url_encode(interp, args):
    return _url.quote(_str("url_encode", _a("url_encode", args, 0)), safe="")


@_reg("url_decode", "кодирование", "url_decode(text)", "Раскодирует строку из URL.")
def b_url_decode(interp, args):
    return _url.unquote(_str("url_decode", _a("url_decode", args, 0)))


@_reg("md5", "кодирование", "md5(text)", "MD5-хеш строки в hex.")
def b_md5(interp, args):
    return hashlib.md5(to_str(_a("md5", args, 0)).encode("utf-8")).hexdigest()


@_reg("sha1", "кодирование", "sha1(text)", "SHA-1-хеш строки в hex.")
def b_sha1(interp, args):
    return hashlib.sha1(to_str(_a("sha1", args, 0)).encode("utf-8")).hexdigest()


@_reg("sha256", "кодирование", "sha256(text)", "SHA-256-хеш строки в hex.")
def b_sha256(interp, args):
    return hashlib.sha256(to_str(_a("sha256", args, 0)).encode("utf-8")).hexdigest()


@_reg("crc32", "кодирование", "crc32(text)", "Контрольная сумма CRC32.")
def b_crc32(interp, args):
    return zlib.crc32(to_str(_a("crc32", args, 0)).encode("utf-8")) & 0xFFFFFFFF


@_reg("hex", "кодирование", "hex(number)", "Шестнадцатеричная запись числа.")
def b_hex(interp, args):
    return hex(_int("hex", _a("hex", args, 0)))


@_reg("bin", "кодирование", "bin(number)", "Двоичная запись числа.")
def b_bin(interp, args):
    return bin(_int("bin", _a("bin", args, 0)))


@_reg("oct", "кодирование", "oct(number)", "Восьмеричная запись числа.")
def b_oct(interp, args):
    return oct(_int("oct", _a("oct", args, 0)))


# --------------------------------------------------------------------------
# Время
# --------------------------------------------------------------------------


@_reg("now", "время", "now()", "Текущее время в секундах эпохи.")
def b_now(interp, args):
    return _time.time()


@_reg("now_ms", "время", "now_ms()", "Текущее время в миллисекундах.")
def b_now_ms(interp, args):
    return int(_time.time() * 1000)


@_reg("sleep", "время", "sleep(seconds)", "Приостанавливает выполнение.")
def b_sleep(interp, args):
    seconds = _num("sleep", _a("sleep", args, 0))
    if seconds < 0:
        raise HyrdonRuntimeError("sleep: отрицательная задержка")
    _time.sleep(seconds)
    return None


@_reg("date_str", "время", "date_str()", "Текущая дата в формате ГГГГ-ММ-ДД.")
def b_date_str(interp, args):
    return _dt.datetime.now().strftime("%Y-%m-%d")


@_reg("time_str", "время", "time_str()", "Текущее время в формате ЧЧ:ММ:СС.")
def b_time_str(interp, args):
    return _dt.datetime.now().strftime("%H:%M:%S")


@_reg("datetime_str", "время", "datetime_str()", "Текущие дата и время.")
def b_datetime_str(interp, args):
    return _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@_reg("format_time", "время", "format_time(timestamp, format='%Y-%m-%d %H:%M:%S')", "Форматирует метку времени.")
def b_format_time(interp, args):
    stamp = _num("format_time", _a("format_time", args, 0))
    pattern = _str("format_time", _a("format_time", args, 1, "%Y-%m-%d %H:%M:%S"))
    try:
        return _dt.datetime.fromtimestamp(stamp).strftime(pattern)
    except (OverflowError, OSError, ValueError) as error:
        raise HyrdonRuntimeError("format_time: %s" % error)


@_reg("timestamp", "время", "timestamp(year, month, day, hour=0, minute=0, second=0)", "Метка времени из даты.")
def b_timestamp(interp, args):
    year = _int("timestamp", _a("timestamp", args, 0))
    month = _int("timestamp", _a("timestamp", args, 1))
    day = _int("timestamp", _a("timestamp", args, 2))
    hour = _count("timestamp", args, 3, 0)
    minute = _count("timestamp", args, 4, 0)
    second = _count("timestamp", args, 5, 0)
    try:
        return _dt.datetime(year, month, day, hour, minute, second).timestamp()
    except ValueError as error:
        raise HyrdonRuntimeError("timestamp: %s" % error)


# --------------------------------------------------------------------------
# Служебные
# --------------------------------------------------------------------------


@_reg("uuid", "служебные", "uuid()", "Случайный UUID версии 4.")
def b_uuid(interp, args):
    return str(_uuid.uuid4())


@_reg("format_number", "служебные", "format_number(x, decimals=2, sep=' ')", "Форматирует число с разделителями разрядов.")
def b_format_number(interp, args):
    value = _num("format_number", _a("format_number", args, 0))
    decimals = _int("format_number", _a("format_number", args, 1, 2))
    separator = _str("format_number", _a("format_number", args, 2, " "))
    text = ("{:,." + str(max(0, decimals)) + "f}").format(value)
    return text.replace(",", separator)


@_reg("help", "служебные", "help(name=null)", "Справка по встроенной функции.")
def b_help(interp, args):
    name = _a("help", args, 0, None)
    if name is None:
        lines = ["Hyrdon: встроенные функции (%d)" % len(BUILTINS), ""]
        for category in CATEGORIES:
            names = sorted(n for n, info in INFO.items() if info[0] == category)
            lines.append("%s (%d): %s" % (category, len(names), ", ".join(names)))
        return "\n".join(lines)
    text = _str("help", name)
    if text not in INFO:
        return "неизвестная функция '%s'" % text
    category, signature, description = INFO[text]
    return "%s  [%s]\n%s" % (signature, category, description)


@_reg("exit", "служебные", "exit(code=0)", "Завершает программу.")
def b_exit(interp, args):
    import sys

    code = _count("exit", args, 0, 0)
    raise SystemExit(code)


@_reg("time_it", "служебные", "time_it(fn, ...args)", "Возвращает [результат, секунды].")
def b_time_it(interp, args):
    fn = _callable("time_it", _a("time_it", args, 0))
    start = _time.perf_counter()
    result = interp.call_value(fn, list(args[1:]))
    elapsed = _time.perf_counter() - start
    return [result, elapsed]

# --------------------------------------------------------------------------
# Статистика
# --------------------------------------------------------------------------


def _numbers(name, values):
    values = _list(name, values)
    if not values:
        raise HyrdonRuntimeError("%s: пустой список" % name)
    return [_num(name, value) for value in values]


@_reg("sum_by", "статистика", "sum_by(values, fn)", "Сумма значений, вычисленных функцией.")
def b_sum_by(interp, args):
    values = _list("sum_by", _a("sum_by", args, 0))
    fn = _callable("sum_by", _a("sum_by", args, 1))
    return sum(_num("sum_by", interp.call_value(fn, [item])) for item in values)


@_reg("mean", "статистика", "mean(values)", "Среднее арифметическое.", "average", "avg")
def b_mean(interp, args):
    values = _numbers("mean", _a("mean", args, 0))
    return sum(values) / len(values)


@_reg("median", "статистика", "median(values)", "Медиана.")
def b_median(interp, args):
    values = sorted(_numbers("median", _a("median", args, 0)))
    count = len(values)
    middle = count // 2
    if count % 2:
        return values[middle]
    return (values[middle - 1] + values[middle]) / 2


@_reg("mode", "статистика", "mode(values)", "Самое частое значение.")
def b_mode(interp, args):
    values = _list("mode", _a("mode", args, 0))
    if not values:
        raise HyrdonRuntimeError("mode: пустой список")
    counts = {}
    for value in values:
        key = hashable_key(value)
        if key in counts:
            counts[key][1] += 1
        else:
            counts[key] = [value, 1]
    best = None
    for value, count in counts.values():
        if best is None or count > best[1]:
            best = (value, count)
    return best[0]


@_reg("variance", "статистика", "variance(values)", "Дисперсия генеральной совокупности.")
def b_variance(interp, args):
    values = _numbers("variance", _a("variance", args, 0))
    average = sum(values) / len(values)
    return sum((value - average) ** 2 for value in values) / len(values)


@_reg("stddev", "статистика", "stddev(values)", "Стандартное отклонение.")
def b_stddev(interp, args):
    return math.sqrt(b_variance(interp, args))


@_reg("percentile", "статистика", "percentile(values, p)", "Перцентиль p от 0 до 100.")
def b_percentile(interp, args):
    values = sorted(_numbers("percentile", _a("percentile", args, 0)))
    percent = _num("percentile", _a("percentile", args, 1))
    if percent < 0 or percent > 100:
        raise HyrdonRuntimeError("percentile: процент должен быть от 0 до 100")
    if len(values) == 1:
        return values[0]
    position = (len(values) - 1) * percent / 100.0
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return values[lower]
    weight = position - lower
    return values[lower] * (1 - weight) + values[upper] * weight


@_reg("between", "статистика", "between(x, low, high)", "Лежит ли x в диапазоне [low, high].")
def b_between(interp, args):
    value = _num("between", _a("between", args, 0))
    low = _num("between", _a("between", args, 1))
    high = _num("between", _a("between", args, 2))
    return low <= value <= high


@_reg("divisible_by", "статистика", "divisible_by(a, b)", "Делится ли a на b без остатка.")
def b_divisible_by(interp, args):
    left = _int("divisible_by", _a("divisible_by", args, 0))
    right = _int("divisible_by", _a("divisible_by", args, 1))
    if right == 0:
        raise HyrdonRuntimeError("divisible_by: деление на ноль")
    return left % right == 0


@_reg("is_empty", "статистика", "is_empty(value)", "Пустая ли строка, список или словарь.")
def b_is_empty(interp, args):
    value = _a("is_empty", args, 0)
    if isinstance(value, (str, list, dict)):
        return len(value) == 0
    if value is None:
        return True
    return False


@_reg("swap", "статистика", "swap(a, b)", "Возвращает пару [b, a].")
def b_swap(interp, args):
    return [_a("swap", args, 1), _a("swap", args, 0)]

# Русские имена функций: код можно читать по-русски.
from .ru_names import RU_NAMES as ALIASES


for _english, _russian in ALIASES.items():
    if _english in BUILTINS:
        BUILTINS[_russian] = BUILTINS[_english]
        INFO[_russian] = INFO[_english]
