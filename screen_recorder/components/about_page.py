import re
import tkinter as tk
from tkinter import ttk
import webbrowser

from .recorder_theme import SETTINGS_RULE, WINDOW


CONTACTS = (
    ("Почта", "zeter11@gmail.com", "mailto:zeter11@gmail.com"),
    ("Telegram", "@zeter1", "https://t.me/zeter1"),
    ("Telegram-группа", "@zeterchat", "https://t.me/zeterchat"),
    ("Сайт", "dkoles.com", "https://dkoles.com/"),
)
SOCIAL_LINKS = (
    ("LinkedIn", "https://www.linkedin.com/in/zeter/"),
    ("Facebook", "https://www.facebook.com/zeter1"),
    ("ВКонтакте", "https://vk.ru/zeter1"),
    ("Instagram", "https://www.instagram.com/zeter1992/"),
    ("TenChat", "https://tenchat.ru/zeter"),
    ("X", "https://x.com/zeter1"),
    ("Threads", "https://www.threads.com/@zeter1992"),
    ("Одноклассники", "https://ok.ru/zeter1"),
)


class AboutPage(ttk.Frame):
    def __init__(self, parent, title, build):
        super().__init__(parent, padding=(22, 17), style="Screen.TFrame")
        style = ttk.Style(self)
        style.configure("About.ScreenWhite.TLabel", font=("Segoe UI", 19, "bold"))
        style.configure("About.SettingsCardLink.TButton", font=("Segoe UI", 10, "underline"), padding=(1, 2))
        self.scale = self.winfo_fpixels("1i") / 96
        self.card_pad = round(22 * self.scale)
        self.gap = round(24 * self.scale)
        self.layout = None

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        self.canvas = tk.Canvas(self, bg=WINDOW, bd=0, highlightthickness=0, takefocus=False, yscrollincrement=16)
        self.canvas.grid(row=0, column=1, sticky="nsew")
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview, takefocus=False)
        self.scrollbar.grid(row=0, column=2, sticky="ns")
        gutter = self.scrollbar.winfo_reqwidth()
        self.columnconfigure(0, minsize=gutter)
        self.columnconfigure(2, minsize=gutter)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.scrollbar.grid_remove()
        card = ttk.Frame(self.canvas, style="ScreenCard.TFrame", padding=self.card_pad)
        self.card_window = self.canvas.create_window(0, 0, window=card, anchor="n")

        heading = ttk.Frame(card, style="ScreenWhite.TFrame")
        heading.pack(fill="x")
        self.title = ttk.Label(heading, text=title, style="About.ScreenWhite.TLabel")
        self.title.pack(side="left")
        version = re.search(r"-v(\d+)$", build)
        self.version = ttk.Label(heading, text=f"v{version[1]}" if version else build, style="ScreenBusy.TLabel")
        self.version.pack(side="left", padx=(10, 0))
        self.description = ttk.Label(
            card, style="ScreenWhite.TLabel", justify="left",
            text="Записывает экран или выбранную область со звуком компьютера и микрофона. "
                 "Делает скриншоты и позволяет рисовать поверх экрана.",
        )
        self.description.pack(fill="x", pady=(8, 8))
        ttk.Label(card, text="Разработчик", style="ScreenDetail.TLabel").pack(anchor="w")
        self._link(card, "Дмитрий Колесниченко · GitHub", "https://github.com/zeter1").pack(anchor="w")
        tk.Frame(card, bg=SETTINGS_RULE, height=1).pack(fill="x", pady=(14, 14))

        self.sections = ttk.Frame(card, style="ScreenWhite.TFrame")
        self.sections.pack(fill="x")
        self.contacts, self.contact_items = self._section("Контакты для связи")
        for label, address, url in CONTACTS:
            item = ttk.Frame(self.contacts, style="ScreenWhite.TFrame")
            ttk.Label(item, text=label, style="ScreenDetail.TLabel").pack(anchor="w")
            self._link(item, address, url).pack(anchor="w")
            self.contact_items.append(item)
        self.social, self.social_items = self._section("Социальные сети")
        for label, url in SOCIAL_LINKS:
            self.social_items.append(self._link(self.social, label, url))
        self.contacts_min = self._two_column_width([
            max(child.winfo_reqwidth() for child in item.winfo_children()) for item in self.contact_items
        ])
        self.social_min = self._two_column_width([item.winfo_reqwidth() for item in self.social_items])

        self.canvas.bind("<Configure>", self._fit)
        card.bind("<Configure>", self._update_scroll)
        self.bind("<MouseWheel>", self._wheel)
        self.canvas.bind("<MouseWheel>", self._wheel)
        self._bind_card_wheel(card)

    def _section(self, title):
        group = ttk.Frame(self.sections, style="ScreenWhite.TFrame")
        ttk.Label(group, text=title, style="ScreenHeading.TLabel").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 7),
        )
        return group, []

    def _link(self, parent, label, url):
        button = ttk.Button(parent, text=label, style="About.SettingsCardLink.TButton", cursor="hand2",
                            command=lambda: webbrowser.open(url))
        button.bind("<Return>", lambda _event: button.invoke())
        button.bind("<FocusIn>", self._reveal_link)
        return button

    def _two_column_width(self, widths):
        return max(widths[::2]) + self.gap + max(widths[1::2])

    def _fit(self, event):
        width = min(event.width, round(840 * self.scale))
        self.canvas.coords(self.card_window, event.width // 2, 0)
        self.canvas.itemconfigure(self.card_window, width=width)
        inner = max(1, width - 2 * self.card_pad)
        self.description.configure(wraplength=inner)
        self.title.configure(wraplength=max(1, inner - self.version.winfo_reqwidth() - 10))
        side_by_side = inner >= max(round(575 * self.scale), self.contacts_min + self.gap + self.social_min)
        layout = (side_by_side, 2 if inner >= self.contacts_min else 1, 2 if inner >= self.social_min else 1)
        if layout != self.layout:
            self.layout = layout
            self._arrange_sections(*layout)
        self._update_scroll()

    def _arrange_sections(self, side_by_side, contact_columns, social_columns):
        self.sections.columnconfigure(0, weight=1)
        self.sections.columnconfigure(1, weight=int(side_by_side))
        self.contacts.grid(row=0, column=0, sticky="new", padx=(0, self.gap if side_by_side else 0))
        self.social.grid(row=0 if side_by_side else 1, column=int(side_by_side), sticky="new",
                         pady=(0 if side_by_side else 14, 0))
        for group, items, columns in (
            (self.contacts, self.contact_items, contact_columns),
            (self.social, self.social_items, social_columns),
        ):
            group.columnconfigure(0, weight=1)
            group.columnconfigure(1, weight=int(columns == 2))
            for index, widget in enumerate(items):
                row, column = divmod(index, columns)
                widget.grid(row=row + 1, column=column, sticky="nw",
                            padx=(0, self.gap if columns == 2 and column == 0 else 0), pady=(0, 4))

    def _update_scroll(self, _event=None):
        bounds = self.canvas.bbox(self.card_window)
        if not bounds:
            return
        height = bounds[3]
        self.canvas.configure(scrollregion=(0, 0, self.canvas.winfo_width(), height))
        if height > self.canvas.winfo_height():
            self.scrollbar.grid()
        else:
            self.scrollbar.grid_remove()
            self.canvas.yview_moveto(0)

    def _bind_card_wheel(self, widget):
        widget.bind("<MouseWheel>", self._wheel)
        for child in widget.winfo_children():
            self._bind_card_wheel(child)

    def _wheel(self, event):
        if event.delta and self.scrollbar.winfo_ismapped():
            steps = max(1, abs(event.delta) // 120)
            self.canvas.yview_scroll(-steps if event.delta > 0 else steps, "units")
        return "break"

    def _reveal_link(self, event):
        bounds = self.canvas.bbox(self.card_window)
        if not bounds or not self.scrollbar.winfo_ismapped():
            return
        canvas_top = self.canvas.canvasy(0)
        current_y = event.widget.winfo_rooty() - self.canvas.winfo_rooty()
        bottom = current_y + event.widget.winfo_height()
        height = self.canvas.winfo_height()
        if current_y < 0:
            self.canvas.yview_moveto((canvas_top + current_y - 16) / bounds[3])
        elif bottom > height:
            self.canvas.yview_moveto((canvas_top + bottom - height + 16) / bounds[3])
