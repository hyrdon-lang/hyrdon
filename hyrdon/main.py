"""Командная строка и REPL для Hyrdon."""

import os
import sys

from . import builtins as library
from .errors import HyrdonRuntimeError, HyrdonSyntaxError
from .interpreter import Interpreter
from .lexer import KEYWORDS

VERSION = "1.0.0"

BANNER = """Hyrdon %s — язык программирования
Введите код и нажмите Enter. Пустая строка завершает REPL.
Подсказка: help() — список всех встроенных функций.
""" % VERSION


def usage():
    return """Hyrdon %s

Использование:
  hyrdon                     запустить REPL
  hyrdon <файл.hyd> [args]   выполнить файл
  hyrdon -e "<код>"          выполнить код из строки
  hyrdon --builtins          список встроенных функций
  hyrdon --version           версия
  hyrdon --help              эта справка
""" % VERSION


def read_source(path):
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def format_error(error, source_name, source_lines=None):
    parts = []
    if isinstance(error, HyrdonSyntaxError):
        where = source_name
        if error.line:
            where += ", строка %d" % error.line
        parts.append("Синтаксическая ошибка (%s): %s" % (where, error.message))
    else:
        where = source_name
        if error.line:
            where += ", строка %d" % error.line
        parts.append("Ошибка выполнения (%s): %s" % (where, error.message))

    if error.line and source_lines and 0 < error.line <= len(source_lines):
        text = source_lines[error.line - 1]
        parts.append("  %4d | %s" % (error.line, text))
        if getattr(error, "col", None):
            parts.append("       | " + " " * max(0, error.col - 1) + "^")

    for frame_name, frame_line in error.frames:
        parts.append("  вызов: %s (строка %d)" % (frame_name, frame_line))
    return "\n".join(parts)


def run_file(interpreter, path, script_args):
    try:
        source = read_source(path)
    except OSError as error:
        sys.stderr.write("Не удалось прочитать файл: %s\n" % error)
        return 2

    interpreter.globals.define("argv", list(script_args), const=True)
    try:
        interpreter.run_source(source, os.path.basename(path))
    except SystemExit as signal:
        return int(signal.code or 0)
    except HyrdonSyntaxError as error:
        sys.stderr.write(format_error(error, path, source.splitlines()) + "\n")
        return 1
    except HyrdonRuntimeError as error:
        sys.stderr.write(format_error(error, path, source.splitlines()) + "\n")
        return 1
    except RecursionError:
        sys.stderr.write("Ошибка выполнения: слишком глубокая рекурсия\n")
        return 1
    interpreter.out.flush()
    return 0


def run_string(interpreter, code, label="<код>"):
    try:
        interpreter.run_source(code, label)
    except SystemExit as signal:
        return int(signal.code or 0)
    except HyrdonSyntaxError as error:
        sys.stderr.write(format_error(error, label, code.splitlines()) + "\n")
        return 1
    except HyrdonRuntimeError as error:
        sys.stderr.write(format_error(error, label, code.splitlines()) + "\n")
        return 1
    return 0


def braces_open(code):
    depth = 0
    in_string = False
    quote = ""
    escaped = False
    index = 0
    while index < len(code):
        char = code[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                in_string = False
        else:
            if char in "\"'":
                in_string = True
                quote = char
            elif char == "#":
                while index < len(code) and code[index] != "\n":
                    index += 1
            elif char in "([{":
                depth += 1
            elif char in ")]}":
                depth -= 1
        index += 1
    return depth > 0


def repl():
    interpreter = Interpreter()
    sys.stdout.write(BANNER)
    buffer = []
    while True:
        prompt = "... " if buffer else "hyd> "
        try:
            line = input(prompt)
        except (EOFError, KeyboardInterrupt):
            sys.stdout.write("\n")
            break

        if not buffer and line.strip() in ("exit", "quit", ":q"):
            break

        buffer.append(line)
        code = "\n".join(buffer)
        if braces_open(code):
            continue
        buffer = []

        if not code.strip():
            continue

        try:
            value = interpreter.run_source(code, "<repl>")
            statement_like = code.strip().split(" ", 1)[0]
            if value is not None and statement_like not in KEYWORDS:
                print(interpreter_repr(value))
            elif code.strip().startswith("("):
                print(interpreter_repr(value))
        except HyrdonSyntaxError as error:
            sys.stderr.write(format_error(error, "<repl>", code.splitlines()) + "\n")
        except HyrdonRuntimeError as error:
            sys.stderr.write(format_error(error, "<repl>", code.splitlines()) + "\n")
        except SystemExit:
            break
        except KeyboardInterrupt:
            sys.stderr.write("Прервано\n")
    return 0


def interpreter_repr(value):
    from .runtime import repr_value

    return repr_value(value)


def list_builtins():
    lines = ["Встроенные функции Hyrdon (%d):" % len(library.BUILTINS), ""]
    for category in library.CATEGORIES:
        names = sorted(
            name for name, info in library.INFO.items() if info[0] == category
        )
        lines.append("== %s (%d) ==" % (category, len(names)))
        for name in names:
            _, signature, description = library.INFO[name]
            lines.append("  %-34s %s" % (signature, description))
        lines.append("")
    return "\n".join(lines)


def main(argv=None):
    arguments = list(sys.argv[1:] if argv is None else argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

    try:
        sys.setrecursionlimit(20000)
    except (ValueError, RecursionError):
        pass

    if not arguments:
        return repl()

    first = arguments[0]

    if first in ("-h", "--help", "-?"):
        sys.stdout.write(usage())
        return 0
    if first in ("-v", "--version"):
        sys.stdout.write("Hyrdon %s\n" % VERSION)
        return 0
    if first == "--builtins":
        sys.stdout.write(list_builtins() + "\n")
        return 0
    if first == "-e":
        if len(arguments) < 2:
            sys.stderr.write("Не указан код после -e\n")
            return 2
        return run_string(Interpreter(), arguments[1])
    if first.startswith("-") and first != "-":
        sys.stderr.write("Неизвестная опция %s\n\n" % first)
        sys.stderr.write(usage())
        return 2

    return run_file(Interpreter(), first, arguments[1:])


if __name__ == "__main__":
    sys.exit(main())
