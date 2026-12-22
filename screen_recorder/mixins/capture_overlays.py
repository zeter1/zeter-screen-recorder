from ..shared import *


class CaptureOverlaysMixin:
    def start_keys_overlay(self):
        """Экранный оверлей последних нажатых клавиш (для обучающих видео).

        Это обычное topmost-окно, поэтому ddagrab/gdigrab захватывают его прямо
        в видео. Глобальный хук keyboard работает в своём потоке — обновляем GUI
        строго через root.after.
        """
        try:
            if not self.show_keys_overlay_var.get() or not HOTKEY_AVAILABLE:
                return
            import keyboard as _kb
            ov = tk.Toplevel(self.root)
            ov.overrideredirect(True)
            ov.attributes("-topmost", True)
            try:
                ov.attributes("-alpha", 0.8)
            except Exception:
                pass
            ov.configure(bg="black")
            lbl = tk.Label(ov, text="", font=("Consolas", 22, "bold"), fg="white", bg="black", padx=18, pady=8)
            lbl.pack()
            ov.withdraw()
            self._keys_overlay = ov
            self._keys_overlay_label = lbl
            self._keys_recent = []

            def on_key(event):
                try:
                    name = getattr(event, "name", "") or ""
                    if name:
                        self.root.after(0, lambda n=name: self._push_key(n))
                except Exception:
                    pass

            self._keys_hook = _kb.on_press(on_key)
        except Exception as exc:
            self.log_exception("start_keys_overlay", exc)

    def _push_key(self, name):
        try:
            if not self._keys_overlay:
                return
            pretty = name.upper() if len(name) == 1 else name
            self._keys_recent.append(pretty)
            self._keys_recent = self._keys_recent[-6:]
            self._keys_overlay_label.config(text="   ".join(self._keys_recent))
            ov = self._keys_overlay
            ov.update_idletasks()
            sw, sh = ov.winfo_screenwidth(), ov.winfo_screenheight()
            w, h = ov.winfo_width(), ov.winfo_height()
            ov.geometry(f"+{(sw - w) // 2}+{sh - h - 80}")
            ov.deiconify()
            ov.lift()
            self._keys_clear_at = time.perf_counter() + 1.5
            self.root.after(1600, self._maybe_clear_keys)
        except Exception:
            pass

    def _maybe_clear_keys(self):
        try:
            if self._keys_overlay and time.perf_counter() >= getattr(self, "_keys_clear_at", 0):
                self._keys_recent = []
                self._keys_overlay_label.config(text="")
                self._keys_overlay.withdraw()
        except Exception:
            pass

    @staticmethod
    def get_tk_toplevel_hwnd(window):
        """Возвращает Win32 wrapper HWND, а не внутреннее client-окно Tk."""
        if os.name != "nt" or window is None:
            return 0
        try:
            window.update_idletasks()
            client_hwnd = wintypes.HWND(int(window.winfo_id()))
            get_ancestor = ctypes.windll.user32.GetAncestor
            get_ancestor.argtypes = [wintypes.HWND, wintypes.UINT]
            get_ancestor.restype = wintypes.HWND
            wrapper_hwnd = get_ancestor(client_hwnd, 2)  # GA_ROOT
            return int(wrapper_hwnd or client_hwnd.value or 0)
        except Exception:
            return 0

    def make_window_clickthrough(self, window):
        """Делает оверлей некликабельным для мыши на Windows."""
        if os.name != "nt" or window is None:
            return False
        try:
            hwnd = self.get_tk_toplevel_hwnd(window)
            if not hwnd:
                return False
            user32 = ctypes.windll.user32
            GWL_EXSTYLE = -20
            WS_EX_LAYERED = 0x00080000
            WS_EX_TRANSPARENT = 0x00000020
            WS_EX_TOOLWINDOW = 0x00000080
            required_style = WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            get_long.argtypes = [wintypes.HWND, ctypes.c_int]
            get_long.restype = ctypes.c_ssize_t
            set_long.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]
            set_long.restype = ctypes.c_ssize_t
            hwnd_value = wintypes.HWND(hwnd)
            style = get_long(hwnd_value, GWL_EXSTYLE)
            set_long(hwnd_value, GWL_EXSTYLE, style | required_style)
            applied_style = get_long(hwnd_value, GWL_EXSTYLE)
            return (applied_style & required_style) == required_style
        except Exception:
            return False

    @staticmethod
    def build_cursor_overlay_geometry(width, height, x, y):
        """Строка geometry для fallback вне Win32-позиционирования."""
        width = max(1, int(width))
        height = max(1, int(height))
        x = int(x)
        y = int(y)
        return f"{width}x{height}{x:+d}{y:+d}"

    def position_cursor_overlay_window(self, window, width, height, x, y):
        """Ставит overlay в абсолютные координаты виртуального экрана."""
        if window is None:
            return False
        width = max(1, int(width))
        height = max(1, int(height))
        x = int(x)
        y = int(y)
        if os.name != "nt":
            try:
                window.geometry(self.build_cursor_overlay_geometry(width, height, x, y))
                return True
            except Exception:
                return False
        try:
            hwnd = self.get_tk_toplevel_hwnd(window)
            if not hwnd:
                return False
            HWND_TOPMOST = -1
            SWP_NOACTIVATE = 0x0010
            SWP_SHOWWINDOW = 0x0040
            set_window_pos = ctypes.windll.user32.SetWindowPos
            set_window_pos.argtypes = [
                wintypes.HWND,
                wintypes.HWND,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                ctypes.c_int,
                wintypes.UINT,
            ]
            set_window_pos.restype = wintypes.BOOL
            return bool(set_window_pos(
                wintypes.HWND(hwnd),
                wintypes.HWND(HWND_TOPMOST),
                x,
                y,
                width,
                height,
                SWP_NOACTIVATE | SWP_SHOWWINDOW,
            ))
        except Exception:
            return False

    def start_cursor_highlight_overlay(self):
        """Один click-through overlay для подсветки и нестандартного курсора."""
        self.recording_custom_cursor_overlay_ready = False
        try:
            visible = bool(getattr(self, "recording_cursor_visible", True))
            size_percent = normalize_recording_cursor_size_percent(
                getattr(self, "recording_cursor_size_percent", 100)
            )
            highlight = bool(getattr(self, "recording_cursor_highlight", False))
            custom_cursor = visible and size_percent != 100
            if not highlight and not custom_cursor:
                self.stop_cursor_highlight_overlay()
                return False

            self.stop_cursor_highlight_overlay()
            highlight_size = max(
                20,
                min(200, int(getattr(self, "recording_cursor_highlight_size", 70))),
            )
            cursor_size = max(12, int(round(34 * size_percent / 100.0)))
            margin = max(3, int(round(cursor_size * 0.08)))
            ring_width = max(2, int(round(highlight_size * 0.08))) if highlight else 0
            ring_radius = max(10, highlight_size // 2) if highlight else 0
            left_extent = max(margin, ring_radius + ring_width + 2)
            top_extent = max(margin, ring_radius + ring_width + 2)
            right_extent = max(left_extent, cursor_size + margin)
            bottom_extent = max(top_extent, cursor_size + margin)
            overlay_width = left_extent + right_extent + 1
            overlay_height = top_extent + bottom_extent + 1

            transparent = "#ff00ff"
            win = tk.Toplevel(self.root)
            self._cursor_highlight_window = win
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.configure(bg=transparent)
            try:
                win.wm_attributes("-transparentcolor", transparent)
            except Exception as exc:
                raise RuntimeError("Tk не поддерживает прозрачный cursor overlay") from exc
            canvas = tk.Canvas(
                win,
                width=overlay_width,
                height=overlay_height,
                bg=transparent,
                highlightthickness=0,
                bd=0,
            )
            self._cursor_highlight_canvas = canvas
            canvas.pack(fill="both", expand=True)
            hotspot_x = left_extent
            hotspot_y = top_extent
            if highlight:
                canvas.create_oval(
                    hotspot_x - ring_radius,
                    hotspot_y - ring_radius,
                    hotspot_x + ring_radius,
                    hotspot_y + ring_radius,
                    outline="yellow",
                    width=ring_width,
                )
            if custom_cursor:
                scale = cursor_size / 34.0
                outline_points = ((1, 1), (1, 27), (8, 21), (13, 33), (19, 31), (14, 20), (25, 20))
                fill_points = ((4, 5), (4, 21), (9, 16), (14, 29), (16, 28), (11, 16), (19, 16))

                def scaled_points(points):
                    result = []
                    for point_x, point_y in points:
                        result.extend((
                            hotspot_x + point_x * scale,
                            hotspot_y + point_y * scale,
                        ))
                    return result

                canvas.create_polygon(
                    *scaled_points(outline_points),
                    fill="#111111",
                    outline="#111111",
                )
                canvas.create_polygon(
                    *scaled_points(fill_points),
                    fill="#ffffff",
                    outline="#ffffff",
                )

            position = self.get_cursor_position()
            if position is None:
                raise RuntimeError("Windows не вернула позицию курсора для overlay")
            cursor_x, cursor_y = position
            if not self.position_cursor_overlay_window(
                win,
                overlay_width,
                overlay_height,
                cursor_x - left_extent,
                cursor_y - top_extent,
            ):
                raise RuntimeError("Не удалось позиционировать cursor overlay")
            if not self.make_window_clickthrough(win):
                raise RuntimeError("Не удалось включить click-through для cursor overlay")
            self._cursor_overlay_offset_x = left_extent
            self._cursor_overlay_offset_y = top_extent
            self._cursor_overlay_width = overlay_width
            self._cursor_overlay_height = overlay_height
            self.recording_custom_cursor_overlay_ready = bool(custom_cursor)
            self._update_cursor_highlight_overlay()
            return bool(custom_cursor)
        except Exception as exc:
            self.stop_cursor_highlight_overlay()
            self.log_exception("start_cursor_highlight_overlay", exc)
            return False

    def _update_cursor_highlight_overlay(self):
        try:
            win = self._cursor_highlight_window
            if not win or not self.is_recording:
                self._cursor_highlight_job = None
                return
            position = self.get_cursor_position()
            if position is None:
                raise RuntimeError("Windows не вернула позицию курсора")
            cursor_x, cursor_y = position
            if not self.position_cursor_overlay_window(
                win,
                self._cursor_overlay_width,
                self._cursor_overlay_height,
                cursor_x - self._cursor_overlay_offset_x,
                cursor_y - self._cursor_overlay_offset_y,
            ):
                raise RuntimeError("Не удалось обновить позицию cursor overlay")
            win.attributes("-topmost", True)
            self._cursor_highlight_job = self.root.after(16, self._update_cursor_highlight_overlay)
        except Exception:
            try:
                if self._cursor_highlight_window is not None and self.is_recording:
                    self._cursor_highlight_job = self.root.after(80, self._update_cursor_highlight_overlay)
                else:
                    self._cursor_highlight_job = None
            except Exception:
                self._cursor_highlight_job = None

    def stop_cursor_highlight_overlay(self):
        self.recording_custom_cursor_overlay_ready = False
        try:
            if self._cursor_highlight_job is not None:
                try:
                    self.root.after_cancel(self._cursor_highlight_job)
                except Exception:
                    pass
                self._cursor_highlight_job = None
            if self._cursor_highlight_window is not None:
                try:
                    self._cursor_highlight_window.destroy()
                except Exception:
                    pass
            self._cursor_highlight_window = None
            self._cursor_highlight_canvas = None
        except Exception:
            pass

    def stop_keys_overlay(self):
        try:
            if self._keys_hook is not None:
                try:
                    import keyboard as _kb
                    _kb.unhook(self._keys_hook)
                except Exception:
                    pass
                self._keys_hook = None
            if self._keys_overlay is not None:
                try:
                    self._keys_overlay.destroy()
                except Exception:
                    pass
                self._keys_overlay = None
                self._keys_overlay_label = None
        except Exception:
            pass

