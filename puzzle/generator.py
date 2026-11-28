"""Данные конструктора приложений: блоки, описания, экспорт.

Модуль не зависит от tkinter: его можно использовать из тестов и скриптов.
Описания (`what`, `how`, `example`) показываются в панели «Описание».
"""

from __future__ import annotations

import base64
import html as _html
import json
import mimetypes
import ssl
import urllib.error
import urllib.request
import uuid
from typing import Any, Callable

MAX_DOWNLOAD = 5 * 1024 * 1024  # 5 МБ — предел для одного файла
USER_AGENT = "Hyrdon-Constructor/1.0"


def _ssl_contexts() -> list:
    """Набор TLS-контекстов: у Python на Windows часто нет корневых сертификатов."""
    contexts = []
    try:
        import truststore

        contexts.append(truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT))
    except Exception:
        pass
    try:
        import certifi

        contexts.append(ssl.create_default_context(cafile=certifi.where()))
    except Exception:
        pass
    contexts.append(ssl.create_default_context())
    return contexts


def _open_response(request: urllib.request.Request, timeout: float):
    """Открывает ссылку, перебирая контексты при ошибке сертификата."""
    last: Exception | None = None
    for context in _ssl_contexts():
        try:
            return urllib.request.urlopen(request, timeout=timeout, context=context)
        except urllib.error.URLError as error:
            reason = str(getattr(error, "reason", error)).upper()
            if "CERTIFICATE" not in reason and "SSL" not in reason:
                raise
            last = error
        except ssl.SSLError as error:
            last = error
    if last is None:
        raise ValueError("Не удалось соединиться с сайтом")
    raise last


