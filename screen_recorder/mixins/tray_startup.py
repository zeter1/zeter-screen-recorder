from ..shared import *


class TrayStartupMixin:
    def get_startup_command(self):
        """Возвращает переносимую команду Run для .py и собранного .exe."""
        if getattr(sys, "frozen", False):
            executable = Path(sys.executable).resolve()
            if not executable.is_file():
                raise FileNotFoundError(f"Не найден файл программы для автозапуска: {executable}")
            return f'"{executable}" --tray'

        # sys.argv[0] может быть относительным и при запуске из реестра
        # разрешиться относительно другой рабочей папки. __file__ всегда
        # указывает именно на эту копию программы.
        script_path = get_program_entry_path()
        exe = Path(sys.executable).resolve()
        if exe.name.lower() == "python.exe":
            pythonw = exe.with_name("pythonw.exe")
            if pythonw.is_file():
                exe = pythonw
        if not exe.is_file():
            raise FileNotFoundError(f"Не найден Python для автозапуска: {exe}")
        if not script_path.is_file():
            raise FileNotFoundError(f"Не найден файл программы для автозапуска: {script_path}")
        return f'"{exe}" "{script_path}" --tray'

    def sync_startup_tray_setting(self, show_errors=True, source="settings"):
        """Синхронизирует настройку с HKCU Run и проверяет результат записи."""
        if os.name != "nt":
            return False
        enabled = bool(self.startup_tray_var.get())
        expected_command = None
        previous_command = None
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            access = winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, access) as key:
                try:
                    previous_command = winreg.QueryValueEx(key, APP_NAME)[0]
                except FileNotFoundError:
                    previous_command = None

                if enabled:
                    expected_command = self.get_startup_command()
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, expected_command)
                    actual_command, actual_type = winreg.QueryValueEx(key, APP_NAME)
                    if actual_type != winreg.REG_SZ or str(actual_command) != expected_command:
                        raise RuntimeError(
                            "Windows не подтвердила записанную команду автозапуска"
                        )
                    self.status_var.set("Автозапуск включён: при входе в Windows появятся трей и плавающая кнопка.")
                else:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except FileNotFoundError:
                        pass
                    try:
                        winreg.QueryValueEx(key, APP_NAME)
                    except FileNotFoundError:
                        pass
                    else:
                        raise RuntimeError("Windows не удалила запись автозапуска")
                    self.status_var.set("Автозапуск программы выключен.")

            self.diagnostic_log("windows_startup_synchronized", {
                "source": source,
                "enabled": enabled,
                "previous_command": previous_command,
                "expected_command": expected_command,
                "verified": True,
            })
            return True
        except Exception as exc:
            self.diagnostic_log("windows_startup_sync_failed", {
                "source": source,
                "enabled": enabled,
                "previous_command": previous_command,
                "expected_command": expected_command,
                "error": repr(exc),
            }, level="ERROR")
            self.status_var.set(f"Не удалось изменить автозапуск: {exc}")
            if show_errors:
                messagebox.showerror("Ошибка автозапуска", f"Не удалось изменить автозапуск:\n{exc}")
            return False

    def create_tray_image(self):
        """Создаёт понятную иконку для системного трея.

        Иконка зависит только от Pillow и не использует захват экрана.
        Поэтому трей может работать независимо от модулей записи.
        """
        if not PIL_AVAILABLE:
            return None
        image = Image.new("RGBA", (64, 64), (30, 30, 30, 255))
        draw = ImageDraw.Draw(image)
        # Красная кнопка записи
        draw.ellipse((13, 13, 51, 51), fill=(230, 60, 60, 255), outline=(255, 255, 255, 255), width=3)
        # Белый квадрат внутри — как стоп/rec-индикатор
        draw.rectangle((27, 27, 37, 37), fill=(255, 255, 255, 255))
        # Маленькая синяя полоска, чтобы иконка отличалась от других красных значков
        draw.rectangle((6, 54, 58, 60), fill=(80, 170, 255, 255))
        return image

    def tray_available(self):
        return bool(TRAY_AVAILABLE and PIL_AVAILABLE)

    @staticmethod
    def tray_registered_in_windows(icon):
        if os.name != "nt":
            return bool(icon.visible)
        hwnd = getattr(icon, "_hwnd", None)
        if not hwnd:
            return False

        class IconIdentifier(ctypes.Structure):
            _fields_ = [
                ("size", wintypes.DWORD), ("hwnd", wintypes.HWND),
                ("icon_id", wintypes.UINT), ("guid", wintypes.DWORD * 4),
            ]

        get_rect = ctypes.windll.shell32.Shell_NotifyIconGetRect
        get_rect.argtypes = [ctypes.POINTER(IconIdentifier), ctypes.POINTER(wintypes.RECT)]
        get_rect.restype = ctypes.c_long
        rectangle = wintypes.RECT()
        # pystray 0.19.5 sends the ID as hID, so uID stays zero. Accept the
        # truncated object ID too, in case the backend sets uID directly.
        for icon_id in (0, ctypes.c_uint(id(icon)).value):
            identifier = IconIdentifier(ctypes.sizeof(IconIdentifier), hwnd, icon_id)
            if get_rect(ctypes.byref(identifier), ctypes.byref(rectangle)) == 0:
                return True
        return False

    def run_tray_icon_safely(self, icon):
        setup_cancelled = threading.Event()

        def setup(ready_icon):
            try:
                if setup_cancelled.is_set():
                    return
                if self._exiting or self.tray_icon is not icon:
                    ready_icon.stop()
                    return
                ready_icon.visible = True
                if not self.tray_registered_in_windows(ready_icon):
                    raise RuntimeError("Windows did not register the tray icon")
            except Exception as exc:
                self.enqueue_hotkey_action(("tray_ready", icon, False))
                self.log_exception("tray_icon_setup", exc)
                ready_icon.stop()
                return
            self.enqueue_hotkey_action(("tray_ready", icon, True))
            self.diagnostic_log("tray_icon_ready", {
                "started_from_windows_startup": self.started_from_windows_startup,
            })

        try:
            icon.run(setup=setup)
        except Exception as exc:
            # pystray 0.19 starts a setup thread before creating the HWND.
            # If creating the HWND fails, _mark_ready never wakes that thread.
            setup_cancelled.set()
            setup_queue = getattr(icon, "_Icon__queue", None)
            if setup_queue is not None:
                setup_queue.put(False)
            self.log_exception("run_tray_icon_safely", exc)
        finally:
            self.enqueue_hotkey_action(("tray_ready", icon, False))

    def ensure_tray_icon(self):
        """Starts the tray asynchronously. None means Windows has yet to confirm."""
        if self.tray_icon is not None:
            return True if self.tray_confirmed else None

        if not self.tray_available():
            if not self.tray_unavailable_warned:
                self.tray_unavailable_warned = True
                self.diagnostic_log("tray_icon_dependencies_missing", level="WARN")
            return False

        menu = pystray.Menu(
            pystray.MenuItem("Открыть окно записи", lambda _icon, _item: self.enqueue_hotkey_action("show_recorder"), default=True),
            pystray.MenuItem("Последняя запись", lambda _icon, _item: self.enqueue_hotkey_action("show_latest_recording")),
            pystray.MenuItem("Показать плавающую панель", lambda _icon, _item: self.enqueue_hotkey_action("show_panel")),
            pystray.MenuItem("Настройки", lambda _icon, _item: self.enqueue_hotkey_action("open_settings")),
            pystray.MenuItem("Начать запись", lambda _icon, _item: self.enqueue_hotkey_action("tray_start")),
            pystray.MenuItem("Остановить запись", lambda _icon, _item: self.enqueue_hotkey_action("tray_stop")),
            pystray.MenuItem("Закрыть программу", lambda _icon, _item: self.enqueue_hotkey_action("exit_app")),
        )
        icon = pystray.Icon(APP_NAME, self.create_tray_image(), APP_TITLE, menu)
        self.tray_icon = icon
        self.tray_confirmed = False
        self.tray_setup_job = self.root.after(1200, self.on_tray_setup_timeout, icon)
        self.tray_thread = threading.Thread(target=self.run_tray_icon_safely, args=(icon,), daemon=True)
        self.tray_thread.start()
        return None

    def on_tray_setup_timeout(self, icon):
        self.tray_setup_job = None
        if self.tray_icon is icon and not self.tray_confirmed:
            self.tray_icon = None
            self.diagnostic_log("tray_setup_timed_out", level="WARN")
            self.apply_tray_visibility(False)
            threading.Thread(target=icon.stop, name="recorder-stop-tray", daemon=True).start()

    def finish_tray_setup(self, icon, ready):
        if self._exiting or self.tray_icon is not icon:
            return
        if self.tray_setup_job:
            self.root.after_cancel(self.tray_setup_job)
            self.tray_setup_job = None
        self.tray_confirmed = ready
        if not ready:
            self.tray_icon = None
        self.apply_tray_visibility(ready)

    def apply_tray_visibility(self, ready):
        minimize = self.minimize_when_tray_ready
        self.minimize_when_tray_ready = False
        if ready and minimize:
            self.root.withdraw()
            self.show_annotation_overlay(open_toolbar=False)
            self.status_var.set("Программа работает в трее.")
        elif not ready:
            self.status_var.set("Не удалось открыть значок в трее.")
            if self.started_from_windows_startup and self.root.state() == "withdrawn":
                self.show_recorder_window()
            elif minimize:
                self.root.iconify()
            elif (self.root.state() == "withdrawn" and not self.is_recording
                  and not self.is_starting and not self.is_finalizing):
                self.show_recorder_window()

    def minimize_to_tray(self):
        """Keeps the window available until the tray is ready."""
        self.stop_inline_audio_check()
        self.minimize_when_tray_ready = True
        ready = self.ensure_tray_icon()
        if ready is not None:
            self.apply_tray_visibility(ready)
        return ready is not False

    def show_from_tray(self):
        # Это действие показывает панель, сохраняя состояние главного окна.
        try:
            self.show_annotation_overlay(open_toolbar=True)
        except Exception as exc:
            self.status_var.set(f"Не удалось показать плавающую панель: {exc}")
