from ..shared import *
from ..settings_model import AppSettings, NUMERIC_SETTINGS, parse_setting_number, normalize_setting_bool
from .problem_logs import ProblemLogsMixin
from ..components.appearance import THEMES
from .finalize import FinalizeMixin


def build_default_settings(*, resolve_folder=True) -> AppSettings:
    """Значения настроек по умолчанию — единый источник для сброса вкладок.

    Должны совпадать с дефолтами из app.py: сброс возвращает ровно те значения,
    с которыми программа стартует на чистом settings.json.
    """
    return {
        "output_folder": default_recording_output_folder() if resolve_folder else "",
        "format": "mkv",
        "appearance": THEMES[0],
        "fps": "60",
        "auto_adjust_fps": False,
        "video_bitrate": "16",
        "capture_method": DEFAULT_CAPTURE_METHOD,
        "encoder": DEFAULT_ENCODER_METHOD,
        "webcam_device": WEBCAM_AUTO,
        "audio_bitrate": "192k",
        "mic_device": MIC_AUDIO_DEFAULT,
        "system_device": SYSTEM_AUDIO_DEFAULT,
        "mic_volume": 100,
        "system_volume": 100,
        "floating_panel_size": 34,
        "cursor_visible": True,
        "cursor_size_percent": 100,
        "cursor_highlight": False,
        "cursor_highlight_size": 70,
        "startup_tray": False,
        "hotkey": "ctrl+shift+r",
        "pause_hotkey": PAUSE_HOTKEY_DEFAULT,
        "screenshot_hotkey": "f10",
        "monitor_index": "1",
        "countdown_enabled": True,
        "show_keys_overlay": False,
        "open_folder_after_stop": False,
        "problem_logs_enabled": True,
        "problem_logs_cleanup_on_start": True,
        "problem_logs_keep_successful": True,
        **{key: rule[3] for key, rule in NUMERIC_SETTINGS.items()},
    }


# Какие ключи настроек сбрасывает каждая вкладка. Ключ — имя переменной
# Tkinter без суффикса «_var».
SETTINGS_TAB_VARS = {
    "overview": ("appearance", "fps", "video_bitrate", "encoder", "auto_adjust_fps"),
    "file": ("output_folder", "format"),
    "video": (
        "fps", "auto_adjust_fps", "video_bitrate", "capture_method", "encoder",
        "monitor_index", "cursor_visible", "cursor_size_percent", "cursor_highlight",
        "cursor_highlight_size", "webcam_device",
    ),
    "audio": ("mic_device", "system_device", "mic_volume", "system_volume", "audio_bitrate"),
    "controls": (
        "hotkey", "pause_hotkey", "screenshot_hotkey", "floating_panel_size",
        "startup_tray", "auto_stop_minutes", "countdown_enabled",
        "show_keys_overlay", "open_folder_after_stop",
    ),
    "logs": (
        "problem_logs_enabled", "problem_logs_retention_days",
        "problem_logs_error_retention_days", "problem_logs_max_file_mb",
        "problem_logs_cleanup_on_start", "problem_logs_keep_successful",
    ),
}


SCREENSHOT_STYLE_DEFAULTS = {
    "screenshot_draw_color": "#ff3b30",
    "screenshot_draw_size": 5,
    "screenshot_arrow_color": "#ff3b30",
    "screenshot_arrow_size": 4,
}
GEOMETRY_KEYS = (
    "floating_panel_x", "floating_panel_y", "webcam_preview_x",
    "webcam_preview_y", "webcam_preview_width", "webcam_preview_height",
    "screenshot_toolbar_x", "screenshot_toolbar_y",
)


