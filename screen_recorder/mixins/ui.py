from textwrap import fill

from ..shared import *
from .settings import parse_setting_number
from ..components.about_page import AboutPage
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


from .ui_recordings import RecordingsUiMixin
from .ui_settings import SettingsUiMixin


class UiMixin(RecordingsUiMixin, SettingsUiMixin):
    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        # Базовые стили используются окном настроек. Они светлые, в той же
        # палитре, что и главное окно: раньше настройки открывались в тёмной
        # теме (#1e1e1e), а главное окно было светлым — интерфейс разваливался
        # на два разных оформления.
        style.configure("TFrame", background=WINDOW)
        style.configure("TLabel", background=PAPER, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI", 10), padding=(9, 5), background=PAPER,
                        foreground=TEXT, bordercolor=BORDER, relief="flat")
        style.map("TButton", background=[("active", BLUE_SOFT), ("disabled", "#edeff4")],
                  foreground=[("disabled", MUTED)])
        style.configure("TEntry", fieldbackground=PAPER, foreground=TEXT, bordercolor=BORDER, padding=5,
                        insertcolor=TEXT)
        style.map("TEntry", fieldbackground=[("disabled", WINDOW)], foreground=[("disabled", MUTED)])
        # Поле с недопустимым значением: красная рамка и подпись. Стиль ставится
        # виджету явно из валидаторов настроек, пока пользователь не исправит ввод.
        style.configure("Error.TEntry", fieldbackground="#fdf1f2", foreground="#8b2833",
                        bordercolor="#c2565e", padding=5, insertcolor="#8b2833")
        style.configure("TCombobox", fieldbackground=PAPER, foreground=TEXT, bordercolor=BORDER,
                        arrowcolor=MUTED, padding=5)
        style.map("TCombobox", fieldbackground=[("readonly", PAPER), ("disabled", WINDOW)],
                  foreground=[("disabled", MUTED), ("readonly", TEXT)])
        style.configure("TCheckbutton", background=PAPER, foreground=TEXT, font=("Segoe UI", 10))
        style.map("TCheckbutton", background=[("active", PAPER)], foreground=[("disabled", MUTED)])
        style.configure("TLabelframe", background=PAPER, foreground=TEXT, bordercolor=BORDER)
        style.configure("TLabelframe.Label", background=PAPER, foreground=BLUE, font=("Segoe UI", 10, "bold"))
        style.configure("TNotebook", background=WINDOW, borderwidth=0, tabmargins=(0, 8, 0, 0))
        style.configure("TNotebook.Tab", background="#e8ebf3", foreground=MUTED, padding=(14, 7),
                        font=("Segoe UI", 10))
        style.map("TNotebook.Tab", background=[("selected", PAPER)], foreground=[("selected", BLUE)],
                  expand=[("selected", (0, 2, 0, 0))])
        style.configure("Vertical.TScrollbar", troughcolor=WINDOW, background=BORDER, bordercolor=WINDOW,
                        arrowcolor=MUTED, relief="flat")
        style.configure("Horizontal.TScale", background=PAPER, troughcolor="#e8ebf3", bordercolor=BORDER)
        style.configure("Red.TLabel", background=WINDOW, foreground="#b3261e", font=("Segoe UI", 13, "bold"))
        style.configure("Green.TLabel", background=WINDOW, foreground=GREEN, font=("Segoe UI", 13, "bold"))
        style.configure("Yellow.TLabel", background=WINDOW, foreground="#8a5521", font=("Segoe UI", 13, "bold"))
        style.configure("Audio.Horizontal.TProgressbar", troughcolor="#e8ebf3", background="#4a8a66", thickness=12)
        configure_recorder_styles(self.root)

    def create_ui(self):
        menu = tk.Menu(self.root)
        file_menu = tk.Menu(menu, tearoff=0)
        file_menu.add_command(label="Настройки", command=self.open_settings_window)
        file_menu.add_command(label="Последняя запись", command=self.show_latest_recording)
        file_menu.add_command(label="Свернуть в трей", command=self.minimize_to_tray)
        file_menu.add_separator()
        file_menu.add_command(label="Закрыть программу", command=self.exit_app)
        menu.add_cascade(label="Файл", menu=file_menu)
        self.root.config(menu=menu)

        icons = self.root.recorder_icons
        self.body = ttk.Frame(self.root, style="Screen.TFrame")
        self.body.pack(fill="both", expand=True)
        self.tab_bar = ttk.Frame(self.body, padding=(22, 14, 22, 0), style="Screen.TFrame")
        self.tab_bar.pack(fill="x")
        tab_holder = ttk.Frame(self.tab_bar, padding=3, style="ScreenModes.TFrame")
        tab_holder.pack(side="left")
        self.tab_setup_button = ttk.Button(
            tab_holder, text="  Запись экрана", command=self.show_recording_setup,
            style="ScreenModeOn.TButton", cursor="hand2",
        )
        self.tab_setup_button.grid(row=0, column=0, sticky="ew")
        self.tab_recordings_button = ttk.Button(
            tab_holder, text="  Последние записи", command=self.show_recordings_tab,
            style="ScreenMode.TButton", cursor="hand2",
        )
        self.tab_recordings_button.grid(row=0, column=1, sticky="ew", padx=(4, 0))
        self.tab_settings_button = ttk.Button(
            tab_holder, text="  Настройки", command=self.open_settings_window,
            style="ScreenMode.TButton", cursor="hand2",
        )
        self.tab_settings_button.grid(row=0, column=2, sticky="ew", padx=(4, 0))
        self.tab_about_button = ttk.Button(
            tab_holder, text="  О программе", command=lambda: self.show_recording_tab("about"),
            style="ScreenMode.TButton", cursor="hand2",
        )
        self.tab_about_button.grid(row=0, column=3, sticky="ew", padx=(4, 0))
        main_tab_labels = (
            (self.tab_setup_button, "  Запись экрана", "  Запись"),
            (self.tab_recordings_button, "  Последние записи", "  Записи"),
            (self.tab_settings_button, "  Настройки", "  Настройки"),
            (self.tab_about_button, "  О программе", "  О программе"),
        )
        tab_layout = None

        def fit_main_tabs(event):
            nonlocal tab_layout
            scale = float(self.root.tk.call("tk", "scaling")) * 0.75
            available = event.width - 44
            compact = available < 485 * scale
            columns = 2 if available < 400 * scale else 4
            if tab_layout == (compact, columns):
                return
            tab_layout = (compact, columns)
            for index, (button, full, short) in enumerate(main_tab_labels):
                button.configure(text=short if compact else full)
                row, column = divmod(index, columns)
                button.grid_configure(row=row, column=column, padx=(4 if column else 0, 0),
                                      pady=(4 if row else 0, 0))

        self.tab_bar.bind("<Configure>", fit_main_tabs)
        main = ttk.Frame(self.body, padding=(22, 17), style="Screen.TFrame")
        main.pack(fill="both", expand=True)
        self.main_content = main
        title = ttk.Frame(main, style="Screen.TFrame")
        title.pack(fill="x", pady=(0, 12))
        ttk.Label(title, text="Запись экрана", style="ScreenTitle.TLabel").pack(side="left")

        self.setup_controls = []
        self.showing_result = False
        self.setup_window_height = 480
        self.result_available = False
        self.show_result_after_screenshot = False
        self.capture_source = "monitor"
        self.capture_selection_active = False
        self._restore_recording_window = False
        self.main_audio_check_active = False
        self.region_summary = tk.StringVar()
        self.source_summary = tk.StringVar()
        self.monitor_index_var.trace_add("write", self.refresh_recording_source)
        self.output_summary = tk.StringVar()
        self.hotkey_summary = tk.StringVar()
        for var in (self.output_folder, self.format_var, self.fps_var, self.auto_adjust_fps_var):
            var.trace_add("write", self.refresh_output_summary)
        self.hotkey_var.trace_add("write", self.refresh_hotkey_summary)
        self.refresh_output_summary()
        self.refresh_hotkey_summary()
        # Сводка вкладки «Обзор» и подсказки вкладки «Файл» пересчитываются с
        # задержкой после любого изменения влияющих настроек.
        for var in (
            self.output_folder, self.format_var, self.fps_var, self.auto_adjust_fps_var,
            self.video_bitrate_var, self.encoder_var, self.mic_device_var,
            self.system_device_var, self.monitor_index_var,
            self.hotkey_var, self.pause_hotkey_var, self.screenshot_hotkey_var,
        ):
            var.trace_add("write", self.schedule_settings_overview_refresh)

        columns = ttk.Frame(main, style="Screen.TFrame")
        columns.pack(fill="x")
        columns.columnconfigure(0, weight=53, uniform="setup")
        columns.columnconfigure(1, weight=47, uniform="setup")
        capture = ttk.Frame(columns, style="ScreenCard.TFrame", padding=(14, 12))
        capture.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        audio = ttk.Frame(columns, style="ScreenCard.TFrame", padding=(14, 12))
        audio.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        ttk.Label(capture, text="Что записать", style="ScreenHeading.TLabel").pack(anchor="w")
        modes = ttk.Frame(capture, padding=3, style="ScreenModes.TFrame")
        modes.pack(fill="x", pady=(10, 10))
        modes.columnconfigure((0, 1), weight=1, uniform="capture_mode")
        self.use_monitor_button = ttk.Button(modes, text="  Монитор", image=icons.get("monitor"), compound="left",
                                             command=self.use_monitor_source, style="ScreenButton.TButton", cursor="hand2")
        self.use_monitor_button.grid(row=0, column=0, sticky="ew")
        self.use_area_button = ttk.Button(modes, text="  Область", image=icons.get("area"), compound="left",
                                          command=self.use_area_source, style="ScreenButton.TButton", cursor="hand2")
        self.use_area_button.grid(row=0, column=1, sticky="ew")
        source_row = ttk.Frame(capture, style="ScreenWhite.TFrame")
        source_row.pack(fill="x")
        source_text = ttk.Frame(source_row, style="ScreenWhite.TFrame")
        source_text.pack(side="left", fill="x", expand=True)
        ttk.Label(source_text, textvariable=self.source_summary, style="ScreenHeading.TLabel").pack(anchor="w")
        ttk.Label(source_text, textvariable=self.region_summary, style="ScreenDetail.TLabel").pack(anchor="w", pady=(4, 0))
        self.choose_source_button = ttk.Button(source_row, text="Выбрать", command=self.choose_capture_source,
                                               style="ScreenButton.TButton", cursor="hand2")
        self.choose_source_button.pack(side="right")
        self.monitor_menu = tk.Menu(self.choose_source_button, tearoff=0)
        self.setup_controls.extend((self.use_monitor_button, self.use_area_button, self.choose_source_button))

        ttk.Label(audio, text="Звук в записи", style="ScreenHeading.TLabel").pack(anchor="w")
        self.main_audio_combos = {}
        self.main_audio_toggles = {}
        self.main_audio_switches = {}
        self.last_enabled_audio_choice = {}
        for source, label, var, default, level, level_text in (
            ("mic", "Микрофон", self.mic_device_var, MIC_AUDIO_DEFAULT, self.mic_level_var, self.mic_level_text),
            ("system", "Звук компьютера", self.system_device_var, SYSTEM_AUDIO_DEFAULT, self.system_level_var, self.system_level_text),
        ):
            row = ttk.Frame(audio, style="ScreenWhite.TFrame")
            row.pack(fill="x", pady=(6, 2))
            icon = icons.get("mic" if source == "mic" else "speaker")
            ttk.Label(row, text=f"  {label}", image=icon, compound="left", style="ScreenWhite.TLabel").pack(side="left")
            enabled = tk.BooleanVar(value=var.get() != NO_AUDIO)
            toggle = ttk.Checkbutton(
                row, text="Вкл.", variable=enabled, style="ScreenSwitch.TCheckbutton",
                command=lambda s=source, v=var, d=default, e=enabled: self.toggle_main_audio(s, v, d, e),
            )
            toggle.pack(side="right")
            combo = ttk.Combobox(audio, textvariable=var, state="readonly", style="Screen.TCombobox")
            combo.pack(fill="x")
            meter = ttk.Frame(audio, style="ScreenWhite.TFrame")
            meter.pack(fill="x", pady=(4, 0))
            ttk.Label(meter, textvariable=level_text, style="ScreenWhite.TLabel", width=5, anchor="e").pack(side="right")
            ttk.Progressbar(
                meter, orient="horizontal", maximum=100,
                variable=level, style="Screen.Horizontal.TProgressbar",
            ).pack(side="left", padx=(0, 6), fill="x", expand=True)
            self.setup_controls.append(toggle)
            self.main_audio_combos[source] = combo
            self.main_audio_toggles[source] = enabled
            self.main_audio_switches[source] = toggle
            var.trace_add("write", lambda *_args, s=source, v=var: self.refresh_main_audio(s, v))
            self.refresh_main_audio(source, var)
        self.refresh_main_audio_choices()
        self.check_audio_button = ttk.Button(
            audio, text="Проверить звук", command=self.toggle_inline_audio_check, style="ScreenSoft.TButton",
            cursor="hand2",
        )
        self.check_audio_button.pack(anchor="w", pady=(8, 0))
        self.setup_controls.append(self.check_audio_button)

        destination = ttk.Frame(main, style="Screen.TFrame")
        destination.pack(fill="x", pady=(12, 0))
        choose = ttk.Button(
            destination, text="Изменить папку", command=self.choose_folder, style="ScreenCanvasButton.TButton",
            cursor="hand2",
        )
        choose.pack(side="right", padx=(10, 0))
        self.setup_controls.append(choose)
        self.destination_label = ttk.Label(
            destination, textvariable=self.output_summary, wraplength=480,
            image=icons.get("folder"), compound="left", style="Screen.TLabel",
        )
        self.destination_label.pack(side="left", fill="x", expand=True)

        self.recording_footer = ttk.Frame(self.body, style="ScreenWhite.TFrame", padding=(22, 10))
        self.recording_footer.pack(side="bottom", fill="x", before=main)
        self.footer_rule = tk.Frame(self.body, height=1, bg=BORDER)
        self.footer_rule.pack(side="bottom", fill="x", before=main)
        ttk.Button(
            self.recording_footer, text="  Скриншот", image=icons.get("camera"), compound="left",
            command=self.take_screenshot, style="ScreenButton.TButton", cursor="hand2",
        ).pack(side="left")
        self.start_button = ttk.Button(
            self.recording_footer, text="●  Начать запись", command=self.start_recording,
            style="ScreenPrimary.TButton", cursor="hand2",
        )
        self.start_button.pack(side="right")
        # «Пауза» и «Стоп» всегда видны на панели, но включены только во время
        # записи. Так кнопки не «прыгают» при старте и остановке.
        self.pause_button = ttk.Button(
            self.recording_footer, text="  Пауза", image=icons.get("pause"), compound="left",
            command=self.toggle_pause, state="disabled",
            style="ScreenButton.TButton", cursor="hand2",
        )
        self.pause_button.pack(side="right", padx=(0, 6))
        self.stop_button = ttk.Button(
            self.recording_footer, text="  Стоп", image=icons.get("stop"), compound="left",
            command=self.stop_recording, state="disabled", style="ScreenPrimary.TButton", cursor="hand2",
        )
        self.stop_button.pack(side="right")
        self.hotkey_hint = ttk.Label(self.recording_footer, textvariable=self.hotkey_summary, style="ScreenDetail.TLabel")
        self.hotkey_hint.pack(side="right", padx=10)
        self.recording_status = ttk.Frame(main, style="Screen.TFrame")
        ttk.Label(self.recording_status, textvariable=self.timer_var, style="Screen.TLabel").pack(side="left", padx=(0, 8))
        self.recorder_status_label = ttk.Label(
            self.recording_status, textvariable=self.status_var, wraplength=470, style="ScreenMuted.TLabel",
        )
        self.recorder_status_label.pack(side="left", fill="x", expand=True)
        self.create_recordings_tab(self.body)
        self.settings_page = ttk.Frame(self.body, padding=(22, 17), style="Screen.TFrame")
        self.settings_page_visible = False
        self.about_page = None
        self.root.bind("<Configure>", self.resize_recording_window, add="+")
        self.root.bind("<Unmap>", self.on_recorder_window_hidden, add="+")
        self.root.bind("<Map>", self.on_recorder_window_shown, add="+")
        self.rec_indicator_var.trace_add("write", self.update_recorder_controls)
        self.refresh_recording_source()

    def set_pause_button(self, state, text):
        """Ставит кнопке «Пауза» состояние, подпись и подходящий значок.

        Символы «⏸» и «▶» из шрифта вставали выше строки текста, поэтому значок
        рисуется картинкой и стоит на одной линии с подписью.
        """
        icon_kind = "play" if str(text).lstrip().startswith("▶") else "pause"
        label = str(text).lstrip("⏸▶⏳ ").strip()
        icons = getattr(self.root, "recorder_icons", {}) or {}
        icon = icons.get(icon_kind)
        self.pause_button.configure(
            state=state,
            text=f"  {label}" if icon else label,
            image=icon if icon else "",
        )

    def update_recorder_controls(self, *_args):
        recording = self.is_recording and not self.is_finalizing
        if recording:
            self.start_button.pack_forget()
            self.hotkey_hint.pack_forget()
            self.recording_status.pack(fill="x", pady=(5, 0))
        else:
            self.start_button.pack(side="right")
            self.hotkey_hint.pack(side="right", padx=10)
            status = self.rec_indicator_var.get()
            if status == "● Готово к записи":
                self.recording_status.pack_forget()
            else:
                self.recording_status.pack(fill="x", pady=(5, 0))
        # «Пауза» и «Стоп» остаются на своих местах всегда: раньше кнопки
        # появлялись и исчезали при старте/остановке, и пользователь не мог
        # понять, куда они делись. Их состояние настраивают обработчики записи.

    def _install_scale_click_to_position(self, widget, variable=None, from_value=0, to_value=100, on_change=None):
        """Клик по дорожке сразу ставит ползунок в точку клика.

        Стандартный Scale при клике по дорожке двигается только на ~10% диапазона,
        поэтому точное значение приходилось добывать долгим перетаскиванием тонкого
        ползунка. Здесь клик переносит ползунок точно под курсор; дальше значение
        можно подправить перетаскиванием или стрелками с клавиатуры.
        """
        dragging = False

        def set_at_pointer(event):
            # Tk учитывает реальные края дорожки, размер ручки и DPI.
            value = int(round(widget.get(event.x, event.y)))
            value = max(min(from_value, to_value), min(max(from_value, to_value), value))
            if widget.get() != value:
                widget.set(value)
                if on_change is not None:
                    on_change(value)

        def press(event):
            nonlocal dragging
            dragging = not widget.instate(("disabled",))
            if dragging:
                widget.focus_set()
                # Нажатие на ручку не должно сдвигать уже выбранное значение.
                if not widget.identify(event.x, event.y).endswith("slider"):
                    set_at_pointer(event)
            return "break"

        def move(event):
            if dragging and not widget.instate(("disabled",)):
                set_at_pointer(event)
            return "break"

        def release(event):
            nonlocal dragging
            dragging = False
            return "break"

        # Обрабатываем весь жест: один только break на Button-1 запрещал
        # стандартному TScale запомнить начало перетаскивания.
        widget.bind("<Button-1>", press, add="+")
        widget.bind("<B1-Motion>", move, add="+")
        widget.bind("<ButtonRelease-1>", release, add="+")

    def on_recorder_window_hidden(self, event):
        if event.widget is self.root and not self._exiting:
            self.stop_inline_audio_check()

    def on_recorder_window_shown(self, event):
        # Окно вернули из трея или свернули/развернули — индикаторы должны
        # соответствовать тому, видно ли окно сейчас.
        if event.widget is self.root and not self._exiting:
            self.root.after(200, self.sync_audio_meters)

    def resize_recording_window(self, event):
        if event.widget is not self.root:
            return
        # <Configure> приходит потоком при каждом шаге растягивания окна.
        # Раньше каждая пара событий пересчитывала wraplength трёх надписей и
        # перекомпоновывала всё окно, из-за чего изменение размера «залипало».
        # Теперь пересчёт выполняется один раз после короткой паузы.
        if getattr(self, "_resize_job", None) is not None:
            try:
                self.root.after_cancel(self._resize_job)
            except Exception:
                pass
        self._resize_job = self.root.after(40, self._apply_recording_window_resize)

    def _apply_recording_window_resize(self):
        self._resize_job = None
        try:
            width = self.root.winfo_width()
        except Exception:
            return
        try:
            self.destination_label.configure(wraplength=max(180, width - 206))
            self.recorder_status_label.configure(wraplength=max(160, width - 233))
            self.result_label.configure(wraplength=max(180, width - 72))
        except Exception:
            pass

    def refresh_output_summary(self, *_args):
        # В строке папки остаётся только сам путь: формат и режим FPS повторяли
        # настройки и занимали место в нижней строке окна.
        folder = str(resolve_recording_output_folder(self.output_folder.get()))
        display = folder if len(folder) <= 68 else f"{folder[:30]}…{folder[-33:]}"
        self.output_summary.set(f"  {display}")

    def refresh_hotkey_summary(self, *_args):
        hotkey = self.hotkey_var.get().strip()
        names = {"ctrl": "Ctrl", "shift": "Shift", "alt": "Alt"}
        self.hotkey_summary.set("+".join(names.get(part, part.upper()) for part in hotkey.split("+")))

    def refresh_main_audio_choices(self):
        for source, attr in (("mic", "mic_audio_devices"), ("system", "system_audio_devices")):
            values = getattr(self, attr)
            combo = getattr(self, "main_audio_combos", {}).get(source)
            if combo is not None:
                combo.configure(values=values)
            # Списки устройств обновляются и на плавающей панели.
            panel_combo = getattr(self, "extra_audio_combos", {}).get(source)
            if panel_combo is not None:
                try:
                    panel_combo.configure(values=values)
                except Exception:
                    pass

    def refresh_main_audio(self, source, var):
        choice = var.get()
        enabled = choice != NO_AUDIO
        if enabled:
            self.last_enabled_audio_choice[source] = choice
        self.main_audio_toggles[source].set(enabled)
        self.main_audio_switches[source].configure(text="Вкл." if enabled else "Выкл.")

    def toggle_main_audio(self, source, var, default, enabled):
        choice = self.last_enabled_audio_choice.get(source, default)
        if choice not in self.main_audio_combos[source]["values"]:
            choice = default
        var.set(choice if enabled.get() else NO_AUDIO)

    def toggle_inline_audio_check(self):
        """Перепроверяет устройства и заново запускает индикаторы уровня.

        Уровни теперь работают сами, пока окно видно, поэтому кнопка не
        «включает проверку», а перезапускает её — удобно после подключения
        нового микрофона или динамиков.
        """
        if self.is_starting or self.is_recording or self.is_finalizing:
            return
        for selected, label in (
            (self.mic_device_var, self.mic_level_text),
            (self.system_device_var, self.system_level_text),
        ):
            if selected.get() != NO_AUDIO:
                label.set("…")
        self.refresh_audio_devices(silent=False)
        self.schedule_meter_restart()

    def stop_inline_audio_check(self):
        """Гасит индикаторы и обнуляет показания, пока их не видно."""
        self.main_audio_check_active = False
        self.stop_audio_meters(join_timeout=0.02)
        try:
            self.mic_level_var.set(0)
            self.system_level_var.set(0)
            self.mic_level_text.set("0%")
            self.system_level_text.set("0%")
        except Exception:
            pass

    def use_monitor_source(self, _event=None):
        self._pending_region = None
        self.capture_source = "monitor"
        self.refresh_recording_source()

    def use_area_source(self):
        self.capture_source = "area"
        self.refresh_recording_source()

    def choose_capture_source(self):
        if self.capture_source == "area":
            self.select_recording_area()
            return
        self.monitor_menu.delete(0, "end")
        for index, (_x, _y, width, height) in enumerate(self.get_monitor_rects(), start=1):
            self.monitor_menu.add_command(
                label=f"Монитор {index}  ·  {width} × {height}",
                command=lambda selected=index: self.monitor_index_var.set(str(selected)),
            )
        button = self.choose_source_button
        self.monitor_menu.post(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        self.monitor_menu.focus_set()

    def refresh_recording_source(self, *_args):
        uses_area = self.capture_source == "area"
        self.use_monitor_button.configure(style="ScreenModeOn.TButton" if not uses_area else "ScreenMode.TButton")
        self.use_area_button.configure(style="ScreenModeOn.TButton" if uses_area else "ScreenMode.TButton")
        if uses_area and self._pending_region:
            _x, _y, width, height = self._pending_region
            self.source_summary.set("Выбранная область")
            self.region_summary.set(f"{width} × {height}")
        elif uses_area:
            self.source_summary.set("Область экрана")
            self.region_summary.set("Выберите прямоугольник на экране")
        else:
            displays = self.get_monitor_rects()
            index = self.get_configured_monitor_index(len(displays))
            _x, _y, width, height = displays[index]
            self.source_summary.set(f"Монитор {index + 1}")
            self.region_summary.set(f"{width} × {height}")
        self.schedule_settings_overview_refresh()

    def select_recording_area(self, start_after_select=False):
        """Выбор области экрана.

        С плавающей панели («Записать область») после выделения запись
        начинается сразу — отдельно нажимать «Запись» не нужно.
        """
        if (self.is_recording or self.is_starting or self.is_finalizing
                or self.capture_selection_active or self._screenshot_in_progress):
            return
        self.capture_selection_active = True
        show_main = self.root.state() in ("normal", "zoomed")
        overlay = self.annotation_overlay
        self.stop_inline_audio_check()
        if show_main:
            self.root.withdraw()
        if overlay:
            overlay.hide_toolbar()
            overlay.hide_layer()
            if overlay.bubble:
                overlay.bubble.withdraw()
        self.root.update_idletasks()

        def apply_area(region):
            self.capture_selection_active = False
            if not self.running or self._exiting:
                return
            start_now = bool(region and start_after_select)
            if region:
                self._pending_region = region
                self.use_area_source()
            # Возвращаем плавающий индикатор: во время записи он нужен для стопа.
            if overlay is self.annotation_overlay and overlay is not None:
                if overlay.pen_active:
                    overlay.show_layer()
                else:
                    overlay.show_bubble_only()
                if overlay.toolbar_pinned and not start_now:
                    overlay.show_toolbar()
            if start_now:
                self.diagnostic_log("recording_area_selected_start", {
                    "capture_region": region,
                    "capture_source": self.capture_source,
                })
                self.start_recording()
                return
            self.show_recording_setup()
            self.show_recorder_window()

        self.select_capture_region(on_done=apply_area)

    def show_recorder_window(self):
        if getattr(self, "_exiting", False) or self.capture_selection_active or self._screenshot_in_progress:
            return
        self._restore_recording_window = False
        self.minimize_when_tray_ready = False
        if self.is_recording or self.is_starting:
            self.show_recording_setup()
        self.refresh_recording_source()
        self.update_after_recording_buttons()
        self.root.deiconify()
        self.root.lift()
        self.root.after(200, self.sync_audio_meters)

    def hide_recorder_for_capture(self):
        self.stop_inline_audio_check()
        self._restore_recording_window = self.root.state() in ("normal", "zoomed")
        if self._restore_recording_window:
            self.root.withdraw()
            self.root.update_idletasks()

    def restore_recorder_after_capture(self):
        if self._restore_recording_window:
            self.show_recorder_window()

    def show_recording_setup(self):
        """Вкладка «Запись экрана»: выбор источника и старт записи."""
        self.root.minsize(660, 470)
        if self.root.state() != "zoomed" and self.root.winfo_height() < 470:
            self.root.geometry(f"{max(660, self.root.winfo_width())}x{self.setup_window_height}")
        self.show_recording_tab("setup")

    def show_recordings_tab(self):
        """Вкладка «Последние записи»: карточка последней записи и список файлов."""
        if self.is_starting or self.is_recording or self.is_finalizing:
            return
        self.show_recording_tab("recordings")
        self.show_recorder_window()

    def show_recording_tab(self, tab):
        """Переключает вкладки главного окна."""
        buttons = {
            "setup": getattr(self, "tab_setup_button", None),
            "recordings": getattr(self, "tab_recordings_button", None),
            "settings": getattr(self, "tab_settings_button", None),
            "about": getattr(self, "tab_about_button", None),
        }
        for name, button in buttons.items():
            if button is None:
                continue
            try:
                button.configure(style="ScreenModeOn.TButton" if name == tab else "ScreenMode.TButton")
            except Exception:
                pass
        self.showing_result = tab == "recordings"
        self.settings_page_visible = tab == "settings"
        if not self.settings_page_visible:
            self.cancel_settings_widget_reveal()
            self.commit_settings_hotkeys()
            self.commit_settings_retention()
        if tab != "about" and getattr(self, "about_page", None) is not None:
            self.about_page.pack_forget()
        if tab == "setup":
            self.recordings_tab.pack_forget()
            self.settings_page.pack_forget()
            if not self.main_content.winfo_manager():
                self.main_content.pack(fill="both", expand=True)
            if not self.recording_footer.winfo_manager():
                self.recording_footer.pack(side="bottom", fill="x", before=self.main_content)
                self.footer_rule.pack(side="bottom", fill="x", before=self.main_content)
        elif tab == "recordings":
            self.main_content.pack_forget()
            self.settings_page.pack_forget()
            self.recording_footer.pack_forget()
            self.footer_rule.pack_forget()
            if not self.recordings_tab.winfo_manager():
                self.recordings_tab.pack(fill="both", expand=True)
            self.refresh_recent_recordings()
        elif tab == "about":
            self.main_content.pack_forget()
            self.recordings_tab.pack_forget()
            self.settings_page.pack_forget()
            self.recording_footer.pack_forget()
            self.footer_rule.pack_forget()
            if self.about_page is None:
                self.about_page = AboutPage(self.body, APP_TITLE, APP_BUILD)
            self.about_page.pack(fill="both", expand=True)
        else:
            self.main_content.pack_forget()
            self.recordings_tab.pack_forget()
            self.recording_footer.pack_forget()
            self.footer_rule.pack_forget()
            if not self.settings_page.winfo_manager():
                self.settings_page.pack(fill="both", expand=True)
            self.ensure_settings_page_built()
            self.on_settings_tab_changed()
        if tab != "settings":
            self.cancel_audio_device_refresh()
            self.sync_audio_meters()

    def show_settings_tab(self):
        """Открывает настройки вкладкой главного окна.

        Во время записи вкладку можно открыть, но параметры заблокированы —
        об этом говорит жёлтый баннер над разделами, а поля неактивны.
        """
        self.show_recorder_window()
        self.show_recording_tab("settings")

    def show_latest_recording(self):
        if self.is_recording or self.is_starting or self.is_finalizing:
            return
        self.show_recording_tab("recordings")
        self.show_recorder_window()
