"""Persisted settings contract (partial legacy dictionaries remain valid)."""
from typing import TypedDict, Mapping, TypeAlias
from types import MappingProxyType


class AppSettings(TypedDict, total=False):
    """Known normalized keys; unknown legacy keys are preserved by the storage layer."""
    output_folder: str
    format: str
    fps: str
    auto_adjust_fps: bool
    video_bitrate: str
    capture_method: str
    encoder: str
    webcam_device: str
    audio_bitrate: str
    mic_device: str
    system_device: str
    mic_volume: int
    system_volume: int
    draw_enabled: bool
    floating_panel_size: int
    cursor_visible: bool
    cursor_size_percent: int
    cursor_highlight: bool
    cursor_highlight_size: int
    startup_tray: bool
    hotkey: str
    pause_hotkey: str
    screenshot_hotkey: str
    monitor_index: str
    auto_stop_minutes: str
    appearance: str
    countdown_enabled: bool
    show_keys_overlay: bool
    open_folder_after_stop: bool
    problem_logs_enabled: bool
    problem_logs_retention_days: str
    problem_logs_error_retention_days: str
    problem_logs_max_file_mb: str
    problem_logs_cleanup_on_start: bool
    problem_logs_keep_successful: bool
    screenshot_draw_color: str
    screenshot_draw_size: int
    screenshot_arrow_color: str
    screenshot_arrow_size: int
    floating_panel_x: int
    floating_panel_y: int
    webcam_preview_x: int
    webcam_preview_y: int
    webcam_preview_width: int
    webcam_preview_height: int
    screenshot_toolbar_x: int
    screenshot_toolbar_y: int


NUMERIC_SETTINGS = {
    "auto_stop_minutes": (float, 0, 100000, "0"),
    "problem_logs_retention_days": (int, 0, 3650, "120"),
    "problem_logs_error_retention_days": (int, 0, 3650, "120"),
    "problem_logs_max_file_mb": (float, 0.2, 20, "2"),
}


def parse_setting_number(key, raw):
    """Возвращает запись принятого числа для settings.json или None."""
    cast, minimum, maximum, _default = NUMERIC_SETTINGS[key]
    try:
        value = cast(str(raw).strip().replace(",", "."))
    except (TypeError, ValueError, OverflowError):
        return None
    if not minimum <= value <= maximum:
        return None
    return str(int(value)) if cast is int or value.is_integer() else str(value)


def normalize_setting_bool(value, default):
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    if isinstance(value, str):
        value = value.strip().lower()
        if value in ("true", "1", "yes", "on"):
            return True
        if value in ("false", "0", "no", "off"):
            return False
    return default




# GUI captures plain values, not Tk handles. Legacy persisted AppSettings remains a dict.
SnapshotValue: TypeAlias = str | int | float | bool | None | tuple[str, ...]
RecordingSettingsSnapshot: TypeAlias = Mapping[str, SnapshotValue]


def freeze_recording_settings(values: Mapping[str, object]) -> RecordingSettingsSnapshot:
    """Copy known scalar values and immutable key list at the session boundary."""
    frozen: dict[str, SnapshotValue] = {}
    for key, value in values.items():
        if isinstance(value, (str, int, float, bool)) or value is None:
            frozen[key] = value
        elif key == "raw_settings_keys" and isinstance(value, (list, tuple)):
            frozen[key] = tuple(str(item) for item in value)
        else:
            # Diagnostic metadata must not retain Tk variables or mutable owner objects.
            frozen[key] = None
    return MappingProxyType(frozen)