class SettingsMixin:
    def apply_default_settings(self, keys):
        """Ставит перечисленным ключам значения по умолчанию и сохраняет их.

        Побочные эффекты (перерегистрация хоткеев, индикаторы звука, размер
        плавающей кнопки) срабатывают сами через уже подписанные trace-обработчики.
        """
        defaults = build_default_settings()
        changed = []
        for key in keys:
            if key not in defaults:
                continue
            # Обычно настройка живёт в Tk-переменной «{key}_var»; «output_folder»
            # хранится в переменной без суффикса.
            var = getattr(self, f"{key}_var", None)
            if var is None:
                var = getattr(self, key, None)
            if var is None:
                continue
            value = defaults[key]
            try:
                old_value = var.get()
                var.set(value)
            except Exception:
                continue
            # StringVar.get() возвращает строку, а дефолт может быть числом:
            # сравниваем как текст, чтобы «100» не считался изменением от 100.
            if str(old_value) != str(value):
                changed.append(key)
        self.schedule_save_settings()
        return changed

    def reset_settings_tab(self, tab_key):
        keys = SETTINGS_TAB_VARS.get(tab_key, ())
        return self.apply_default_settings(keys)

    def reset_all_settings(self):
        # Screenshot styles live in the settings dictionary, not Tk variables.
        # Preserve window placement and unknown keys from newer versions.
        if not isinstance(getattr(self, "settings", None), dict):
            self.settings = {}
        changed = []
        for key, default in SCREENSHOT_STYLE_DEFAULTS.items():
            if self.settings.get(key, default) != default:
                changed.append(key)
            self.settings[key] = default
        return changed + self.apply_default_settings(list(build_default_settings().keys()))

    def normalize_loaded_settings(self, data) -> AppSettings:
        if not isinstance(data, dict):
            raise ValueError("Корень settings.json должен быть объектом JSON")
        data = dict(data)
        if "appearance" in data and data["appearance"] not in THEMES:
            data["appearance"] = THEMES[0]
        normalized_keys = []
        for key in ("mic_volume", "system_volume"):
            if key not in data:
                continue
            try:
                if type(data[key]) is bool:
                    raise ValueError("boolean volume")
                value = int(data[key])
            except (TypeError, ValueError, OverflowError):
                value = 100
            # Match the UI's 0..200 percent range; preserve all unrelated fields.
            normalized = max(0, min(200, value))
            if type(data[key]) is not int or data[key] != normalized:
                normalized_keys.append(key)
            data[key] = normalized
        if normalized_keys:
            self.diagnostic_log("settings_audio_volume_normalized", {"keys": normalized_keys}, level="WARN")
        for key, (cast, minimum, maximum, default) in NUMERIC_SETTINGS.items():
            if key not in data:
                continue
            old_value = data[key]
            if type(old_value) not in (str, int, float):
                data[key] = "0" if key.endswith("retention_days") else default
                continue
            if key.startswith("problem_logs_"):
                # Сохраняем прежний фактический срок, включая бессрочное хранение.
                old_value = ProblemLogsMixin._coerce_number(old_value, default, minimum, maximum, cast is float)
            data[key] = parse_setting_number(key, old_value) or default
        # Do not fill missing keys: partial legacy files remain supported.
        defaults = build_default_settings(resolve_folder=False)
        for key, default in defaults.items():
            if key not in data:
                continue
            value = data[key]
            if type(default) is bool:
                safe_default = False if key == "problem_logs_cleanup_on_start" else default
                data[key] = normalize_setting_bool(value, safe_default)
            elif key in ("output_folder", "mic_device", "system_device", "webcam_device",
                         "hotkey", "pause_hotkey", "screenshot_hotkey"):
                # Keep actual device names and custom shortcuts intact.
                if not isinstance(value, str) or "\x00" in value or (key not in ("output_folder", "hotkey") and not value.strip()):
                    data[key] = default
            elif key == "format":
                data[key] = normalize_output_format(value)
            elif key == "capture_method":
                data[key] = value if value in CAPTURE_METHODS and "DXcam" not in value else default
            elif key == "encoder":
                data[key] = value if value in ENCODER_METHODS else default
            elif key == "fps":
                allowed = (24, 25, 30, 48, 50, 60, 72, 75, 90, 100, 120, 144, 165, 240)
                try:
                    fps = int(str(value).strip())
                    if fps <= 0:
                        raise ValueError("nonpositive fps")
                    data[key] = str(min(allowed, key=lambda n: abs(n-fps)))
                except (TypeError, ValueError, OverflowError):
                    data[key] = default
            elif key == "video_bitrate":
                if type(value) not in (str, int, float) or str(value).strip().startswith("-"):
                    data[key] = default
                else:
                    data[key] = str(normalize_video_bitrate_mbps(value, default=16))
            elif key == "audio_bitrate":
                data[key] = FinalizeMixin.normalize_audio_bitrate_value(value)
            elif key == "monitor_index":
                try:
                    index = int(str(value).strip())
                    data[key] = str(index) if 1 <= index <= 256 else default
                except (TypeError, ValueError, OverflowError):
                    data[key] = default
            elif key == "floating_panel_size":
                data[key] = normalize_floating_panel_size(value)
            elif key == "cursor_size_percent":
                data[key] = normalize_recording_cursor_size_percent(value)
            elif key == "cursor_highlight_size":
                try:
                    if type(value) is bool:
                        raise ValueError("boolean cursor size")
                    data[key] = max(20, min(200, int(value)))
                except (TypeError, ValueError, OverflowError):
                    data[key] = default

        if "draw_enabled" in data:
            data["draw_enabled"] = True
        for key, default in SCREENSHOT_STYLE_DEFAULTS.items():
            if key in data:
                data[key] = (normalize_screenshot_annotation_color(data[key], default)
                             if key.endswith("_color") else
                             normalize_screenshot_annotation_size(data[key], "draw" if "_draw_" in key else "arrow"))
        for key in GEOMETRY_KEYS:
            if key not in data:
                continue
            try:
                value = int(str(data[key]).strip())
                if not -100000 <= value <= 100000 or (key.endswith(("_width", "_height")) and value <= 0):
                    raise ValueError("invalid geometry")
                data[key] = value
            except (TypeError, ValueError, OverflowError):
                data.pop(key, None)
        return data

    def load_settings(self) -> AppSettings:
        # Главный файл настроек хранится рядом с программой. Резервная копия
        # нужна на случай повреждения JSON после аварийного выключения Windows.
        for candidate, is_backup in (
            (SETTINGS_PATH, False),
            (SETTINGS_BACKUP_PATH, True),
        ):
            try:
                if not candidate.exists():
                    continue
                data = self.normalize_loaded_settings(json.loads(candidate.read_text(encoding="utf-8")))
                if not data:
                    raise ValueError("Пустой файл настроек")
                if is_backup:
                    self.diagnostic_log(
                        "settings_recovered_from_backup",
                        {"backup_path": candidate, "settings_path": SETTINGS_PATH},
                        level="WARN",
                    )
                    try:
                        atomic_write_text(
                            SETTINGS_PATH,
                            json.dumps(data, ensure_ascii=False, indent=2),
                        )
                    except Exception as restore_exc:
                        self.diagnostic_log(
                            "settings_backup_restore_failed",
                            {"error": repr(restore_exc)},
                            level="ERROR",
                        )
                return data
            except Exception as exc:
                self.diagnostic_log(
                    "load_settings_failed",
                    {"settings_path": candidate, "is_backup": is_backup, "error": repr(exc)},
                    level="ERROR",
                )

        # Мягкая миграция со старой версии, где настройки лежали в AppData.
        try:
            old_path = Path(os.getenv("APPDATA", str(Path.home()))) / APP_NAME / "settings.json"
            if old_path.exists():
                data = self.normalize_loaded_settings(json.loads(old_path.read_text(encoding="utf-8")))
                try:
                    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
                    atomic_write_text(
                        SETTINGS_PATH,
                        json.dumps(data, ensure_ascii=False, indent=2),
                    )
                except Exception as exc:
                    self.diagnostic_log("settings_legacy_migration_failed", {
                        "old_path": old_path, "settings_path": SETTINGS_PATH, "error": repr(exc),
                        "loaded_in_memory": True,
                    }, level="WARN")
                else:
                    self.diagnostic_log("settings_migrated_from_appdata", {"old_path": old_path, "settings_path": SETTINGS_PATH})
                return data
        except Exception as exc:
            self.diagnostic_log("load_old_settings_failed", {"error": repr(exc)}, level="WARN")

        return {}

    def save_settings(self):
        if self.initializing:
            return
        if getattr(self, "_exiting", False):
            self.commit_settings_hotkeys()
            self.commit_settings_retention()
        data = {
            "output_folder": self.output_folder.get(),
            "format": self.format_var.get(),
            "fps": self.fps_var.get(),
            "auto_adjust_fps": bool(self.auto_adjust_fps_var.get()),
            "video_bitrate": str(normalize_video_bitrate_mbps(self.video_bitrate_var.get())),
            "capture_method": self.capture_method_var.get(),
            "encoder": self.encoder_var.get(),
            "webcam_device": self.webcam_device_var.get().strip() or WEBCAM_AUTO,
            "audio_bitrate": self.audio_bitrate_var.get(),
            "mic_device": self.mic_device_var.get(),
            "system_device": self.system_device_var.get(),
            "mic_volume": int(self.mic_volume_var.get()),
            "system_volume": int(self.system_volume_var.get()),
            "draw_enabled": True,
            "floating_panel_size": normalize_floating_panel_size(self.floating_panel_size_var.get()),
            "cursor_visible": bool(self.cursor_visible_var.get()),
            "cursor_size_percent": normalize_recording_cursor_size_percent(self.cursor_size_percent_var.get()),
            "cursor_highlight": bool(self.cursor_highlight_var.get()),
            "cursor_highlight_size": int(self.cursor_highlight_size_var.get()),
            "startup_tray": bool(self.startup_tray_var.get()),
            "hotkey": self.hotkey_var.get().strip(),
            "pause_hotkey": self.pause_hotkey_var.get().strip() or PAUSE_HOTKEY_DEFAULT,
            "screenshot_hotkey": self.screenshot_hotkey_var.get().strip(),
            "monitor_index": self.monitor_index_var.get().strip() or "1",
            "auto_stop_minutes": self.auto_stop_minutes_var.get().strip() or "0",
            "countdown_enabled": bool(self.countdown_enabled_var.get()),
            "show_keys_overlay": bool(self.show_keys_overlay_var.get()),
            "open_folder_after_stop": bool(self.open_folder_after_stop_var.get()),
            "problem_logs_enabled": bool(self.problem_logs_enabled_var.get()),
            "problem_logs_retention_days": str(self.problem_logs_retention_days_var.get()).strip() or "120",
            "problem_logs_error_retention_days": str(self.problem_logs_error_retention_days_var.get()).strip() or "120",
            "problem_logs_max_file_mb": str(self.problem_logs_max_file_mb_var.get()).strip() or "2",
            "problem_logs_cleanup_on_start": bool(self.problem_logs_cleanup_on_start_var.get()),
            "problem_logs_keep_successful": bool(self.problem_logs_keep_successful_var.get()),
        }
        raw_settings = self.settings if isinstance(getattr(self, "settings", None), dict) else {}
        if "appearance_var" in vars(self):
            data["appearance"] = self.appearance_var.get()
        data.update({
            "screenshot_draw_color": normalize_screenshot_annotation_color(
                raw_settings.get("screenshot_draw_color"),
            ),
            "screenshot_draw_size": normalize_screenshot_annotation_size(
                raw_settings.get("screenshot_draw_size"),
                "draw",
            ),
            "screenshot_arrow_color": normalize_screenshot_annotation_color(
                raw_settings.get("screenshot_arrow_color"),
            ),
            "screenshot_arrow_size": normalize_screenshot_annotation_size(
                raw_settings.get("screenshot_arrow_size"),
                "arrow",
            ),
        })
        # Keep unknown fields; validate each stored coordinate independently.
        data = self.normalize_loaded_settings({**raw_settings, **data})
        if isinstance(getattr(self, "settings", None), dict):
            self.settings.clear()
            self.settings.update(data)
        else:
            self.settings = dict(data)
        try:
            SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(data, ensure_ascii=False, indent=2)
            # Обновляем backup только из заведомо корректного старого JSON. Если
            # основной файл уже повреждён, хорошую резервную копию не затираем.
            try:
                if SETTINGS_PATH.exists():
                    previous_text = SETTINGS_PATH.read_text(encoding="utf-8")
                    previous_data = json.loads(previous_text)
                    normalized_previous = self.normalize_loaded_settings(previous_data)
                    if not previous_data or json.dumps(normalized_previous, sort_keys=True) != json.dumps(previous_data, sort_keys=True):
                        raise ValueError("Предыдущие настройки требуют исправления значений; хорошая резервная копия сохранена.")
                    # Avoid replacing a known-good backup with equivalent JSON.
                    try:
                        backup_data = json.loads(SETTINGS_BACKUP_PATH.read_text(encoding="utf-8"))
                    except (OSError, ValueError):
                        backup_data = None
                    known_keys = set(build_default_settings(resolve_folder=False)) | set(SCREENSHOT_STYLE_DEFAULTS)
                    if isinstance(backup_data, dict) and (known_keys & backup_data.keys()) - previous_data.keys():
                        raise ValueError("Основной файл настроек неполный; резервная копия сохранена.")
                    if json.dumps(backup_data, sort_keys=True) != json.dumps(previous_data, sort_keys=True):
                        atomic_write_text(SETTINGS_BACKUP_PATH, previous_text)
            except Exception as backup_exc:
                self.diagnostic_log(
                    "settings_backup_update_skipped",
                    {"error": repr(backup_exc)},
                    level="WARN",
                )
            atomic_write_text(SETTINGS_PATH, serialized)
            self.diagnostic_log("settings_saved", {"settings_path": SETTINGS_PATH, "settings": data})
            try:
                self.flash_settings_saved_badge()
            except Exception:
                pass
        except Exception as exc:
            self.log_exception("save_settings", exc)
            self.set_settings_save_notice("Не удалось сохранить настройки", failed=True)

    def set_settings_save_notice(self, text, *, failed=False):
        job = getattr(self, "settings_saved_badge_job", None)
        if job is not None:
            self.root.after_cancel(job)
            self.settings_saved_badge_job = None
        style = "SettingsSaveError.TLabel" if failed else "SettingsSaved.TLabel"
        self.settings_save_notice = (text, style)
        badge = getattr(self, "settings_saved_badge", None)
        if badge is not None and badge.winfo_exists():
            badge.configure(text=text, style=style)

    def update_cursor_state_text(self):
        try:
            if not hasattr(self, "cursor_state_text"):
                return
            visible = "виден" if self.cursor_visible_var.get() else "скрыт"
            size_percent = normalize_recording_cursor_size_percent(self.cursor_size_percent_var.get())
            if self.cursor_highlight_var.get():
                self.cursor_state_text.set(
                    f"{visible} {size_percent}%, подсветка {int(self.cursor_highlight_size_var.get())}"
                )
            else:
                self.cursor_state_text.set(f"{visible} {size_percent}%, без подсветки")
        except Exception:
            pass

    def update_auto_adjust_fps_text(self):
        try:
            if not hasattr(self, "auto_adjust_fps_text"):
                return
            self.auto_adjust_fps_text.set("включена" if self.auto_adjust_fps_var.get() else "выключена")
        except Exception:
            pass

    def on_cursor_setting_changed(self, *_args):
        self.update_cursor_state_text()
        self.schedule_save_settings()

    def on_floating_panel_setting_changed(self, *_args):
        self.schedule_save_settings()
        if self.initializing:
            return
        try:
            # В новой логике плавающая панель — единственный основной интерфейс.
            # Не даём старым настройкам или случайному изменению переменной
            # выключить её и оставить программу только в фоне.
            if not self.draw_enabled_var.get():
                self.draw_enabled_var.set(True)
                return
            self.show_annotation_overlay(open_toolbar=True)
        except Exception as exc:
            self.log_exception("on_floating_panel_setting_changed", exc)

    def on_floating_panel_size_changed(self, *_args):
        self.schedule_save_settings()
        if self.initializing:
            return
        try:
            if self.annotation_overlay is not None:
                self.annotation_overlay.apply_bubble_size()
        except Exception as exc:
            self.log_exception("on_floating_panel_size_changed", exc)

    def schedule_save_settings(self, *_args):
        if self.initializing or getattr(self, "_exiting", False):
            return
        self.update_cursor_state_text()
        self.update_auto_adjust_fps_text()
        self.set_settings_save_notice("Сохраняю изменения…")
        if self.save_job:
            self.root.after_cancel(self.save_job)
        self.save_job = self.root.after(400, self.save_settings)

    def bind_setting_traces(self):
        if "appearance_var" in vars(self):
            self.appearance_var.trace_add("write", self.change_appearance)
            self.appearance_var.trace_add("write", self.schedule_save_settings)
        general_vars = [
            self.output_folder,
            self.format_var,
            self.fps_var,
            self.auto_adjust_fps_var,
            self.video_bitrate_var,
            self.capture_method_var,
            self.encoder_var,
            self.audio_bitrate_var,
            self.mic_volume_var,
            self.system_volume_var,
            self.auto_stop_minutes_var,
            self.countdown_enabled_var,
            self.show_keys_overlay_var,
            self.open_folder_after_stop_var,
            self.cursor_visible_var,
            self.cursor_size_percent_var,
            self.cursor_highlight_var,
            self.cursor_highlight_size_var,
            self.monitor_index_var,
            self.problem_logs_enabled_var,
            self.problem_logs_retention_days_var,
            self.problem_logs_error_retention_days_var,
            self.problem_logs_max_file_mb_var,
            self.problem_logs_cleanup_on_start_var,
            self.problem_logs_keep_successful_var,
        ]
        for var in general_vars:
            var.trace_add("write", self.schedule_save_settings)

        for var in (
            self.problem_logs_enabled_var,
            self.problem_logs_retention_days_var,
            self.problem_logs_error_retention_days_var,
            self.problem_logs_max_file_mb_var,
            self.problem_logs_cleanup_on_start_var,
            self.problem_logs_keep_successful_var,
        ):
            var.trace_add("write", self.on_problem_logs_setting_changed)

        self.draw_enabled_var.trace_add("write", self.on_floating_panel_setting_changed)
        self.floating_panel_size_var.trace_add("write", self.on_floating_panel_size_changed)
        self.mic_device_var.trace_add("write", self.on_audio_device_changed)
        self.system_device_var.trace_add("write", self.on_audio_device_changed)
        self.webcam_device_var.trace_add("write", self.on_webcam_device_changed)
        self.hotkey_var.trace_add("write", self.on_hotkey_changed)
        self.pause_hotkey_var.trace_add("write", self.on_hotkey_changed)
        self.screenshot_hotkey_var.trace_add("write", self.on_hotkey_changed)
        self.startup_tray_var.trace_add("write", self.on_startup_tray_changed)

    def on_audio_device_changed(self, *_args):
        self.schedule_save_settings()
        self.schedule_meter_restart()

    def on_webcam_device_changed(self, *_args):
        self.schedule_save_settings()
        if self.initializing or getattr(self, "_exiting", False):
            return
        preview = getattr(self, "webcam_preview", None)
        if preview is None or not preview.is_open():
            return
        preview.close()
        # Keep the identity even when cleanup completed synchronously.
        if self.webcam_preview is None:
            self.webcam_preview = preview
        deadline = time.monotonic() + 10
        def reopen_when_released():
            if getattr(self, "_exiting", False) or self.webcam_preview is not preview or preview.is_open():
                return
            if not preview.has_pending_resources():
                self.toggle_webcam_preview()
            elif time.monotonic() < deadline:
                schedule_reopen()
            else:
                self.status_var.set("Не удалось переключить вебкамеру: предыдущий драйвер не освободился.")
        def schedule_reopen():
            try:
                self.root.after(120, reopen_when_released)
            except Exception:
                # The old owner must survive a failed GUI scheduling call.
                self.status_var.set("Не удалось запланировать переключение вебкамеры.")
        schedule_reopen()

    def on_hotkey_changed(self, *_args):
        if not self.screenshot_hotkey_capture_active:
            self.screenshot_hotkey_display_var.set(self.screenshot_hotkey_var.get())
        if self.initializing or getattr(self, "_exiting", False):
            return
        self.schedule_save_settings()
        if self.hotkey_job:
            self.root.after_cancel(self.hotkey_job)
        self.hotkey_job = self.root.after(600, self.register_hotkey)

    def on_startup_tray_changed(self, *_args):
        self.schedule_save_settings()
        if self.initializing:
            return
        if self.sync_startup_tray_setting(show_errors=True, source="settings_change"):
            # Не ждём отложенного сохранения: состояние файла настроек и Run
            # должны измениться вместе даже при быстром закрытии программы.
            self.save_settings()
