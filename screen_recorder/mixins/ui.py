from textwrap import fill

from ..shared import *
from .settings import parse_setting_number
from ..components import appearance
from ..components.dashboard import SourceDiagram, LevelMeter, brand_mark, Notice, SummaryButton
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
        surface = lambda value: appearance.color(self.root, value)
        style.configure("TFrame", background=surface(WINDOW))
        style.configure("TLabel", background=surface(PAPER), foreground=surface(TEXT), font=("Segoe UI", 10))
        style.configure("TButton", font=("Segoe UI", 10), padding=(9, 5), background=surface(PAPER),
                        foreground=surface(TEXT), bordercolor=surface(BORDER), relief="flat")
        style.map("TButton", background=[("active", surface(BLUE_SOFT)), ("disabled", surface("#edeff4"))],
                  foreground=[("disabled", surface(MUTED))])
        style.configure("TEntry", lightcolor=surface(BORDER), darkcolor=surface(BORDER), fieldbackground=surface(PAPER), foreground=surface(TEXT), bordercolor=surface(BORDER), padding=5,
                        insertcolor=surface(TEXT))
        style.map("TEntry", fieldbackground=[("disabled", surface(WINDOW))], foreground=[("disabled", surface(MUTED))])
        # Поле с недопустимым значением: красная рамка и подпись. Стиль ставится
        # виджету явно из валидаторов настроек, пока пользователь не исправит ввод.
        style.configure("Error.TEntry", fieldbackground=surface("#fdf1f2"), foreground=surface("#8b2833"),
                        bordercolor=surface("#c2565e"), padding=5, insertcolor=surface("#8b2833"))
        style.configure("TCombobox", background=surface(PAPER), lightcolor=surface(BORDER), darkcolor=surface(BORDER), fieldbackground=surface(PAPER), foreground=surface(TEXT), bordercolor=surface(BORDER),
                        arrowcolor=surface(MUTED), padding=5)
        style.map("TCombobox", fieldbackground=[("readonly", surface(PAPER)), ("disabled", surface(WINDOW))],
                  foreground=[("disabled", surface(MUTED)), ("readonly", surface(TEXT))])
        style.configure("TCheckbutton", background=surface(PAPER), foreground=surface(TEXT), font=("Segoe UI", 10))
        style.map("TCheckbutton", background=[("active", surface(PAPER))], foreground=[("disabled", surface(MUTED))])
        style.configure("TLabelframe", background=surface(PAPER), foreground=surface(TEXT), bordercolor=surface(BORDER))
        style.configure("TLabelframe.Label", background=surface(PAPER), foreground=surface(BLUE), font=("Segoe UI", 10, "bold"))
        style.configure("TNotebook", background=surface(WINDOW), borderwidth=0, tabmargins=(0, 8, 0, 0))
        style.configure("TNotebook.Tab", background=surface("#e8ebf3"), foreground=surface(MUTED), padding=(14, 7),
                        font=("Segoe UI", 10))
        style.map("TNotebook.Tab", background=[("selected", surface(PAPER))], foreground=[("selected", surface(BLUE))],
                  expand=[("selected", (0, 2, 0, 0))])
        style.configure("Vertical.TScrollbar", troughcolor=surface(WINDOW), background=surface(BORDER), bordercolor=surface(WINDOW),
                        arrowcolor=surface(MUTED), relief="flat")
        style.configure("Horizontal.TScale", background=surface(PAPER), troughcolor=surface("#e8ebf3"), bordercolor=surface(BORDER))
        style.configure("Red.TLabel", background=surface(WINDOW), foreground=surface("#b3261e"), font=("Segoe UI", 13, "bold"))
        style.configure("Green.TLabel", background=surface(WINDOW), foreground=surface(GREEN), font=("Segoe UI", 13, "bold"))
        style.configure("Yellow.TLabel", background=surface(WINDOW), foreground=surface("#8a5521"), font=("Segoe UI", 13, "bold"))
        style.configure("Audio.Horizontal.TProgressbar", troughcolor=surface("#e8ebf3"), background=surface("#4a8a66"), thickness=12)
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
        self.tab_bar = ttk.Frame(self.body, padding=(20, 0), style="ScreenWhite.TFrame")
        self.tab_bar.pack(fill="x")
        self.brand = brand_mark(self.root)
        self.brand_label = ttk.Label(self.tab_bar, image=self.brand, compound="left",
                                     text="  ZeTer Screen Recorder", style="Brand.TLabel")
        self.brand_label.pack(side="left", pady=13)
        self.nav = ttk.Frame(self.tab_bar, style="ScreenWhite.TFrame")
        self.nav.pack(side="right", fill="y")
        self.tab_links = {}
        self.current_tab = "setup"
        for col, (name, title, symbol, command) in enumerate((
            ("setup", "Запись", "record", self.show_recording_setup),
            ("recordings", "История", "history", self.show_recordings_tab),
            ("settings", "Настройки", "settings", self.open_settings_window),
            ("about", "О программе", "about", lambda: self.show_recording_tab("about")),
        )):
            button = ttk.Button(self.nav, text="  "+title, image=icons.get(symbol), compound="left",
                                command=command, style="Nav.TButton", cursor="hand2")
            button.grid(row=0, column=col, sticky="ns", padx=2, pady=(3,0))
            line = tk.Frame(self.nav, bg=PAPER, height=3)
            line.grid(row=1, column=col, sticky="ew", padx=8)
            self.tab_links[name] = (button, line, title, symbol)
            setattr(self, "tab_"+name+"_button", button)
        self.nav.rowconfigure(0, weight=1)
        self.tab_bar.bind("<Configure>", self.update_navigation)
        self.update_navigation()
        tk.Frame(self.body, bg=BORDER, height=1).pack(fill="x")
        main = ttk.Frame(self.body, padding=(18, 15), style="Screen.TFrame")
        main.pack(fill="both", expand=True)
        self.main_content = main
        self.notice = Notice(self)
        self.setup_controls = []
        self.showing_result = False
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
        for var in (self.output_folder, self.format_var, self.fps_var, self.auto_adjust_fps_var,
                    self.video_bitrate_var, self.encoder_var):
            var.trace_add("write", self.refresh_output_summary)
        self.hotkey_var.trace_add("write", self.refresh_hotkey_summary)
        self.screenshot_hotkey_var.trace_add("write", self.refresh_hotkey_summary)
        # Сводка вкладки «Обзор» и подсказки вкладки «Файл» пересчитываются с
        # задержкой после любого изменения влияющих настроек.
        for var in (
            self.output_folder, self.format_var, self.fps_var, self.auto_adjust_fps_var,
            self.video_bitrate_var, self.encoder_var, self.mic_device_var,
            self.system_device_var, self.monitor_index_var,
            self.hotkey_var, self.pause_hotkey_var, self.screenshot_hotkey_var,
        ):
            var.trace_add("write", self.schedule_settings_overview_refresh)

        self.summary = ttk.Frame(main, padding=(7, 9), style="ScreenCard.TFrame")
        self.summary.pack(side="bottom", fill="x", pady=(14,0))
        self.summary.columnconfigure((0,2), weight=1, uniform="info")
        self.quality_button = SummaryButton(self.summary, self.root, "quality", self.open_profiles)
        self.quality_button.grid(row=0, column=0, sticky="ew")
        tk.Frame(self.summary, bg=BORDER, width=1).grid(row=0,column=1,sticky="ns",pady=4)
        self.destination_label = SummaryButton(self.summary, self.root, "folder", self.choose_folder)
        self.destination_label.grid(row=0,column=2,sticky="ew")
        self.setup_controls.extend((self.quality_button, self.destination_label))
        self.quick_menu = tk.Menu(self.quality_button, tearoff=0)
        self.free_caption = "Проверяю место…"
        self.disk_refresh_id = None
        self.refresh_output_summary()
        self.output_folder.trace_add("write", self.queue_disk_refresh)
        self.queue_disk_refresh()

        columns = ttk.Frame(main, style="Screen.TFrame")
        columns.pack(fill="both", expand=True)
        columns.columnconfigure((0,1), weight=1, uniform="setup")
        columns.rowconfigure(0, weight=1)
        self.capture_card = capture = ttk.Frame(columns, style="ScreenCard.TFrame", padding=(14, 12))
        capture.grid(row=0, column=0, sticky="nsew", padx=(0, 6))
        self.audio_card = audio = ttk.Frame(columns, style="ScreenCard.TFrame", padding=(14, 12))
        audio.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        head = ttk.Frame(capture, style="ScreenWhite.TFrame")
        head.pack(fill="x", pady=(0, 8))
        self.source_title = ttk.Label(head, text="Что записать", style="Section.TLabel")
        self.source_title.pack(side="left")
        modes = ttk.Frame(head, padding=3, style="ScreenModes.TFrame")
        modes.pack(side="right")
        self.use_monitor_button = ttk.Button(modes, text="  Монитор", image=icons.get("monitor"), compound="left",
                                             command=self.use_monitor_source, style="ScreenModeOn.TButton", cursor="hand2")
        self.use_monitor_button.pack(side="left")
        self.use_area_button = ttk.Button(modes, text="  Область", image=icons.get("area"), compound="left",
                                          command=self.use_area_source, style="ScreenMode.TButton", cursor="hand2")
        self.use_area_button.pack(side="left")
        source_row = ttk.Frame(capture, style="ScreenWhite.TFrame")
        source_row.pack(side="bottom",fill="x",pady=(7,0))
        self.choose_source_button = ttk.Button(source_row, text="Выбрать", command=self.choose_capture_source,
                                               style="Inline.TButton", cursor="hand2")
        self.choose_source_button.pack(side="right")
        self.monitor_menu = tk.Menu(self.choose_source_button, tearoff=0)
        self.setup_controls.extend((self.use_monitor_button, self.use_area_button, self.choose_source_button))
        ttk.Label(source_row, textvariable=self.source_summary, style="Caption.TLabel").pack(side="left")
        ttk.Label(source_row, textvariable=self.region_summary, style="Small.TLabel").pack(side="left", padx=(8,0))
        self.source_diagram = SourceDiagram(capture,self)
        self.source_diagram.pack(fill="both",expand=True)
        row = ttk.Frame(audio, style="ScreenWhite.TFrame")
        row.pack(fill="x", pady=(0,4))
        self.audio_title = ttk.Label(row, text="Звук в записи", style="Section.TLabel")
        self.audio_title.pack(side="left")
        self.check_audio_button = ttk.Button(row, text="  Обновить устройства", image=icons.get("refresh"),
                                             compound="left", command=self.toggle_inline_audio_check,
                                             style="Inline.TButton", cursor="hand2")
        self.check_audio_button.pack(side="right")
        self.setup_controls.append(self.check_audio_button)
        self.audio_rows = []
        self.main_audio_combos = {}
        self.main_audio_toggles = {}
        self.main_audio_switches = {}
        self.main_level_labels = {}
        self.last_enabled_audio_choice = {}
        for source, label, var, default, level, level_text in (
            ("mic", "Микрофон", self.mic_device_var, MIC_AUDIO_DEFAULT, self.mic_level_var, self.mic_level_text),
            ("system", "Звук компьютера", self.system_device_var, SYSTEM_AUDIO_DEFAULT, self.system_level_var, self.system_level_text),
        ):
            if source == "system":
                tk.Frame(audio,bg=SETTINGS_RULE,height=1).pack(fill="x",pady=(6,1))
            group = ttk.Frame(audio, style="ScreenWhite.TFrame")
            group.pack(fill="x", expand=True)
            row = ttk.Frame(group, style="ScreenWhite.TFrame")
            row.pack(fill="x", pady=(3, 4))
            icon = icons.get("mic" if source == "mic" else "speaker")
            ttk.Label(row, text=f"  {label}", image=icon, compound="left", style="ScreenWhite.TLabel").pack(side="left")
            enabled = tk.BooleanVar(value=var.get() != NO_AUDIO)
            toggle = ttk.Checkbutton(
                row, text="Вкл.", variable=enabled, width=5, cursor="hand2", style="ScreenSwitch.TCheckbutton",
                command=lambda s=source, v=var, d=default, e=enabled: self.toggle_main_audio(s, v, d, e),
            )
            toggle.pack(side="right")
            combo = ttk.Combobox(group, width=6, textvariable=var, state="readonly", style="Screen.TCombobox")
            combo.pack(fill="x")
            meter = ttk.Frame(group, style="ScreenWhite.TFrame")
            meter.pack(fill="x", pady=(4, 0))
            value = ttk.Label(meter, textvariable=level_text, style="ScreenWhite.TLabel", width=6, anchor="e")
            value.pack(side="right")
            self.main_level_labels[source] = value
            LevelMeter(meter, level).pack(side="left", padx=(0, 6), fill="x", expand=True)
            self.audio_rows.append((row, meter))
            self.setup_controls.append(toggle)
            self.main_audio_combos[source] = combo
            self.main_audio_toggles[source] = enabled
            self.main_audio_switches[source] = toggle
            var.trace_add("write", lambda *_args, s=source, v=var: self.refresh_main_audio(s, v))
            self.refresh_main_audio(source, var)
        self.refresh_main_audio_choices()
        self.recording_footer = ttk.Frame(self.body, style="ScreenWhite.TFrame", padding=(20, 13))
        self.recording_footer.pack(side="bottom", fill="x", before=main)
        self.footer_rule = tk.Frame(self.body, height=1, bg=BORDER)
        self.footer_rule.pack(side="bottom", fill="x", before=main)
        self.shot_button = ttk.Button(self.recording_footer, image=icons.get("camera"), compound="left",
                                      command=self.take_screenshot, style="Large.ScreenButton.TButton", cursor="hand2")
        self.shot_button.pack(side="left")
        self.trial_button = ttk.Button(self.recording_footer, text="  Проба 5 с", image=icons.get("trial"),
                                        compound="left", command=self.start_trial, cursor="hand2",
                                        style="Large.ScreenButton.TButton")
        self.trial_button.pack(side="left", padx=8)
        self.setup_controls.append(self.trial_button)
        self.start_button = ttk.Button(self.recording_footer, text="●  Начать запись", command=self.start_recording,
                                        style="Large.ScreenPrimary.TButton", cursor="hand2")
        self.start_button.pack(side="right")
        self.pause_button = ttk.Button(self.recording_footer, text="  Пауза", image=icons.get("pause"),
                                       compound="left", command=self.toggle_pause, state="disabled",
                                       style="Large.ScreenButton.TButton", cursor="hand2")
        self.stop_button = ttk.Button(self.recording_footer, text="  Стоп", image=icons.get("stop"),
                                      compound="left", command=self.stop_recording, state="disabled",
                                      style="Large.ScreenPrimary.TButton", cursor="hand2")
        self.recording_status = ttk.Frame(self.recording_footer, style="ScreenWhite.TFrame")
        ttk.Label(self.recording_status, textvariable=self.timer_var, style="Timer.TLabel").pack(side="left", padx=(0, 8))
        self.recorder_status_label = ttk.Label(self.recording_status, textvariable=self.rec_indicator_var,
                                               style="Caption.TLabel")
        self.recorder_status_label.pack(side="left", fill="x", expand=True)
        self.audio_issues = {}
        self.audio_issue_text = ""
        self.audio_warning = ttk.Label(main, style="ScreenWarnCanvas.TLabel", wraplength=560)
        self.refresh_hotkey_summary()
        self.status_var.trace_add("write", self.show_audio_issue)
        self.root.bind("<FocusIn>", self.refresh_system_appearance, add="+")
        self.create_recordings_tab(self.body)
        self.settings_page = ttk.Frame(self.body, padding=(22, 17), style="Screen.TFrame")
        self.settings_page_visible = False
        self.about_page = None
        self.root.bind("<Configure>", self.resize_recording_window, add="+")
        self.start_button.bind("<Map>", self._fit_first_layout, add="+")
        self.root.bind("<Unmap>", self.on_recorder_window_hidden, add="+")
        self.root.bind("<Map>", self.on_recorder_window_shown, add="+")
        self.rec_indicator_var.trace_add("write", self.update_recorder_controls)
        self.refresh_recording_source()
        appearance.paint_native(self.body, self.root.dark_ui)

    def update_navigation(self, event=None):
        width = event.width if event else self.root.winfo_width()
        scaled = width / max(1, self.root.winfo_fpixels("1i")/96)
        small = 1 < scaled < 795
        self.brand_label.configure(text="" if 1 < scaled < 640 else "  ZeTer Screen Recorder")
        for key,(button, line, title, icon) in self.tab_links.items():
            active = key == self.current_tab
            button.configure(style="NavOn.TButton" if active else "Nav.TButton",
                             text=title if small else "  "+title,
                             image="" if small else self.root.recorder_icons.get(icon, ""),
                             padding=(5 if small else 9,7))
            line.configure(bg=appearance.color(self.root, BLUE if active else PAPER))

    def change_appearance(self, *_):
        if not (self.is_recording or self.is_starting or self.is_finalizing or self._exiting):
            appearance.activate(self)

    def refresh_system_appearance(self, event):
        if event.widget is self.root and self.appearance_var.get()==appearance.THEMES[0]:
            self.change_appearance()

    def queue_disk_refresh(self, *_):
        if self.disk_refresh_id is not None:
            self.root.after_cancel(self.disk_refresh_id)
        self.free_caption = "Проверяю место…"
        self.destination_label.show(self.output_summary.get(), self.free_caption)
        self.disk_refresh_id = self.root.after(350, self.request_dashboard_space)

    def request_dashboard_space(self):
        self.disk_refresh_id = None
        if not (self.is_starting or self.is_recording or self.is_finalizing or self._exiting):
            self._request_settings_space(resolve_recording_output_folder(self.output_folder.get()))

    def open_profiles(self):
        if self.is_starting or self.is_recording or self.is_finalizing:
            return
        menu = self.quick_menu
        menu.delete(0, "end")
        for key in ("standard", "motion", "text", "economy", "maximum"):
            preset = QUALITY_PRESETS[key]
            menu.add_command(label=f"{self.profile_title(key)}   ·   {preset['summary']}",
                             command=lambda k=key: self.apply_quality_preset(k))
        menu.add_separator()
        menu.add_command(label="Формат файла…", command=lambda:self.open_video_preferences("file"))
        menu.add_command(label="Все параметры видео…", command=lambda:self.open_video_preferences("video"))
        menu.tk_popup(self.quality_button.winfo_rootx(), self.quality_button.winfo_rooty()+self.quality_button.winfo_height())

    def open_video_preferences(self, tab):
        self.show_settings_tab()
        self.select_settings_tab(tab)

    @staticmethod
    def profile_title(key):
        return QUALITY_PRESETS[key]["title"]

    def start_trial(self):
        if self.is_recording or self.is_starting or self.is_finalizing or self.capture_selection_active:
            return
        if self.capture_source == "area" and not self._pending_region:
            self.select_recording_area()
            return
        self._trial_requesting = True
        self._trial_start_perf = None
        try:
            self.start_recording()
            if self.is_starting:
                self._trial_start_perf = self.recording_start_requested_perf
        finally:
            self._trial_requesting = False

    def show_audio_issue(self, *_):
        text = self.status_var.get()
        if not self.is_recording:
            self.clear_audio_issue()
            if text.startswith(("Не удалось", "Нельзя", "Ошибка", "Скриншот сохранён")):
                self.notice.show(text[:135])
            return
        if "недоступен. Запись видео" in text:
            source = "mic" if text.startswith("Микрофон") else "system"
            self.audio_issues[source] = (self.live_audio_tracks or {}).get(source)
            if len(self.audio_issues) == 2:
                text = "Оба источника звука недоступны. Запись видео продолжается."
        elif not text.startswith(("Не удалось", "Ошибка", "Нельзя")):
            return
        self.display_recording_issue(text)

    def refresh_audio_issues(self):
        # A new segment can restore a failed source. Keep the final recording
        # warning owned by the audio pipeline, clear only the live indication.
        tracks = self.live_audio_tracks or {}
        stale = [key for key, failed in self.audio_issues.items() if tracks.get(key) is not failed]
        if not stale:
            return
        for key in stale:
            del self.audio_issues[key]
        if self.audio_issues:
            label = "Микрофон" if "mic" in self.audio_issues else "Системный звук"
            self.display_recording_issue(label + " недоступен. Запись видео продолжается.")
        else:
            self.clear_audio_issue()

    def display_recording_issue(self, text):
        self.audio_issue_text = text[:160]
        self.refresh_audio_captions()
        self.audio_warning.configure(text=self.audio_issue_text)
        self.audio_warning.pack(side="bottom", fill="x", pady=(7,0))
        if self.annotation_overlay:
            self.annotation_overlay.show_audio_issue(self.audio_issue_text)

    def clear_audio_issue(self):
        if not self.audio_issue_text:
            return
        self.audio_issue_text = ""
        self.audio_issues.clear()
        self.refresh_audio_captions()
        self.audio_warning.pack_forget()
        if self.annotation_overlay:
            self.annotation_overlay.show_audio_issue("")

    def refresh_audio_captions(self):
        for key in vars(self).get("main_level_labels", {}):
            self.set_audio_caption(key, self.main_audio_toggles[key].get())

    def set_audio_caption(self, source, enabled):
        failed = enabled and source in vars(self).get("audio_issues", ())
        self.main_audio_switches[source].configure(text="Сбой" if failed else "Вкл." if enabled else "Выкл.")
        label = vars(self).get("main_level_labels", {}).get(source)
        if label is not None:
            if failed:
                label.configure(textvariable="", text="Обрыв")
            else:
                label.configure(textvariable=getattr(self, source + "_level_text"))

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
        busy = self.is_recording or self.is_starting or self.is_finalizing
        for widget in (self.start_button, self.shot_button, self.trial_button, self.stop_button,
                       self.pause_button, self.recording_status):
            widget.pack_forget()
        if busy:
            if self.audio_issues and self.is_recording and not (self.is_paused or self.is_pause_transitioning):
                self.refresh_audio_issues()
            self.notice.cancel()
            self.stop_button.pack(side="right")
            self.pause_button.pack(side="right", padx=(6,8))
            self.shot_button.pack(side="left",padx=(0,10))
            self.recording_status.pack(side="left",fill="x", expand=True)
            self.summary.pack_forget()
        else:
            self.shot_button.pack(side="left")
            self.trial_button.pack(side="left", padx=8)
            self.start_button.pack(side="right")
            if not self.summary.winfo_manager():
                self.summary.pack(side="bottom",fill="x",pady=(14,0),before=self.main_content.pack_slaves()[0])
            self.clear_audio_issue()
        self.tab_recordings_button.configure(state="disabled" if busy else "normal")
        if self.is_recording and not self.is_finalizing:
            state = "disabled" if self.is_pause_transitioning else "normal"
            for switch in self.main_audio_switches.values():
                switch.configure(state=state)
        self.refresh_hotkey_summary()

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

    def _fit_first_layout(self, _event):
        if not hasattr(self, "_layout_ready"):
            self._layout_ready = True
            if getattr(self, "_resize_job", None) is not None:
                self.root.after_cancel(self._resize_job)
            self._apply_recording_window_resize()

    def resize_recording_window(self, event):
        if event.widget is not self.root or self._exiting:
            return
        size = event.width, event.height
        if getattr(self, "_layout_size", None) == size:
            return
        self._layout_size = size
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
        scaled = width / max(1, self.root.winfo_fpixels("1i")/96)
        small = scaled < 796
        tight = scaled < 715
        roomy = self.root.winfo_height() / max(1, self.root.winfo_fpixels("1i")/96) >= 540
        for card in (self.capture_card, self.audio_card):
            card.configure(padding=(18, 17) if roomy and not small else (13, 10))
        for row, meter in self.audio_rows:
            row.pack_configure(pady=(4, 9 if roomy else 4))
            meter.pack_configure(pady=(10 if roomy else 4, 0))
        self.main_content.configure(padding=(20, 18) if roomy and not small else (13, 10))
        self.summary.configure(padding=(8, 11) if roomy else (5, 5))
        self.recording_footer.configure(padding=(20, 14) if roomy else (15, 9))
        for title in (self.source_title, self.audio_title):
            title.configure(style="Caption.TLabel" if small else "Section.TLabel")
        for button, text, key in ((self.use_monitor_button,"Монитор","monitor"),
                                  (self.use_area_button,"Область","area")):
            button.configure(image="" if small else self.root.recorder_icons.get(key, ""),
                             text=text if small else "  "+text, padding=(6 if tight else 9,5), width=0)
        self.check_audio_button.configure(text="  Обновить" if tight else "  Обновить устройства")
        self.refresh_hotkey_summary()
        self.result_badge.configure(wraplength=max(180,width-100))
        self.audio_warning.configure(wraplength=max(180,width-80))

    def refresh_output_summary(self, *_args):
        folder = str(resolve_recording_output_folder(self.output_folder.get()))
        self.output_summary.set(folder)
        fps = self.fps_var.get()
        mbps = normalize_video_bitrate_mbps(self.video_bitrate_var.get())
        encoder = self.encoder_var.get()
        auto = self.auto_adjust_fps_var.get()
        key = next((k for k,p in QUALITY_PRESETS.items() if not auto and
                    (fps,str(mbps),encoder)==(p["fps"],p["bitrate"],p["encoder"])), None)
        title = self.profile_title(key) if key else "Свои параметры"
        rate = "FPS авто" if auto else f"{fps} кадр/с"
        size = estimate_recording_mb_per_minute(mbps)
        self.quality_button.show(title, f"{self.format_var.get().upper()} · {rate} · ≈ {size:.0f} МБ/мин")
        self.destination_label.show(folder, self.free_caption+" · Изменить папку")

    def refresh_hotkey_summary(self, *_args):
        hint = self.format_hotkey_label(self.hotkey_var.get()) if self.hotkey_var.get() else ""
        shot = self.format_hotkey_label(self.screenshot_hotkey_var.get()) if self.screenshot_hotkey_var.get() else ""
        self.hotkey_summary.set(hint)
        small = self.root.winfo_width() < 710 * max(1, self.root.winfo_fpixels("1i")/96)
        area = self.capture_source == "area" and not self._pending_region
        label = "Выделить область" if area else "●  Начать запись"
        self.start_button.configure(text=label if small or not hint else label+"     "+hint,
                                    style="Large.ScreenButton.TButton" if area else "Large.ScreenPrimary.TButton")
        self.shot_button.configure(text="  Скриншот" if small or not shot else "  Скриншот    "+shot)
        if area:
            self.trial_button.state(["disabled"])
        elif not (self.is_recording or self.is_finalizing or self.is_starting):
            self.trial_button.state(["!disabled"])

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
        self.set_audio_caption(source, enabled)
        if not (self.is_starting or self.is_recording or self.is_finalizing):
            self.main_audio_combos[source].configure(state="readonly" if enabled else "disabled")

    def toggle_main_audio(self, source, var, default, enabled):
        previous = var.get()
        if self.is_starting or self.is_finalizing or self.is_pause_transitioning:
            enabled.set(previous != NO_AUDIO)
            return
        active = enabled.get()
        choice = self.last_enabled_audio_choice.get(source, default)
        if choice not in self.main_audio_combos[source]["values"]:
            choice = default
        var.set(choice if active else NO_AUDIO)
        if self.is_recording:
            try:
                self.set_recording_audio(source, active)
            except Exception as exc:
                var.set(previous)
                enabled.set(previous != NO_AUDIO)
                self.status_var.set(f"Не удалось переключить звук: {exc}")
                self.log_exception("toggle_recording_audio." + source, exc)
                return
            if vars(self).get("audio_issue_text", "").startswith("Не удалось переключить звук") and not self.audio_issues:
                self.clear_audio_issue()
            getattr(self, source + "_level_var").set(0)
            getattr(self, source + "_level_text").set("0%" if active else "выкл.")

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
        region = self.capture_region if self.is_recording else self._pending_region
        uses_area = bool(region) if self.is_recording else self.capture_source == "area"
        self.use_monitor_button.configure(style="ScreenModeOn.TButton" if not uses_area else "ScreenMode.TButton")
        self.use_area_button.configure(style="ScreenModeOn.TButton" if uses_area else "ScreenMode.TButton")
        displays = self.get_monitor_rects()
        self.source_diagram.rects = displays
        self.source_diagram.schedule()
        if uses_area:
            self.source_summary.set("Область")
            self.region_summary.set(f"{region[2]} × {region[3]}" if region else "Не выбрана")
            self.choose_source_button.configure(text="Изменить" if region else "Выделить")
        else:
            index = self.get_configured_monitor_index(len(displays))
            _x, _y, width, height = displays[index]
            self.source_summary.set(f"Монитор {index + 1}")
            self.region_summary.set(f"{width} × {height}")
            self.choose_source_button.configure(text="Выбрать ▾")
        self.refresh_hotkey_summary()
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
        self.root.minsize(*self.recorder_minimum)
        self.show_recording_tab("setup")

    def show_recordings_tab(self):
        """Вкладка «Последние записи»: карточка последней записи и список файлов."""
        if self.is_starting or self.is_recording or self.is_finalizing:
            return
        self.show_recording_tab("recordings")
        self.show_recorder_window()

    def show_recording_tab(self, tab):
        """Переключает вкладки главного окна."""
        if self.current_tab == "recordings" and tab != "recordings":
            self.posters.cancel()
        self.current_tab = tab
        self.update_navigation()
        self.notice.cancel()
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
                appearance.paint_native(self.about_page, self.root.dark_ui)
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
        self._focus_result = True
        if self.is_recording or self.is_starting or self.is_finalizing:
            return
        self.show_recording_tab("recordings")
        self.show_recorder_window()