def fetch_bytes(url: str, timeout: float = 20.0,
                limit: int = MAX_DOWNLOAD) -> tuple[bytes, str]:
    """Скачивает файл по HTTP(S). Больше лимита — ошибка."""
    text = str(url or "").strip()
    if not text.lower().startswith(("http://", "https://")):
        raise ValueError("Нужна ссылка http:// или https://")
    request = urllib.request.Request(text, headers={"User-Agent": USER_AGENT})
    with _open_response(request, timeout) as response:
        data = response.read(limit + 1)
        kind = response.headers.get_content_type()
    if len(data) > limit:
        raise ValueError("Файл больше {0} МБ".format(limit // (1024 * 1024)))
    if not data:
        raise ValueError("Пустой ответ")
    return data, kind


def download(url: str, path: str) -> int:
    """Скачивает файл в указанный путь и возвращает размер в байтах."""
    data, _kind = fetch_bytes(url)
    with open(path, "wb") as handle:
        handle.write(data)
    return len(data)


def data_uri(url: str, fetcher: Callable[[str], tuple[bytes, str]] | None = None) -> str:
    """Превращает ссылку в data:-URI, чтобы приложение было одним файлом."""
    data, kind = (fetcher or fetch_bytes)(url)
    if not kind or kind == "application/octet-stream":
        kind = mimetypes.guess_type(url)[0] or "image/png"
    return "data:{0};base64,{1}".format(kind, base64.b64encode(data).decode("ascii"))


def _with_embedded_image(piece: dict[str, Any], fetcher: Callable | None) -> dict[str, Any]:
    src = str(piece.get("src") or "").strip()
    if not src.lower().startswith(("http://", "https://")):
        return piece
    try:
        clone = dict(piece)
        clone["src"] = data_uri(src, fetcher)
        return clone
    except Exception:  # noqa: BLE001 — сборка не должна падать из-за картинки
        return piece

THEMES: dict[str, dict[str, str]] = {
    "light": {
        "title": "Светлая",
        "bg": "#f7f5f0",
        "card": "#ffffff",
        "ink": "#17242b",
        "muted": "#5f6f74",
        "line": "#e3ded3",
    },
    "dark": {
        "title": "Тёмная",
        "bg": "#141b1f",
        "card": "#1d262b",
        "ink": "#eef2f1",
        "muted": "#a3b1b3",
        "line": "#2f3b40",
    },
    "mint": {
        "title": "Мятная",
        "bg": "#eef6f2",
        "card": "#ffffff",
        "ink": "#14312b",
        "muted": "#4f6f68",
        "line": "#cfe3da",
    },
}

ACCENT_DEFAULT = "#157a6e"


def new_id() -> str:
    return "p" + uuid.uuid4().hex[:10]


def esc(value: Any) -> str:
    return _html.escape("" if value is None else str(value), quote=True)


def attr(value: Any) -> str:
    return esc(value)


def as_lines(value: Any) -> list[str]:
    """Список пунктов из списка или многострочного текста."""
    if isinstance(value, (list, tuple)):
        return [str(item) for item in value]
    text = "" if value is None else str(value)
    return [line.strip() for line in text.splitlines() if line.strip()]


def _number(value: Any, fallback: float) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return float(fallback)


def _fmt_number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


# ---------------------------------------------------------------------------
# Типы блоков
# ---------------------------------------------------------------------------

TYPES: dict[str, dict[str, Any]] = {
    "heading": {
        "group": "Текст",
        "name": "Заголовок",
        "badge": "H1",
        "what": "Крупный заголовок экрана — с него обычно начинается приложение.",
        "how": (
            "Впишите текст и выберите размер: крупный, средний или мелкий. "
            "На экране заголовок набирается крупным шрифтом, поэтому "
            "формулируйте его коротко — в одну мысль."
        ),
        "example": "Соберите своё приложение",
        "defaults": {"text": "Новый заголовок", "level": "1"},
        "fields": [
            {"key": "text", "label": "Текст заголовка", "kind": "text",
             "hint": "Коротко: 3–7 слов"},
            {"key": "level", "label": "Размер", "kind": "select",
             "options": [("1", "Крупный"), ("2", "Средний"), ("3", "Мелкий")],
             "hint": "Крупный — для главного заголовка, мелкий — для подразделов"},
        ],
        "summary": lambda p: str(p.get("text", "")),
        "html": lambda p: "<h{0}>{1}</h{0}>".format(
            p.get("level") if str(p.get("level")) in {"1", "2", "3"} else "1",
            esc(p.get("text")),
        ),
    },
    "text": {
        "group": "Текст",
        "name": "Абзац",
        "badge": "¶",
        "what": "Обычный абзац текста: объяснение, инструкция, описание.",
        "how": (
            "Пишите простыми предложениями. Переносы строк сохранятся на экране. "
            "Один абзац — одна мысль; для перечислений есть блок «Список»."
        ),
        "example": "Этот экран собран из блоков. Меняйте порядок и текст.",
        "defaults": {"content": "Новый абзац текста. Выберите блок и отредактируйте его справа."},
        "fields": [
            {"key": "content", "label": "Текст абзаца", "kind": "area",
             "hint": "Можно несколько строк"},
        ],
        "summary": lambda p: str(p.get("content", "")),
        "html": lambda p: '<p class="pz-text">{0}</p>'.format(
            esc(p.get("content")).replace("\n", "<br>")
        ),
    },
    "quote": {
        "group": "Текст",
        "name": "Цитата",
        "badge": "“”",
        "what": "Выделенная цитата с необязательной подписью автора.",
        "how": (
            "Текст цитаты печатается крупнее обычного и отделяется цветной "
            "линией слева. Автора можно оставить пустым."
        ),
        "example": "Простое важнее сложного. — Поговорка",
        "defaults": {"text": "Хорошая мысль стоит того, чтобы её сохранить.", "author": ""},
        "fields": [
            {"key": "text", "label": "Текст цитаты", "kind": "area",
             "hint": "Сама цитата, без кавычек"},
            {"key": "author", "label": "Автор", "kind": "text",
             "hint": "Необязательно"},
        ],
        "summary": lambda p: str(p.get("text", "")),
        "html": lambda p: '<blockquote class="pz-quote">{0}{1}</blockquote>'.format(
            esc(p.get("text")),
            "<footer>— " + esc(p.get("author")) + "</footer>" if p.get("author") else "",
        ),
    },
    "image": {
        "group": "Медиа",
        "name": "Картинка",
        "badge": "▧",
        "what": "Иллюстрация по ссылке или заглушка, если ссылки ещё нет.",
        "how": (
            "Укажите адрес картинки (http:// или https://). Подпись появится под "
            "изображением. Без ссылки на экране видна серая заглушка — так место "
            "сразу заметно."
        ),
        "example": "https://example.com/photo.jpg",
        "defaults": {"src": "", "alt": "Иллюстрация", "caption": ""},
        "fields": [
            {"key": "src", "label": "Адрес картинки", "kind": "text",
             "hint": "Ссылка на файл изображения"},
            {"key": "alt", "label": "Описание", "kind": "text",
             "hint": "Что на картинке — для незрячих и поиска"},
            {"key": "caption", "label": "Подпись", "kind": "text",
             "hint": "Необязательно, печатается под картинкой"},
        ],
        "summary": lambda p: (
            "картинка встроена в проект"
            if str(p.get("src") or "").startswith("data:")
            else str(p.get("caption") or p.get("alt") or p.get("src") or "Без картинки")
        ),
        "html": lambda p: (
            '<figure class="pz-figure"><img src="{0}" alt="{1}" loading="lazy">{2}</figure>'.format(
                attr(p.get("src")),
                attr(p.get("alt")),
                "<figcaption>" + esc(p.get("caption")) + "</figcaption>" if p.get("caption") else "",
            )
            if p.get("src")
            else '<div class="pz-img-empty" role="img" aria-label="{0}">{1}</div>'.format(
                attr(p.get("alt") or "Иллюстрация"),
                esc(p.get("caption") or p.get("alt") or "Иллюстрация"),
            )
        ),
    },
    "card": {
        "group": "Медиа",
        "name": "Карточка",
        "badge": "▤",
        "what": "Рамка с заголовком и текстом, чтобы выделить важную мысль.",
        "how": (
            "Заголовок — короткий, текст — в 2–4 строки. Карточка отделяется от "
            "остального экрана рамкой и фоном."
        ),
        "example": "Как это работает",
        "defaults": {"title": "Заголовок карточки", "text": "Короткое пояснение внутри карточки."},
        "fields": [
            {"key": "title", "label": "Заголовок карточки", "kind": "text",
             "hint": "Одна строка"},
            {"key": "text", "label": "Текст карточки", "kind": "area",
             "hint": "2–4 строки"},
        ],
        "summary": lambda p: str(p.get("title", "")),
        "html": lambda p: '<section class="pz-card"><h3>{0}</h3><p>{1}</p></section>'.format(
            esc(p.get("title")),
            esc(p.get("text")).replace("\n", "<br>"),
        ),
    },
    "divider": {
        "group": "Медиа",
        "name": "Разделитель",
        "badge": "—",
        "what": "Тонкая горизонтальная линия между блоками.",
        "how": "Настроек нет: поставьте линию между смысловыми частями экрана.",
        "example": "—",
        "defaults": {},
        "fields": [],
        "summary": lambda p: "Горизонтальная линия",
        "html": lambda p: "<hr>",
    },
    "button": {
        "group": "Действия",
        "name": "Кнопка",
        "badge": "▶",
        "what": "Кнопка, которая что-то делает: показывает сообщение или открывает ссылку.",
        "how": (
            "Выберите действие. Для «Показать сообщение» задайте текст — он появится "
            "во всплывающем окне. Для «Открыть ссылку» укажите адрес: он откроется "
            "в новой вкладке браузера."
        ),
        "example": "Сказать привет",
        "defaults": {
            "label": "Нажмите",
            "action": "alert",
            "message": "Привет! Это приложение собрано из блоков.",
            "href": "https://example.com",
        },
        "fields": [
            {"key": "label", "label": "Надпись на кнопке", "kind": "text",
             "hint": "Глагол: «Открыть», «Сказать привет»"},
            {"key": "action", "label": "Действие", "kind": "select",
             "options": [("alert", "Показать сообщение"), ("link", "Открыть ссылку")],
             "hint": "Что произойдёт по нажатию"},
            {"key": "message", "label": "Текст сообщения", "kind": "text",
             "hint": "Для действия «Показать сообщение»", "when": "alert"},
            {"key": "href", "label": "Адрес ссылки", "kind": "text",
             "hint": "Для действия «Открыть ссылку»", "when": "link"},
        ],
        "summary": lambda p: str(p.get("label", "")),
        "html": lambda p: (
            '<a class="pz-btn" href="{0}" target="_blank" rel="noopener">{1}</a>'.format(
                attr(p.get("href") or "#"), esc(p.get("label")))
            if p.get("action") == "link"
            else '<button type="button" class="pz-btn" data-action="alert" data-message="{0}">{1}</button>'.format(
                attr(p.get("message")), esc(p.get("label")))
        ),
    },
    "download": {
        "group": "Действия",
        "name": "Скачать с сайта",
        "badge": "⤓",
        "what": "Кнопка, которая скачивает файл по ссылке: документ, картинку, архив.",
        "how": (
            "Вставьте прямую ссылку на файл (http:// или https://) и надпись на кнопке. "
            "Имя файла можно задать своё — тогда файл сохранится под ним, иначе "
            "браузер возьмёт имя из ссылки. Подпись под кнопкой подсказывает, что "
            "внутри: например, «PDF, 2 МБ»."
        ),
        "example": "https://example.com/report.pdf",
        "defaults": {
            "label": "Скачать файл",
            "src": "",
            "filename": "",
            "note": "",
        },
        "fields": [
            {"key": "label", "label": "Надпись на кнопке", "kind": "text",
             "hint": "Например: «Скачать презентацию»"},
            {"key": "src", "label": "Ссылка на файл", "kind": "text",
             "hint": "Прямой адрес файла: http:// или https://"},
            {"key": "filename", "label": "Имя файла (необязательно)", "kind": "text",
             "hint": "Под каким именем сохранить, например report.pdf"},
            {"key": "note", "label": "Подпись под кнопкой", "kind": "text",
             "hint": "Что за файл и сколько весит"},
        ],
        "summary": lambda p: str(p.get("label") or p.get("src") or "Кнопка скачивания"),
        "html": lambda p: _download_html(p),
    },
    "input": {
        "group": "Действия",
        "name": "Поле ввода",
        "badge": "✎",
        "what": "Поле для ввода: имя, почта, число.",
        "how": (
            "Подпись объясняет, что вводить; подсказка — пример внутри поля. "
            "Тип поля задаёт клавиатуру на телефоне и проверку формата почты."
        ),
        "example": "Ваше имя",
        "defaults": {"label": "Ваше имя", "placeholder": "Введите текст", "field_type": "text"},
        "fields": [
            {"key": "label", "label": "Подпись", "kind": "text",
             "hint": "Что нужно ввести"},
            {"key": "placeholder", "label": "Подсказка в поле", "kind": "text",
             "hint": "Серый пример внутри пустого поля"},
            {"key": "field_type", "label": "Тип данных", "kind": "select",
             "options": [("text", "Текст"), ("email", "Эл. почта"), ("number", "Число")],
             "hint": "Меняет клавиатуру и проверку"},
        ],
        "summary": lambda p: str(p.get("label", "")),
        "html": lambda p: '<label class="pz-field"><span>{0}</span><input type="{1}" placeholder="{2}"></label>'.format(
            esc(p.get("label")), attr(p.get("field_type") or "text"), attr(p.get("placeholder"))
        ),
    },
    "list": {
        "group": "Действия",
        "name": "Список",
        "badge": "≡",
        "what": "Список пунктов; при желании читатель может добавлять свои.",
        "how": (
            "Пункты вводятся по одному в строке. Флажок «Можно добавлять пункты» "
            "показывает в приложении поле и кнопку «Добавить»."
        ),
        "example": "Покупатель может дописать пункт сам",
        "defaults": {"title": "Список", "items": ["Первый пункт", "Второй пункт", "Третий пункт"], "addable": True},
        "fields": [
            {"key": "title", "label": "Заголовок списка", "kind": "text",
             "hint": "Например: «План на день»"},
            {"key": "items", "label": "Пункты — по одному в строке", "kind": "lines",
             "hint": "Каждая строка станет отдельным пунктом"},
            {"key": "addable", "label": "Можно добавлять пункты", "kind": "bool",
             "hint": "Добавит поле ввода и кнопку"},
        ],
        "summary": lambda p: "{0} · {1}".format(p.get("title", ""), len(as_lines(p.get("items")))),
        "html": lambda p: (
            '<div class="pz-list"><h3>{0}</h3><ul>{1}</ul>{2}</div>'.format(
                esc(p.get("title")),
                "".join("<li>{0}</li>".format(esc(item)) for item in as_lines(p.get("items"))),
                '<div class="add"><input class="pz-input" placeholder="Новый пункт" aria-label="Новый пункт">'
                '<button type="button" class="pz-btn small" data-list-add>Добавить</button></div>'
                if p.get("addable") else "",
            )
        ),
    },
    "counter": {
        "group": "Интерактив",
        "name": "Счётчик",
        "badge": "±",
        "what": "Счётчик с кнопками «−» и «+»: считает клики, баллы, остатки.",
        "how": (
            "Задайте подпись, начальное значение и шаг. Шаг может быть "
            "отрицательным — тогда получится обратный отсчёт. Например, старт 10, "
            "шаг −1."
        ),
        "example": "Собрано блоков · 4",
        "defaults": {"label": "Счётчик", "start": 0, "step": 1},
        "fields": [
            {"key": "label", "label": "Подпись", "kind": "text",
             "hint": "Что считаем"},
            {"key": "start", "label": "Начальное значение", "kind": "num",
             "hint": "С какого числа начинать"},
            {"key": "step", "label": "Шаг", "kind": "num",
             "hint": "1 — вперёд, −1 — назад"},
        ],
        "summary": lambda p: "{0} · {1}".format(p.get("label", ""), _fmt_number(_number(p.get("start"), 0))),
        "html": lambda p: (
            '<div class="pz-counter"><span>{0}</span><div class="pz-counter-controls">'
            '<button type="button" class="pz-icon-btn" data-counter="{1}" aria-label="Уменьшить">−</button>'
            "<output data-counter-value>{2}</output>"
            '<button type="button" class="pz-icon-btn" data-counter="{3}" aria-label="Увеличить">+</button>'
            "</div></div>"
        ).format(
            esc(p.get("label")),
            _fmt_number(-_number(p.get("step"), 1)),
            _fmt_number(_number(p.get("start"), 0)),
            _fmt_number(_number(p.get("step"), 1)),
        ),
    },
    "timer": {
        "group": "Интерактив",
        "name": "Таймер",
        "badge": "◷",
        "what": "Обратный отсчёт с кнопками «Старт» и «Сброс».",
        "how": (
            "Укажите подпись и число секунд. После «Старта» время уменьшается "
            "каждую секунду, «Сброс» возвращает исходное значение."
        ),
        "example": "Таймер · 60 с",
        "defaults": {"label": "Таймер", "seconds": 60},
        "fields": [
            {"key": "label", "label": "Подпись", "kind": "text",
             "hint": "Например: «Время на ответ»"},
            {"key": "seconds", "label": "Секунды", "kind": "num",
             "hint": "Целое число, больше нуля"},
        ],
        "summary": lambda p: "{0} · {1} с".format(p.get("label", ""), _fmt_number(_number(p.get("seconds"), 60))),
        "html": lambda p: (
            '<div class="pz-timer" data-seconds="{0}"><span>{1}</span>'
            '<div class="pz-counter-controls"><output data-timer-value>--:--</output>'
            '<button type="button" class="pz-btn small" data-timer="start">Старт</button>'
            '<button type="button" class="pz-btn small ghost" data-timer="reset">Сброс</button>'
            "</div></div>"
        ).format(
            max(1, int(_number(p.get("seconds"), 60))),
            esc(p.get("label")),
        ),
    },
    "progress": {
        "group": "Интерактив",
        "name": "Прогресс",
        "badge": "▰",
        "what": "Полоса прогресса: сколько сделано из ста.",
        "how": "Задайте подпись и значение от 0 до 100. Значение выше 100 обрезается.",
        "example": "Пройдено · 60%",
        "defaults": {"label": "Прогресс", "value": 60},
        "fields": [
            {"key": "label", "label": "Подпись", "kind": "text",
             "hint": "Что измеряем"},
            {"key": "value", "label": "Значение, %", "kind": "num",
             "hint": "От 0 до 100"},
        ],
        "summary": lambda p: "{0} · {1}%".format(p.get("label", ""), _fmt_number(_number(p.get("value"), 0))),
        "html": lambda p: (
            '<div class="pz-progress"><span>{0}</span><div class="bar">'
            '<i style="width:{1}%"></i></div><em>{1}%</em></div>'
        ).format(
            esc(p.get("label")),
            int(max(0, min(100, _number(p.get("value"), 0)))),
        ),
    },
    "quiz": {
        "group": "Интерактив",
        "name": "Вопрос",
        "badge": "?",
        "what": "Вопрос с вариантами ответа и кнопкой «Проверить».",
        "how": (
            "Варианты вводятся по одному в строке. Номер верного варианта считается "
            "с единицы: 1 — первый вариант в списке. После проверки приложение "
            "пишет «Верно» или «Неверно»."
        ),
        "example": "Сколько будет 2 + 2 * 2?",
        "defaults": {"question": "Сколько будет 2 + 2 * 2?", "options": ["4", "6", "8"], "correct": 1},
        "fields": [
            {"key": "question", "label": "Текст вопроса", "kind": "area",
             "hint": "Один вопрос — одна строка"},
            {"key": "options", "label": "Варианты — по одному в строке", "kind": "lines",
             "hint": "От 2 до 6 вариантов"},
            {"key": "correct", "label": "Номер верного варианта", "kind": "num",
             "hint": "1 — первый из списка"},
        ],
        "summary": lambda p: str(p.get("question", "")),
        "html": lambda p: _quiz_html(p),
    },
    "tasks": {
        "group": "Интерактив",
        "name": "Чек-лист",
        "badge": "✓",
        "what": "Список шагов с галочками: отмечайте выполненное.",
        "how": "Заголовок и пункты — по одному в строке. Выполненные пункты зачёркиваются.",
        "example": "План на день",
        "defaults": {"title": "Чек-лист", "items": ["Первый шаг", "Второй шаг", "Третий шаг"]},
        "fields": [
            {"key": "title", "label": "Заголовок", "kind": "text",
             "hint": "Например: «Что сделать»"},
            {"key": "items", "label": "Пункты — по одному в строке", "kind": "lines",
             "hint": "Каждая строка — отдельная галочка"},
        ],
        "summary": lambda p: "{0} · {1}".format(p.get("title", ""), len(as_lines(p.get("items")))),
        "html": lambda p: '<div class="pz-tasks"><h3>{0}</h3>{1}</div>'.format(
            esc(p.get("title")),
            "".join('<label><input type="checkbox"><span>{0}</span></label>'.format(esc(item))
                    for item in as_lines(p.get("items"))),
        ),
    },
}


def _download_html(piece: dict) -> str:
    """Кнопка «Скачать с сайта»: ссылка на файл плюс необязательная подпись."""
    src = str(piece.get("src") or "").strip()
    label = esc(piece.get("label") or "Скачать файл")
    note = str(piece.get("note") or "").strip()
    caption = '<p class="pz-note">{0}</p>'.format(esc(note)) if note else ""
    if not src.lower().startswith(("http://", "https://")):
        return (
            '<div class="pz-download"><span class="pz-btn disabled">{0}</span>'
            '<p class="pz-note">Впишите ссылку на файл в настройках блока.</p></div>'
        ).format(label)
    filename = str(piece.get("filename") or "").strip()
    return (
        '<div class="pz-download"><a class="pz-btn" href="{0}" download="{1}" '
        'target="_blank" rel="noopener">{2}</a>{3}</div>'
    ).format(attr(src), attr(filename), label, caption)


def _quiz_html(piece: dict) -> str:
    options = as_lines(piece.get("options"))
    if not options:
        options = ["Первый вариант", "Второй вариант"]
    answer = int(max(1, min(len(options), int(_number(piece.get("correct"), 1))))) - 1
    rows = "".join(
        '<label><input type="radio" name="q_{0}" value="{1}"><span>{2}</span></label>'.format(
            attr(piece.get("id") or "q"), index, esc(option))
        for index, option in enumerate(options)
    )
    return (
        '<div class="pz-quiz" data-answer="{0}"><h3>{1}</h3>{2}'
        '<button type="button" class="pz-btn small" data-quiz-check>Проверить</button>'
        '<p class="pz-quiz-result" data-quiz-result></p></div>'
    ).format(answer, esc(piece.get("question")), rows)


# ---------------------------------------------------------------------------
# Блоки и проекты
# ---------------------------------------------------------------------------


def make_piece(type_name: str, **overrides: Any) -> dict[str, Any]:
    spec = TYPES[type_name]
    piece: dict[str, Any] = {}
    for key, value in spec["defaults"].items():
        piece[key] = list(value) if isinstance(value, list) else value
    piece.update(overrides)
    piece["id"] = new_id()
    piece["type"] = type_name
    return piece


def summary(piece: dict[str, Any]) -> str:
    spec = TYPES.get(piece.get("type", ""))
    if not spec:
        return "(неизвестный блок)"
    try:
        text = str(spec["summary"](piece))
    except Exception:
        text = ""
    text = " ".join(text.split())
    return text if len(text) <= 64 else text[:61] + "…"


def fields_for(piece: dict[str, Any]) -> list[dict[str, Any]]:
    """Поля, подходящие текущим настройкам (скрывает message/href у кнопки)."""
    spec = TYPES[piece["type"]]
    result = []
    for field in spec["fields"]:
        condition = field.get("when")
        if condition and piece.get("action") != condition:
            continue
        result.append(field)
    return result


PURPOSES: dict[str, str] = {
    "heading": "крупный заголовок",
    "text": "обычный текст",
    "quote": "цитата с автором",
    "image": "картинка по ссылке",
    "card": "рамка с текстом",
    "divider": "линия-разделитель",
    "button": "кнопка или ссылка",
    "download": "скачать файл с сайта",
    "input": "поле ввода",
    "list": "список пунктов",
    "counter": "счётчик «−» и «+»",
    "timer": "таймер",
    "progress": "полоса выполнения",
    "quiz": "вопрос с проверкой",
    "tasks": "чек-лист с галочками",
}


def purpose(type_name: str) -> str:
    """Короткое назначение блока — для списка и панели описания."""
    return PURPOSES.get(type_name, "")


def describe(type_name: str) -> dict[str, str]:
    """Тексты для панели «Описание»."""
    spec = TYPES[type_name]
    settings = []
    for field in spec["fields"]:
        note = field.get("hint", "")
        settings.append("• {0}{1}".format(field["label"], " — " + note if note else ""))
    return {
        "title": "{0} — {1}".format(spec["name"], purpose(type_name)),
        "group": spec["group"],
        "what": spec["what"],
        "how": spec["how"],
        "settings": "\n".join(settings) if settings else "• Настроек нет",
        "example": spec["example"],
    }


# ---------------------------------------------------------------------------
# Шаблоны готовых проектов
# ---------------------------------------------------------------------------


def template_landing() -> dict[str, Any]:
    return {
        "name": "Моё приложение",
        "theme": "light",
        "accent": ACCENT_DEFAULT,
        "pieces": [
            make_piece("heading", text="Соберите своё приложение", level="1"),
            make_piece("text", content=(
                "Этот экран собран из блоков. Выберите блок слева — внизу появятся "
                "его настройки. Блоки идут сверху вниз, в том порядке, который нужен."
            )),
            make_piece("card", title="Как это работает", text=(
                "Блоки идут сверху вниз — в том порядке, который вы задали. "
                "Двигайте их кнопками «Выше» и «Ниже», а готовое приложение сохраняйте в HTML или Hyrdon."
            )),
            make_piece("counter", label="Собрано блоков", start=4, step=1),
            make_piece("button", label="Сказать привет", action="alert",
                       message="Привет! Это приложение собрано в конструкторе Hyrdon."),
            make_piece("divider"),
            make_piece("text", content=(
                "Подсказка: кнопка «Экспорт → Hyrdon» создаёт программу, которая "
                "печатает это приложение в файл app.html."
            )),
        ],
    }


def template_quiz() -> dict[str, Any]:
    return {
        "name": "Мини-викторина",
        "theme": "mint",
        "accent": "#0f766e",
        "pieces": [
            make_piece("heading", text="Проверьте себя", level="1"),
            make_piece("text", content="Три коротких вопроса. Выберите ответ и нажмите «Проверить»."),
            make_piece("quiz", question="Сколько будет 2 + 2 * 2?",
                       options=["4", "6", "8"], correct=2),
            make_piece("quiz", question="Какой язык мы собираем?",
                       options=["Python", "Hyrdon", "JavaScript"], correct=2),
            make_piece("quiz", question="Что делает блок «Счётчик»?",
                       options=["Считает нажатия", "Печатает текст", "Меняет тему"], correct=1),
            make_piece("progress", label="Пройдено", value=0),
        ],
    }


def template_notes() -> dict[str, Any]:
    return {
        "name": "Заметки на день",
        "theme": "light",
        "accent": "#b45309",
        "pieces": [
            make_piece("heading", text="Заметки на день", level="1"),
            make_piece("tasks", title="Утром", items=["Проверить календарь", "Ответить на письма"]),
            make_piece("tasks", title="Днём", items=["Собрать отчёт", "Созвон в 15:00"]),
            make_piece("quote", text="Сделанное лучше идеального.", author="Правило дня"),
            make_piece("timer", label="Сфокусированная работа", seconds=1500),
            make_piece("progress", label="День пройден", value=40),
        ],
    }


TEMPLATES: dict[str, dict[str, Any]] = {
    "landing": {"title": "Лендинг", "build": template_landing,
                "what": "Приветственный экран: заголовок, карточка, счётчик и кнопка."},
    "quiz": {"title": "Викторина", "build": template_quiz,
             "what": "Три вопроса с проверкой ответов и полоса прогресса."},
    "notes": {"title": "Заметки", "build": template_notes,
              "what": "Чек-листы на день, таймер и цитата."},
}


def new_project(name: str = "Моё приложение") -> dict[str, Any]:
    project = template_landing()
    project["name"] = name
    return project


# ---------------------------------------------------------------------------
# Экспорт: HTML и Hyrdon
# ---------------------------------------------------------------------------


def app_styles(theme_name: str, accent: str) -> str:
    theme = THEMES.get(theme_name, THEMES["light"])
    color = accent if _is_hex(accent) else ACCENT_DEFAULT
    return "\n".join([
        ":root{--bg:" + theme["bg"] + ";--card:" + theme["card"] + ";--ink:" + theme["ink"] +
        ";--muted:" + theme["muted"] + ";--line:" + theme["line"] + ";--accent:" + color + "}",
        "*{box-sizing:border-box}",
        "html,body{margin:0}",
        'body{background:var(--bg);color:var(--ink);font-family:"Segoe UI",system-ui,-apple-system,'
        '"Helvetica Neue",Arial,sans-serif;line-height:1.6;-webkit-font-smoothing:antialiased}',
        ".app{max-width:720px;margin:0 auto;padding:56px 24px 96px;display:flex;flex-direction:column;gap:20px}",
        'h1,h2,h3{margin:0;line-height:1.18;font-family:Georgia,"Times New Roman",serif;letter-spacing:-.01em}',
        "h1{font-size:clamp(32px,5vw,46px)}",
        "h2{font-size:clamp(26px,4vw,34px)}",
        "h3{font-size:22px}",
        "p{margin:0;font-size:17px}",
        ".pz-text{color:var(--ink)}",
        ".pz-quote{margin:0;padding:6px 0 6px 18px;border-left:3px solid var(--accent);font-size:19px}",
        ".pz-quote footer{margin-top:6px;font-size:14px;color:var(--muted)}",
        ".pz-card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;"
        "display:flex;flex-direction:column;gap:8px}",
        ".pz-card p{color:var(--muted);font-size:16px}",
        "hr{border:0;border-top:1px solid var(--line);margin:4px 0;width:100%}",
        ".pz-btn{display:inline-flex;align-items:center;justify-content:center;gap:8px;padding:13px 20px;"
        "border-radius:10px;background:var(--accent);color:#fff;border:1px solid transparent;font:inherit;"
        "font-weight:600;cursor:pointer;text-decoration:none;width:fit-content}",
        ".pz-btn:hover{filter:brightness(1.06)}",
        ".pz-btn.small{padding:9px 14px;font-size:14px}",
        ".pz-btn.ghost{background:transparent;color:var(--ink);border-color:var(--line)}",
        ".pz-btn.disabled{background:var(--line);color:var(--muted);cursor:not-allowed}",
        ".pz-download{display:flex;flex-direction:column;gap:8px}",
        ".pz-download .pz-note{margin:0;font-size:13px;color:var(--muted)}",
        ".pz-icon-btn{width:34px;height:34px;border-radius:9px;border:1px solid var(--line);"
        "background:var(--card);color:var(--ink);font-size:18px;line-height:1;cursor:pointer}",
        ".pz-icon-btn:hover{border-color:var(--accent)}",
        ".pz-field{display:flex;flex-direction:column;gap:6px;font-size:14px;color:var(--muted)}",
        ".pz-field input{padding:12px 14px;border-radius:10px;border:1px solid var(--line);"
        "background:var(--card);color:var(--ink);font:inherit}",
        ".pz-list{display:flex;flex-direction:column;gap:10px}",
        ".pz-list ul{margin:0;padding-left:20px;display:flex;flex-direction:column;gap:6px}",
        ".pz-list .add{display:flex;gap:8px}",
        ".pz-input{flex:1;padding:10px 12px;border:1px solid var(--line);border-radius:10px;"
        "background:var(--card);color:var(--ink);font:inherit}",
        ".pz-counter,.pz-timer{display:flex;align-items:center;justify-content:space-between;gap:16px;"
        "background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 18px}",
        ".pz-counter-controls{display:flex;align-items:center;gap:10px}",
        ".pz-counter output,.pz-timer output{font-size:24px;font-variant-numeric:tabular-nums;"
        "min-width:3ch;text-align:center}",
        '.pz-timer output{font-family:"Cascadia Code",Consolas,monospace;font-size:22px}',
        ".pz-progress{display:flex;flex-direction:column;gap:8px}",
        ".pz-progress .bar{height:10px;border-radius:99px;background:var(--line);overflow:hidden}",
        ".pz-progress i{display:block;height:100%;background:var(--accent);border-radius:99px}",
        ".pz-progress em{font-style:normal;font-size:13px;color:var(--muted)}",
        ".pz-quiz{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px;"
        "display:flex;flex-direction:column;gap:10px}",
        ".pz-quiz label{display:flex;gap:10px;align-items:center;font-size:15px;cursor:pointer}",
        ".pz-quiz input{accent-color:var(--accent)}",
        ".pz-quiz-result{margin:0;min-height:1.3em;font-size:14px}",
        ".pz-quiz-result.hit{color:#1e7a52}",
        ".pz-quiz-result.miss{color:#b0472f}",
        ".pz-tasks{display:flex;flex-direction:column;gap:8px}",
        ".pz-tasks label{display:flex;gap:10px;align-items:flex-start;font-size:16px;cursor:pointer}",
        ".pz-tasks input{margin-top:4px;accent-color:var(--accent)}",
        ".pz-tasks input:checked + span{text-decoration:line-through;color:var(--muted)}",
        ".pz-figure{margin:0}",
        ".pz-figure img{display:block;width:100%;border-radius:14px;border:1px solid var(--line)}",
        ".pz-figure figcaption{margin-top:8px;font-size:13px;color:var(--muted)}",
        ".pz-img-empty{display:grid;place-items:center;min-height:200px;border:1px dashed var(--line);"
        "border-radius:14px;color:var(--muted);font-size:14px;"
        "background:repeating-linear-gradient(45deg,transparent 0 12px,rgba(128,140,140,.12) 12px 13px)}",
        ":focus-visible{outline:2px solid var(--accent);outline-offset:2px}",
        "@media (max-width:520px){.app{padding:32px 16px 64px}"
        ".pz-counter,.pz-timer{flex-direction:column;align-items:flex-start}}",
    ])


def _is_hex(value: Any) -> bool:
    text = str(value or "")
    if len(text) != 7 or not text.startswith("#"):
        return False
    return all(ch in "0123456789abcdefABCDEF" for ch in text[1:])


def build_body(project: dict[str, Any], embed_images: bool = False,
               fetcher: Callable | None = None) -> str:
    pieces = project.get("pieces", [])
    if embed_images:
        pieces = [_with_embedded_image(piece, fetcher) for piece in pieces]
    body = "\n".join(
        spec["html"](piece) for piece in pieces
        if (spec := TYPES.get(piece.get("type"))) is not None
    )
    if not body:
        body = '<p class="pz-text">Приложение пока пустое — добавьте блоки в конструкторе.</p>'
    return '<main class="app">' + body + "</main>"


APP_RUNTIME_JS = r"""function appRuntime(){
  var root = APP_ROOT;
  if (!root) return;
  function fmtTime(seconds){
    var m = Math.floor(seconds / 60), s = seconds % 60;
    return (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
  }
  if (!root.__pzBound) {
    root.__pzBound = true;
    root.addEventListener("click", function(event){
      var action = event.target.closest("[data-action]");
      if (action && action.getAttribute("data-action") === "alert") {
        alert(action.getAttribute("data-message") || "");
      }
      var inc = event.target.closest("[data-counter]");
      if (inc) {
        var counterBox = inc.closest(".pz-counter");
        var out = counterBox.querySelector("[data-counter-value]");
        var step = parseFloat(inc.getAttribute("data-counter")) || 0;
        out.textContent = String((parseFloat(out.textContent) || 0) + step);
      }
      var add = event.target.closest("[data-list-add]");
      if (add) {
        var listBox = add.closest(".pz-list");
        var input = listBox.querySelector(".add input");
        var text = input.value.trim();
        if (text) {
          var li = document.createElement("li");
          li.textContent = text;
          listBox.querySelector("ul").appendChild(li);
          input.value = "";
          input.focus();
        }
      }
      var check = event.target.closest("[data-quiz-check]");
      if (check) {
        var quiz = check.closest(".pz-quiz");
        var picked = quiz.querySelector("input[type=radio]:checked");
        var result = quiz.querySelector("[data-quiz-result]");
        if (!picked) {
          result.textContent = "Сначала выберите вариант.";
          result.className = "pz-quiz-result miss";
        } else if (picked.value === quiz.getAttribute("data-answer")) {
          result.textContent = "Верно.";
          result.className = "pz-quiz-result hit";
        } else {
          result.textContent = "Неверно. Попробуйте ещё раз.";
          result.className = "pz-quiz-result miss";
        }
      }
    });
    root.addEventListener("keydown", function(event){
      if (event.key !== "Enter") return;
      var input = event.target.closest(".add input");
      if (!input) return;
      var list = input.closest(".pz-list");
      var button = list.querySelector("[data-list-add]");
      if (button) { button.click(); event.preventDefault(); }
    });
  }
  if (root.__pzTimers) {
    root.__pzTimers.forEach(function(id){ clearInterval(id); });
  }
  root.__pzTimers = [];
  Array.prototype.forEach.call(root.querySelectorAll(".pz-timer"), function(box){
    var out = box.querySelector("[data-timer-value]");
    var total = parseInt(box.getAttribute("data-seconds"), 10) || 60;
    var left = total, id = null;
    function paint(){ out.textContent = fmtTime(Math.max(0, left)); }
    paint();
    Array.prototype.forEach.call(box.querySelectorAll("[data-timer]"), function(button){
      button.addEventListener("click", function(){
        var command = button.getAttribute("data-timer");
        if (command === "start") {
          if (id) return;
          id = setInterval(function(){
            left -= 1;
            if (left <= 0) { left = 0; clearInterval(id); id = null; paint(); return; }
            paint();
          }, 1000);
          root.__pzTimers.push(id);
        } else {
          if (id) { clearInterval(id); id = null; }
          left = total;
          paint();
        }
      });
    });
  });
}"""


def build_html(project: dict[str, Any], embed_images: bool = False,
               fetcher: Callable | None = None) -> str:
    return "\n".join([
        "<!DOCTYPE html>",
        '<html lang="ru">',
        "<head>",
        '<meta charset="utf-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        "<title>" + esc(project.get("name", "Приложение")) + "</title>",
        "<style>",
        app_styles(project.get("theme", "light"), project.get("accent", ACCENT_DEFAULT)),
        "</style>",
        "</head>",
        "<body>",
        build_body(project, embed_images=embed_images, fetcher=fetcher),
        "<script>",
        "var APP_ROOT = document;",
        APP_RUNTIME_JS,
        "appRuntime();",
        "<" + "/script>",
        "</body>",
        "</html>",
    ])


def build_hyd(project: dict[str, Any], embed_images: bool = False,
              fetcher: Callable | None = None) -> str:
    page = build_html(project, embed_images=embed_images, fetcher=fetcher)
    encoded = base64.b64encode(page.encode("utf-8")).decode("ascii")
    safe_name = " ".join(str(project.get("name") or "Приложение").split())
    return "\n".join([
        '# Приложение «' + safe_name + '», собранное в конструкторе Hyrdon',
        "# Запуск: python run.py app.hyd",
        'const PAGE = base64_decode("' + encoded + '")',
        'write_file("app.html", PAGE)',
        'print("Готово: app.html")',
        'print(fmt("Размер: {} символов", len(PAGE)))',
        "",
    ])


def slug(name: str) -> str:
    table = {
        "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
        "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
        "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "c",
        "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e", "ю": "yu",
        "я": "ya",
    }
    text = "".join(table.get(ch, ch) for ch in str(name or "").lower())
    cleaned = "".join(ch if ch.isalnum() else "-" for ch in text)
    while "--" in cleaned:
        cleaned = cleaned.replace("--", "-")
    return cleaned.strip("-") or "hyrdon-app"


# ---------------------------------------------------------------------------
# Сохранение проекта
# ---------------------------------------------------------------------------


def project_to_json(project: dict[str, Any]) -> str:
    return json.dumps(project, ensure_ascii=False, indent=2)


def project_from_json(text: str) -> dict[str, Any]:
    data = json.loads(text)
    if not isinstance(data, dict) or not isinstance(data.get("pieces"), list):
        raise ValueError("Это не файл проекта Hyrdon")
    project = {
        "name": str(data.get("name") or "Моё приложение"),
        "theme": data.get("theme") if data.get("theme") in THEMES else "light",
        "accent": data.get("accent") if _is_hex(data.get("accent")) else ACCENT_DEFAULT,
        "pieces": [],
    }
    for raw in data["pieces"]:
        if not isinstance(raw, dict) or raw.get("type") not in TYPES:
            continue
        piece = make_piece(raw["type"])
        for key, value in raw.items():
            if key in {"id", "type"}:
                continue
            if key in TYPES[raw["type"]]["defaults"]:
                piece[key] = value
        project["pieces"].append(piece)
    return project
