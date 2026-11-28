"""Hyrdon Puzzle — настольный конструктор приложений.

Запуск:  python puzzle/app.py
Проверка: python puzzle/app.py --smoke
"""

from __future__ import annotations

import base64
import json
import os
import sys
import tempfile
import tkinter as tk
import webbrowser
from tkinter import colorchooser, filedialog, messagebox, ttk

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generator as gen  # noqa: E402


APP_TITLE = "Hyrdon — конструктор приложений"
PAD = 10


class PreviewWindow(tk.Toplevel):
    """Окно предпросмотра: собранное приложение настоящими виджетами."""

    def __init__(self, master: "PuzzleApp") -> None:
        super().__init__(master)
        self.app = master
        self.title("Как выглядит приложение — " + master.state.get("name", "Приложение"))
        self.geometry("760x720")
        self.minsize(420, 400)
        self.timers: dict[str, str] = {}
        self.photos: list[tk.PhotoImage] = []
        self._build()

    def _build(self) -> None:
        theme = gen.THEMES.get(self.app.state.get("theme"), gen.THEMES["light"])
        accent = self.app.state.get("accent", gen.ACCENT_DEFAULT)
        self.configure(bg=theme["bg"])
        self.canvas = tk.Canvas(self, bg=theme["bg"], highlightthickness=0)
        scroll = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=theme["bg"])
        self.window_id = self.canvas.create_window((0, 0), window=self.body, anchor="n")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.window_id, width=e.width))
        self.canvas.bind_all("<MouseWheel>", self._on_wheel)
        self.render()

    def _on_wheel(self, event: tk.Event) -> None:
        try:
            self.canvas.yview_scroll(int(-event.delta / 120), "units")
        except tk.TclError:
            pass

    def render(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()
        for timer_id in self.timers.values():
            self.after_cancel(timer_id)
        self.timers.clear()
        theme = gen.THEMES.get(self.app.state.get("theme"), gen.THEMES["light"])
        accent = self.app.state.get("accent", gen.ACCENT_DEFAULT)
        colors = {"bg": theme["bg"], "card": theme["card"], "ink": theme["ink"],
                  "muted": theme["muted"], "line": theme["line"], "accent": accent}
        wrapper = tk.Frame(self.body, bg=colors["bg"], padx=28, pady=28)
        wrapper.pack(fill="both", expand=True)
        pieces = self.app.state.get("pieces", [])
        if not pieces:
            tk.Label(wrapper, text="Приложение пока пустое — добавьте блоки в конструкторе.",
                     bg=colors["bg"], fg=colors["muted"], font=("Segoe UI", 11)).pack(anchor="w")
            return
        for piece in pieces:
            renderer = getattr(self, "draw_" + piece["type"], None)
            if renderer:
                renderer(wrapper, piece, colors)

    # --- рисование блоков -------------------------------------------------

    def draw_heading(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        size = {"1": 30, "2": 22, "3": 17}.get(str(piece.get("level")), 30)
        tk.Label(parent, text=piece.get("text", ""), bg=c["bg"], fg=c["ink"],
                 font=("Georgia", size, "bold"), justify="left",
                 wraplength=640).pack(anchor="w", pady=(0, 12))

    def draw_text(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        tk.Label(parent, text=piece.get("content", ""), bg=c["bg"], fg=c["ink"],
                 font=("Segoe UI", 11), justify="left", wraplength=640).pack(anchor="w", pady=(0, 10))

    def draw_quote(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        box = tk.Frame(parent, bg=c["bg"])
        box.pack(fill="x", pady=(0, 12))
        tk.Frame(box, bg=c["accent"], width=3).pack(side="left", fill="y")
        inner = tk.Frame(box, bg=c["bg"], padx=14)
        inner.pack(side="left", fill="x", expand=True)
        tk.Label(inner, text=piece.get("text", ""), bg=c["bg"], fg=c["ink"],
                 font=("Georgia", 13, "italic"), justify="left",
                 wraplength=600).pack(anchor="w")
        if piece.get("author"):
            tk.Label(inner, text="— " + str(piece["author"]), bg=c["bg"], fg=c["muted"],
                     font=("Segoe UI", 9)).pack(anchor="w", pady=(4, 0))

    def draw_image(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        url = str(piece.get("src") or "").strip()
        photo = self._load_photo(url)
        frame = tk.Frame(parent, bg=c["card"], highlightbackground=c["line"],
                         highlightthickness=1, padx=16, pady=16)
        frame.pack(fill="x", pady=(0, 12))
        if photo is not None:
            tk.Label(frame, image=photo, bg=c["card"]).pack(anchor="w")
        else:
            if url.startswith("data:"):
                text = "Картинка встроена в проект"
            elif url:
                text = "Картинка по ссылке:\n" + url
            else:
                text = "Место для картинки\n" + str(piece.get("alt") or "Иллюстрация")
            tk.Label(frame, text=text, bg=c["card"], fg=c["muted"], justify="left",
                     font=("Segoe UI", 10), wraplength=580).pack(anchor="w")
        if piece.get("caption"):
            tk.Label(parent, text=str(piece["caption"]), bg=c["bg"], fg=c["muted"],
                     font=("Segoe UI", 9)).pack(anchor="w", pady=(0, 10))

    def _load_photo(self, url: str) -> tk.PhotoImage | None:
        """Показывает PNG/GIF: из data-URI или локального файла."""
        path = None
        try:
            if url.startswith("data:") and ";base64," in url:
                payload = url.split(";base64,", 1)[1]
                data = base64.b64decode(payload, validate=False)
                handle = tempfile.NamedTemporaryFile(delete=False, suffix=".png")
                handle.write(data)
                handle.close()
                path = handle.name
            elif url and os.path.exists(url):
                path = url
            if not path:
                return None
            photo = tk.PhotoImage(file=path)
        except Exception:  # noqa: BLE001 — битая ссылка не должна ломать окно
            return None
        self.photos.append(photo)
        return photo

    def draw_card(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        frame = tk.Frame(parent, bg=c["card"], highlightbackground=c["line"],
                         highlightthickness=1, padx=18, pady=14)
        frame.pack(fill="x", pady=(0, 14))
        tk.Label(frame, text=piece.get("title", ""), bg=c["card"], fg=c["ink"],
                 font=("Georgia", 14, "bold"), anchor="w", justify="left").pack(anchor="w")
        tk.Label(frame, text=piece.get("text", ""), bg=c["card"], fg=c["muted"],
                 font=("Segoe UI", 10), anchor="w", justify="left",
                 wraplength=580).pack(anchor="w", pady=(6, 0))

    def draw_divider(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        tk.Frame(parent, bg=c["line"], height=1).pack(fill="x", pady=8)

    def draw_button(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        label = str(piece.get("label") or "Кнопка")
        if piece.get("action") == "link":
            target = str(piece.get("href") or "")
            action = lambda: webbrowser.open(target) if target else None
        else:
            message = str(piece.get("message") or "")
            action = lambda: messagebox.showinfo("Сообщение", message, parent=self)
        tk.Button(parent, text=label, command=action, bg=c["accent"], fg="#ffffff",
                  activebackground=c["accent"], activeforeground="#ffffff",
                  relief="flat", bd=0, padx=18, pady=9, cursor="hand2",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(0, 12))

    def draw_download(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        url = str(piece.get("src") or "").strip()
        label = str(piece.get("label") or "Скачать файл")
        ready = url.lower().startswith(("http://", "https://"))
        frame = tk.Frame(parent, bg=c["bg"])
        frame.pack(fill="x", pady=(0, 12))
        hint = tk.Label(frame, text="Файл скачается в папку «Загрузки».",
                        bg=c["bg"], fg=c["muted"], font=("Segoe UI", 9))
        if ready:
            filename = str(piece.get("filename") or "")
            tk.Button(frame, text=label,
                      command=lambda: self._save_download(url, filename, hint),
                      bg=c["accent"], fg="#ffffff", activebackground=c["accent"],
                      activeforeground="#ffffff", relief="flat", bd=0, padx=18, pady=9,
                      cursor="hand2", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        else:
            tk.Label(frame, text=label, bg=c["line"], fg=c["muted"], padx=18, pady=9,
                     font=("Segoe UI", 10, "bold")).pack(anchor="w")
            hint.configure(text="Укажите ссылку на файл в настройках блока.")
        hint.pack(anchor="w", pady=(6, 0))
        if piece.get("note"):
            tk.Label(frame, text=str(piece["note"]), bg=c["bg"], fg=c["muted"],
                     font=("Segoe UI", 9)).pack(anchor="w", pady=(2, 0))

    def _save_download(self, url: str, filename: str, hint: tk.Label) -> None:
        folder = os.path.join(os.path.expanduser("~"), "Downloads")
        try:
            os.makedirs(folder, exist_ok=True)
        except OSError as error:
            hint.configure(text="Не удалось открыть папку загрузок: " + str(error))
            return
        name = os.path.basename(str(filename).replace("\\", "/"))
        if not name:
            name = os.path.basename(url.split("?")[0].rstrip("/")) or "файл.bin"
        target = os.path.join(folder, name)
        counter = 1
        while os.path.exists(target):
            base, ext = os.path.splitext(name)
            target = os.path.join(folder, "{0} ({1}){2}".format(base, counter, ext))
            counter += 1
        hint.configure(text="Скачиваю…")
        self.update_idletasks()
        try:
            size = gen.download(url, target)
        except Exception as error:  # noqa: BLE001 — сеть может отказать по-разному
            hint.configure(text="Не скачалось: " + str(error))
            return
        hint.configure(text="Скачано: {0} ({1:.0f} КБ)".format(target, size / 1024))
        messagebox.showinfo("Готово", "Файл сохранён:\n" + target, parent=self)

    def draw_input(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        tk.Label(parent, text=piece.get("label", ""), bg=c["bg"], fg=c["muted"],
                 font=("Segoe UI", 9)).pack(anchor="w")
        entry = tk.Entry(parent, bg=c["card"], fg=c["ink"], insertbackground=c["ink"],
                         relief="flat", highlightbackground=c["line"], highlightthickness=1)
        entry.pack(fill="x", pady=(4, 12), ipady=6)

    def draw_list(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        box = tk.Frame(parent, bg=c["bg"])
        box.pack(fill="x", pady=(0, 12))
        tk.Label(box, text=piece.get("title", ""), bg=c["bg"], fg=c["ink"],
                 font=("Georgia", 13, "bold")).pack(anchor="w")
        holder = tk.Frame(box, bg=c["bg"])
        holder.pack(fill="x", pady=(6, 0))

        def add_item(text: str, row: int) -> None:
            tk.Label(holder, text="• " + text, bg=c["bg"], fg=c["ink"],
                     font=("Segoe UI", 10), anchor="w").grid(row=row, column=0, sticky="w")

        for index, item in enumerate(gen.as_lines(piece.get("items"))):
            add_item(item, index)
        if piece.get("addable"):
            adder = tk.Frame(box, bg=c["bg"])
            adder.pack(fill="x", pady=(8, 0))
            entry = tk.Entry(adder, bg=c["card"], fg=c["ink"], relief="flat",
                             highlightbackground=c["line"], highlightthickness=1)
            entry.pack(side="left", fill="x", expand=True, ipady=5)
            counter = {"n": len(gen.as_lines(piece.get("items")))}
            button = tk.Button(adder, text="Добавить", bg=c["accent"], fg="#ffffff",
                               relief="flat", bd=0, padx=12, pady=4, cursor="hand2",
                               font=("Segoe UI", 9),
                               command=lambda: (add_item(entry.get().strip(), counter["n"]),
                                                counter.update(n=counter["n"] + 1),
                                                entry.delete(0, "end"))
                               if entry.get().strip() else None)
            button.pack(side="left", padx=(6, 0))

    def draw_counter(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        box = tk.Frame(parent, bg=c["card"], highlightbackground=c["line"], highlightthickness=1)
        box.pack(fill="x", pady=(0, 12))
        tk.Label(box, text=piece.get("label", ""), bg=c["card"], fg=c["ink"],
                 font=("Segoe UI", 11)).pack(side="left", padx=16, pady=12)
        step = gen._number(piece.get("step"), 1)
        start = gen._number(piece.get("start"), 0)
        value = tk.StringVar(value=gen._fmt_number(start))
        controls = tk.Frame(box, bg=c["card"])
        controls.pack(side="right", padx=14)
        out = tk.Label(controls, textvariable=value, bg=c["card"], fg=c["ink"],
                       font=("Segoe UI", 15, "bold"), width=4)
        out.pack(side="left")
        tk.Button(controls, text="−", width=2, relief="flat", bd=0, cursor="hand2",
                  bg=c["card"], fg=c["ink"],
                  command=lambda: value.set(gen._fmt_number(gen._number(value.get(), 0) - step))
                  ).pack(side="left", padx=(0, 4))
        tk.Button(controls, text="+", width=2, relief="flat", bd=0, cursor="hand2",
                  bg=c["card"], fg=c["ink"],
                  command=lambda: value.set(gen._fmt_number(gen._number(value.get(), 0) + step))
                  ).pack(side="left")

    def draw_timer(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        total = int(max(1, gen._number(piece.get("seconds"), 60)))
        state = {"left": total, "id": None}
        box = tk.Frame(parent, bg=c["card"], highlightbackground=c["line"], highlightthickness=1)
        box.pack(fill="x", pady=(0, 12))
        tk.Label(box, text=piece.get("label", ""), bg=c["card"], fg=c["ink"],
                 font=("Segoe UI", 11)).pack(side="left", padx=16, pady=12)
        out = tk.Label(box, text=_clock(total), bg=c["card"], fg=c["ink"],
                       font=("Consolas", 14, "bold"))
        out.pack(side="right", padx=(0, 10))
        controls = tk.Frame(box, bg=c["card"])
        controls.pack(side="right")

        def tick() -> None:
            state["left"] -= 1
            if state["left"] <= 0:
                state["left"] = 0
                if state["id"]:
                    self.after_cancel(state["id"])
                    self.timers.pop(str(id(state)), None)
                    state["id"] = None
            out.configure(text=_clock(state["left"]))
            if state["left"] > 0 and state["id"]:
                state["id"] = self.after(1000, tick)
                self.timers[str(id(state))] = state["id"]

        def start() -> None:
            if state["id"]:
                return
            state["id"] = self.after(1000, tick)
            self.timers[str(id(state))] = state["id"]

        def reset() -> None:
            if state["id"]:
                self.after_cancel(state["id"])
                state["id"] = None
                self.timers.pop(str(id(state)), None)
            state["left"] = total
            out.configure(text=_clock(total))

        tk.Button(controls, text="Старт", bg=c["accent"], fg="#ffffff", relief="flat",
                  bd=0, padx=12, pady=4, cursor="hand2", command=start).pack(side="left")
        tk.Button(controls, text="Сброс", bg=c["bg"], fg=c["ink"], relief="flat",
                  bd=0, padx=12, pady=4, cursor="hand2", command=reset).pack(side="left", padx=(6, 0))

    def draw_progress(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        value = int(max(0, min(100, gen._number(piece.get("value"), 0))))
        box = tk.Frame(parent, bg=c["bg"])
        box.pack(fill="x", pady=(0, 12))
        tk.Label(box, text=piece.get("label", ""), bg=c["bg"], fg=c["ink"],
                 font=("Segoe UI", 10)).pack(anchor="w")
        bar = tk.Canvas(box, height=10, bg=c["line"], highlightthickness=0)
        bar.pack(fill="x", pady=(6, 4))

        def paint(event: tk.Event | None = None) -> None:
            bar.delete("all")
            width = max(1, bar.winfo_width())
            bar.create_rectangle(0, 0, width * value / 100, 10, fill=c["accent"], outline="")

        bar.bind("<Configure>", paint)
        tk.Label(box, text="{0}%".format(value), bg=c["bg"], fg=c["muted"],
                 font=("Segoe UI", 8)).pack(anchor="w")

    def draw_quiz(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        options = gen.as_lines(piece.get("options")) or ["Первый вариант", "Второй вариант"]
        correct = int(max(1, min(len(options), int(gen._number(piece.get("correct"), 1))))) - 1
        box = tk.Frame(parent, bg=c["card"], highlightbackground=c["line"], highlightthickness=1)
        box.pack(fill="x", pady=(0, 12))
        inner = tk.Frame(box, bg=c["card"], padx=16, pady=12)
        inner.pack(fill="x")
        tk.Label(inner, text=piece.get("question", ""), bg=c["card"], fg=c["ink"],
                 font=("Segoe UI", 11, "bold"), justify="left",
                 wraplength=580).pack(anchor="w", pady=(0, 8))
        choice = tk.IntVar(value=-1)
        for index, option in enumerate(options):
            tk.Radiobutton(inner, text=option, variable=choice, value=index, bg=c["card"],
                           fg=c["ink"], activebackground=c["card"], selectcolor=c["card"],
                           font=("Segoe UI", 10), anchor="w").pack(anchor="w")
        result = tk.Label(inner, text="", bg=c["card"], fg=c["muted"], font=("Segoe UI", 9))
        result.pack(anchor="w", pady=(6, 0))

        def check() -> None:
            if choice.get() < 0:
                result.configure(text="Сначала выберите вариант.", fg="#b0472f")
            elif choice.get() == correct:
                result.configure(text="Верно.", fg="#1e7a52")
            else:
                result.configure(text="Неверно. Попробуйте ещё раз.", fg="#b0472f")

        tk.Button(inner, text="Проверить", bg=c["accent"], fg="#ffffff", relief="flat",
                  bd=0, padx=14, pady=5, cursor="hand2", command=check).pack(anchor="w", pady=(8, 0))

    def draw_tasks(self, parent: tk.Misc, piece: dict, c: dict) -> None:
        box = tk.Frame(parent, bg=c["bg"])
        box.pack(fill="x", pady=(0, 12))
        tk.Label(box, text=piece.get("title", ""), bg=c["bg"], fg=c["ink"],
                 font=("Georgia", 13, "bold")).pack(anchor="w")
        for item in gen.as_lines(piece.get("items")):
            var = tk.BooleanVar(value=False)
            tk.Checkbutton(box, text=item, variable=var, bg=c["bg"], fg=c["ink"],
                           activebackground=c["bg"], selectcolor=c["bg"],
                           font=("Segoe UI", 10), anchor="w").pack(anchor="w")


def _clock(seconds: int) -> str:
    minutes, rest = divmod(max(0, int(seconds)), 60)
    return "{0:02d}:{1:02d}".format(minutes, rest)


class PuzzleApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title(APP_TITLE)
        self.geometry("1420x900")
        self.minsize(1200, 780)
        self.state = gen.new_project()
        self.current_index: int | None = None
        self.selected_type: str | None = None
        self.project_path: str | None = None
        self.preview: PreviewWindow | None = None
        self.field_widgets: dict[str, tuple[str, tk.Variable | tk.Text]] = {}

        self._build_toolbar()
        self._build_body()
        self._build_status()
        self.refresh_all(select=0)

    # --- каркас ------------------------------------------------------------

    def _build_toolbar(self) -> None:
        top = tk.Frame(self, padx=PAD, pady=4)
        top.pack(side="top", fill="x")
        tk.Label(top, text="Hyrdon", font=("Georgia", 16, "bold")).pack(side="left")
        tk.Label(top, text="конструктор приложений", fg="#5f6f74").pack(side="left", padx=(8, 0))
        tk.Label(top, text="Название:", fg="#5f6f74").pack(side="left", padx=(18, 4))
        self.name_var = tk.StringVar(value=self.state["name"])
        name_entry = tk.Entry(top, textvariable=self.name_var, width=30)
        name_entry.pack(side="left")
        name_entry.bind("<FocusOut>", lambda e: self._commit_name())
        name_entry.bind("<Return>", lambda e: self._commit_name())
        tk.Button(top, text="Посмотреть", relief="flat", bg="#157a6e", fg="#ffffff",
                  padx=16, pady=5, cursor="hand2", font=("Segoe UI", 10, "bold"),
                  command=self.show_preview).pack(side="right")

        row = tk.Frame(self, padx=PAD, pady=4)
        row.pack(side="top", fill="x")
        tk.Label(row, text="Шаблон:", fg="#5f6f74").pack(side="left")
        self.template_var = tk.StringVar(value="")
        template_box = ttk.Combobox(row, textvariable=self.template_var, width=12, state="readonly",
                                    values=[spec["title"] for spec in gen.TEMPLATES.values()])
        template_box.pack(side="left", padx=(4, 12))
        template_box.bind("<<ComboboxSelected>>", self._apply_template)

        tk.Label(row, text="Тема:", fg="#5f6f74").pack(side="left")
        self.theme_var = tk.StringVar(value=gen.THEMES[self.state["theme"]]["title"])
        theme_box = ttk.Combobox(row, textvariable=self.theme_var, width=10, state="readonly",
                                 values=[theme["title"] for theme in gen.THEMES.values()])
        theme_box.pack(side="left", padx=(4, 12))
        theme_box.bind("<<ComboboxSelected>>", self._apply_theme)

        self.accent_button = tk.Button(row, text="Цвет", width=9, relief="flat", cursor="hand2",
                                       command=self._pick_accent)
        self.accent_button.pack(side="left")
        self._paint_accent_button()

        tk.Button(row, text="Сохранить в Hyrdon", relief="flat", padx=10, pady=3,
                  cursor="hand2", command=lambda: self.export("hyd")).pack(side="right", padx=(6, 0))
        tk.Button(row, text="Сохранить в HTML", relief="flat", padx=10, pady=3,
                  cursor="hand2", command=lambda: self.export("html")).pack(side="right", padx=(6, 0))
        tk.Button(row, text="Открыть проект", relief="flat", padx=10, pady=3,
                  cursor="hand2", command=self.open_project).pack(side="right", padx=(6, 0))
        tk.Button(row, text="Сохранить проект", relief="flat", padx=10, pady=3,
                  cursor="hand2", command=self.save_project).pack(side="right", padx=(6, 0))

        steps = tk.Label(
            self,
            text="Порядок работы:  1. выберите блок слева   →   2. «Добавить блок»   →   "
                 "3. настройте справа и нажмите «Применить»   →   4. «Посмотреть»",
            bg="#eef2f1", fg="#33474c", anchor="w", padx=10, pady=5,
        )
        steps.pack(side="top", fill="x", padx=PAD)

    def _build_body(self) -> None:
        body = tk.Frame(self, padx=PAD)
        body.pack(fill="both", expand=True, pady=(0, PAD))
        body.columnconfigure(0, minsize=340, weight=0)
        body.columnconfigure(1, weight=1)
        body.columnconfigure(2, minsize=392, weight=0)
        body.rowconfigure(0, weight=1)

        left = tk.LabelFrame(body, text="Блоки", padx=8, pady=8)
        left.grid(row=0, column=0, sticky="nsew")
        tk.Label(left, text="Выберите блок — справа появится описание.\nДвойной щелчок сразу добавит его в приложение.",
                 fg="#5f6f74", justify="left", anchor="w").pack(fill="x", pady=(0, 6))
        tk.Button(left, text="Добавить блок", command=self.add_selected_type,
                  relief="flat", bg="#157a6e", fg="#ffffff", pady=6, cursor="hand2",
                  font=("Segoe UI", 10, "bold")).pack(
            side="bottom", fill="x", pady=(8, 0))
        palette_area = tk.Frame(left)
        palette_area.pack(side="top", fill="both", expand=True)
        self.palette_tree = ttk.Treeview(palette_area, show="tree headings", columns=("about",),
                                         height=16, selectmode="browse")
        self.palette_tree.heading("#0", text="Блок")
        self.palette_tree.heading("about", text="Что делает")
        self.palette_tree.column("#0", width=132, stretch=False)
        self.palette_tree.column("about", width=178, stretch=True)
        palette_scroll = ttk.Scrollbar(palette_area, orient="vertical", command=self.palette_tree.yview)
        self.palette_tree.configure(yscrollcommand=palette_scroll.set)
        palette_scroll.pack(side="right", fill="y")
        self.palette_tree.pack(side="left", fill="both", expand=True)
        self.palette_tree.bind("<<TreeviewSelect>>", self._on_palette_select)
        self.palette_tree.bind("<Double-1>", lambda e: self.add_selected_type())

        center = tk.LabelFrame(body, text="Ваше приложение", padx=8, pady=8)
        center.grid(row=0, column=1, sticky="nsew", padx=PAD)
        tools = tk.Frame(center)
        tools.pack(side="bottom", fill="x", pady=(8, 0))
        for label, command in (("↑ Выше", lambda: self.move_piece(-1)),
                               ("↓ Ниже", lambda: self.move_piece(1)),
                               ("Копировать", self.duplicate_piece),
                               ("Удалить", self.delete_piece),
                               ("Очистить", self.clear_pieces)):
            tk.Button(tools, text=label, command=command, relief="flat", padx=8, pady=3,
                      cursor="hand2").pack(side="left", padx=(0, 6))
        tk.Label(center, text="Блоки идут сверху вниз — так они появятся в приложении.",
                 fg="#5f6f74").pack(side="bottom", anchor="w", pady=(6, 0))

        tree_area = tk.Frame(center)
        tree_area.pack(side="top", fill="both", expand=True)
        self.pieces_tree = ttk.Treeview(tree_area, columns=("no", "kind", "content"), show="headings",
                                        selectmode="browse")
        self.pieces_tree.heading("no", text="№")
        self.pieces_tree.heading("kind", text="Блок")
        self.pieces_tree.heading("content", text="Что будет на экране")
        self.pieces_tree.column("no", width=34, anchor="center", stretch=False)
        self.pieces_tree.column("kind", width=98, anchor="w", stretch=False)
        self.pieces_tree.column("content", width=240, anchor="w", stretch=True)
        pieces_scroll = ttk.Scrollbar(tree_area, orient="vertical", command=self.pieces_tree.yview)
        self.pieces_tree.configure(yscrollcommand=pieces_scroll.set)
        pieces_scroll.pack(side="right", fill="y")
        self.pieces_tree.pack(side="left", fill="both", expand=True)
        self.pieces_tree.bind("<<TreeviewSelect>>", self._on_piece_select)

        right = tk.Frame(body)
        right.grid(row=0, column=2, sticky="nsew")
        right.columnconfigure(0, weight=1)
        right.rowconfigure(0, weight=1)

        desc_box = tk.LabelFrame(right, text="Что это и как настроить", padx=8, pady=8)
        desc_box.grid(row=0, column=0, sticky="nsew")
        self.desc_text = tk.Text(desc_box, width=40, height=12, wrap="word", relief="flat",
                                 bg="#f7f9f8", padx=8, pady=6, font=("Segoe UI", 9))
        self.desc_text.pack(fill="both", expand=True)
        self.desc_text.configure(state="disabled")

        props_box = tk.LabelFrame(right, text="Настройки блока", padx=8, pady=8)
        props_box.grid(row=1, column=0, sticky="nsew", pady=(PAD, 0))
        tk.Button(props_box, text="Применить изменения", command=self.apply_properties,
                  relief="flat", bg="#157a6e", fg="#ffffff", pady=6, cursor="hand2",
                  font=("Segoe UI", 10, "bold")).pack(
            side="bottom", fill="x", pady=(8, 0))
        area = tk.Frame(props_box)
        area.pack(side="top", fill="both", expand=True)
        self.props_canvas = tk.Canvas(area, width=360, height=210, highlightthickness=0)
        props_scroll = ttk.Scrollbar(area, orient="vertical", command=self.props_canvas.yview)
        self.props_canvas.configure(yscrollcommand=props_scroll.set)
        props_scroll.pack(side="right", fill="y")
        self.props_canvas.pack(side="left", fill="both", expand=True)
        self.props_frame = tk.Frame(self.props_canvas)
        self.props_canvas.create_window((0, 0), window=self.props_frame, anchor="nw")
        self.props_frame.bind("<Configure>", lambda e: self.props_canvas.configure(
            scrollregion=self.props_canvas.bbox("all")))

    def _build_status(self) -> None:
        bar = tk.Frame(self, padx=PAD, pady=6, bg="#eef2f1")
        bar.pack(side="bottom", fill="x")
        self.status_label = tk.Label(bar, text="Готово", bg="#eef2f1", fg="#33474c")
        self.status_label.pack(side="left")
        self.count_label = tk.Label(bar, text="Блоков: 0", bg="#eef2f1", fg="#33474c")
        self.count_label.pack(side="right")

    # --- данные ------------------------------------------------------------

    def _commit_name(self) -> None:
        name = self.name_var.get().strip() or "Моё приложение"
        if name != self.state["name"]:
            self.state["name"] = name
            if self.preview and self.preview.winfo_exists():
                self.preview.title("Как выглядит приложение — " + name)
            self._status("Название изменено")

    def _paint_accent_button(self) -> None:
        accent = self.state.get("accent", gen.ACCENT_DEFAULT)
        ink = "#ffffff" if _luminance(accent) < 0.55 else "#17242b"
        self.accent_button.configure(bg=accent, activebackground=accent, fg=ink,
                                     text=accent.upper())

    def _pick_accent(self) -> None:
        chosen = colorchooser.askcolor(color=self.state.get("accent"), title="Цвет акцента")
        if chosen and chosen[1]:
            self.state["accent"] = chosen[1].upper()
            self._paint_accent_button()
            self._refresh_preview()
            self._status("Цвет акцента обновлён")

    def _apply_theme(self, _event: tk.Event | None = None) -> None:
        for key, theme in gen.THEMES.items():
            if theme["title"] == self.theme_var.get():
                self.state["theme"] = key
                break
        self._refresh_preview()
        self._status("Тема: " + self.theme_var.get())

    def _apply_template(self, _event: tk.Event | None = None) -> None:
        title = self.template_var.get()
        for spec in gen.TEMPLATES.values():
            if spec["title"] == title:
                if not messagebox.askyesno("Шаблон", "Заменить текущую сборку шаблоном «{0}»?".format(title)):
                    return
                project = spec["build"]()
                project["name"] = self.state["name"]
                self.state = project
                self.name_var.set(project["name"])
                self.theme_var.set(gen.THEMES[project["theme"]]["title"])
                self._paint_accent_button()
                self.refresh_all(select=0)
                self._refresh_preview()
                self._status("Загружен шаблон «{0}»".format(title))
                return

    def _status(self, message: str) -> None:
        self.status_label.configure(text=message)

    # --- палитра и сборка --------------------------------------------------

    def _fill_palette(self) -> None:
        self.palette_tree.delete(*self.palette_tree.get_children())
        for key, spec in gen.TYPES.items():
            self.palette_tree.insert(
                "", "end", iid=key,
                text=spec["name"],
                values=(gen.purpose(key),),
            )
        first = next(iter(gen.TYPES))
        self.palette_tree.selection_set(first)
        self._on_palette_select()

    def _on_palette_select(self, _event: tk.Event | None = None) -> None:
        selection = self.palette_tree.selection()
        if not selection or selection[0] not in gen.TYPES:
            return
        self.selected_type = selection[0]
        self._show_description(gen.describe(self.selected_type))

    def _show_description(self, info: dict[str, str]) -> None:
        text = (
            info["title"] + "\n\n"
            "Что это:\n" + info["what"] + "\n\n"
            "Как настроить:\n" + info["how"] + "\n\n"
            "Настройки:\n" + info["settings"] + "\n\n"
            "Пример:\n" + info["example"]
        )
        self.desc_text.configure(state="normal")
        self.desc_text.delete("1.0", "end")
        self.desc_text.insert("1.0", text)
        self.desc_text.configure(state="disabled")

    def add_selected_type(self) -> None:
        if not self.selected_type:
            return
        piece = gen.make_piece(self.selected_type)
        self.state["pieces"].append(piece)
        self.refresh_all(select=len(self.state["pieces"]) - 1)
        self._refresh_preview()
        self._status("Добавлен блок «{0}»".format(gen.TYPES[piece["type"]]["name"]))

    def _fill_pieces(self, select: int | None = None) -> None:
        self.pieces_tree.delete(*self.pieces_tree.get_children())
        for index, piece in enumerate(self.state["pieces"]):
            spec = gen.TYPES.get(piece["type"])
            kind = spec["name"] if spec else piece["type"]
            self.pieces_tree.insert("", "end", iid=str(index),
                                    values=(index + 1, kind, gen.summary(piece)))
        if select is not None and 0 <= select < len(self.state["pieces"]):
            iid = str(select)
            self.pieces_tree.selection_set(iid)
            self.pieces_tree.see(iid)
            self.current_index = select
        elif self.state["pieces"]:
            self.current_index = 0
            self.pieces_tree.selection_set("0")
        else:
            self.current_index = None
        self._render_properties()
        self.count_label.configure(text="Блоков: {0}".format(len(self.state["pieces"])))

    def _on_piece_select(self, _event: tk.Event | None = None) -> None:
        selection = self.pieces_tree.selection()
        if not selection:
            return
        index = int(selection[0])
        if index == self.current_index:
            return
        self.current_index = index
        self._render_properties()

    def move_piece(self, delta: int) -> None:
        index = self.current_index
        if index is None:
            return
        target = index + delta
        if not (0 <= target < len(self.state["pieces"])):
            return
        pieces = self.state["pieces"]
        pieces[index], pieces[target] = pieces[target], pieces[index]
        self.refresh_all(select=target)
        self._refresh_preview()
        self._status("Порядок изменён")

    def duplicate_piece(self) -> None:
        if self.current_index is None:
            return
        clone = json.loads(json.dumps(self.state["pieces"][self.current_index]))
        clone["id"] = gen.new_id()
        self.state["pieces"].insert(self.current_index + 1, clone)
        self.refresh_all(select=self.current_index + 1)
        self._refresh_preview()
        self._status("Блок скопирован")

    def delete_piece(self) -> None:
        if self.current_index is None:
            return
        removed = self.state["pieces"].pop(self.current_index)
        self.refresh_all(select=min(self.current_index, len(self.state["pieces"]) - 1))
        self._refresh_preview()
        self._status("Удалён блок «{0}»".format(gen.TYPES[removed["type"]]["name"]))

    def clear_pieces(self) -> None:
        if not self.state["pieces"]:
            return
        if not messagebox.askyesno("Очистить", "Убрать все блоки из приложения?", parent=self):
            return
        self.state["pieces"] = []
        self.refresh_all(select=None)
        self._refresh_preview()
        self._status("Приложение очищено")

    # --- свойства ----------------------------------------------------------

    def _render_properties(self) -> None:
        for child in self.props_frame.winfo_children():
            child.destroy()
        self.field_widgets.clear()
        if self.current_index is None:
            tk.Label(self.props_frame, text="Выберите блок в приложении, чтобы изменить его настройки.",
                     fg="#5f6f74", wraplength=300, justify="left").pack(anchor="w", padx=4, pady=8)
            return
        piece = self.state["pieces"][self.current_index]
        spec = gen.TYPES[piece["type"]]
        tk.Label(self.props_frame, text=spec["name"], font=("Segoe UI", 11, "bold")).pack(
            anchor="w", padx=4, pady=(2, 6))
        fields = gen.fields_for(piece)
        if not fields:
            tk.Label(self.props_frame, text="У этого блока нет настроек.", fg="#5f6f74").pack(
                anchor="w", padx=4, pady=6)
        for field in fields:
            box = tk.Frame(self.props_frame)
            box.pack(fill="x", padx=4, pady=(0, 8))
            tk.Label(box, text=field["label"], anchor="w").pack(fill="x")
            if field.get("hint"):
                tk.Label(box, text=field["hint"], fg="#5f6f74", font=("Segoe UI", 8),
                         anchor="w", wraplength=310, justify="left").pack(fill="x")
            kind = field["kind"]
            value = piece.get(field["key"])
            if kind == "select":
                var = tk.StringVar(value=str(value or ""))
                ttk.Combobox(box, textvariable=var, state="readonly",
                             values=[label for _, label in field["options"]]).pack(fill="x", pady=(2, 0))
                self.field_widgets[field["key"]] = ("select", var)
            elif kind == "bool":
                var = tk.BooleanVar(value=bool(value))
                tk.Checkbutton(box, variable=var).pack(anchor="w")
                self.field_widgets[field["key"]] = ("bool", var)
            elif kind in {"area", "lines"}:
                text = tk.Text(box, height=4 if kind == "area" else 4, wrap="word", relief="flat",
                               highlightbackground="#c9d6d2", highlightthickness=1)
                content = value if isinstance(value, str) else "\n".join(gen.as_lines(value))
                text.insert("1.0", str(content))
                text.pack(fill="x", pady=(2, 0))
                self.field_widgets[field["key"]] = ("text", text)
            else:
                var = tk.StringVar(value=gen._fmt_number(value) if kind == "num" else str(value or ""))
                tk.Entry(box, textvariable=var).pack(fill="x", pady=(2, 0))
                self.field_widgets[field["key"]] = ("entry", var)

        if piece["type"] == "image":
            tk.Button(self.props_frame, text="Скачать картинку по ссылке",
                      command=self.download_image).pack(fill="x", padx=4, pady=(4, 2))
            tk.Label(self.props_frame,
                     text="Ссылка http:// или https:// — картинка скачается и сохранится "
                          "внутри проекта, поэтому приложение откроется и без интернета.",
                     fg="#5f6f74", font=("Segoe UI", 8), wraplength=310,
                     justify="left").pack(fill="x", padx=4)

    def download_image(self) -> None:
        if self.current_index is None:
            return
        piece = self.state["pieces"][self.current_index]
        if piece["type"] != "image":
            return
        self.apply_properties()
        url = str(piece.get("src") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            messagebox.showwarning(
                "Адрес картинки",
                "Сначала впишите в поле «Адрес картинки» ссылку на файл: она начинается "
                "с http:// или https://",
                parent=self,
            )
            return
        try:
            piece["src"] = gen.data_uri(url)
        except Exception as error:  # noqa: BLE001 — сеть может отказать по-разному
            messagebox.showerror("Картинка не скачалась", str(error), parent=self)
            return
        self._fill_pieces(select=self.current_index)
        self._refresh_preview()
        self._status("Картинка скачана и встроена в проект")

    def apply_properties(self) -> None:
        if self.current_index is None:
            return
        piece = self.state["pieces"][self.current_index]
        for field in gen.fields_for(piece):
            key = field["key"]
            if key not in self.field_widgets:
                continue
            kind, widget = self.field_widgets[key]
            if kind == "text":
                raw = widget.get("1.0", "end").strip("\n")
                piece[key] = gen.as_lines(raw) if field["kind"] == "lines" else raw
            elif kind == "bool":
                piece[key] = bool(widget.get())
            elif kind == "num":
                piece[key] = _clean_number(widget.get())
            elif kind == "select":
                label = widget.get()
                mapping = {text: code for code, text in field["options"]}
                piece[key] = mapping.get(label, label)
            else:
                piece[key] = widget.get()
        self._fill_pieces(select=self.current_index)
        self._refresh_preview()
        self._status("Изменения применены")

    # --- обновление --------------------------------------------------------

    def refresh_all(self, select: int | None = None) -> None:
        self._fill_palette()
        self._fill_pieces(select=select)

    def _refresh_preview(self) -> None:
        if self.preview and self.preview.winfo_exists():
            self.preview.title("Как выглядит приложение — " + self.state.get("name", "Приложение"))
            self.preview.render()

    def show_preview(self) -> None:
        if self.preview and self.preview.winfo_exists():
            self.preview.render()
            self.preview.lift()
            self.preview.focus_force()
            return
        self.preview = PreviewWindow(self)
        self._status("Открыто окно «Как выглядит приложение»")

    # --- файлы -------------------------------------------------------------

    def save_project(self) -> None:
        path = filedialog.asksaveasfilename(
            parent=self, title="Сохранить проект",
            defaultextension=".json",
            initialfile=gen.slug(self.state.get("name")) + ".json",
            filetypes=[("Проект Hyrdon Puzzle", "*.json"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(gen.project_to_json(self.state))
        self.project_path = path
        self._status("Проект сохранён: " + os.path.basename(path))

    def open_project(self) -> None:
        path = filedialog.askopenfilename(
            parent=self, title="Открыть проект",
            filetypes=[("Проект Hyrdon Puzzle", "*.json"), ("Все файлы", "*.*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as handle:
                project = gen.project_from_json(handle.read())
        except Exception as error:  # noqa: BLE001
            messagebox.showerror("Не удалось открыть", str(error), parent=self)
            return
        self.state = project
        self.project_path = path
        self.name_var.set(project["name"])
        self.theme_var.set(gen.THEMES[project["theme"]]["title"])
        self._paint_accent_button()
        self.refresh_all(select=0)
        self._refresh_preview()
        self._status("Открыт проект: " + os.path.basename(path))

    def export(self, kind: str) -> None:
        base = gen.slug(self.state.get("name"))
        if kind == "html":
            path = filedialog.asksaveasfilename(
                parent=self, title="Экспорт приложения", defaultextension=".html",
                initialfile=base + ".html",
                filetypes=[("HTML-страница", "*.html"), ("Все файлы", "*.*")],
            )
            if not path:
                return
            content = gen.build_html(self.state)
        else:
            path = filedialog.asksaveasfilename(
                parent=self, title="Экспорт программы Hyrdon", defaultextension=".hyd",
                initialfile=base + "-builder.hyd",
                filetypes=[("Программа Hyrdon", "*.hyd"), ("Все файлы", "*.*")],
            )
            if not path:
                return
            content = gen.build_hyd(self.state)
        with open(path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        self._status("Сохранено: " + os.path.basename(path))


def _clean_number(raw: str) -> int | float:
    text = str(raw).strip().replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return 0
    return int(value) if value.is_integer() else value


def _luminance(hex_color: str) -> float:
    text = hex_color.lstrip("#")
    if len(text) != 6:
        return 1.0
    try:
        red, green, blue = (int(text[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        return 1.0
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def smoke() -> None:
    """Быстрая проверка без показа окна пользователю."""
    app = PuzzleApp()
    app.withdraw()
    app.update_idletasks()
    assert app.pieces_tree.get_children(), "сборка не заполнилась"
    app.current_index = 0
    app.apply_properties()
    preview = PreviewWindow(app)
    preview.withdraw()
    app.update_idletasks()
    assert preview.body.winfo_children(), "предпросмотр пуст"
    preview.destroy()
    html = gen.build_html(app.state)
    hyd = gen.build_hyd(app.state)
    assert "<!DOCTYPE html>" in html and "appRuntime" in html
    assert 'base64_decode("' in hyd and "write_file" in hyd
    folder = tempfile.mkdtemp(prefix="hyrdon-puzzle-")
    with open(os.path.join(folder, "app.html"), "w", encoding="utf-8") as handle:
        handle.write(html)
    app.destroy()
    print("SMOKE OK", len(html), len(hyd), folder)


if __name__ == "__main__":
    if "--smoke" in sys.argv:
        smoke()
    else:
        PuzzleApp().mainloop()
