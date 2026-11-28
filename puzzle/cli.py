"""Командная строка конструктора Hyrdon.

Примеры:
    python puzzle/cli.py new landing -o project.json
    python puzzle/cli.py build project.json -o app.html
    python puzzle/cli.py watch project.json -o app.html
    python puzzle/cli.py fetch https://example.com/pic.png -o pic.png
    python puzzle/cli.py edit project.json
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator as gen  # noqa: E402

try:  # русский текст в консоли Windows
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:  # noqa: BLE001
    pass

VERSION = "1.0"


def _fail(message: str, code: int = 1) -> "NoReturn":  # noqa: F821
    print("Ошибка: " + message, file=sys.stderr)
    raise SystemExit(code)


def _human_size(size: int) -> str:
    if size < 1024:
        return "{0} Б".format(size)
    if size < 1024 * 1024:
        return "{0:.0f} КБ".format(size / 1024)
    return "{0:.1f} МБ".format(size / (1024 * 1024))


def _load(path: str) -> dict:
    if not os.path.exists(path):
        _fail("файл проекта не найден: " + path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return gen.project_from_json(handle.read())
    except ValueError as error:
        _fail(str(error))
    except json.JSONDecodeError as error:
        _fail("не разобрать JSON: строка {0}, колонка {1} — {2}".format(
            error.lineno, error.colno, error.msg))
    return {}


def _out_path(args, project: dict, suffix: str) -> str:
    if args.out:
        return args.out
    return gen.slug(project.get("name", "")) + suffix


# ---------------------------------------------------------------------------
# Команды
# ---------------------------------------------------------------------------


def cmd_new(args: argparse.Namespace) -> None:
    spec = gen.TEMPLATES[args.template]
    project = spec["build"]()
    if args.name:
        project["name"] = args.name
    path = args.out or gen.slug(project["name"]) + ".json"
    if os.path.exists(path) and not args.force:
        _fail("файл уже существует: {0} (добавьте --force)".format(path))
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(gen.project_to_json(project))
    print("Создан проект: {0} — блоков: {1}".format(path, len(project["pieces"])))
    print("Дальше: python puzzle/cli.py edit " + path)


def cmd_build(args: argparse.Namespace) -> None:
    project = _load(args.project)
    try:
        page = gen.build_html(project, embed_images=args.fetch_images)
    except Exception as error:  # noqa: BLE001
        _fail(str(error))
    path = _out_path(args, project, ".html")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    size = os.path.getsize(path)
    note = " (картинки встроены)" if args.fetch_images else ""
    print("Собрано: {0} — {1}, блоков: {2}{3}".format(
        path, _human_size(size), len(project["pieces"]), note))


def cmd_hyrdon(args: argparse.Namespace) -> None:
    project = _load(args.project)
    page = gen.build_hyd(project, embed_images=args.fetch_images)
    path = _out_path(args, project, "-builder.hyd")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(page)
    print("Готово: {0} — запустите: python run.py {0}".format(path))


def cmd_validate(args: argparse.Namespace) -> None:
    if not os.path.exists(args.project):
        _fail("файл проекта не найден: " + args.project)
    try:
        with open(args.project, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except json.JSONDecodeError as error:
        _fail("не разобрать JSON: строка {0}, колонка {1} — {2}".format(
            error.lineno, error.colno, error.msg))

    problems: list[str] = []
    if not isinstance(data, dict):
        _fail("в файле должен быть объект {…}")
    pieces = data.get("pieces")
    if not isinstance(pieces, list):
        _fail("нет списка pieces")
    if data.get("theme") not in gen.THEMES:
        problems.append("тема «{0}» неизвестна, будет светлая".format(data.get("theme")))
    if not gen._is_hex(data.get("accent")):
        problems.append("цвет акцента не вида #RRGGBB — будет принят по умолчанию")

    for index, piece in enumerate(pieces, start=1):
        if not isinstance(piece, dict):
            problems.append("блок {0}: должен быть объектом".format(index))
            continue
        kind = piece.get("type")
        if kind not in gen.TYPES:
            problems.append("блок {0}: неизвестный тип «{1}» — будет пропущен".format(index, kind))
            continue
        for field in gen.fields_for(piece):
            if field["key"] not in piece:
                problems.append("блок {0} ({1}): нет поля «{2}»".format(
                    index, gen.TYPES[kind]["name"], field["key"]))
        if kind == "quiz":
            options = gen.as_lines(piece.get("options"))
            if len(options) < 2:
                problems.append("блок {0}: у вопроса меньше двух вариантов".format(index))
            number = int(gen._number(piece.get("correct"), 1))
            if not 1 <= number <= max(1, len(options)):
                problems.append("блок {0}: верный вариант вне списка".format(index))
        if kind == "button" and piece.get("action") not in {"alert", "link"}:
            problems.append("блок {0}: действие кнопки должно быть alert или link".format(index))

    if problems:
        print("Проверка нашла замечания ({0}):".format(len(problems)))
        for item in problems:
            print("  - " + item)
        raise SystemExit(1)
    print("Проект в порядке: «{0}», блоков {1}, тема {2}".format(
        data.get("name", "без названия"), len(pieces), data.get("theme", "light")))


def cmd_list(args: argparse.Namespace) -> None:
    print("Блоки (имя — назначение):")
    width = max(len(spec["name"]) for spec in gen.TYPES.values())
    for key, spec in gen.TYPES.items():
        print("  {0:<{1}}  {2:<22}  {3}".format(
            spec["name"], width, key, gen.purpose(key)))
    print("\nВсего: {0}".format(len(gen.TYPES)))


def cmd_edit(args: argparse.Namespace) -> None:
    path = os.path.abspath(args.project)
    if not os.path.exists(path):
        _fail("файл проекта не найден: " + path)
    code = shutil.which("code") or shutil.which("code.cmd")
    if code:
        command = [code, "-g", path] if args.line else [code, path]
        if args.line:
            command = [code, "-g", "{0}:{1}".format(path, args.line)]
        subprocess.Popen(command)
        print("Открываю в VS Code: " + path)
        return
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
        print("VS Code не найден, открываю системным редактором: " + path)
        return
    _fail("VS Code не найден в PATH. Откройте файл вручную: " + path)


def cmd_watch(args: argparse.Namespace) -> None:
    _load(args.project)  # проверить файл до запуска
    last = 0.0
    print("Слежу за {0}. Правьте в VS Code, файл соберётся сам. Ctrl+C — выход.".format(args.project))
    try:
        while True:
            try:
                stamp = os.path.getmtime(args.project)
            except OSError:
                time.sleep(args.interval)
                continue
            if stamp != last:
                last = stamp
                try:
                    build_args = argparse.Namespace(
                        project=args.project, out=args.out, fetch_images=args.fetch_images)
                    cmd_build(build_args)
                except SystemExit:
                    print("Сборка не удалась — исправьте файл, попробую снова.")
                print("   " + time.strftime("%H:%M:%S"))
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\nНаблюдение остановлено.")


def cmd_fetch(args: argparse.Namespace) -> None:
    target = args.out
    if not target:
        name = os.path.basename(args.url.split("?")[0]) or "download.bin"
        target = os.path.join(args.dir or ".", name)
    try:
        size = gen.download(args.url, target)
    except Exception as error:  # noqa: BLE001
        _fail("скачать не удалось: {0}".format(error))
    print("Скачано: {0} ({1})".format(target, _human_size(size)))


# ---------------------------------------------------------------------------
# Разбор аргументов
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="puzzle",
        description="Конструктор приложений Hyrdon: сборка без окна, из командной строки.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Примеры:\n"
            "  python puzzle/cli.py new quiz -o project.json\n"
            "  python puzzle/cli.py build project.json -o app.html\n"
            "  python puzzle/cli.py watch project.json -o app.html\n"
            "  python puzzle/cli.py fetch https://example.com/a.png -o a.png\n"
        ),
    )
    parser.add_argument("--version", action="version", version="Hyrdon конструктор " + VERSION)
    subs = parser.add_subparsers(dest="command", required=True, metavar="команда")

    p_new = subs.add_parser("new", help="создать проект из шаблона")
    p_new.add_argument("template", nargs="?", default="landing",
                       choices=list(gen.TEMPLATES), help="лендинг, викторина или заметки")
    p_new.add_argument("-n", "--name", help="название приложения")
    p_new.add_argument("-o", "--out", help="файл проекта (по умолчанию из названия)")
    p_new.add_argument("--force", action="store_true", help="перезаписать файл")
    p_new.set_defaults(func=cmd_new)

    p_build = subs.add_parser("build", help="собрать приложение в HTML")
    p_build.add_argument("project", help="файл проекта .json")
    p_build.add_argument("-o", "--out", help="куда сохранить HTML")
    p_build.add_argument("--fetch-images", action="store_true",
                         help="скачать картинки по ссылкам и встроить в файл")
    p_build.set_defaults(func=cmd_build)

    p_hyd = subs.add_parser("hyrdon", help="сделать программу .hyd")
    p_hyd.add_argument("project", help="файл проекта .json")
    p_hyd.add_argument("-o", "--out", help="куда сохранить .hyd")
    p_hyd.add_argument("--fetch-images", action="store_true", help="встроить картинки")
    p_hyd.set_defaults(func=cmd_hyrdon)

    p_val = subs.add_parser("validate", help="проверить проект и подсказать ошибки")
    p_val.add_argument("project", help="файл проекта .json")
    p_val.set_defaults(func=cmd_validate)

    p_list = subs.add_parser("list", help="показать все блоки и их назначение")
    p_list.set_defaults(func=cmd_list)

    p_edit = subs.add_parser("edit", help="открыть проект в VS Code")
    p_edit.add_argument("project", help="файл проекта .json")
    p_edit.add_argument("-l", "--line", type=int, help="перейти к строке")
    p_edit.set_defaults(func=cmd_edit)

    p_watch = subs.add_parser("watch", help="собирать заново после каждого сохранения")
    p_watch.add_argument("project", help="файл проекта .json")
    p_watch.add_argument("-o", "--out", help="куда сохранять HTML")
    p_watch.add_argument("--fetch-images", action="store_true", help="встроить картинки")
    p_watch.add_argument("--interval", type=float, default=1.0, help="проверка раз в N секунд")
    p_watch.set_defaults(func=cmd_watch)

    p_fetch = subs.add_parser("fetch", help="скачать файл по ссылке")
    p_fetch.add_argument("url", help="ссылка http:// или https://")
    p_fetch.add_argument("-o", "--out", help="имя файла")
    p_fetch.add_argument("--dir", help="папка для сохранения")
    p_fetch.set_defaults(func=cmd_fetch)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
