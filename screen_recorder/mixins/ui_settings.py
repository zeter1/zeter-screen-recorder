from textwrap import fill

from ..shared import *
from ..components import appearance
from .. import background_jobs
from .settings import parse_setting_number
from ..components.recorder_theme import (
    BLUE,
    BLUE_SOFT,
    BORDER,
    GREEN,
    MUTED,
    PAPER,
    RED,
    SETTINGS_NAVY,
    SETTINGS_NAVY_MUTED,
    SETTINGS_NAVY_RULE,
    SETTINGS_RULE,
    TEXT,
    WINDOW,
    configure_recorder_styles,
)

# Сколько записей хранит история вкладки «Последние записи».
RECENT_HISTORY_LIMIT = 30


class SettingsUiMixin:
    def open_settings_window(self):
        """Настройки открываются на вкладке главного окна, а не отдельным окном."""
        self.show_settings_tab()

    def ensure_settings_page_built(self):
        """Строит страницу настроек один раз: дальше она живёт во вкладке окна."""
        if self.settings_notebook is not None:
            return
        page = self.settings_page
        self.settings_tab_titles = {
            "overview": "Обзор", "file": "Файл", "video": "Видео",
            "audio": "Звук", "controls": "Управление", "logs": "Логи",
        }
        self.settings_nav_widgets = set()
        self.settings_disclosures = {}
        self.settings_tab_scrollers = {}
        self.settings_preset_buttons = []
        self.settings_profile_value = tk.StringVar(master=page)
        self.settings_focus_targets = {}
        self.settings_tab_buttons = {}
        self.settings_tabs_tight = False
        nav = ttk.Frame(page, style="Screen.TFrame")
        nav.pack(fill="x")
        nav.columnconfigure(1, weight=1)
        tabs = ttk.Frame(nav, style="Screen.TFrame")
        tabs.grid(row=0, column=0, sticky="w")
        tab_items = []
        for column, (key, title) in enumerate(self.settings_tab_titles.items()):
            item = ttk.Frame(tabs, style="Screen.TFrame")
            item.grid(row=0, column=column, sticky="w")
            button = ttk.Button(item, text=title, style="SettingsTab.TButton", cursor="hand2",
                                command=lambda key=key: self.select_settings_tab(key))
            button.pack(fill="x")
            indicator = tk.Frame(item, bg=WINDOW, height=3)
            indicator.pack(fill="x", padx=5)
            self.settings_tab_buttons[key] = (button, indicator)
            tab_items.append((item, button))
            self.settings_nav_widgets.add(button)
            button.bind("<Left>", lambda _event, key=key: self.move_settings_tab_focus(key, -1))
            button.bind("<Right>", lambda _event, key=key: self.move_settings_tab_focus(key, 1))

        search_row = ttk.Frame(nav, style="Screen.TFrame")
        search_row.grid(row=0, column=1, sticky="e", padx=(14, 0), pady=(0, 4))
        search_row.columnconfigure(0, weight=1)
        self.settings_search_var = tk.StringVar(master=page)
        self.settings_search_entry = ttk.Entry(search_row, textvariable=self.settings_search_var,
                                               style="SettingsSearch.TEntry", width=25)
        self.settings_search_entry.grid(row=0, column=0, sticky="ew")
        self.settings_nav_widgets.add(self.settings_search_entry)
        search_icon = getattr(self.root, "settings_search_icon", None)
        if search_icon:
            icon = ttk.Label(search_row, image=search_icon, style="ScreenWhite.TLabel")
            icon.place(in_=self.settings_search_entry, x=6, rely=0.5, anchor="w")
            icon.bind("<Button-1>", lambda _event: self.settings_search_entry.focus_set())
        search_prompt = ttk.Label(search_row, text="Найти настройку", style="ScreenDetail.TLabel")
        search_prompt.place(in_=self.settings_search_entry, x=25, rely=0.5, anchor="w")
        search_prompt.bind("<Button-1>", lambda _event: self.settings_search_entry.focus_set())
        self.settings_search_prompt = search_prompt
        self.settings_search_entry.bind("<FocusIn>", self.update_settings_search_prompt)
        self.settings_search_entry.bind("<FocusOut>", self.update_settings_search_prompt)
        self.settings_search_entry.bind("<Escape>", self.clear_settings_search)
        self.settings_search_entry.bind("<Down>", self.focus_settings_search_results)
        self.settings_search_entry.bind("<Return>", self.activate_settings_search_result)
        self.settings_search_job = None
        self.settings_search_index = []
        self.settings_search_matches = []
        self.settings_search_panel = tk.Frame(page, bg=PAPER, highlightbackground=BORDER, highlightthickness=1)
        self.settings_search_count = ttk.Label(self.settings_search_panel, style="ScreenDetail.TLabel")
        self.settings_search_count.pack(anchor="w", padx=8, pady=(5, 2))
        search_list = tk.Listbox(self.settings_search_panel, bg=PAPER, fg=TEXT, selectbackground=BLUE_SOFT,
                                 selectforeground=BLUE, borderwidth=0, highlightthickness=0,
                                 font=("Segoe UI", 10), exportselection=False, activestyle="none",
                                 takefocus=False, cursor="hand2")
        search_scroll = ttk.Scrollbar(self.settings_search_panel, orient="vertical", command=search_list.yview)
        search_list.configure(yscrollcommand=search_scroll.set)
        search_scroll.pack(side="right", fill="y")
        search_list.pack(side="left", fill="both", expand=True, padx=(5, 0), pady=(0, 5))
        search_list.bind("<ButtonRelease-1>", self.activate_settings_search_result)
        search_list.bind("<Return>", self.activate_settings_search_result)
        search_list.bind("<Escape>", self.clear_settings_search)
        self.settings_search_list = search_list
        self.settings_search_var.trace_add("write", self.on_settings_search_typed)

        def place_search(event):
            padding_difference = 8
            current_width = sum(button.winfo_reqwidth() for _, button in tab_items)
            normal_width = current_width + (padding_difference * len(tab_items) if self.settings_tabs_tight else 0)
            tight = normal_width > event.width
            if self.settings_tabs_tight != tight:
                self.settings_tabs_tight = tight
                for key, (button, _) in self.settings_tab_buttons.items():
                    button.configure(style=self.settings_tab_style(key == self.settings_selected_key))
            widths = [button.winfo_reqwidth() for _, button in tab_items]
            tab_width = sum(widths)
            columns = len(widths) if tab_width <= event.width else max(1, event.width // max(widths))
            for index, (item, _) in enumerate(tab_items):
                row, column = divmod(index, columns)
                item.grid_configure(row=row, column=column)
            wrapped = tab_width + search_row.winfo_reqwidth() + 14 > event.width
            search_row.grid_configure(row=1 if wrapped else 0, column=0 if wrapped else 1,
                                      columnspan=2 if wrapped else 1, sticky="ew" if wrapped else "e",
                                      padx=0 if wrapped else (14, 0))

        nav.bind("<Configure>", place_search)
        tk.Frame(page, bg=BORDER, height=1).pack(fill="x")
        self.settings_lock_banner = ttk.Label(
            page,
            text="Параметры станут доступны после завершения записи и сохранения файла.",
            style="ScreenWarn.TLabel",
            wraplength=560,
        )
        footer = ttk.Frame(page, style="Screen.TFrame")
        footer.pack(side="bottom", fill="x", pady=(4, 0))
        tk.Frame(footer, bg=BORDER, height=1).pack(fill="x", pady=(0, 3))
        self.settings_reset_button = ttk.Button(
            footer, text="Сбросить раздел", style="SettingsLink.TButton", cursor="hand2",
            command=lambda: self.confirm_reset_settings_tab(self.settings_selected_key),
        )
        self.settings_reset_button.pack(side="left")
        notice, notice_style = getattr(self, "settings_save_notice", ("Автосохранение", "SettingsSaved.TLabel"))
        self.settings_saved_badge = ttk.Label(footer, text=notice, style=notice_style)
        self.settings_saved_badge.pack(side="right", padx=(8, 0))
        footer.bind("<Configure>", lambda event: self.settings_saved_badge.configure(
            wraplength=max(1, event.width - self.settings_reset_button.winfo_reqwidth() - 8)
        ))

        layout = ttk.Frame(page, style="Screen.TFrame")
        layout.pack(fill="both", expand=True, pady=(12, 0))
        self.settings_layout = layout
        layout.columnconfigure(0, weight=1)
        self.settings_compact = None
        self.settings_summary_expanded = False
        self.build_settings_summary(layout)

        notebook = ttk.Notebook(layout, style="Settings.TNotebook", takefocus=False)
        self.settings_notebook = notebook
        self.settings_tab_builders = {}
        self.settings_tab_keys = {}
        for key, builder in (
            ("overview", self.build_overview_settings), ("file", self.build_file_settings),
            ("video", self.build_video_settings), ("audio", self.build_audio_settings),
            ("controls", self.build_controls_settings), ("logs", self.build_logs_settings),
        ):
            tab = ttk.Frame(notebook, style="Screen.TFrame")
            notebook.add(tab, text=self.settings_tab_titles[key])
            setattr(self, f"settings_{key}_tab", tab)
            self.settings_tab_builders[str(tab)] = (tab, builder)
            self.settings_tab_keys[str(tab)] = key
        self.settings_selected_key = "overview"
        notebook.bind("<<NotebookTabChanged>>", self.on_settings_tab_changed)
        layout.bind("<Configure>", self.layout_settings_summary)
        self.layout_settings_summary()
        self.build_settings_tab(str(self.settings_overview_tab))
        appearance.paint_native(page, self.root.dark_ui)
        self.refresh_settings_overview()

    def select_settings_tab(self, key):
        if self.settings_search_var.get():
            self.clear_settings_search()
        self.open_settings_section(key)

    def settings_tab_style(self, active):
        prefix = "Tight." if self.settings_tabs_tight else ""
        return prefix + ("SettingsTabOn.TButton" if active else "SettingsTab.TButton")

    def move_settings_tab_focus(self, key, offset):
        keys = tuple(self.settings_tab_buttons)
        target = keys[(keys.index(key) + offset) % len(keys)]
        self.select_settings_tab(target)
        self.settings_tab_buttons[target][0].focus_set()
        return "break"

    def build_settings_summary(self, parent):
        summary = ttk.Frame(parent, style="SettingsSummary.TFrame", padding=(12, 8))
        self.settings_summary_card = summary
        self.settings_summary_values = {
            key: tk.StringVar(master=summary)
            for key in ("source", "video", "audio", "folder", "size", "free", "compact")
        }
        compact = ttk.Button(summary, textvariable=self.settings_summary_values["compact"],
                             style="SettingsSummary.TButton", cursor="hand2",
                             command=self.toggle_settings_summary)
        self.settings_summary_toggle = compact
        self.settings_nav_widgets.add(compact)
        self.settings_summary_details = tk.Frame(summary, bg=SETTINGS_NAVY)
        details = self.create_scrollable_settings_tab(
            self.settings_summary_details, height=1, background=SETTINGS_NAVY,
            style="SettingsSummary.TFrame",
        )
        self.settings_summary_canvas = details.master
        self.settings_summary_content = details
        details.bind("<Configure>", lambda _event: self.resize_settings_summary(), add="+")
        ttk.Label(details, text="Что запишется", style="SettingsSummaryTitle.TLabel").pack(
            anchor="w", pady=(2, 6))
        for key, icon, tab_key, target in (
            ("source", "monitor", "video", "monitor"),
            ("video", "play", "video", "profiles"),
            ("audio", "speaker", "audio", "mic"),
            ("folder", "folder", "file", "folder"),
        ):
            tk.Frame(details, bg=SETTINGS_NAVY_RULE, height=1).pack(fill="x")
            row = tk.Frame(details, bg=SETTINGS_NAVY)
            row.pack(fill="x")
            button = ttk.Button(
                row, textvariable=self.settings_summary_values[key],
                image=getattr(self.root, "settings_summary_icons", {}).get(icon, ""), compound="left",
                style="SettingsSummary.TButton", cursor="hand2",
                command=lambda t=tab_key, w=target: self.open_settings_summary_target(t, w),
            )
            arrow = tk.Label(row, text="›", bg=SETTINGS_NAVY, fg=SETTINGS_NAVY_MUTED,
                             cursor="hand2", font=("Segoe UI", 12))
            arrow.pack(side="right", padx=(0, 4))
            button.pack(side="left", fill="x", expand=True)
            arrow.bind("<Button-1>", lambda _event, widget=button: widget.invoke())
            self.settings_nav_widgets.add(button)
        estimate = ttk.Frame(details, style="SettingsEstimate.TFrame", padding=(8, 5))
        estimate.pack(fill="x", pady=(5, 3))
        for key, text, label_style in (
            (None, "Оценка размера", "SettingsEstimateNote.TLabel"),
            ("size", "", "SettingsEstimateValue.TLabel"),
            ("free", "", "SettingsEstimateNote.TLabel"),
        ):
            ttk.Label(estimate, text=text, style=label_style,
                      textvariable=self.settings_summary_values.get(key, "")).pack(anchor="w")

    def layout_settings_summary(self, event=None):
        layout = self.settings_layout
        width = event.width if event is not None else self.root.winfo_width() - 44
        scale = float(self.root.tk.call("tk", "scaling")) * 0.75
        compact = width < 745 * max(1.0, scale)
        layout.columnconfigure(1, minsize=0 if compact else min(355, (width - 14) // 3))
        if compact == self.settings_compact:
            self.resize_settings_summary()
            return
        self.settings_compact = compact
        layout.rowconfigure(0, weight=0 if compact else 1)
        layout.rowconfigure(1, weight=1 if compact else 0)
        if compact:
            self.settings_summary_card.grid(row=0, column=0, sticky="ew", padx=0, pady=(0, 8))
            self.settings_summary_toggle.pack(fill="x", before=self.settings_summary_details
                                              if self.settings_summary_details.winfo_manager() else None)
            self.settings_notebook.grid(row=1, column=0, sticky="nsew")
        else:
            self.settings_summary_toggle.pack_forget()
            self.settings_summary_card.grid(row=0, column=1, sticky="new", padx=(14, 0), pady=0)
            self.settings_notebook.grid(row=0, column=0, sticky="nsew")
        self.update_settings_summary_expansion()

    def toggle_settings_summary(self):
        self.settings_summary_expanded = not self.settings_summary_expanded
        self.update_settings_summary_expansion()
        self.refresh_settings_overview()

    def update_settings_summary_expansion(self):
        details = self.settings_summary_details
        if not self.settings_compact or self.settings_summary_expanded:
            details.pack(fill="x", ipadx=3)
        else:
            details.pack_forget()
        self.resize_settings_summary()

    def resize_settings_summary(self):
        canvas = self.settings_summary_canvas
        available = self.settings_layout.winfo_height() - 16
        if self.settings_compact:
            room = available - self.settings_summary_toggle.winfo_reqheight() - 8
            available = min(room // 3, room - 64)
        height = max(1, min(available, self.settings_summary_content.winfo_reqheight()))
        if height != int(canvas.cget("height")):
            canvas.configure(height=height)

    def open_settings_summary_target(self, tab_key, target):
        if self.settings_compact and self.settings_summary_expanded:
            self.toggle_settings_summary()
        self.select_settings_tab(tab_key)
        widget = self.settings_focus_targets.get((tab_key, target))
        if widget is not None:
            self.reveal_settings_widget(tab_key, widget)

    def settings_card(self, parent, title="", *, pack=True):
        """Карточка раздела настроек в оформлении главного окна."""
        card = ttk.Frame(parent, style="ScreenCard.TFrame", padding=(14, 12))
        if pack:
            card.pack(fill="x", pady=(0, 9))
        if title:
            ttk.Label(card, text=title, style="SettingsTitle.TLabel").pack(anchor="w", pady=(0, 8))
        return card

    def settings_disclosure(self, parent, title):
        card = self.settings_card(parent)
        card.configure(padding=(14, 5))
        button = ttk.Button(card, text=f"›   {title}", style="SettingsDisclosure.TButton", cursor="hand2")
        button.pack(fill="x")
        body = ttk.Frame(card, style="ScreenWhite.TFrame", padding=(0, 3, 0, 6))

        def set_open(opened):
            if opened:
                body.pack(fill="x")
            else:
                body.pack_forget()
            button.configure(text=f"{'⌄' if opened else '›'}   {title}")

        button.configure(command=lambda: set_open(not bool(body.winfo_manager())))
        self.settings_nav_widgets.add(button)
        self.settings_disclosures[body] = set_open
        return body

    def settings_field_row(self, parent, label=None, rule=True):
        if rule:
            tk.Frame(parent, bg=SETTINGS_RULE, height=1).pack(fill="x")
        row = ttk.Frame(parent, style="ScreenWhite.TFrame", padding=(0, 3))
        row.pack(fill="x")
        row.columnconfigure(0, weight=1)
        if label:
            ttk.Label(row, text=label, style="SettingsField.TLabel").grid(row=0, column=0, sticky="w")
        return row

    def settings_switch(self, parent, text, variable, rule=True):
        row = self.settings_field_row(parent, rule=rule)
        switch = ttk.Checkbutton(row, text=text, variable=variable,
                                 style="SettingsSwitch.TCheckbutton", cursor="hand2")
        switch.grid(row=0, column=0, sticky="ew")
        return switch

    def settings_note(self, parent, text="", *, textvariable="", style="ScreenDetail.TLabel"):
        label = ttk.Label(parent, text=text, textvariable=textvariable, style=style, justify="left")
        label.pack(fill="x", pady=(4, 0))
        parent.bind("<Configure>", lambda event: label.configure(wraplength=max(1, event.width - 30)), add="+")
        return label

    def settings_numeric_field(self, parent, title, key, units, message, *, defer=False):
        row = self.settings_field_row(parent, title)
        row.columnconfigure(2, minsize=43)
        value = getattr(self, f"{key}_var")
        draft = tk.StringVar(master=row, value=value.get())
        entry = ttk.Entry(row, textvariable=draft, width=9)
        entry.grid(row=0, column=1, sticky="e")
        ttk.Label(row, text=units, style="ScreenDetail.TLabel").grid(row=0, column=2, sticky="w", padx=(7, 0))
        error = ttk.Label(row, text=message, foreground=RED, wraplength=410)
        error.grid(row=1, column=0, columnspan=3, sticky="w")
        error.grid_remove()
        accepting = False

        def accept_draft(*_args, commit=not defer):
            nonlocal accepting
            accepted = parse_setting_number(key, draft.get())
            if accepted is None:
                entry.configure(style="Error.TEntry")
                error.grid()
                return
            entry.configure(style="TEntry")
            error.grid_remove()
            if commit and not entry.instate(("disabled",)) and value.get() != accepted:
                accepting = True
                try:
                    value.set(accepted)
                finally:
                    accepting = False

        def show_saved_value(*_args):
            if not accepting and draft.get() != value.get():
                draft.set(value.get())

        draft.trace_add("write", accept_draft)
        value.trace_add("write", show_saved_value)
        if defer:
            def commit(*_args):
                accept_draft(commit=True)

            entry.bind("<FocusOut>", commit, add="+")
            entry.bind("<Return>", commit, add="+")
            self.settings_retention_commits.append(commit)
        return entry

    def commit_settings_retention(self):
        for commit in getattr(self, "settings_retention_commits", ()):
            commit()

    def cleanup_from_settings(self):
        self.commit_settings_retention()
        self.cleanup_problem_logs_manual()

    def build_settings_presets(self, parent, tab_key):
        row = ttk.Frame(parent, style="ScreenWhite.TFrame")
        row.pack(fill="x")
        buttons = []
        for index, key in enumerate(QUALITY_PRESET_ORDER):
            preset = QUALITY_PRESETS[key]
            line, column = divmod(index, 3)
            button = ttk.Button(
                row, text=self.settings_preset_text(preset, selected=False),
                command=lambda key=key: self.apply_quality_preset(key),
                style="SettingsPreset.TButton", cursor="hand2",
            )
            button.grid(row=line, column=column, sticky="nsew", padx=(0, 5 if column < 2 else 0),
                        pady=(0, 5))
            buttons.append(button)
            self.settings_preset_buttons.append((key, button))
            if key == "standard" and tab_key == "video":
                self.register_settings_search_item(
                    "Профили качества", "video", button,
                    "профиль частота кадров fps битрейт видео кодирование кодек кодер nvenc h265 x264 мбит игры уроки презентации",
                    target="profiles",
                )
        last_columns = None

        def fit_presets(event):
            nonlocal last_columns
            width = max(button.winfo_reqwidth() for button in buttons)
            columns = max(1, min(3, (event.width + 5) // (width + 5)))
            if columns == last_columns:
                return
            last_columns = columns
            for column in range(3):
                active = column < columns
                row.columnconfigure(column, weight=int(active), uniform="preset" if active else "")
            for index, button in enumerate(buttons):
                line, column = divmod(index, columns)
                button.grid_configure(row=line, column=column, padx=(0, 5 if column < columns - 1 else 0))

        row.bind("<Configure>", fit_presets)
        self.settings_note(parent, textvariable=self.settings_profile_value)

    @staticmethod
    def settings_preset_text(preset, selected):
        bullet = "◉" if selected else "○"
        detail = f"{preset['fps']} FPS · {preset['bitrate']} Мбит/с"
        guidance = fill(preset.get("use_when", ""), width=20, break_long_words=False,
                        break_on_hyphens=False)
        return f"{bullet}  {preset['title']}\n{detail}\n{guidance}".rstrip()

    def collapsible_hint(self, parent, summary, details):
        """Короткая кнопка «Почему?», раскрывающая длинное пояснение."""
        frame = ttk.Frame(parent, style="ScreenWhite.TFrame")
        frame.pack(fill="x", padx=10, pady=(0, 6))
        detail_label = ttk.Label(
            frame, text=details, wraplength=540, foreground=MUTED,
            style="ScreenWhite.TLabel", justify="left",
        )
        button = ttk.Button(frame, text=f"▸  {summary}", style="ScreenButton.TButton", cursor="hand2")

        def toggle():
            if detail_label.winfo_manager():
                detail_label.pack_forget()
                button.configure(text=f"▸  {summary}")
            else:
                detail_label.pack(anchor="w", pady=(4, 0))
                button.configure(text=f"▾  {summary}")

        button.configure(command=toggle)
        button.pack(anchor="w")
        return frame

    def open_settings_section(self, tab_key):
        """Открывает вкладку настроек по ключу раздела (чипы сводки, поиск)."""
        if not getattr(self, "settings_page_visible", False):
            self.show_recording_tab("settings")
        notebook = getattr(self, "settings_notebook", None)
        tab = getattr(self, f"settings_{tab_key}_tab", None)
        if notebook is not None and tab is not None:
            notebook.select(tab)
            self.on_settings_tab_changed()

    def register_settings_search_item(self, terms, tab_key, widget, aliases="", *, target=None):
        """Добавляет настройку в индекс поиска: подпись, раздел и виджет."""
        index = getattr(self, "settings_search_index", None)
        if index is None:
            self.settings_search_index = []
        self.settings_search_index.append((str(terms).strip(), tab_key, widget))
        widget.settings_search_aliases = aliases
        if target is not None:
            self.settings_focus_targets[(tab_key, target)] = widget

    def update_settings_search_prompt(self, _event=None):
        entry = self.settings_search_entry
        if self.settings_search_var.get() or self.root.focus_get() is entry:
            self.settings_search_prompt.place_forget()
        else:
            self.settings_search_prompt.place(in_=entry, x=25, rely=0.5, anchor="w")

    def on_settings_search_typed(self, *_args):
        self.update_settings_search_prompt()
        job = getattr(self, "settings_search_job", None)
        if job is not None:
            self.root.after_cancel(job)
        if self.settings_search_var.get().strip():
            self.settings_search_job = self.root.after(200, self._apply_settings_search)
        else:
            self._apply_settings_search()

    def _apply_settings_search(self):
        job = self.settings_search_job
        if job is not None:
            self.root.after_cancel(job)
        self.settings_search_job = None
        panel = getattr(self, "settings_search_panel", None)
        if panel is None or not panel.winfo_exists():
            return
        query = (self.settings_search_var.get() or "").strip().lower()
        if not query:
            panel.place_forget()
            self.settings_search_matches = []
            return
        # Первый поиск достраивает ещё не открытые вкладки, чтобы индекс был полным.
        for pending_key in list(getattr(self, "settings_tab_builders", {}).keys()):
            self.build_settings_tab(pending_key)
        words = re.findall(r"\w+", query.replace("ё", "е"))
        matches = []
        if words:
            for terms, tab_key, widget in self.settings_search_index:
                indexed = re.findall(r"\w+", f"{terms} {widget.settings_search_aliases}".lower().replace("ё", "е"))
                if all(any(token.startswith(word) for token in indexed) for word in words):
                    matches.append((terms, tab_key, widget))
        if query in ("битрейт", "битрейт видео"):
            matches.sort(key=lambda item: item[1] != "video")
        self.settings_search_matches = matches
        self.settings_search_count.configure(text=f"Найдено: {len(matches)}" if matches else "Ничего не найдено")
        results = self.settings_search_list
        results.delete(0, "end")
        for terms, tab_key, _widget in matches:
            results.insert("end", f"{terms}  ·  {self.settings_tab_titles[tab_key]}")
        results.configure(height=max(1, min(len(matches), 7)))
        if matches:
            results.selection_set(0)
            results.activate(0)
        entry = self.settings_search_entry
        top = entry.winfo_rooty() - self.settings_page.winfo_rooty() + entry.winfo_height()
        scale = float(self.root.tk.call("tk", "scaling")) * 0.75
        width = min(self.settings_page.winfo_width(), round(335 * max(1.0, scale)))
        panel.place(relx=1, y=top + 4, anchor="ne", width=width)
        panel.lift()

    def focus_settings_search_results(self, _event=None):
        if self.settings_search_job is not None:
            self._apply_settings_search()
        if self.settings_search_matches:
            self.settings_search_list.focus_set()
        return "break"

    def activate_settings_search_result(self, event=None):
        if self.settings_search_job is not None:
            self._apply_settings_search()
        matches = self.settings_search_matches
        if not matches:
            return "break"
        selection = self.settings_search_list.curselection()
        if selection:
            _terms, tab_key, widget = matches[selection[0]]
            self.open_settings_search_result(tab_key, widget)
        return "break"

    def open_settings_search_result(self, tab_key, widget):
        self.settings_search_var.set("")
        if self.settings_compact and self.settings_summary_expanded:
            self.toggle_settings_summary()
        self.open_settings_section(tab_key)
        self.reveal_settings_widget(tab_key, widget)

    def reveal_settings_widget(self, tab_key, widget):
        self.cancel_settings_widget_reveal()
        tab = getattr(self, f"settings_{tab_key}_tab")
        parents = []
        ancestor = widget.master
        while ancestor is not None and ancestor is not tab:
            if ancestor in self.settings_disclosures:
                parents.append(ancestor)
            ancestor = ancestor.master
        for parent in reversed(parents):
            self.settings_disclosures[parent](True)

        idle_job = None
        map_binding = None

        def cancel():
            if idle_job is not None:
                widget.after_cancel(idle_job)
            if map_binding is not None and widget.winfo_exists():
                widget.unbind("<Map>", map_binding)

        def when_mapped(event):
            nonlocal idle_job
            if event.widget is widget and idle_job is None and self.settings_reveal_cancel is cancel:
                idle_job = widget.after_idle(reveal)

        def reveal():
            nonlocal idle_job, map_binding
            idle_job = None
            if self.settings_reveal_cancel is not cancel:
                return
            if not self.settings_page_visible or self.settings_selected_key != tab_key or not widget.winfo_exists():
                self.cancel_settings_widget_reveal()
                return
            if not widget.winfo_viewable():
                if map_binding is None:
                    map_binding = widget.bind("<Map>", when_mapped, add="+")
                return
            self.cancel_settings_widget_reveal()
            self.settings_tab_scrollers[tab](widget)
            widget.focus_set()

        self.settings_reveal_cancel = cancel
        idle_job = widget.after_idle(reveal)

    def cancel_settings_widget_reveal(self):
        cancel = getattr(self, "settings_reveal_cancel", None)
        if cancel is not None:
            self.settings_reveal_cancel = None
            cancel()

    def clear_settings_search(self, _event=None):
        self.settings_search_var.set("")
        if _event is not None:
            self.settings_search_entry.focus_set()
        return "break"

    def flash_settings_saved_badge(self):
        """Показывает «Сохранено» на пару секунд после записи settings.json."""
        self.set_settings_save_notice("Сохранено ✓")

        def finish():
            self.settings_saved_badge_job = None
            self.set_settings_save_notice("Автосохранение")

        self.settings_saved_badge_job = self.root.after(1600, finish)

    def confirm_reset_settings_tab(self, tab_key):
        title = self.settings_tab_titles.get(tab_key, tab_key)
        if not messagebox.askyesno(
            "Сброс вкладки",
            f"Вернуть значения вкладки «{title}» к настройкам по умолчанию?",
            parent=self.root,
        ):
            return
        changed = self.reset_settings_tab(tab_key)
        if changed:
            self.status_var.set(f"Настройки вкладки «{title}» возвращены к значениям по умолчанию.")
        else:
            self.status_var.set(f"Настройки вкладки «{title}» уже соответствуют значениям по умолчанию.")

    def confirm_reset_all_settings(self):
        if not messagebox.askyesno(
            "Сброс всех настроек",
            "Вернуть все настройки по умолчанию (FPS 60, NVENC, битрейт 16, "
            "стандартные папки и клавиши)? Записи и логи не удаляются.",
            parent=self.root,
        ):
            return
        self.reset_all_settings()
        self.status_var.set("Все настройки возвращены к значениям по умолчанию.")

    def open_settings_folder(self):
        """Открывает папку с файлом настроек в проводнике."""
        try:
            SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
            target = SETTINGS_PATH if SETTINGS_PATH.is_file() else SETTINGS_DIR
            self.reveal_in_file_manager(target)
        except Exception as exc:
            messagebox.showerror("Настройки", f"Не удалось открыть папку настроек:\n{exc}", parent=self.root)

    def format_hotkey_label(self, hotkey):
        """Ctrl+Alt+F9 вместо ctrl+alt+f9 — для сводки и подсказок."""
        names = {
            "ctrl": "Ctrl", "shift": "Shift", "alt": "Alt",
            "print_screen": "Print Screen", "print screen": "Print Screen",
        }
        parts = [part for part in str(hotkey or "").split("+") if part.strip()]
        if not parts:
            return "не назначена"
        return "+".join(names.get(part.lower(), part.upper()) for part in parts)

    def schedule_settings_overview_refresh(self, *_args):
        if getattr(self, "settings_notebook", None) is None:
            return
        job = getattr(self, "settings_overview_refresh_job", None)
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception:
                pass
        self.settings_overview_refresh_job = self.root.after(300, self._apply_settings_overview_refresh)

    def _apply_settings_overview_refresh(self):
        self.settings_overview_refresh_job = None
        if not self.settings_page_visible or self._exiting:
            return
        self.refresh_settings_overview()
        self.refresh_settings_file_info()

    def apply_quality_preset(self, key):
        preset = QUALITY_PRESETS.get(key)
        if preset is None or self.is_starting or self.is_recording or self.is_finalizing:
            return
        self.fps_var.set(preset["fps"])
        self.video_bitrate_var.set(preset["bitrate"])
        self.encoder_var.set(preset["encoder"])
        self.auto_adjust_fps_var.set(False)
        if "notice" in vars(self):
            self.notice.show(f"{self.profile_title(key)} · {preset['summary']}")
        self.status_var.set(f"Профиль «{preset['title']}» применён: {preset['summary']}.")

    def refresh_settings_overview(self, *_args):
        if getattr(self, "settings_notebook", None) is None:
            return
        try:
            source_text = self.source_summary.get()
            region = self.region_summary.get()
            if self.capture_source == "monitor" or self._pending_region:
                source_text = f"{source_text} · {region.replace(' ', '')}"
        except Exception:
            source_text = f"Монитор {self.monitor_index_var.get().strip() or '1'}"
        fps = self.fps_var.get().strip() or "60"
        encoder = self.encoder_var.get()
        encoder_short = encoder
        for long_name, short_name in (
            ("Авто — NVIDIA NVENC", "NVENC"),
            ("NVIDIA NVENC H.265 (HEVC)", "NVENC H.265"),
            ("NVIDIA NVENC", "NVENC"),
            ("CPU x264", "x264"),
            ("CPU x265 (HEVC)", "x265"),
        ):
            encoder_short = encoder_short.replace(long_name, short_name)
        quality_text = f"{fps} FPS · {encoder_short} · {self.format_var.get()}"
        if self.auto_adjust_fps_var.get():
            quality_text += " · FPS авто"
        mic_on = self.mic_device_var.get() != NO_AUDIO
        sys_on = self.system_device_var.get() != NO_AUDIO
        if mic_on and sys_on:
            audio_text = "Микрофон и звук ПК"
        elif mic_on:
            audio_text = "Только микрофон"
        elif sys_on:
            audio_text = "Только звук ПК"
        else:
            audio_text = "Без звука"
        mbps = normalize_video_bitrate_mbps(self.video_bitrate_var.get())
        mb_per_min = estimate_recording_mb_per_minute(mbps)
        folder = resolve_recording_output_folder(self.output_folder.get())
        self._request_settings_space(folder)
        size_text = f"≈ {mb_per_min:.0f} МБ/мин" if mb_per_min else "Размер неизвестен"
        fmt = self.format_var.get().upper()
        simple_video = f"{fmt} · {fps} FPS" if not self.auto_adjust_fps_var.get() else f"{fmt} · FPS авто"
        folder_name = Path(folder).name or str(folder)
        if len(folder_name) > 60:
            folder_name = folder_name[:59] + "…"
        font = ("Segoe UI", 10, "bold")
        rendered_length = self.root.tk.call("font", "measure", font, folder_name)
        if rendered_length > 190:
            while len(folder_name) > 1 and self.root.tk.call("font", "measure", font, folder_name + "…") > 190:
                folder_name = folder_name[:-1]
            folder_name = folder_name.rstrip("…") + "…"
        for key, value in {
            "source": f"Источник\n{source_text}",
            "video": f"Видео\n{simple_video}",
            "audio": f"Звук\n{audio_text}",
            "folder": f"Папка\n{folder_name}",
            "size": size_text,
            "compact": f"Сводка записи  ·  {simple_video}    "
                       f"{'⌃' if self.settings_summary_expanded else '⌄'}",
        }.items():
            variable = self.settings_summary_values[key]
            if variable.get() != value:
                variable.set(value)
        current = (
            self.fps_var.get().strip(),
            str(mbps),
            self.auto_adjust_fps_var.get(),
        )
        selected_profile = None
        for key, button in self.settings_preset_buttons:
            preset = QUALITY_PRESETS[key]
            encoder_matches = encoder == preset["encoder"] or (key == "maximum" and encoder == "CPU x265 (HEVC)")
            selected = current == (preset["fps"], preset["bitrate"], False) and encoder_matches
            if selected:
                selected_profile = preset
            button.configure(style="SettingsPresetOn.TButton" if selected else "SettingsPreset.TButton",
                             text=self.settings_preset_text(preset, selected))
        if selected_profile:
            summary = selected_profile["summary"]
            if encoder != selected_profile["encoder"]:
                summary = f"{fps} FPS · {mbps} Мбит/с · {encoder}"
            profile = f"Выбран профиль «{selected_profile['title']}» · {summary}"
        else:
            profile = f"Сохранённые параметры · {quality_text} · {mbps} Мбит/с. Выберите профиль качества."
        self.settings_profile_value.set(profile)
        for label_var, key_var in getattr(self, "settings_hotkey_values", ()):
            label_var.set(self.format_hotkey_label(key_var.get()).replace("+", " + "))

    def _request_settings_space(self, folder):
        """Один запрос на обе вкладки. При смене папки показываем только новый ответ."""
        slot, flag = "_settings_space_job", "_settings_space_busy"
        if vars(self).get("_settings_space_folder") != folder:
            self._settings_space_folder = folder
            self._show_settings_space(None, pending=True)
        if background_jobs.busy(self, slot, flag):
            return

        def deliver(free, error):
            current = resolve_recording_output_folder(self.output_folder.get())
            if current != folder:
                self._request_settings_space(current)
                return
            self._show_settings_space(free if error is None else None)

        background_jobs.start(
            self, slot, flag, name="settings_disk_space", prepare=lambda: None,
            worker=lambda job: shutil.disk_usage(str(folder)).free, deliver=deliver,
            failed=lambda error: self._show_settings_space(None),
            release_before_delivery=True,
        )

    def _show_settings_space(self, free_bytes, pending=False):
        text = "Проверяю свободное место…" if pending else "Свободное место неизвестно"
        if free_bytes is not None:
            summary_text = format_free_disk_bytes(free_bytes)
            text = summary_text[0].upper() + summary_text[1:]
        if "destination_label" in vars(self):
            self.free_caption = text
            self.destination_label.show(self.output_summary.get(), text+" · Изменить папку")
        summary = getattr(self, "settings_summary_values", {}).get("free")
        if summary is not None and summary.get() != text:
            summary.set(text)
        label = getattr(self, "file_free_space_label", None)
        if label is not None and label.winfo_exists():
            rate = estimate_recording_mb_per_minute(normalize_video_bitrate_mbps(self.video_bitrate_var.get()))
            if free_bytes is not None and rate:
                hours = free_bytes / (rate * 1024 * 1024) / 60.0
                text += f" — хватит примерно на {hours:.0f} ч"
            if label.cget("text") != text:
                label.configure(text=text)

    def refresh_settings_file_info(self, *_args):
        label = getattr(self, "file_free_space_label", None)
        name_var = getattr(self, "file_name_preview_var", None)
        if label is None and name_var is None:
            return
        try:
            folder = resolve_recording_output_folder(self.output_folder.get())
        except Exception:
            return
        self._request_settings_space(folder)
        try:
            if name_var is not None:
                fmt = normalize_output_format(self.format_var.get())
                name_var.set(f"Запись экрана [дата и время сохранения].{fmt}")
        except Exception:
            pass

    def build_settings_tab(self, selected):
        pending = self.settings_tab_builders.get(selected)
        if pending is None:
            return
        tab, build = pending
        build(self.create_scrollable_settings_tab(tab))
        self.settings_tab_builders.pop(selected)
        appearance.paint_native(tab, self.root.dark_ui)
        if self.is_starting or self.is_recording or self.is_finalizing:
            self.set_settings_window_enabled(False)

    def build_file_settings(self, file_tab):
        save = self.settings_card(file_tab, "Сохранение видео")
        ttk.Label(save, text="Папка сохранения", style="SettingsField.TLabel").pack(anchor="w")
        folder_row = ttk.Frame(save, style="ScreenWhite.TFrame")
        folder_row.pack(fill="x", pady=(5, 0))
        folder_entry = ttk.Entry(folder_row, textvariable=self.output_folder, width=12)
        folder_entry.pack(side="left", fill="x", expand=True)
        ttk.Button(folder_row, text="Выбрать…", command=self.choose_folder,
                   style="ScreenButton.TButton", cursor="hand2").pack(side="right", padx=(8, 0))
        self.file_free_space_label = self.settings_note(save)
        self.register_settings_search_item("Папка сохранения", "file", folder_entry, "путь каталог диск",
                                           target="folder")

        row = self.settings_field_row(save, "Формат видео")
        format_combo = ttk.Combobox(row, textvariable=self.format_var, values=VIDEO_FORMATS,
                                    state="readonly", style="Settings.TCombobox", width=18)
        format_combo.grid(row=0, column=1, sticky="ew")
        self.register_settings_search_item("Формат видео", "file", format_combo, "контейнер mp4 mkv avi mov")

        example = self.settings_card(file_tab, "Имя файла")
        self.settings_note(example, "Программа подставляет дату и время сохранения.")
        self.file_name_preview_var = tk.StringVar(master=example)
        self.settings_note(example, textvariable=self.file_name_preview_var, style="SettingsExample.TLabel")
        self.refresh_settings_file_info()

    def build_video_settings(self, video_tab):
        video_box = self.settings_card(video_tab, "Качество видео")
        self.build_settings_presets(video_box, "video")

        cursor_box = self.settings_disclosure(video_tab, "Курсор и вебкамера")
        switch = self.settings_switch(cursor_box, "Показывать курсор в записи", self.cursor_visible_var, rule=False)
        self.register_settings_search_item("Показывать курсор в записи", "video", switch, "мышь указатель")
        row = self.settings_field_row(cursor_box, "Размер курсора")
        cursor_size_combo = ttk.Combobox(
            row, textvariable=self.cursor_size_percent_var, style="Settings.TCombobox", width=8,
            values=tuple(str(value) for value in RECORDING_CURSOR_SIZE_PERCENT_OPTIONS), state="readonly",
        )
        cursor_size_combo.grid(row=0, column=1, sticky="ew")
        ttk.Label(row, text="%", style="ScreenDetail.TLabel").grid(row=0, column=2, padx=(8, 0))
        ttk.Label(row, text="При 100% сохраняется системный курсор.",
                  style="ScreenDetail.TLabel").grid(row=1, column=0, columnspan=3, sticky="w", pady=(3, 0))
        self.register_settings_search_item("Размер курсора", "video", cursor_size_combo, "мыши масштаб указатель")

        switch = self.settings_switch(cursor_box, "Подсветка курсора", self.cursor_highlight_var)
        self.register_settings_search_item("Подсветка курсора", "video", switch, "включить указатель")
        row = self.settings_field_row(cursor_box, "Размер подсветки")
        cursor_size_scale = ttk.Scale(
            row, from_=20, to=200, variable=self.cursor_highlight_size_var, length=125,
            orient="horizontal", style="Screen.Horizontal.TScale", cursor="hand2",
        )
        cursor_size_scale.grid(row=0, column=1, sticky="ew")
        self._install_scale_click_to_position(cursor_size_scale, self.cursor_highlight_size_var, 20, 200)
        self.register_settings_search_item("Размер подсветки курсора", "video", cursor_size_scale)
        ttk.Label(row, textvariable=self.cursor_highlight_size_var, width=4,
                  style="ScreenDetail.TLabel").grid(row=0, column=2, padx=(8, 0))

        webcam_row = self.settings_field_row(cursor_box)
        ttk.Label(webcam_row, text="Вебкамера", style="SettingsField.TLabel").grid(row=0, column=0, sticky="w")
        self.webcam_combo = ttk.Combobox(
            webcam_row, textvariable=self.webcam_device_var, values=self.webcam_devices,
            state="readonly", style="Settings.TCombobox", width=12,
        )
        self.webcam_combo.grid(row=1, column=0, sticky="ew", pady=(5, 0))
        self.register_settings_search_item("Вебкамера", "video", self.webcam_combo, "камера")
        ttk.Button(webcam_row, text="Обновить", command=lambda: self.refresh_webcam_devices(silent=False),
                   style="ScreenButton.TButton", cursor="hand2").grid(row=1, column=1, padx=(8, 0), pady=(5, 0))
        ttk.Label(webcam_row, text="Окно камеры поверх экрана попадёт в запись.",
                  style="ScreenDetail.TLabel").grid(row=2, column=0, columnspan=2, sticky="w", pady=(5, 0))

        capture_box = self.settings_disclosure(video_tab, "Способ захвата")
        row = self.settings_field_row(capture_box, "Монитор", rule=False)
        self.settings_monitor_combo = monitor_combo = ttk.Combobox(
            row, textvariable=self.monitor_index_var,
            state="readonly", style="Settings.TCombobox", width=18,
            postcommand=self.refresh_settings_monitor_choices,
        )
        monitor_combo.grid(row=0, column=1, sticky="ew")
        self.register_settings_search_item("Монитор для записи", "video", monitor_combo,
                                           "экран источник разрешение", target="monitor")

        row = self.settings_field_row(capture_box, "Способ захвата")
        capture_combo = ttk.Combobox(
            row, textvariable=self.capture_method_var, values=CAPTURE_METHODS,
            state="readonly", style="Settings.TCombobox", width=22,
        )
        capture_combo.grid(row=0, column=1, sticky="ew")
        self.register_settings_search_item("Способ захвата", "video", capture_combo, "экран ddagrab gdi")

        self.collapsible_hint(
            capture_box,
            "Как выбрать способ захвата?",
            "Рекомендуемый режим — Desktop Duplication / ddagrab. Если ddagrab недоступен, "
            "программа перейдёт на GDI. Область записи выбирается в главном окне или на плавающей панели.",
        )

    def refresh_settings_monitor_choices(self):
        displays = self.get_monitor_rects()
        combo = self.settings_monitor_combo
        combo.configure(values=[str(index + 1) for index in range(len(displays))])
        selected = str(self.get_configured_monitor_index(len(displays)) + 1)
        if self.monitor_index_var.get() != selected and not combo.instate(("disabled",)):
            self.monitor_index_var.set(selected)
        else:
            self.refresh_recording_source()

    def build_audio_settings(self, audio_tab):
        tools = self.settings_card(audio_tab, "Проверка звука")
        actions = ttk.Frame(tools, style="ScreenWhite.TFrame")
        actions.pack(fill="x")
        check = ttk.Button(actions, text="Проверить звук", command=self.toggle_inline_audio_check,
                           style="SettingsAction.TButton", cursor="hand2")
        check.pack(side="left")
        self.register_settings_search_item("Проверить звук", "audio", check, "уровень сигнал")
        refresh = ttk.Button(actions, text="Обновить список устройств",
                             command=lambda: self.refresh_audio_devices(silent=False),
                             style="ScreenButton.TButton", cursor="hand2")
        refresh.pack(side="left", padx=(8, 0))
        self.register_settings_search_item("Обновить список устройств", "audio", refresh)
        self.settings_note(tools, "Уровни сигнала обновляются, пока видно окно.")

        cards = ttk.Frame(audio_tab, style="Screen.TFrame")
        cards.pack(fill="x", pady=(0, 9))
        cards.columnconfigure(0, weight=1)
        cards.columnconfigure(1, weight=1)
        mic_card = self.settings_card(cards, "Микрофон", pack=False)
        self.mic_combo = self.build_settings_audio_source(
            mic_card, "Микрофон", "Громкость микрофона", "голос вход устройство",
            self.mic_device_var, self.mic_audio_devices, self.mic_volume_var, self.mic_level_var, self.mic_level_text,
        )
        system_card = self.settings_card(cards, "Звук компьютера", pack=False)
        self.system_combo = self.build_settings_audio_source(
            system_card, "Звук компьютера", "Громкость звука компьютера", "системный звук динамики loopback",
            self.system_device_var, self.system_audio_devices, self.system_volume_var,
            self.system_level_var, self.system_level_text,
        )
        last_layout = None

        def layout_cards(event):
            nonlocal last_layout
            two_columns = event.width >= mic_card.winfo_reqwidth() + system_card.winfo_reqwidth() + 9
            if two_columns == last_layout:
                return
            last_layout = two_columns
            if two_columns:
                mic_card.grid(row=0, column=0, columnspan=1, sticky="nsew", padx=(0, 5), pady=0)
                system_card.grid(row=0, column=1, columnspan=1, sticky="nsew", padx=(4, 0), pady=0)
            else:
                mic_card.grid(row=0, column=0, columnspan=2, sticky="ew", padx=0, pady=(0, 9))
                system_card.grid(row=1, column=0, columnspan=2, sticky="ew", padx=0, pady=0)

        cards.bind("<Configure>", layout_cards)
        mic_card.grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        system_card.grid(row=0, column=1, sticky="nsew", padx=(4, 0))

        audio = self.settings_card(audio_tab)
        row = self.settings_field_row(audio, "Битрейт аудио", rule=False)
        bitrate = ttk.Combobox(row, textvariable=self.audio_bitrate_var, values=("128k", "192k", "256k", "320k"),
                               state="readonly", style="Settings.TCombobox", width=12)
        bitrate.grid(row=0, column=1, sticky="ew")
        self.register_settings_search_item("Битрейт аудио", "audio", bitrate, "качество звука")
        self.settings_note(audio, "Для звука игр и браузера выберите устройство вывода, например динамики или наушники.")
        self.collapsible_hint(
            audio, "Как выбрать источник?",
            "Используйте устройство звука компьютера по умолчанию или WASAPI loopback. "
            "Если FFmpeg без WASAPI, программа запишет системный звук через Windows CoreAudio loopback.",
        )

    def build_settings_audio_source(self, card, title, volume_title, aliases, device_var, devices,
                                    volume_var, level_var, level_text):
        prefix = "Microphone" if device_var is self.mic_device_var else "SystemAudio"
        style_name = f"{prefix}.Settings.TCombobox"
        device = ttk.Combobox(card, textvariable=device_var, values=devices, state="readonly",
                              style=style_name, width=10)
        device.pack(fill="x")
        self.register_settings_search_item(title, "audio", device, aliases,
                                           target="mic" if device_var is self.mic_device_var else None)
        full_name = ttk.Label(card, textvariable=device_var, style="ScreenDetail.TLabel", justify="left")
        volume_label = ttk.Label(card, text=volume_title, style="SettingsField.TLabel")
        volume_label.pack(anchor="w", pady=(7, 0))

        def display_full_name(*_args):
            width = device.winfo_width()
            name_width = self.root.tk.call("font", "measure", device.cget("font"), device_var.get())
            if width > 1 and name_width > width - 32:
                full_name.configure(wraplength=width)
                full_name.pack(before=volume_label, fill="x", pady=(4, 0))
            else:
                full_name.pack_forget()

        def fit_dropdown():
            # Tk учитывает -postoffset при размещении штатного списка Combobox.
            width = device.winfo_width()
            longest = max((self.root.tk.call("font", "measure", "TkDefaultFont", name)
                           for name in device.cget("values")), default=0)
            x, y = device.winfo_rootx(), device.winfo_rooty()
            screen = next((rect for rect in self.get_monitor_rects()
                           if rect[0] <= x < rect[0] + rect[2] and rect[1] <= y < rect[1] + rect[3]), None)
            desired = max(width, longest + 32)
            shift = 0
            if screen is not None:
                left, _, screen_width, _ = screen
                desired = min(desired, screen_width)
                shift = min(0, left + screen_width - x - desired)
            ttk.Style(device).configure(style_name, postoffset=(shift, 0, desired - width, 0))

        device.bind("<Configure>", display_full_name, add="+")
        device_var.trace_add("write", display_full_name)
        device.configure(postcommand=fit_dropdown)
        volume_row = ttk.Frame(card, style="ScreenWhite.TFrame")
        volume_row.pack(fill="x", pady=(2, 4))
        scale = self.build_settings_scale(volume_row, volume_var, 0, 200, "%")
        self.register_settings_search_item(volume_title, "audio", scale, "усиление")
        meter = ttk.Frame(card, style="ScreenWhite.TFrame")
        meter.pack(fill="x")
        ttk.Label(meter, text="Уровень сигнала", style="ScreenDetail.TLabel").pack(side="left")
        ttk.Label(meter, textvariable=level_text, style="ScreenDetail.TLabel", width=6).pack(side="right")
        ttk.Progressbar(card, variable=level_var, maximum=100, style="Screen.Horizontal.TProgressbar").pack(
            fill="x", pady=(4, 0))
        return device

    def build_settings_scale(self, parent, var, low, high, unit):
        value = tk.StringVar(master=parent)

        def display_value(*_args):
            value.set(f"{var.get()}{unit}")

        display_value()
        var.trace_add("write", display_value)
        ttk.Label(parent, textvariable=value, width=6, anchor="e", style="ScreenDetail.TLabel").pack(
            side="right", padx=(6, 0))
        scale = ttk.Scale(parent, from_=low, to=high, variable=var, length=84,
                          orient="horizontal", style="Screen.Horizontal.TScale", cursor="hand2")
        scale.pack(side="left", fill="x", expand=True)
        self._install_scale_click_to_position(scale, var, low, high)
        return scale

    def build_controls_settings(self, controls_tab):
        hotkeys = self.settings_card(controls_tab, "Горячие клавиши")
        self.settings_hotkey_commits = []
        self.hotkey_combo = self.build_settings_hotkey_field(
            hotkeys, "Старт / остановка записи", "record", self.hotkey_var,
            ("f8", "f9", "f10", "ctrl+shift+r", "ctrl+alt+r", "ctrl+alt+f9"),
        )
        self.register_settings_search_item("Горячая клавиша записи", "controls", self.hotkey_combo,
                                           "старт остановка сочетание", target="hotkey")

        self.pause_hotkey_combo = self.build_settings_hotkey_field(
            hotkeys, "Пауза / продолжение записи", "pause", self.pause_hotkey_var, PAUSE_HOTKEY_CHOICES,
        )
        self.register_settings_search_item("Горячая клавиша паузы", "controls", self.pause_hotkey_combo,
                                           "продолжить сочетание")

        row = self.settings_field_row(hotkeys, "Снимок области экрана")
        self.screenshot_hotkey_display_var.set(self.screenshot_hotkey_var.get())
        self.screenshot_hotkey_combo = ttk.Entry(row, textvariable=self.screenshot_hotkey_display_var,
                                                  state="readonly", width=21, cursor="hand2")
        self.screenshot_hotkey_combo.grid(row=0, column=1, sticky="ew")

        def capture_screenshot_hotkey(event):
            if self.screenshot_hotkey_combo.instate(("disabled",)):
                return "break"
            return self.on_screenshot_hotkey_field_clicked(event)

        for key in ("<Button-1>", "<Return>", "<space>"):
            self.screenshot_hotkey_combo.bind(key, capture_screenshot_hotkey)
        self.register_settings_search_item("Горячая клавиша скриншота", "controls", self.screenshot_hotkey_combo,
                                           "снимок области print screen сочетание")
        self.settings_note(hotkeys, "Для выбора клавиши снимка нажмите на её поле. Esc отменяет выбор.")

        screenshot = self.settings_disclosure(controls_tab, "Снимок области")
        self.settings_note(screenshot, "Снимок копируется в буфер обмена Windows. Вставить его можно через Ctrl+V.")
        take = ttk.Button(screenshot, text="Выбрать область и скопировать", command=self.take_screenshot,
                          style="ScreenButton.TButton", cursor="hand2")
        take.pack(anchor="w", pady=(7, 0))
        self.register_settings_search_item("Выбрать область и скопировать снимок", "controls", take,
                                           "буфер обмена изображение")
        self.settings_note(screenshot, textvariable=self.screenshot_status_var)

        behavior = self.settings_disclosure(controls_tab, "Поведение записи")
        self.auto_stop_entry = self.settings_numeric_field(
            behavior, "Автоматическая остановка", "auto_stop_minutes", "мин",
            "Введите от 0 до 100 000 минут. Можно дробное число, например 1,5.",
        )
        self.settings_note(behavior, "0 — без ограничения.")
        self.register_settings_search_item("Автоматическая остановка", "controls", self.auto_stop_entry,
                                           "автоостановка автостоп авто стоп таймер длительность время")
        for text, variable, aliases in (
            ("Обратный отсчёт 3–2–1", self.countdown_enabled_var, "перед записью"),
            ("Показывать нажатые клавиши в записи", self.show_keys_overlay_var, "оверлей"),
            ("Открывать папку с видео после остановки", self.open_folder_after_stop_var, "выделять стоп"),
        ):
            switch = self.settings_switch(behavior, text, variable)
            self.register_settings_search_item(text, "controls", switch, aliases)

        floating = self.settings_disclosure(controls_tab, "Плавающая панель и запуск Windows")
        row = self.settings_field_row(floating, "Размер плавающей кнопки", rule=False)
        size_controls = ttk.Frame(row, style="ScreenWhite.TFrame")
        size_controls.grid(row=0, column=1, sticky="ew")
        floating_scale = self.build_settings_scale(size_controls, self.floating_panel_size_var, 24, 72, " px")
        self.register_settings_search_item("Размер плавающей кнопки", "controls", floating_scale, "панель")
        startup = self.settings_switch(floating, "Запускаться в трей при входе в Windows", self.startup_tray_var)
        self.register_settings_search_item("Автозапуск Windows", "controls", startup, "трей плавающая кнопка")

        folders = self.settings_disclosure(controls_tab, "Папки и сброс настроек")
        actions = ttk.Frame(folders, style="ScreenWhite.TFrame")
        actions.pack(fill="x", pady=(0, 7))
        open_settings = ttk.Button(actions, text="Открыть папку настроек", command=self.open_settings_folder,
                                   style="ScreenButton.TButton", cursor="hand2")
        open_settings.pack(side="left")
        self.register_settings_search_item("Открыть папку настроек", "controls", open_settings, "файл settings json")
        goto_logs = ttk.Button(
            actions, text="Перейти к папке логов",
            command=lambda: self.open_settings_summary_target("logs", "logs_folder"),
            style="ScreenButton.TButton", cursor="hand2",
        )
        goto_logs.pack(side="left", padx=(8, 0))
        self.settings_nav_widgets.add(goto_logs)
        tk.Frame(folders, bg=SETTINGS_RULE, height=1).pack(fill="x", pady=(0, 7))
        reset = ttk.Button(folders, text="Сбросить все настройки", command=self.confirm_reset_all_settings,
                           style="SettingsDanger.TButton", cursor="hand2")
        reset.pack(anchor="w")
        self.register_settings_search_item("Сбросить все настройки", "controls", reset, "значения по умолчанию")

    def build_settings_hotkey_field(self, parent, title, action, saved, choices):
        row = self.settings_field_row(parent, title)
        draft = tk.StringVar(master=row, value=saved.get())
        combo = ttk.Combobox(row, textvariable=draft, values=choices,
                             style="Settings.TCombobox", width=20)
        combo.grid(row=0, column=1, sticky="ew")
        error = ttk.Label(row, style="ScreenDetail.TLabel", foreground=RED, wraplength=360)
        error.grid(row=1, column=0, columnspan=2, sticky="w")
        error.grid_remove()
        row.bind("<Configure>", lambda event: error.configure(wraplength=max(1, event.width - 8)))

        def display_saved(*_args):
            draft.set(saved.get())
            error.grid_remove()

        def commit(_event=None):
            candidate = draft.get().strip()
            if not combo.instate(("disabled",)) and candidate != saved.get():
                message = self.hotkey_validation_error(action, candidate)
                if message:
                    draft.set(saved.get())
                    error.configure(text=message)
                    error.grid()
                else:
                    saved.set(candidate)

        saved.trace_add("write", display_saved)
        combo.bind("<<ComboboxSelected>>", commit, add="+")
        combo.bind("<FocusOut>", commit, add="+")
        combo.bind("<Return>", commit, add="+")
        combo.bind("<Escape>", display_saved, add="+")
        self.settings_hotkey_commits.append(commit)
        return combo

    def commit_settings_hotkeys(self):
        for commit in getattr(self, "settings_hotkey_commits", ()):
            commit()

    def build_logs_settings(self, logs_tab):
        diagnostics = self.settings_card(logs_tab, "Диагностика записи")
        enable = self.settings_switch(diagnostics, "Писать логи проблем", self.problem_logs_enabled_var)
        self.register_settings_search_item("Писать логи проблем", "logs", enable, "диагностика ffmpeg")
        self.settings_note(
            diagnostics, "Для каждой записи создаётся отдельная папка с событиями, командами FFmpeg и ошибками.",
        )

        retention = self.settings_card(logs_tab, "Хранение логов")
        self.settings_retention_commits = []
        self.retention_entry = self.settings_numeric_field(
            retention, "Обычные логи", "problem_logs_retention_days", "дней",
            "Введите целое число дней от 0 до 3650.", defer=True,
        )
        self.register_settings_search_item("Хранение обычных логов", "logs", self.retention_entry, "срок дни")
        self.error_retention_entry = self.settings_numeric_field(
            retention, "Логи с ошибками", "problem_logs_error_retention_days", "дней",
            "Введите целое число дней от 0 до 3650.", defer=True,
        )
        self.register_settings_search_item("Хранение логов с ошибками", "logs", self.error_retention_entry, "срок дни")
        self.settings_note(retention, "0 — хранить бессрочно. Срок применяется после Enter или выхода из поля.")
        self.max_file_mb_entry = self.settings_numeric_field(
            retention, "Максимальный размер файла лога", "problem_logs_max_file_mb", "МБ",
            "Введите число от 0,2 до 20 МБ.",
        )
        self.register_settings_search_item("Максимальный размер файла лога", "logs", self.max_file_mb_entry, "лимит")
        cleanup = self.settings_switch(retention, "Очищать старые логи при запуске",
                                       self.problem_logs_cleanup_on_start_var)
        self.register_settings_search_item("Очищать старые логи при запуске", "logs", cleanup, "автоочистка")
        keep = self.settings_switch(retention, "Хранить логи успешных записей", self.problem_logs_keep_successful_var)
        self.register_settings_search_item("Хранить логи успешных записей", "logs", keep, "сохранять")
        self.settings_note(retention, "При ошибке лог сохраняется независимо от этой настройки.")

        folder = self.settings_disclosure(logs_tab, "Папка логов и очистка")
        self.settings_note(folder, str(LOGS_DIR))
        actions = ttk.Frame(folder, style="ScreenWhite.TFrame")
        actions.pack(fill="x", pady=(7, 0))
        for index, (text, command, style, aliases) in enumerate((
            ("Открыть папку логов", self.open_problem_logs_folder, "ScreenButton.TButton", "проблем"),
            ("Очистить старые", self.cleanup_from_settings, "ScreenButton.TButton", "логи сейчас"),
            ("Удалить все логи", self.delete_all_problem_logs_prompt, "SettingsDanger.TButton", ""),
        )):
            button = ttk.Button(actions, text=text, command=command, style=style, cursor="hand2")
            button.pack(side="left", padx=(0 if index == 0 else 7, 0))
            self.register_settings_search_item(text, "logs", button, aliases,
                                               target="logs_folder" if index == 0 else None)
        self.settings_note(folder, textvariable=self.problem_logs_status_var)

    def build_overview_settings(self, tab):
        profile = self.settings_card(tab, "Профиль записи")
        self.build_settings_presets(profile, "overview")

        theme_card = self.settings_card(tab)
        row = self.settings_field_row(theme_card, "Оформление", rule=False)
        self.appearance_combo = ttk.Combobox(row, textvariable=self.appearance_var, values=appearance.THEMES,
                                              width=16, state="readonly", style="Settings.TCombobox")
        self.appearance_combo.grid(row=0, column=1, sticky="e")
        self.register_settings_search_item("Оформление", "overview", self.appearance_combo,
                                           "тема светлая тёмная темная системная Windows")
        hotkeys = self.settings_card(tab)
        header = ttk.Frame(hotkeys, style="ScreenWhite.TFrame")
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text="Горячие клавиши", style="SettingsTitle.TLabel").pack(side="left")
        edit = ttk.Button(
            header, text="Изменить ↗", style="SettingsCardLink.TButton", cursor="hand2",
            command=lambda: self.open_settings_summary_target("controls", "hotkey"),
        )
        edit.pack(side="right")
        self.settings_nav_widgets.add(edit)
        self.settings_hotkey_values = []
        for text, key_var in (
            ("Старт / остановка", self.hotkey_var),
            ("Пауза / продолжение", self.pause_hotkey_var),
            ("Снимок области", self.screenshot_hotkey_var),
        ):
            row = self.settings_field_row(hotkeys, text)
            label_var = tk.StringVar(master=row)
            ttk.Label(row, textvariable=label_var, style="SettingsKey.TLabel").grid(row=0, column=1, sticky="e")
            self.settings_hotkey_values.append((label_var, key_var))

    def on_settings_tab_changed(self, event=None):
        notebook = self.settings_notebook
        if notebook is None or (event is not None and event.widget is not notebook):
            return
        selected = notebook.select()
        key = self.settings_tab_keys.get(selected)
        if key is None:
            return
        if event is not None and self.settings_selected_key == key:
            return
        if self.settings_selected_key != key:
            self.cancel_settings_widget_reveal()
            if self.settings_selected_key == "logs":
                self.commit_settings_retention()
            elif self.settings_selected_key == "controls":
                self.commit_settings_hotkeys()
        self.settings_selected_key = key
        for tab_key, (button, indicator) in self.settings_tab_buttons.items():
            active = tab_key == key
            button.configure(style=self.settings_tab_style(active))
            indicator.configure(bg=appearance.color(self.root, BLUE if active else WINDOW))
        self.build_settings_tab(selected)
        if selected == str(self.settings_audio_tab):
            self.refresh_audio_devices(silent=True)
            self.schedule_audio_device_refresh()
            self.sync_audio_meters()
        elif not self.audio_meters_visible():
            self.cancel_audio_device_refresh()
            self.stop_audio_meters(join_timeout=0.02)
        if selected == str(self.settings_video_tab):
            self.refresh_settings_monitor_choices()
            self.refresh_webcam_devices(silent=True)
        if selected == str(self.settings_logs_tab):
            self.update_problem_logs_status_text()
        if selected == str(self.settings_file_tab):
            self.refresh_settings_file_info()
        self.refresh_settings_overview()

    def create_scrollable_settings_tab(self, parent, *, height=None, background=WINDOW, style="Screen.TFrame"):
        container = ttk.Frame(parent, style=style)
        container.pack(fill="both", expand=True)
        size = {"width": 1, "height": height} if height is not None else {}
        canvas = tk.Canvas(container, bg=background, highlightthickness=0, bd=0, **size)
        scrollbar = ttk.Scrollbar(container, orient="vertical", command=canvas.yview)
        content = ttk.Frame(canvas, style=style)
        window_id = canvas.create_window((0, 0), window=content, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        overflowing = False

        def update_scrollregion(_event=None):
            nonlocal overflowing
            canvas.configure(scrollregion=canvas.bbox(window_id))
            needs_scroll = content.winfo_reqheight() > canvas.winfo_height()
            if needs_scroll != overflowing:
                overflowing = needs_scroll
                if needs_scroll:
                    scrollbar.pack(side="right", fill="y", padx=(3, 0), before=canvas)
                else:
                    scrollbar.pack_forget()
            if not overflowing:
                canvas.yview_moveto(0)

        def update_content_width(event):
            canvas.itemconfigure(window_id, width=event.width)
            update_scrollregion()

        def on_mousewheel(event):
            if overflowing:
                if event.num in (4, 5):
                    delta = -1 if event.num == 4 else 1
                else:
                    delta = -int(event.delta / 120)
                if delta:
                    canvas.yview_scroll(delta, "units")
            return "break"

        def scroll_to_widget(widget):
            height = canvas.winfo_height()
            content_height = content.winfo_height()
            if content_height <= height:
                return
            canvas.configure(scrollregion=canvas.bbox(window_id))
            top = canvas.canvasy(0)
            field_top = widget.winfo_rooty() - content.winfo_rooty()
            field_bottom = field_top + widget.winfo_height()
            if field_top < top:
                canvas.yview_moveto(max(0, field_top - 5) / content_height)
            elif field_bottom > top + height:
                canvas.yview_moveto((field_bottom - height + 5) / content_height)

        content.bind("<Configure>", update_scrollregion)
        canvas.bind("<Configure>", update_content_width)
        self.settings_tab_scrollers[parent] = scroll_to_widget

        def install_mousewheel_bindings(event):
            if event.widget is not canvas:
                return
            canvas.unbind("<Map>", map_binding)

            def walk(widget):
                for event_name in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
                    widget.bind(event_name, on_mousewheel, add="+")
                widget.bind("<FocusIn>", lambda event: scroll_to_widget(event.widget), add="+")
                for child in widget.winfo_children():
                    walk(child)

            walk(canvas)
            update_scrollregion()

        map_binding = canvas.bind("<Map>", install_mousewheel_bindings, add="+")
        return content



    def set_settings_window_enabled(self, enabled):
        """Блокирует параметры записи на время записи/сохранения.

        Менять FPS, формат, устройства звука или кодер во время записи нельзя:
        сегменты могут получиться с разными параметрами, а concat -c copy потом
        собирает повреждённый файл.
        """
        try:
            banner = getattr(self, "settings_lock_banner", None)
            if banner is not None and banner.winfo_exists():
                if enabled:
                    banner.pack_forget()
                elif not banner.winfo_manager():
                    banner.pack(fill="x", before=self.settings_layout, pady=(6, 0))
        except Exception:
            pass
        if enabled and "disk_refresh_id" in vars(self):
            self.queue_disk_refresh()
        if not enabled and "posters" in vars(self):
            self.posters.cancel()
            self.notice.cancel()
        state = "normal" if enabled else "disabled"
        combo_state = "readonly" if enabled else "disabled"
        for widget in getattr(self, "setup_controls", ()):
            widget.configure(state=state)
        for name, combo in getattr(self, "main_audio_combos", {}).items():
            active = vars(self).get("main_audio_toggles", {}).get(name)
            combo.configure(state=combo_state if active is None or active.get() else "disabled")
        if "trial_button" in vars(self):
            self.update_recorder_controls()
        if self.is_recording and not self.is_finalizing:
            for switch in getattr(self, "main_audio_switches", {}).values():
                switch.configure(state="normal")

        def walk(widget):
            try:
                children = widget.winfo_children()
            except Exception:
                children = []
            for child in children:
                try:
                    if child in getattr(self, "settings_nav_widgets", ()):
                        continue
                    cls = child.winfo_class()
                    text = ""
                    try:
                        text = str(child.cget("text"))
                    except Exception:
                        pass
                    if cls in ("TEntry", "Entry"):
                        # Поле клавиши скриншота всегда readonly: после блокировки
                        # ему нужно возвращать «readonly», а не «normal», иначе оно
                        # становилось редактируемым после окончания записи.
                        child.configure(
                            state=combo_state if child is getattr(self, "screenshot_hotkey_combo", None) else state
                        )
                    elif cls in ("TCombobox",):
                        editable_hotkeys = (getattr(self, "hotkey_combo", None),
                                            getattr(self, "pause_hotkey_combo", None))
                        child.configure(state=state if child in editable_hotkeys else combo_state)
                    elif cls in ("TScale", "Scale", "TCheckbutton", "Checkbutton"):
                        child.configure(state=state)
                    elif cls in ("TButton", "Button") and text not in ("Закрыть",):
                        child.configure(state=state)
                except Exception:
                    pass
                walk(child)

        try:
            page = getattr(self, "settings_page", None)
            if page is not None and page.winfo_exists():
                walk(page)
        except Exception:
            pass

