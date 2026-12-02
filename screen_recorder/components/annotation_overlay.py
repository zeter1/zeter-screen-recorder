from ..shared import *
from ..gui_dispatch import AnnotationEscapeEvent, report_error
from .recorder_theme import BLUE, BLUE_SOFT, BORDER, GREEN, MUTED, PAPER, RED, TEXT, round_floating_window


class AnnotationOverlay:
    """Плавающая панель записи поверх экрана с инструментами рисования.

    Панель раскрывается при наведении/клике на маленький индикатор,
    умеет запускать/останавливать запись, ставить запись на паузу,
    продолжать запись и включать карандаш для пометок на экране.
    Маленький индикатор можно перетаскивать в любое место; положение
    сохраняется в settings.json.
    """

    PEN_COLORS = (("Красный", "red"), ("Жёлтый", "yellow"), ("Зелёный", "lime"),
                  ("Синий", "deepskyblue"), ("Белый", "white"))

    TRANSPARENT_COLOR = "#ff00ff"
    WDA_MONITOR = 0x00000001
    WDA_EXCLUDEFROMCAPTURE = 0x00000011

    def __init__(self, app, *, initialize=True):
        self.app = app
        self.root = app.root
        self._destroyed = False
        self._pen_generation = 0
        self._layer_show_token = 0
        self._layer_show_job = None
        self._layer_show_pending = False
        self._layer_rect = None
        self._incomplete_layers = set()
        self._owned_variable_traces = []

        self.overlay = None          # слой с видимыми линиями
        self.input_blocker = None    # прозрачный перехватчик кликов во время рисования
        self.bubble = None           # маленькая плавающая кнопка
        self.bubble_label = None
        self.bubble_menu = None
        self.bubble_size = 34
        self.bubble_position = (0, 0)
        self.toolbar = None          # раскрывающаяся панель
        self.canvas = None
        self.toolbar_pinned = False
        self.toolbar_shape_size = None
        self.bubble_shape_size = None
        self.bubble_hidden_for_toolbar = False
        self.toolbar_record_button = None
        self.toolbar_pause_button = None
        self.toolbar_stop_button = None
        self.toolbar_window_button = None
        self._esc_hotkey_handle = None

        self.last_x = None
        self.last_y = None
        self.pen_color = "yellow"
        self.pen_width = 5
        self.pen_active = False
        self.mouse_is_down = False

        self.bubble_rect = (0, 0, 0, 0)
        self.toolbar_rect = (0, 0, 0, 0)
        self._rect_lock = threading.Lock()
        self.toolbar_visible = False
        self.bubble_hover = False
        self.toolbar_hover = False
        self._toolbar_hide_job = None
        self._toolbar_hide_generation = 0
        self._toolbar_record_action = None
        self._toolbar_record_job = None
        self._toolbar_record_running = None
        self._toolbar_layout_job = None
        self._toolbar_settle_job = None
        self._toolbar_last_size = None
        self._topmost_job = None
        self._rect_job = None
        self._bubble_feedback_job = None
        self._drag_start = None
        self._drag_window_start = None
        self._drag_moved = False

        if initialize:
            self.initialize_ui()

    def initialize_ui(self):
        # The App facade publishes ownership before creating Tk resources.
        if self._destroyed:
            raise RuntimeError("Annotation overlay already destroyed")
        self.create_bubble()
        self.update_control_rects()
        self.keep_controls_on_top()

    # -------------------- Windows helpers --------------------

    def is_windows(self):
        return os.name == "nt"

    def make_window_not_recorded(self, window):
        """Просим Windows не показывать служебное окно в захвате экрана.

        Используем только для невидимого окна-перехватчика мыши.
        Индикатор и плавающая панель не исключаются: они должны быть видны в записи.
        """
        if not self.is_windows() or not window:
            return False
        try:
            window.update_idletasks()
            hwnd = int(window.winfo_id())
            user32 = ctypes.windll.user32

            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            try:
                get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
                set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
                get_long.restype = ctypes.c_ssize_t
                get_long.argtypes = [wintypes.HWND, ctypes.c_int]
                set_long.restype = ctypes.c_ssize_t
                set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
                style = get_long(hwnd, GWL_EXSTYLE)
                style = (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW
                set_long(hwnd, GWL_EXSTYLE, style)
            except Exception:
                pass

            try:
                user32.SetWindowDisplayAffinity.argtypes = [wintypes.HWND, wintypes.DWORD]
                user32.SetWindowDisplayAffinity.restype = wintypes.BOOL
            except Exception:
                pass

            result = user32.SetWindowDisplayAffinity(hwnd, self.WDA_EXCLUDEFROMCAPTURE)
            if not result:
                result = user32.SetWindowDisplayAffinity(hwnd, self.WDA_MONITOR)
            return bool(result)
        except Exception:
            return False

    # -------------------- UI windows --------------------

    def _desktop_rect(self):
        x, y, w, h = map(int, self.app.get_virtual_screen_rect())
        if w <= 0 or h <= 0:
            raise RuntimeError("Invalid virtual desktop extent")
        return x, y, w, h

    @staticmethod
    def _set_layer_geometry(window, rect):
        x, y, w, h = rect
        # The first '+' selects absolute left/top offsets, even for negative values.
        window.geometry(f"{w}x{h}+{x}+{y}")

    @staticmethod
    def _verify_layer_geometry(window, rect):
        window.update_idletasks()
        actual = (window.winfo_rootx(), window.winfo_rooty(),
                  window.winfo_width(), window.winfo_height())
        if actual != rect:
            raise RuntimeError(f"Annotation layer geometry mismatch: {actual} != {rect}")

    def _release_drawing_window(self, attr):
        window = getattr(self, attr, None)
        if window is None:
            return True
        try:
            window.withdraw()
        except Exception as exc:
            report_error(self.app, "annotation.withdraw." + attr, exc)
        try:
            window.destroy()
        except Exception as exc:
            report_error(self.app, "annotation.destroy." + attr, exc)
            try:
                if window.winfo_exists():
                    return False
            except Exception:
                return False
        setattr(self, attr, None)
        getattr(self, "_incomplete_layers", set()).discard(attr)
        if attr == "overlay":
            self.canvas = None
        return True

    def _create_drawing_window(self, attr, initialize):
        # A failed initialization is never reusable, even if cleanup failed.
        pending = getattr(self, "_incomplete_layers", set())
        self._incomplete_layers = pending
        if getattr(self, attr) is not None:
            if attr not in pending:
                return
            if not self._release_drawing_window(attr):
                raise RuntimeError("Previous annotation window is still owned")
        pending.add(attr)
        try:
            setattr(self, attr, tk.Toplevel(self.root))
            getattr(self, attr).withdraw()
            initialize()
        except Exception as exc:
            self._release_drawing_window(attr)
            raise RuntimeError(f"Cannot initialize annotation window: {attr}") from exc
        pending.discard(attr)

    def create_overlay(self):
        self._create_drawing_window("overlay", self._initialize_overlay)

    def _initialize_overlay(self):
        """Прозрачный слой, где видны только нарисованные линии."""
        self.overlay.title("Слой рисования")
        self.overlay.overrideredirect(True)
        self.overlay.configure(bg=self.TRANSPARENT_COLOR)
        self.overlay.attributes("-topmost", True)

        self._set_layer_geometry(self.overlay, self._desktop_rect())
        self.overlay.wm_attributes("-transparentcolor", self.TRANSPARENT_COLOR)

        self.canvas = tk.Canvas(
            self.overlay,
            bg=self.TRANSPARENT_COLOR,
            highlightthickness=0,
            bd=0,
            cursor="pencil",
        )
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self.start_draw_event)
        self.canvas.bind("<B1-Motion>", self.move_draw_event)
        self.canvas.bind("<ButtonRelease-1>", self.end_draw_event)
        self.canvas.bind("<ButtonPress-2>", self.block_event)
        self.canvas.bind("<ButtonPress-3>", self.block_event)
        self.canvas.bind("<MouseWheel>", self.block_event)
        self.overlay.bind("<Escape>", self.handle_escape_key)
        self.overlay.withdraw()

    def create_input_blocker(self):
        self._create_drawing_window("input_blocker", self._initialize_input_blocker)

    def _initialize_input_blocker(self):
        """Прозрачное окно-перехватчик кликов.

        Оно включается только когда карандаш выбран. Пока карандаш не выбран,
        кликать по экрану можно как обычно.
        """
        self.input_blocker.title("Перехват мыши для карандаша")
        self.input_blocker.overrideredirect(True)
        self.input_blocker.configure(bg="black")
        self.input_blocker.attributes("-topmost", True)
        self.input_blocker.attributes("-alpha", 0.01)
        self._set_layer_geometry(self.input_blocker, self._desktop_rect())
        self.input_blocker.configure(cursor="pencil")
        self.input_blocker.bind("<ButtonPress-1>", self.start_draw_event)
        self.input_blocker.bind("<B1-Motion>", self.move_draw_event)
        self.input_blocker.bind("<ButtonRelease-1>", self.end_draw_event)
        self.input_blocker.bind("<ButtonPress-2>", self.block_event)
        self.input_blocker.bind("<ButtonPress-3>", self.block_event)
        self.input_blocker.bind("<MouseWheel>", self.block_event)
        self.input_blocker.bind("<Escape>", self.handle_escape_key)
        self.input_blocker.update_idletasks()
        self.make_window_not_recorded(self.input_blocker)
        self.input_blocker.withdraw()

    def get_bubble_size(self):
        try:
            if hasattr(self.app, "floating_panel_size_var"):
                return normalize_floating_panel_size(self.app.floating_panel_size_var.get())
        except Exception:
            pass
        try:
            return normalize_floating_panel_size(getattr(self.app, "settings", {}).get("floating_panel_size", 34))
        except Exception:
            return 34

    @staticmethod
    def get_bubble_font_size(size):
        try:
            return max(11, min(34, int(round(int(size) * 0.48))))
        except Exception:
            return 16

    def get_work_area_for_position(self, x=None, y=None, size=None):
        """Возвращает рабочую область ближайшего монитора без панели задач."""
        screen_w = max(1, int(self.root.winfo_screenwidth()))
        screen_h = max(1, int(self.root.winfo_screenheight()))
        fallback = (0, 0, screen_w, screen_h)
        if not self.is_windows():
            return fallback
        try:
            class MonitorInfo(ctypes.Structure):
                _fields_ = [
                    ("cbSize", wintypes.DWORD),
                    ("rcMonitor", wintypes.RECT),
                    ("rcWork", wintypes.RECT),
                    ("dwFlags", wintypes.DWORD),
                ]

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.MonitorFromPoint.argtypes = [wintypes.POINT, wintypes.DWORD]
            user32.MonitorFromPoint.restype = wintypes.HANDLE
            user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MonitorInfo)]
            user32.GetMonitorInfoW.restype = wintypes.BOOL

            panel_size = max(1, int(size or self.bubble_size or 1))
            point_x = int(x) + panel_size // 2 if x is not None else screen_w // 2
            point_y = int(y) + panel_size // 2 if y is not None else screen_h // 2
            monitor = user32.MonitorFromPoint(wintypes.POINT(point_x, point_y), 0x00000002)
            info = MonitorInfo()
            info.cbSize = ctypes.sizeof(MonitorInfo)
            if monitor and user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                work = info.rcWork
                area = (int(work.left), int(work.top), int(work.right), int(work.bottom))
                if area[2] > area[0] and area[3] > area[1]:
                    return area
        except Exception:
            pass
        return fallback

    @staticmethod
    def clamp_panel_position(x, y, size, work_area, padding=8):
        """Не даёт плавающей кнопке уйти под taskbar или за край монитора."""
        left, top, right, bottom = [int(value) for value in work_area]
        size = max(1, int(size))
        padding = max(0, int(padding))
        min_x = left + padding
        min_y = top + padding
        max_x = right - size - padding
        max_y = bottom - size - padding
        if max_x < min_x:
            min_x = max_x = left
        if max_y < min_y:
            min_y = max_y = top
        return (
            max(min_x, min(max_x, int(x))),
            max(min_y, min(max_y, int(y))),
        )

    def apply_bubble_size(self):
        """Применяет новый размер плавающей кнопки без пересоздания панели."""
        if not self.bubble:
            return
        size = self.get_bubble_size()
        try:
            x, y = self.bubble_position
            work_area = self.get_work_area_for_position(x, y, size)
            x, y = self.clamp_panel_position(x, y, size, work_area)
            self.bubble_position = (x, y)
            self.bubble.geometry(f"{size}x{size}+{x}+{y}")
            self.bubble_size = size
            if self.bubble_label:
                self.bubble_label.configure(font=("Segoe UI", self.get_bubble_font_size(size), "bold"))
            if self.toolbar_visible:
                self.place_toolbar_near_bubble()
            self.update_control_rects_now()
        except Exception:
            pass

    def create_bubble(self):
        self.bubble = tk.Toplevel(self.root)
        self.bubble.withdraw()
        self.bubble.title("Плавающая панель записи")
        self.bubble.overrideredirect(True)
        self.bubble.attributes("-topmost", True)
        self.bubble.configure(bg=PAPER, highlightthickness=1, highlightbackground=BORDER)

        size = self.get_bubble_size()
        self.bubble_size = size
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        default_x = max(0, screen_w - size - 22)
        default_y = 22
        try:
            x = int(getattr(self.app, "settings", {}).get("floating_panel_x", default_x))
            y = int(getattr(self.app, "settings", {}).get("floating_panel_y", default_y))
        except Exception:
            x, y = default_x, default_y
        requested_x, requested_y = x, y
        work_area = self.get_work_area_for_position(x, y, size)
        x, y = self.clamp_panel_position(x, y, size, work_area)
        self.bubble_position = (x, y)
        self.bubble.geometry(f"{size}x{size}+{x}+{y}")

        position_clamped = (x, y) != (requested_x, requested_y)
        try:
            self.app.diagnostic_log("floating_panel_geometry_initialized", {
                "requested_position": [requested_x, requested_y],
                "actual_position": [x, y],
                "size": size,
                "work_area": list(work_area),
                "position_clamped": position_clamped,
                "reason": "keep_panel_outside_taskbar_and_inside_monitor_work_area",
            }, level="WARN" if position_clamped else "INFO")
        except Exception:
            pass
        if position_clamped:
            try:
                self.app.settings["floating_panel_x"] = x
                self.app.settings["floating_panel_y"] = y
                self.app.schedule_save_settings()
            except Exception:
                pass

        self.bubble_label = tk.Label(
            self.bubble,
            text="●",
            bg=PAPER,
            fg=BLUE,
            font=("Segoe UI", self.get_bubble_font_size(size), "bold"),
            cursor="hand2",
        )
        self.bubble_label.pack(fill="both", expand=True)
        self.bubble_menu = tk.Menu(self.bubble, tearoff=0)
        self.bubble_menu.add_command(label="Закрыть", command=self.exit_app_from_bubble)
        for widget in (self.bubble, self.bubble_label):
            widget.bind("<Enter>", self.on_bubble_enter)
            widget.bind("<Leave>", self.on_bubble_leave)
            widget.bind("<ButtonPress-1>", self.start_drag_controls)
            widget.bind("<B1-Motion>", self.drag_controls)
            widget.bind("<ButtonRelease-1>", self.end_drag_controls)
            widget.bind("<ButtonPress-3>", self.show_bubble_context_menu)

        self.bubble.bind("<Configure>", self.on_bubble_configure, add="+")
        self.bubble.deiconify()

    def on_bubble_configure(self, event):
        if event.widget is self.bubble:
            shape = (event.width, event.height)
            if self.bubble_shape_size != shape and min(shape) > 1:
                self.bubble_shape_size = shape
                round_floating_window(self.bubble, *shape, radius=min(12, min(shape) // 3))

    def show_bubble_context_menu(self, event):
        """Показывает меню полного выхода по правому клику на плавающей кнопке."""
        if not self.bubble_menu:
            return "break"
        self.bubble_hover = True
        try:
            self.bubble_menu.tk_popup(int(event.x_root), int(event.y_root))
        finally:
            try:
                self.bubble_menu.grab_release()
            except Exception:
                pass
            self.bubble_hover = False
            self.schedule_toolbar_hide()
        return "break"

    def exit_app_from_bubble(self):
        """Закрывает не только панель, а всё приложение и его дочерние процессы."""
        try:
            self.hide_toolbar()
        except Exception:
            pass
        self.root.after_idle(self.app.exit_app)

    def show_screenshot_feedback(self, success=True):
        """Коротко подтверждает снимок на самой плавающей кнопке."""
        if not self.bubble_label:
            return
        if self._bubble_feedback_job:
            try:
                self.root.after_cancel(self._bubble_feedback_job)
            except Exception:
                pass
            self._bubble_feedback_job = None
        try:
            self.bubble_label.configure(
                text="✓" if success else "!",
                fg=GREEN if success else "#8a5521",
            )
        except Exception:
            return

        def restore():
            if getattr(self, "_destroyed", False):
                return
            self._bubble_feedback_job = None
            try:
                if self.bubble_label:
                    self.update_bubble_indicator()
            except Exception:
                pass

        self._bubble_feedback_job = self.root.after(900, restore)

    def create_toolbar(self):
        self.toolbar = tk.Toplevel(self.root)
        self.toolbar.withdraw()
        self.toolbar.title("Плавающая панель записи")
        self.toolbar.overrideredirect(True)
        self.toolbar.attributes("-topmost", True)
        self.toolbar.resizable(False, False)
        self.toolbar.configure(bg=PAPER, highlightthickness=1, highlightbackground=BORDER)
        self.toolbar.bind("<Escape>", self.handle_escape_key)
        self.toolbar.bind("<Enter>", self.on_toolbar_enter)
        self.toolbar.bind("<Leave>", self.on_toolbar_leave)
        self.toolbar.bind("<Configure>", self.on_toolbar_configure)

        frame = tk.Frame(self.toolbar, bg=PAPER)
        self.toolbar_row = frame
        frame.pack(fill="both", expand=True, padx=8, pady=7)
        frame.bind("<ButtonPress-1>", self.start_drag_controls)
        frame.bind("<B1-Motion>", self.drag_controls)
        frame.bind("<ButtonRelease-1>", self.end_drag_controls)

        self.status_label = tk.Label(
            frame, textvariable=self.app.rec_indicator_var, bg=PAPER, fg=TEXT,
            font=("Segoe UI", 9, "bold"),
        )
        self.status_label.pack(side="left", padx=(0, 6))
        title = tk.Label(
            frame, textvariable=self.app.timer_var, bg=PAPER, fg=TEXT,
            font=("Consolas", 11, "bold"), cursor="fleur",
        )
        title.pack(side="left", padx=(0, 7))
        self.timer_label = title
        if not getattr(self, "_status_trace_installed", False):
            # «Готово к записи» в покое не показываем: на панели это лишний шум.
            self.add_owned_variable_trace(self.app.rec_indicator_var, self.update_status_label)
            self._status_trace_installed = True
        self.update_status_label()
        title.bind("<ButtonPress-1>", self.start_drag_controls)
        title.bind("<B1-Motion>", self.drag_controls)
        title.bind("<ButtonRelease-1>", self.end_drag_controls)

        icons = self.root.recorder_icons

        def action(label, command, style="ScreenButton.TButton", icon=None):
            button = ttk.Button(frame, text=label, command=command, style=style, image=icons.get(icon),
                                compound="left", cursor="hand2")
            button.pack(side="left", padx=2)
            return button

        self.toolbar_pause_button = action("  Пауза", self.toggle_recording_pause_from_toolbar, icon="pause")
        self.toolbar_record_button = action("●  Запись", self.toggle_recording_from_toolbar, "ScreenPrimary.TButton")
        self.toolbar_stop_button = self.toolbar_record_button
        self.toolbar_region_button = action("  Записать область", self.select_region_from_toolbar)
        self.toolbar_window_button = action("Главное окно", self.app.show_recorder_window)
        self.toolbar_tools_button = action("  Инструменты ▾", self.toggle_toolbar_tools)
        # Настройки доступны и с панели: не нужно искать главное окно.
        self.toolbar_settings_button = action("  Настройки", self.app.open_settings_window, icon="settings")

        # Выбор микрофона и звука компьютера плюс их уровни — сверху панели,
        # чтобы не открывать главное окно ради проверки звука.
        self.audio_row = tk.Frame(self.toolbar, bg=PAPER)
        self.audio_row.pack(fill="x", padx=10, pady=(6, 0), before=self.toolbar_row)
        self.panel_audio_combos = {}
        self.panel_audio_switches = {}
        self.panel_audio_toggles = {}
        self.mic_meter_text = tk.StringVar(self.root)
        self.system_meter_text = tk.StringVar(self.root)

        def audio_line(source, icon_name, caption, default):
            row = tk.Frame(self.audio_row, bg=PAPER)
            row.pack(fill="x", pady=1)
            tk.Label(row, text=caption, image=icons.get(icon_name), compound="left",
                     bg=PAPER, fg=MUTED, font=("Segoe UI", 9), width=16, anchor="w").pack(side="left")
            device_var = getattr(self.app, f"{source}_device_var", None)
            enabled = tk.BooleanVar(self.root, bool(device_var is not None and device_var.get() != NO_AUDIO))
            self.panel_audio_toggles[source] = enabled
            switch = ttk.Checkbutton(
                row, text="Вкл.", variable=enabled, style="ScreenSwitch.TCheckbutton", cursor="hand2",
                command=lambda s=source, v=device_var, d=default, e=enabled: self.toggle_panel_audio(s, v, d, e),
            )
            switch.pack(side="left", padx=(4, 8))
            self.panel_audio_switches[source] = switch
            combo = ttk.Combobox(row, textvariable=device_var, state="readonly",
                                 style="Screen.TCombobox", width=42)
            combo.pack(side="left")
            self.panel_audio_combos[source] = combo
            level_var = getattr(self.app, f"{source}_level_var", None)
            if level_var is not None:
                ttk.Progressbar(row, orient="horizontal", maximum=100, length=80,
                                variable=level_var,
                                style="Screen.Horizontal.TProgressbar").pack(side="left", padx=(8, 4))
            tk.Label(row, textvariable=getattr(self, f"{source}_meter_text"), bg=PAPER, fg=TEXT,
                     width=5, anchor="e", font=("Segoe UI", 9, "bold")).pack(side="left")

        audio_line("mic", "mic", "  Микрофон", MIC_AUDIO_DEFAULT)
        audio_line("system", "speaker", "  Звук компьютера", SYSTEM_AUDIO_DEFAULT)

        def refresh_meter_text(*_args):
            if getattr(self, "_destroyed", False):
                return
            try:
                for source in ("mic", "system"):
                    device_var = getattr(self.app, f"{source}_device_var", None)
                    level_text = getattr(self.app, f"{source}_level_text", None)
                    target = getattr(self, f"{source}_meter_text", None)
                    if device_var is None or level_text is None or target is None:
                        continue
                    target.set(level_text.get() if device_var.get() != NO_AUDIO else "выкл.")
                    toggle = self.panel_audio_toggles.get(source)
                    if toggle is not None:
                        toggle.set(device_var.get() != NO_AUDIO)
            except (tk.TclError, RuntimeError):
                pass

        for var_name in ("mic_level_text", "system_level_text", "mic_device_var", "system_device_var"):
            var = getattr(self.app, var_name, None)
            if var is not None:
                self.add_owned_variable_trace(var, refresh_meter_text)
        refresh_meter_text()

        # Панель обновляет списки устройств вместе с главным окном.
        extra = getattr(self.app, "extra_audio_combos", None)
        if extra is None:
            extra = {}
            self.app.extra_audio_combos = extra
        for source, combo in self.panel_audio_combos.items():
            extra[source] = combo
        try:
            self.app.refresh_main_audio_choices()
        except Exception:
            pass

        self.toolbar_tools = tk.Frame(self.toolbar, bg=PAPER, padx=10, pady=8)
        self.toolbar_tools_visible = False
        tk.Frame(self.toolbar_tools, bg=BORDER, height=1).pack(fill="x", pady=(0, 8))

        drawing = tk.Frame(self.toolbar_tools, bg=PAPER)
        drawing.pack(fill="x")
        self.pencil_button = ttk.Button(
            drawing, text="  Карандаш: выкл.", image=icons.get("pen"), compound="left",
            command=self.toggle_pencil, style="ScreenButton.TButton", cursor="hand2",
        )
        self.pencil_button.pack(side="left", padx=(0, 12))
        self.color_var = tk.StringVar(self.root, self.pen_color)
        self.color_name_var = tk.StringVar(self.root)
        tk.Label(drawing, textvariable=self.color_name_var, width=13, anchor="w",
                 bg=PAPER, fg=MUTED, font=("Segoe UI", 9)).pack(side="left", padx=(0, 4))
        palette = tk.Frame(drawing, bg=PAPER)
        palette.pack(side="left", padx=(0, 14))
        style = ttk.Style(self.root)
        style.configure("ScreenSwatch.TRadiobutton", background=PAPER, padding=2)
        style.map("ScreenSwatch.TRadiobutton", background=[("active", PAPER)])
        style.layout("ScreenSwatch.TRadiobutton", [
            ("Radiobutton.padding", {"sticky": "nswe", "children": [
                ("Radiobutton.focus", {"sticky": "nswe", "children": [
                    ("Radiobutton.label", {"sticky": "nswe"})
                ]})
            ]})
        ])
        factor = max(1.0, float(self.root.tk.call("tk", "scaling")) / (96 / 72))
        size = round(28 * factor)
        # Общая focus-рамка центрирует подпись и переключатель в одной строке.
        # Отдельные соседние focus/indicator давали разный вертикальный отступ.
        switch_style = "ScreenToolsSwitch.TCheckbutton"
        style.configure(switch_style, background=PAPER, foreground=MUTED,
                        font=("Segoe UI", 9), padding=(1, 2))
        style.map(switch_style, background=[("active", PAPER)])
        self.switch_images = []
        if (Image is not None and ImageDraw is not None and ImageTk is not None
                and "ScreenToolsSwitch.indicator" not in style.element_names()):
            width, height = round(32 * factor), round(18 * factor)
            gap = round(8 * factor)
            for enabled in (False, True):
                # Прозрачный отступ входит в размер элемента, а не в padding его детей.
                image = Image.new("RGBA", ((width + gap) * 3, height * 3))
                draw = ImageDraw.Draw(image)
                draw.rounded_rectangle((gap * 3, 3, (width + gap) * 3 - 1, height * 3 - 4),
                                       radius=height * 3 // 2, fill=BLUE if enabled else "#e8ebf3",
                                       outline=BLUE if enabled else BORDER, width=3)
                thumb = height - 6
                x = gap + (width - thumb - 3 if enabled else 3)
                draw.ellipse((x * 3, 9, (x + thumb) * 3, (3 + thumb) * 3),
                             fill=PAPER if enabled else MUTED)
                self.switch_images.append(ImageTk.PhotoImage(
                    image.resize((width + gap, height), Image.Resampling.LANCZOS), master=self.root))
            if "ScreenToolsSwitch.indicator" not in style.element_names():
                style.element_create("ScreenToolsSwitch.indicator", "image", self.switch_images[0],
                                     ("selected", self.switch_images[1]), padding=(8, 0, 0, 0))
            # Ttk-элемент живёт до закрытия root, в том числе после пересоздания панели.
            self.root.recorder_toolbar_switch_images = self.switch_images
            style.layout(switch_style, [
                ("Checkbutton.padding", {"sticky": "nswe", "children": [
                    ("Checkbutton.focus", {"sticky": "nswe", "children": [
                        ("Checkbutton.label", {"side": "left", "sticky": ""}),
                        ("ScreenToolsSwitch.indicator", {"side": "right", "sticky": ""})
                    ]})
                ]})
            ])
        self.color_images = []
        self.color_buttons = {}
        for label, color in self.PEN_COLORS:
            options = {}
            if Image is not None and ImageDraw is not None and ImageTk is not None:
                photos = []
                for selected in (False, True):
                    image = Image.new("RGB", (size * 3, size * 3), PAPER)
                    draw = ImageDraw.Draw(image)
                    if selected:
                        draw.ellipse((2, 2, size * 3 - 3, size * 3 - 3), outline=BLUE, width=5)
                    inset = 5 * 3
                    draw.ellipse((inset, inset, size * 3 - inset - 1, size * 3 - inset - 1),
                                 fill=color, outline=BORDER, width=3)
                    if selected:
                        ink = TEXT if color in ("yellow", "lime", "white", "deepskyblue") else PAPER
                        draw.line(tuple(round(v * size * 3) for v in (.35, .50, .46, .62, .68, .37)),
                                  fill=ink, width=max(3, round(size * .24)))
                    photos.append(ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS), master=self.root))
                self.color_images.extend(photos)
                options = {"image": (photos[0], "selected", photos[1]), "compound": "image"}
            button = ttk.Radiobutton(
                palette, text=label, variable=self.color_var, value=color,
                command=lambda c=color: self.set_color(c), style="ScreenSwatch.TRadiobutton",
                cursor="hand2", takefocus=True, **options,
            )
            button.pack(side="left", padx=1)
            self.color_buttons[color] = button

        tk.Label(drawing, text="Толщина", bg=PAPER, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=(0, 8))
        style.configure("ScreenPen.Horizontal.TScale", background=PAPER, troughcolor=BLUE_SOFT)
        self.width_scale = ttk.Scale(
            drawing, from_=2, to=18, orient="horizontal", length=round(130 * factor),
            value=self.pen_width, command=self.set_width, style="ScreenPen.Horizontal.TScale",
            cursor="hand2", takefocus=True,
        )
        self.width_scale.pack(side="left", fill="x", expand=True)
        self.width_label_var = tk.StringVar(self.root, f"{self.pen_width} px")
        tk.Label(drawing, textvariable=self.width_label_var, width=5, anchor="e",
                 bg=PAPER, fg=TEXT, font=("Segoe UI", 9)).pack(side="left", padx=(8, 0))
        self.app._install_scale_click_to_position(self.width_scale, from_value=2, to_value=18,
                                                 on_change=self.set_width)

        actions = tk.Frame(self.toolbar_tools, bg=PAPER)
        actions.pack(fill="x", pady=(8, 0))
        self.toolbar_clear_button = ttk.Button(
            actions, text="Очистить рисунки", command=self.clear_drawings,
            style="ScreenButton.TButton", cursor="hand2",
        )
        self.toolbar_clear_button.pack(side="left")
        self.pen_hint_var = tk.StringVar(self.root)
        tk.Label(actions, textvariable=self.pen_hint_var, bg=PAPER, fg=MUTED,
                 font=("Segoe UI", 9)).pack(side="left", padx=12)
        self.pin_var = tk.BooleanVar(self.root, self.toolbar_pinned)
        self.pin_button = ttk.Checkbutton(
            actions, text="Не скрывать панель", variable=self.pin_var,
            command=self.toggle_toolbar_pin, style=switch_style, cursor="hand2",
        )
        self.pin_button.pack(side="right")
        self.webcam_var = tk.BooleanVar(self.root, False)
        self.webcam_button = ttk.Checkbutton(
            actions, text="Веб-камера", variable=self.webcam_var,
            command=self.toggle_webcam_preview_from_toolbar, style=switch_style, cursor="hand2",
        )
        self.webcam_button.pack(side="right", padx=(0, 16))
        self.update_tool_controls()

    # -------------------- Bubble / toolbar behaviour --------------------

    def on_bubble_enter(self, _event=None):
        self.bubble_hover = True
        # Если панель уже планировала спрятаться, отменяем: курсор вернулся.
        # Иначе панель могла закрыться прямо под мышью, и кнопки «не нажимались».
        self._cancel_toolbar_hide()
        self.show_toolbar()

    def on_bubble_leave(self, _event=None):
        self.bubble_hover = False
        self.schedule_toolbar_hide()

    def toggle_panel_audio(self, source, device_var, default, enabled):
        """Включает и выключает источник звука прямо с плавающей панели."""
        try:
            if self.app.is_recording or self.app.is_starting or self.app.is_finalizing:
                # Во время записи устройства менять нельзя — возвращаем переключатель.
                if device_var is not None:
                    toggle = self.panel_audio_toggles.get(source)
                    if toggle is not None:
                        toggle.set(device_var.get() != NO_AUDIO)
                return
            if device_var is None:
                return
            combo = self.panel_audio_combos.get(source)
            values = list(combo.cget("values")) if combo is not None else []
            remembered = getattr(self.app, "last_enabled_audio_choice", {}) or {}
            choice = remembered.get(source, default)
            if values and choice not in values:
                choice = default
            device_var.set(choice if enabled.get() else NO_AUDIO)
        except (tk.TclError, RuntimeError):
            pass

    def on_toolbar_enter(self, _event=None):
        self.toolbar_hover = True
        self._cancel_toolbar_hide()

    def on_toolbar_leave(self, _event=None):
        self.toolbar_hover = False
        self.schedule_toolbar_hide()

    def _cancel_toolbar_hide(self):
        # Invalidate first; after_cancel may fail or the callback may be queued.
        self._toolbar_hide_generation = getattr(self, "_toolbar_hide_generation", 0) + 1
        job = getattr(self, "_toolbar_hide_job", None)
        self._toolbar_hide_job = None
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception as exc:
                report_error(self.app, "annotation.cancel_toolbar_hide", exc)

    def schedule_toolbar_hide(self):
        if getattr(self, "_destroyed", False):
            return
        # Автоскрытие работает и во время записи: пользователь видит маленький
        # индикатор ●, а раскрытая панель не занимает лишнее место на экране.
        # Задержка 1 секунда даёт время перевести мышь с индикатора на кнопки:
        # при 650 мс панель часто закрывалась прямо под курсором.
        self._cancel_toolbar_hide()
        generation = self._toolbar_hide_generation
        try:
            job = self.root.after(1000, lambda: self.hide_toolbar_if_not_hovered(generation))
        except Exception as exc:
            self._cancel_toolbar_hide()
            report_error(self.app, "annotation.schedule_toolbar_hide", exc)
        else:
            if generation == self._toolbar_hide_generation:
                self._toolbar_hide_job = job

    def hide_toolbar_if_not_hovered(self, generation=None):
        if getattr(self, "_destroyed", False):
            return
        if generation is not None:
            if (generation != getattr(self, "_toolbar_hide_generation", 0)
                    or not self._toolbar_owner_current()):
                return
            # Claim this callback once, without cancelling the currently running job.
            self._toolbar_hide_generation += 1
            self._toolbar_hide_job = None
        else:
            self._cancel_toolbar_hide()
        if self.toolbar_pinned or self.bubble_hover or self.toolbar_hover:
            return
        self.hide_toolbar()

    def show_toolbar(self):
        if getattr(self, "_destroyed", False):
            return
        if not self.toolbar:
            self.create_toolbar()
        self.update_record_controls()
        self.toolbar_visible = True
        self.place_toolbar_near_bubble()
        # На панели видно уровни звука — просим индикаторы поработать.
        try:
            self.app.touch_audio_meters()
        except Exception:
            pass

    def on_toolbar_configure(self, event):
        if event.widget is self.toolbar:
            shape = (event.width, event.height)
            if self.toolbar_shape_size != shape:
                self.toolbar_shape_size = shape
                round_floating_window(self.toolbar, *shape, radius=11)
            self.update_control_rects_now()

    def hide_toolbar(self):
        self._cancel_toolbar_hide()
        if self._toolbar_layout_job:
            self.root.after_cancel(self._toolbar_layout_job)
            self._toolbar_layout_job = None
        if self._toolbar_settle_job:
            try:
                self.root.after_cancel(self._toolbar_settle_job)
            except Exception:
                pass
            self._toolbar_settle_job = None
        self._toolbar_last_size = None
        if self.toolbar:
            self.toolbar.withdraw()
        self.toolbar_visible = False
        if self.bubble_hidden_for_toolbar:
            self.bubble_hidden_for_toolbar = False
            self.show_bubble_only()
        self.update_control_rects_now()

    @staticmethod
    def toolbar_position(bubble, toolbar_size, work_area):
        x, y, width, height = bubble
        toolbar_width, toolbar_height = toolbar_size
        left, top, right, bottom = work_area
        gap = 8
        left, top, right, bottom = left + gap, top + gap, right - gap, bottom - gap

        def clamp(value, lower, upper):
            return min(max(value, lower), max(lower, upper))

        center_x = clamp(x + (width - toolbar_width) // 2, left, right - toolbar_width)
        center_y = clamp(y + (height - toolbar_height) // 2, top, bottom - toolbar_height)
        sides = [
            (x - left, (x - gap - toolbar_width, center_y)),
            (right - x - width, (x + width + gap, center_y)),
        ]
        vertical = [
            (bottom - y - height, (center_x, y + height + gap)),
            (y - top, (center_x, y - gap - toolbar_height)),
        ]
        for _space, (candidate_x, candidate_y) in (
            sorted(sides, reverse=True) + sorted(vertical, reverse=True)
        ):
            if (left <= candidate_x and candidate_x + toolbar_width <= right
                    and top <= candidate_y and candidate_y + toolbar_height <= bottom):
                return (candidate_x, candidate_y), True
        return (center_x, center_y), False

    def place_toolbar_near_bubble(self):
        if getattr(self, "_destroyed", False):
            return
        if self.toolbar and self.bubble and self.toolbar_visible and self._toolbar_layout_job is None:
            self._toolbar_layout_job = self.root.after_idle(self.apply_toolbar_layout)

    def settle_toolbar_layout(self):
        if getattr(self, "_destroyed", False):
            return
        self._toolbar_settle_job = None
        if self.toolbar and self.toolbar_visible:
            self.apply_toolbar_layout()

    def apply_toolbar_layout(self):
        if getattr(self, "_destroyed", False):
            return
        self._toolbar_layout_job = None
        if not self.toolbar or not self.bubble or not self.toolbar_visible:
            return
        try:
            # pack передаёт желаемый размер через вложенные рамки за несколько idle-обработчиков.
            row_width = self.toolbar_row.winfo_reqwidth()
            row_height = self.toolbar_row.winfo_reqheight()
            audio = getattr(self, "audio_row", None)
            audio_width = audio.winfo_reqwidth() if audio is not None else 0
            audio_height = audio.winfo_reqheight() if audio is not None else 0
            tools = self.toolbar_tools if self.toolbar_tools_visible else None
            if (row_width <= 1 or row_height <= 1
                    or (audio is not None and audio_height <= 1)
                    or (tools is not None and tools.winfo_reqheight() <= 1)):
                self.place_toolbar_near_bubble()
                return
            tw = max(row_width + 16, audio_width + 20, tools.winfo_reqwidth() if tools is not None else 0) + 2
            # audio_row упакована сверху с отступом 6 px — он входит в высоту панели.
            th = audio_height + 6 + row_height + 16 + (tools.winfo_reqheight() if tools is not None else 0)
            bx, by = self.bubble_position
            size = self.bubble_size
            work_area = self.get_work_area_for_position(bx, by, size)
            (x, y), clear = self.toolbar_position((bx, by, size, size), (tw, th), work_area)
            if not clear and not self.bubble_hidden_for_toolbar and self.toolbar_visible:
                self.bubble_hidden_for_toolbar = True
                self.bubble.withdraw()
            elif clear and self.bubble_hidden_for_toolbar:
                self.bubble_hidden_for_toolbar = False
                self.show_bubble_only()
            self.toolbar.geometry(f"{tw}x{th}+{x}+{y}")
            if self.toolbar.state() == "withdrawn":
                self.toolbar.deiconify()
            self.update_control_rects_now()
            # Вложенные рамки сообщают желаемый размер не сразу: если размер
            # изменился, делаем ещё один проход, иначе блок звука обрезается.
            if getattr(self, "_toolbar_last_size", None) != (tw, th):
                self._toolbar_last_size = (tw, th)
                if getattr(self, "_toolbar_settle_job", None) is None:
                    self._toolbar_settle_job = self.root.after(80, self.settle_toolbar_layout)
        except tk.TclError as exc:
            if self.running_safe():
                self.app.log_exception("apply_toolbar_layout", exc)

    def start_drag_controls(self, event):
        try:
            self._cancel_toolbar_hide()
            self._drag_start = (int(event.x_root), int(event.y_root))
            self._drag_window_start = self.bubble_position
            self._drag_moved = False
        except Exception:
            self._drag_start = None
            self._drag_window_start = None
            self._drag_moved = False

    def drag_controls(self, event):
        if not self._drag_start or not self._drag_window_start or not self.bubble:
            return
        try:
            dx = int(event.x_root) - self._drag_start[0]
            dy = int(event.y_root) - self._drag_start[1]
            if abs(dx) + abs(dy) > 4:
                self._drag_moved = True
            x = self._drag_window_start[0] + dx
            y = self._drag_window_start[1] + dy
            bw = self.bubble.winfo_width() or self.bubble_size or 34
            bh = self.bubble.winfo_height() or self.bubble_size or 34
            work_area = self.get_work_area_for_position(x, y, max(bw, bh))
            x, y = self.clamp_panel_position(x, y, max(bw, bh), work_area)
            self.bubble_position = (x, y)
            self.bubble.geometry(f"+{x}+{y}")
            if self.toolbar_visible:
                self.place_toolbar_near_bubble()
            self.update_control_rects_now()
        except Exception:
            pass

    def end_drag_controls(self, _event=None):
        moved = bool(getattr(self, "_drag_moved", False))
        self._drag_start = None
        self._drag_window_start = None
        self._drag_moved = False
        self.update_control_rects_now()
        try:
            if self.bubble:
                x, y = self.bubble_position
                if hasattr(self.app, "settings"):
                    self.app.settings["floating_panel_x"] = x
                    self.app.settings["floating_panel_y"] = y
                    self.app.schedule_save_settings()
        except Exception:
            pass
        # Короткий клик по индикатору открывает панель, а перетаскивание только двигает индикатор.
        if not moved:
            try:
                self.app.diagnostic_log("floating_panel_clicked", {
                    "position": [
                        int(self.bubble.winfo_rootx()),
                        int(self.bubble.winfo_rooty()),
                    ] if self.bubble else None,
                    "toolbar_was_visible": bool(self.toolbar_visible),
                })
            except Exception:
                pass
            self.show_toolbar()

    def prevent_toolbar_close(self):
        try:
            if self.bubble:
                self.bubble.deiconify()
                self.bubble.attributes("-topmost", True)
                self.bubble.lift()
            if hasattr(self.app, "status_var"):
                self.app.status_var.set("Плавающая панель сворачивается в маленький индикатор. Наведи на него, чтобы снова открыть кнопки.")
        except Exception:
            pass
        return "break"

    # -------------------- Commands --------------------

    def install_escape_shortcut(self):
        if getattr(self, "_destroyed", False) or getattr(self.app, "_exiting", False):
            return
        for window in [self.overlay, self.input_blocker, self.toolbar, self.bubble]:
            try:
                if window:
                    window.bind("<Escape>", self.handle_escape_key)
            except Exception:
                pass
        if HOTKEY_AVAILABLE and self._esc_hotkey_handle is None:
            try:
                self._esc_hotkey_handle = keyboard.add_hotkey(
                    "esc",
                    self.enqueue_escape_shortcut,
                    suppress=False,
                )
            except Exception as exc:
                self._esc_hotkey_handle = None
                report_error(self.app, "annotation.install_escape_shortcut", exc)

    def enqueue_escape_shortcut(self):
        # Keyboard callback: only ordinary Python state, no Tk. GUI rechecks
        # identity and generation because cancellation can race with enqueue.
        generation = getattr(self, "_pen_generation", 0)
        if (not getattr(self, "_destroyed", False)
                and self.pen_active
                and not getattr(self.app, "_exiting", False)
                and getattr(self.app, "annotation_overlay", None) is self):
            self.app.enqueue_hotkey_action(AnnotationEscapeEvent(self, generation))

    def handle_escape_key(self, _event=None):
        if not getattr(self, "_destroyed", False) and self.pen_active:
            self.put_down_pencil()
        return "break"



    def select_region_from_toolbar(self):
        """Выделение области с панели: после выделения запись стартует сама."""
        self.app.select_recording_area(start_after_select=True)

    def toggle_toolbar_pin(self):
        self.toolbar_pinned = not self.toolbar_pinned
        self.update_tool_controls()
        if self.toolbar_pinned:
            self._cancel_toolbar_hide()
        else:
            self.schedule_toolbar_hide()

    def toggle_toolbar_tools(self):
        self.toolbar_tools_visible = not self.toolbar_tools_visible
        if self.toolbar_tools_visible:
            self.toolbar_tools.pack(fill="x")
        else:
            self.toolbar_tools.pack_forget()
        self.update_tool_controls()
        self.place_toolbar_near_bubble()
        self.update_control_rects_now()

    def toggle_webcam_preview_from_toolbar(self):
        try:
            self.update_tool_controls()
            def toggle_if_current():
                if not getattr(self, "_destroyed", False) and getattr(self.app, "annotation_overlay", None) is self:
                    self.app.toggle_webcam_preview()
            self.root.after(0, toggle_if_current)
        except Exception as exc:
            try:
                self.app.status_var.set(f"Не удалось переключить вебкамеру: {exc}")
            except Exception:
                pass

    def _toolbar_owner_current(self):
        return (not getattr(self, "_destroyed", False)
                and not getattr(self.app, "_exiting", False)
                and getattr(self.app, "annotation_overlay", None) is self)

    def _toolbar_action_allowed(self, request):
        kind, session, paused = request
        if (not self._toolbar_owner_current()
                or getattr(self.app, "recording_session_id", None) != session
                or getattr(self.app, "is_finalizing", False)):
            return False
        recording = bool(getattr(self.app, "is_recording", False))
        starting = bool(getattr(self.app, "is_starting", False))
        if kind == "stop":
            # The App stop handler intentionally accepts pause/start transitions.
            return recording
        if starting or getattr(self.app, "is_pause_transitioning", False):
            return False
        if kind == "start":
            return not recording
        return (kind == "pause" and recording
                and bool(getattr(self.app, "is_paused", False)) == paused)

    def _cancel_toolbar_record_action(self):
        job = getattr(self, "_toolbar_record_job", None)
        self._toolbar_record_action = None
        self._toolbar_record_job = None
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception as exc:
                report_error(self.app, "annotation.cancel_toolbar_record_action", exc)

    def _refresh_toolbar_record_controls(self):
        if self._toolbar_owner_current():
            try:
                self.update_record_controls()
            except Exception as exc:
                report_error(self.app, "annotation.toolbar_restore_controls", exc)

    def _report_toolbar_action_failure(self, kind, exc):
        report_error(self.app, "annotation.toolbar_" + kind, exc)
        if not self._toolbar_owner_current():
            return
        # A failed scheduler must not leave the Stop/Pause buttons disabled.
        self._refresh_toolbar_record_controls()
        if not self._toolbar_owner_current():
            return
        try:
            self.app.status_var.set(f"Не удалось выполнить команду панели ({kind}): {exc}")
        except Exception as status_exc:
            report_error(self.app, "annotation.toolbar_status", status_exc)

    def _prepare_toolbar_stop(self):
        # End interception before any optional UI work or deferred stop request.
        self.pen_active = False
        self._pen_generation = getattr(self, "_pen_generation", 0) + 1
        self.end_draw_event()
        try:
            self.hide_layer()
        except Exception as exc:
            report_error(self.app, "annotation.toolbar_stop_hide", exc)
        if not self._toolbar_owner_current():
            return
        try:
            self.update_tool_controls()
            self.update_control_rects_now()
        except Exception as exc:
            report_error(self.app, "annotation.toolbar_stop_controls", exc)
        for attr, options in (
            ("toolbar_record_button", {"state": "disabled", "text": "Сохраняю..."}),
            ("toolbar_pause_button", {"state": "disabled"}),
        ):
            try:
                button = getattr(self, attr, None)
                if button:
                    button.configure(**options)
            except Exception as exc:
                report_error(self.app, "annotation.toolbar_stop_button", exc)
        try:
            self.app.status_var.set("Останавливаю запись из плавающей панели...")
        except Exception as exc:
            report_error(self.app, "annotation.toolbar_stop_status", exc)

    def _queue_toolbar_record_action(self, kind):
        request = (kind, getattr(self.app, "recording_session_id", None),
                   bool(getattr(self.app, "is_paused", False)))
        if not self._toolbar_action_allowed(request):
            return False
        running = getattr(self, "_toolbar_record_running", None)
        if running is not None and (kind != "stop" or running[0] == "stop"):
            return False
        pending = getattr(self, "_toolbar_record_action", None)
        if pending is not None:
            if self._toolbar_action_allowed(pending) and (kind != "stop" or pending[0] == "stop"):
                return False
            # Stop supersedes a queued Pause; stale actions never own a new session.
            self._cancel_toolbar_record_action()
        self._toolbar_record_action = request
        try:
            if kind == "stop":
                self._prepare_toolbar_stop()
            elif kind == "start":
                try:
                    self.app.status_var.set("Запускаю запись из плавающей панели...")
                    if self._toolbar_record_action is request and self._toolbar_action_allowed(request):
                        self.update_record_controls()
                    if self._toolbar_record_action is request and self._toolbar_action_allowed(request):
                        self.show_toolbar()
                except Exception as exc:
                    report_error(self.app, "annotation.toolbar_start_controls", exc)
            if self._toolbar_record_action is not request:
                return False
            if not self._toolbar_action_allowed(request):
                self._cancel_toolbar_record_action()
                self._refresh_toolbar_record_controls()
                return False
            job = self.root.after(0, lambda: self._deliver_toolbar_record_action(request))
            if self._toolbar_record_action is request:
                self._toolbar_record_job = job
            return True
        except Exception as exc:
            if self._toolbar_record_action is request:
                self._cancel_toolbar_record_action()
                self._report_toolbar_action_failure(kind, exc)
            return False

    def _deliver_toolbar_record_action(self, request):
        if getattr(self, "_toolbar_record_action", None) is not request:
            return
        self._toolbar_record_action = None
        self._toolbar_record_job = None
        if not self._toolbar_action_allowed(request):
            self._refresh_toolbar_record_controls()
            return
        kind = request[0]
        previous = getattr(self, "_toolbar_record_running", None)
        self._toolbar_record_running = request
        try:
            if kind == "start":
                self.app.start_recording()
            elif kind == "stop":
                self.app.stop_recording()
            else:
                self._toggle_recording_pause_from_toolbar()
        except Exception as exc:
            self._report_toolbar_action_failure(kind, exc)
        finally:
            self._toolbar_record_running = previous

    def toggle_recording_from_toolbar(self):
        if getattr(self.app, "is_finalizing", False) or getattr(self.app, "is_starting", False):
            return
        if getattr(self.app, "is_recording", False):
            self.stop_recording_from_toolbar()
            return
        self._queue_toolbar_record_action("start")

    def toggle_recording_pause_from_toolbar(self):
        self._queue_toolbar_record_action("pause")

    def _toggle_recording_pause_from_toolbar(self):
        session = getattr(self.app, "recording_session_id", None)
        try:
            self.app.toggle_pause()
        finally:
            if (self._toolbar_owner_current()
                    and getattr(self.app, "recording_session_id", None) == session):
                try:
                    self.update_record_controls()
                    self.show_toolbar()
                except Exception as exc:
                    report_error(self.app, "annotation.toolbar_pause_controls", exc)

    def stop_recording_from_toolbar(self):
        self._queue_toolbar_record_action("stop")

    def reset_after_recording_stopped(self):
        """Оставляет плавающую панель на экране, но убирает линии и активный карандаш."""
        self.pen_active = False
        self._pen_generation = getattr(self, "_pen_generation", 0) + 1
        self.end_draw_event()
        if getattr(self, "_destroyed", False):
            return
        # Clear failure must not keep the mouse interception layer visible.
        for operation in (self.clear, self.hide_layer, self.show_bubble_only, self.update_record_controls):
            try:
                operation()
            except Exception as exc:
                try:
                    self.app.log_exception("reset_after_recording_stopped", exc)
                except Exception:
                    pass

    def update_pause_button_text(self):
        self.update_record_controls()

    def update_status_label(self, *_args):
        """Показывает состояние записи на плавающей панели, скрывая «Готово к записи»."""
        if getattr(self, "_destroyed", False):
            return
        label = getattr(self, "status_label", None)
        if label is None:
            return
        try:
            if not label.winfo_exists():
                return
            text = str(self.app.rec_indicator_var.get()).strip()
            idle = text.lstrip("● ").strip() == "Готово к записи"
            shown = bool(label.winfo_manager())
            if idle and shown:
                label.pack_forget()
            elif not idle and not shown:
                timer = getattr(self, "timer_label", None)
                if timer is not None and timer.winfo_exists() and timer.winfo_manager():
                    label.pack(side="left", padx=(0, 6), before=timer)
                else:
                    label.pack(side="left", padx=(0, 6))
        except (tk.TclError, RuntimeError):
            pass

    def update_bubble_indicator(self):
        if self.bubble_label and not self._bubble_feedback_job:
            if self.app.is_paused or self.app.is_finalizing:
                color = "#8a5521"
            else:
                color = RED if self.app.is_recording else BLUE
            self.bubble_label.configure(text="●", fg=color)

    def update_record_controls(self):
        try:
            self.update_bubble_indicator()
            self.update_tool_controls()
            recording = bool(getattr(self.app, "is_recording", False))
            paused = bool(getattr(self.app, "is_paused", False))
            finalizing = bool(getattr(self.app, "is_finalizing", False))
            starting = bool(getattr(self.app, "is_starting", False))
            pause_transitioning = bool(getattr(self.app, "is_pause_transitioning", False))
            busy = recording or finalizing or starting or pause_transitioning
            for button in (getattr(self, "toolbar_region_button", None),):
                if button is not None:
                    if busy:
                        button.pack_forget()
                    elif not button.winfo_manager():
                        # «Записать область» стоит сразу после кнопки записи,
                        # а не в конце ряда после «Главное окно».
                        button.pack(side="left", padx=2, before=self.toolbar_window_button)
            if self.toolbar_record_button:
                if finalizing:
                    self.toolbar_record_button.configure(text="Сохраняю…", state="disabled")
                elif starting:
                    self.toolbar_record_button.configure(text="Запускаю…", state="disabled")
                elif pause_transitioning:
                    self.toolbar_record_button.configure(text="Ждём…", state="disabled")
                elif recording:
                    icons = getattr(self.root, "recorder_icons", {})
                    self.toolbar_record_button.configure(text="  Стоп", image=icons.get("stop", ""), state="normal")
                else:
                    self.toolbar_record_button.configure(text="●  Запись", image="", state="normal")
            if self.toolbar_pause_button:
                self.toolbar_pause_button.configure(
                    text="  Продолжить" if paused else "  Пауза",
                    state="normal" if recording and not starting and not finalizing and not pause_transitioning else "disabled",
                )
            # Во время записи устройства менять нельзя: переключатели и списки
            # звука на панели блокируются вместе с остальными настройками.
            state = "disabled" if busy else "normal"
            combo_state = "disabled" if busy else "readonly"
            for combo in getattr(self, "panel_audio_combos", {}).values():
                combo.configure(state=combo_state)
            for switch in getattr(self, "panel_audio_switches", {}).values():
                switch.configure(state=state)
            settings_button = getattr(self, "toolbar_settings_button", None)
            if settings_button is not None:
                settings_button.configure(state="disabled" if busy else "normal")
        except Exception:
            pass

    # -------------------- Drawing / blocking --------------------

    def start_draw_event(self, event):
        if not self.pen_active or getattr(self, "_layer_show_pending", False):
            return "break"
        x = int(getattr(event, "x_root", event.x))
        y = int(getattr(event, "y_root", event.y))
        if self.is_inside_controls_cached(x, y):
            self.end_draw_event()
            return None
        self.mouse_is_down = True
        self.last_x = x
        self.last_y = y
        return "break"

    def move_draw_event(self, event):
        if (not self.pen_active or not self.mouse_is_down
                or getattr(self, "_layer_show_pending", False)):
            return "break"
        x = int(getattr(event, "x_root", event.x))
        y = int(getattr(event, "y_root", event.y))
        if self.is_inside_controls_cached(x, y):
            self.last_x = self.last_y = None
            return "break"
        if self.last_x is not None and self.last_y is not None:
            if abs(x - self.last_x) + abs(y - self.last_y) < 3:
                return "break"
        self.draw_global(x, y)
        return "break"

    def end_draw_event(self, event=None):
        self.mouse_is_down = False
        self.last_x = None
        self.last_y = None
        return "break"

    def block_event(self, event=None):
        return "break" if self.pen_active else None

    def draw_global(self, x, y):
        if not self.canvas or not self.pen_active:
            return
        if self.last_x is None or self.last_y is None:
            self.last_x = x
            self.last_y = y
            return
        if self._stroke_crosses_controls(self.last_x, self.last_y, x, y):
            self.last_x, self.last_y = x, y
            return
        try:
            origin_x = self.canvas.winfo_rootx()
            origin_y = self.canvas.winfo_rooty()
            rect = getattr(self, "_layer_rect", None)
            if rect is not None and (origin_x, origin_y) != rect[:2]:
                raise RuntimeError("Annotation canvas moved during drawing")
            self.canvas.create_line(
                self.last_x - origin_x,
                self.last_y - origin_y,
                x - origin_x,
                y - origin_y,
                fill=self.pen_color,
                width=self.pen_width,
                capstyle=tk.ROUND,
                joinstyle=tk.ROUND,
                smooth=False,
            )
        except Exception as exc:
            self._disable_failed_pen(exc)
            return
        self.last_x = x
        self.last_y = y

    def _stroke_crosses_controls(self, ax, ay, bx, by):
        with self._rect_lock:
            rects = (self.toolbar_rect, self.bubble_rect)
        # Slab intersection of a segment and each non-empty control rectangle.
        # Treat touching a control boundary conservatively as a stroke break.
        for left, top, right, bottom in rects:
            if left >= right or top >= bottom:
                continue
            lo, hi = 0.0, 1.0
            for start, delta, lower, upper in (
                (ax, bx - ax, left, right), (ay, by - ay, top, bottom)
            ):
                if delta == 0:
                    if not lower <= start <= upper:
                        break
                else:
                    a, b = sorted(((lower-start)/delta, (upper-start)/delta))
                    lo, hi = max(lo, a), min(hi, b)
                    if lo > hi:
                        break
            else:
                return True
        return False

    def update_tool_controls(self):
        if getattr(self, "pencil_button", None) is None:
            return
        self.pencil_button.configure(
            text="  Карандаш: вкл." if self.pen_active else "  Карандаш: выкл.",
            style="ScreenSoft.TButton" if self.pen_active else "ScreenButton.TButton",
        )
        self.pen_hint_var.set("Esc - выйти из рисования" if self.pen_active else "")
        name = dict((color, label.lower()) for label, color in self.PEN_COLORS).get(self.pen_color, self.pen_color)
        self.color_name_var.set(f"Цвет: {name}")
        self.color_var.set(self.pen_color)
        self.pin_var.set(self.toolbar_pinned)
        preview = getattr(self.app, "webcam_preview", None)
        self.webcam_var.set(preview is not None and preview.is_open())
        self.toolbar_tools_button.configure(
            text="  Инструменты ▴" if self.toolbar_tools_visible else "  Инструменты ▾",
            style="ScreenSoft.TButton" if self.toolbar_tools_visible else "ScreenButton.TButton",
        )

    def toggle_pencil(self):
        if getattr(self, "_destroyed", False) or getattr(self.app, "_exiting", False):
            return
        pending = getattr(self, "_toolbar_record_action", None)
        running = getattr(self, "_toolbar_record_running", None)
        if any(action is not None and action[0] == "stop" for action in (pending, running)):
            return
        if self.pen_active:
            self.put_down_pencil()
            return
        try:
            pending = getattr(self, "_incomplete_layers", ())
            if self.overlay is None or "overlay" in pending:
                self.create_overlay()
            if self.input_blocker is None or "input_blocker" in pending:
                self.create_input_blocker()
            self.install_escape_shortcut()
            self._pen_generation = getattr(self, "_pen_generation", 0) + 1
            self.pen_active = True
            self.end_draw_event()
            self.show_layer()
        except Exception as exc:
            self._disable_failed_pen(exc)
        self.update_tool_controls()
        self.schedule_toolbar_hide()

    def _disable_failed_pen(self, exc):
        self.pen_active = False
        self._pen_generation = getattr(self, "_pen_generation", 0) + 1
        self.end_draw_event()
        try:
            self.hide_layer()
        except Exception as cleanup_exc:
            report_error(self.app, "annotation.toggle_cleanup", cleanup_exc)
        report_error(self.app, "annotation.pen", exc)
        try:
            self.app.status_var.set(f"Не удалось включить карандаш: {exc}")
        except Exception as status_exc:
            report_error(self.app, "annotation.toggle_status", status_exc)

    def set_color(self, color):
        # Выбор цвета настраивает карандаш, но не перехватывает мышь.
        self.pen_color = color
        self.update_tool_controls()

    def clear_drawings(self):
        self.end_draw_event()
        try:
            self.clear()
        except Exception as exc:
            report_error(self.app, "annotation.clear_drawings", exc)
            try:
                self.app.status_var.set(f"Не удалось очистить рисунки: {exc}")
            except Exception as status_exc:
                report_error(self.app, "annotation.clear_drawings_status", status_exc)
        finally:
            self.end_draw_event()

    def put_down_pencil(self):
        if getattr(self, "_destroyed", False):
            return
        self.pen_active = False
        self._pen_generation = getattr(self, "_pen_generation", 0) + 1
        self.end_draw_event()
        # Рисунки скрыты до следующего включения; стирает только явная очистка.
        try:
            self.hide_layer()
        except Exception as exc:
            report_error(self.app, "annotation.put_down_pencil", exc)
        self.show_bubble_only()
        self.update_tool_controls()
        self.schedule_toolbar_hide()

    def set_width(self, value):
        try:
            self.pen_width = max(2, min(18, int(round(float(value)))))
        except (ValueError, TypeError, OverflowError):
            self.pen_width = 5
        if getattr(self, "width_label_var", None) is not None:
            self.width_label_var.set(f"{self.pen_width} px")

    def clear(self):
        if self.canvas:
            self.canvas.delete("all")
            try:
                self.canvas.update_idletasks()
            except Exception:
                pass

    def show_layer(self):
        # Also called when restoring the UI after screenshot/region selection.
        if (not self.pen_active or getattr(self, "_destroyed", False)
                or getattr(self.app, "_exiting", False)):
            return False
        self._cancel_layer_show()
        generation = getattr(self, "_pen_generation", 0)
        token = self._layer_show_token
        self._layer_show_pending = True
        self.end_draw_event()
        try:
            self._show_layer(generation, token)
        except Exception as exc:
            self._report_show_failure(generation, token, exc)
            return False
        return True

    def _cancel_layer_show(self):
        # A stale callback must not clear a newer job or map its blocker.
        self._layer_show_token = getattr(self, "_layer_show_token", 0) + 1
        self._layer_show_pending = False
        job = getattr(self, "_layer_show_job", None)
        self._layer_show_job = None
        if job is not None:
            try:
                self.root.after_cancel(job)
            except Exception as exc:
                report_error(self.app, "annotation.cancel_layer_show", exc)

    def _show_is_current(self, generation, token):
        return (generation == getattr(self, "_pen_generation", 0)
                and token == getattr(self, "_layer_show_token", 0)
                and self.pen_active and not getattr(self, "_destroyed", False)
                and not getattr(self.app, "_exiting", False))

    def _check_show_generation(self, generation, token):
        if not self._show_is_current(generation, token):
            raise RuntimeError("Annotation activation was cancelled")

    def _report_show_failure(self, generation, token, exc):
        if self._show_is_current(generation, token):
            self._disable_failed_pen(exc)
            try:
                self.update_tool_controls()
                self.show_bubble_only()
            except Exception as ui_exc:
                report_error(self.app, "annotation.restore_controls", ui_exc)

    def _show_layer(self, generation, token):
        if (self.overlay is None or self.canvas is None or self.input_blocker is None
                or getattr(self, "_incomplete_layers", ())):
            raise RuntimeError("Annotation layers are not initialized")
        rect = self._desktop_rect()
        # Do not keep a previously mapped blocker active during relocation.
        if self.input_blocker.state() != "withdrawn":
            self.input_blocker.withdraw()
        for window in (self.overlay, self.input_blocker):
            self._set_layer_geometry(window, rect)
        self.overlay.deiconify()
        self._verify_layer_geometry(self.overlay, rect)
        self._check_show_generation(generation, token)
        self._finish_layer_show(generation, token, rect, attempts=20)

    def _finish_layer_show(self, generation, token, rect, attempts):
        self._check_show_generation(generation, token)
        # Win32 maps the child canvas only after the normal Tk event loop
        # processes the parent Map/Configure events. Never call root.update().
        self.canvas.update_idletasks()
        self._check_show_generation(generation, token)
        actual = (self.canvas.winfo_rootx(), self.canvas.winfo_rooty(),
                  self.canvas.winfo_width(), self.canvas.winfo_height())
        if not self.canvas.winfo_ismapped() or actual != rect:
            if attempts <= 0:
                raise RuntimeError(f"Annotation canvas did not map at {rect}: {actual}")
            self._layer_show_job = self.root.after(
                25, lambda: self._resume_layer_show(generation, token, rect, attempts-1))
            return
        if self._desktop_rect() != rect:
            raise RuntimeError("Virtual desktop changed during annotation activation")
        old_rect = getattr(self, "_layer_rect", None)
        if old_rect is not None and old_rect[:2] != rect[:2]:
            self.canvas.move("all", old_rect[0] - rect[0], old_rect[1] - rect[1])
        self._layer_rect = rect
        self.input_blocker.deiconify()
        self._verify_layer_geometry(self.input_blocker, rect)
        self._check_show_generation(generation, token)
        if not 0 < float(self.input_blocker.attributes("-alpha")) <= 0.05:
            raise RuntimeError("Annotation blocker is not sufficiently transparent")
        self.input_blocker.attributes("-topmost", True)
        self.make_window_not_recorded(self.input_blocker)
        self._check_show_generation(generation, token)
        self.input_blocker.lift()
        self.overlay.attributes("-topmost", True)
        self.overlay.lift()
        self.show_bubble_only()
        if self.toolbar_visible and self.toolbar:
            self.toolbar.lift()
        self._layer_show_pending = False

    def _resume_layer_show(self, generation, token, rect, attempts):
        if not self._show_is_current(generation, token):
            return
        self._layer_show_job = None
        try:
            # Screenshot hiding historically withdraws the windows directly.
            # Do not map the blocker while another UI operation has hidden us.
            if self.overlay.state() == "withdrawn":
                self._cancel_layer_show()
                return
            self._finish_layer_show(generation, token, rect, attempts)
        except Exception as exc:
            self._report_show_failure(generation, token, exc)

    def hide_layer(self):
        self._cancel_layer_show()
        first_error = None
        for attr in ("input_blocker", "overlay"):
            window = getattr(self, attr)
            if window:
                try:
                    window.withdraw()
                except Exception as exc:
                    if first_error is None:
                        first_error = exc
                    pending = getattr(self, "_incomplete_layers", set())
                    self._incomplete_layers = pending
                    pending.add(attr)
                    self._release_drawing_window(attr)
        if first_error is not None:
            raise first_error

    def show_bubble_only(self):
        if self.bubble and not self.bubble_hidden_for_toolbar and self.bubble.state() == "withdrawn":
            self.bubble.deiconify()
            self.bubble.lift()
        self.update_control_rects_now()

    # -------------------- Geometry / capture exclusion --------------------

    def _window_rect(self, window):
        if not window:
            return None
        try:
            if not window.winfo_exists():
                return None
            if str(window.state()) == "withdrawn":
                return None
            x = int(window.winfo_rootx())
            y = int(window.winfo_rooty())
            w = int(window.winfo_width())
            h = int(window.winfo_height())
            if w <= 1 or h <= 1:
                return None
            return (x, y, x + w, y + h)
        except Exception:
            return None

    def update_control_rects_now(self):
        # Важно: эту функцию можно вызывать только из Tkinter/GUI-потока.
        # DXcam-поток не должен делать winfo/update_idletasks: при остановке
        # из плавающей панели это иногда подвешивало поток записи, FFmpeg не
        # получал EOF по stdin, сохранение длилось десятки секунд, а файл мог
        # остаться без корректного trailer.
        try:
            gui_ident = getattr(self.app, "gui_thread_ident", None)
            if gui_ident is not None and threading.get_ident() != gui_ident:
                return
        except Exception:
            pass

        br = self._window_rect(self.bubble)
        tr = self._window_rect(self.toolbar) if self.toolbar_visible else None
        with self._rect_lock:
            self.bubble_rect = br or (0, 0, 0, 0)
            self.toolbar_rect = tr or (0, 0, 0, 0)

    def update_control_rects(self):
        if getattr(self, "_destroyed", False):
            return
        self.update_control_rects_now()
        if not getattr(self, "_destroyed", False) and self.root and self.running_safe():
            self._rect_job = self.root.after(160, self.update_control_rects)

    def running_safe(self):
        try:
            return bool(getattr(self.app, "running", True))
        except Exception:
            return True

    def is_inside_controls_cached(self, x, y):
        with self._rect_lock:
            rects = (self.toolbar_rect, self.bubble_rect)
        for rect in rects:
            try:
                x1, y1, x2, y2 = rect
                if x1 <= x < x2 and y1 <= y < y2:
                    return True
            except Exception:
                pass
        return False

    def get_control_rects_for_capture(self):
        """Прямоугольники служебных контролов, которые надо вырезать из DXcam-видео.

        Возвращает только кэш. Если вызов пришёл из GUI-потока, кэш можно
        предварительно обновить через Tkinter. Если вызов пришёл из потока
        записи DXcam, Tkinter не трогаем вообще.
        """
        try:
            gui_ident = getattr(self.app, "gui_thread_ident", None)
            if gui_ident is None or threading.get_ident() == gui_ident:
                self.update_control_rects_now()
        except Exception:
            pass

        rects = []
        try:
            with self._rect_lock:
                candidates = [self.bubble_rect, self.toolbar_rect]
        except Exception:
            candidates = []
        for rect in candidates:
            try:
                x1, y1, x2, y2 = rect
                if x2 - x1 > 2 and y2 - y1 > 2:
                    rects.append((int(x1), int(y1), int(x2), int(y2)))
            except Exception:
                pass
        return rects

    def keep_controls_on_top(self):
        if getattr(self, "_destroyed", False):
            return
        try:
            if self.pen_active and not getattr(self, "_layer_show_pending", False):
                rect = getattr(self, "_layer_rect", None)
                if rect is not None:
                    try:
                        changed = self._desktop_rect() != rect
                    except Exception as exc:
                        self._disable_failed_pen(exc)
                        changed = False
                    if changed:
                        self.put_down_pencil()
                if self.pen_active and self.input_blocker:
                    self.input_blocker.attributes("-topmost", True)
                    generation = getattr(self, "_pen_generation", 0)
                    token = getattr(self, "_layer_show_token", 0)
                    blocker = self.input_blocker
                    self.make_window_not_recorded(blocker)
                    if (self._show_is_current(generation, token)
                            and self.input_blocker is blocker):
                        blocker.lift()
                if self.pen_active and self.overlay:
                    self.overlay.attributes("-topmost", True)
                    self.overlay.lift()
            if self.pen_active and self.toolbar_visible and self.toolbar:
                self.toolbar.lift()
            if self.pen_active and self.bubble and not self.bubble_hidden_for_toolbar:
                self.bubble.lift()
            self.update_record_controls()
        except Exception as exc:
            if self.pen_active:
                self._disable_failed_pen(exc)
            else:
                report_error(self.app, "annotation.keep_controls_on_top", exc)
        if not getattr(self, "_destroyed", False):
            try:
                self._topmost_job = self.root.after(900, self.keep_controls_on_top)
            except Exception as exc:
                if self.pen_active:
                    self._disable_failed_pen(exc)
                else:
                    report_error(self.app, "annotation.topmost_schedule", exc)

    def add_owned_variable_trace(self, variable, callback):
        handle = variable.trace_add("write", callback)
        self._owned_variable_traces.append((variable, handle))

    def release_owned_variable_traces(self):
        remaining = []
        for variable, handle in getattr(self, "_owned_variable_traces", ()):
            try:
                variable.trace_remove("write", handle)
            except Exception as exc:
                report_error(self.app, "annotation.trace_remove", exc)
                # If Tcl confirms that the callback no longer exists, release
                # ownership; otherwise preserve the handle for a later retry.
                try:
                    pending = any(name == handle for _mode, name in variable.trace_info())
                except Exception:
                    pending = True
                if pending:
                    remaining.append((variable, handle))
        self._owned_variable_traces = remaining
        return not remaining

    def destroy(self):
        self._destroyed = True
        self.pen_active = False
        self._cancel_layer_show()
        self._cancel_toolbar_hide()
        self._cancel_toolbar_record_action()
        self._pen_generation = getattr(self, "_pen_generation", 0) + 1
        self.mouse_is_down = False
        self.last_x = None
        self.last_y = None
        for job in [self._topmost_job, self._rect_job,
                    self._toolbar_layout_job, self._toolbar_settle_job, self._bubble_feedback_job]:
            if job:
                try:
                    self.root.after_cancel(job)
                except Exception:
                    pass
        self._topmost_job = None
        self._rect_job = None
        self._toolbar_hide_job = None
        self._toolbar_layout_job = None
        self._toolbar_settle_job = None
        self._bubble_feedback_job = None
        self.toolbar_visible = False
        with self._rect_lock:
            self.bubble_rect = self.toolbar_rect = (0, 0, 0, 0)
        traces_released = self.release_owned_variable_traces()
        # First hide the mouse blocker, even if later destroy fails.
        for attr in ("input_blocker", "overlay", "toolbar", "bubble"):
            window = getattr(self, attr, None)
            if window is None:
                continue
            try:
                window.withdraw()
            except Exception as exc:
                report_error(self.app, "annotation.withdraw." + attr, exc)
            try:
                window.destroy()
            except Exception as exc:
                report_error(self.app, "annotation.destroy." + attr, exc)
                try:
                    exists = bool(window.winfo_exists())
                except Exception:
                    exists = True  # Unknown is not confirmation of release.
                if exists:
                    continue
            setattr(self, attr, None)
        if self._esc_hotkey_handle is not None:
            try:
                if not HOTKEY_AVAILABLE:
                    raise RuntimeError("keyboard backend unavailable")
                keyboard.remove_hotkey(self._esc_hotkey_handle)
            except Exception as exc:
                report_error(self.app, "annotation.remove_escape", exc)
            else:
                self._esc_hotkey_handle = None
        if self.toolbar is None:
            extra = getattr(self.app, "extra_audio_combos", None)
            if isinstance(extra, dict):
                for source, combo in getattr(self, "panel_audio_combos", {}).items():
                    if extra.get(source) is combo:
                        extra.pop(source, None)
        if self.bubble is None:
            self.bubble_menu = None
            self.bubble_label = None
        if self.overlay is None:
            self.canvas = None
        return (traces_released and self._esc_hotkey_handle is None
                and all(getattr(self, attr, None) is None
                        for attr in ("overlay", "input_blocker", "toolbar", "bubble")))
