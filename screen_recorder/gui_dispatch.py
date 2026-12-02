"""Bounded GUI dispatch; no Tk, keyboard, capture or runtime imports."""
from dataclasses import dataclass
from queue import Empty

@dataclass(frozen=True)
class HotkeyEvent:
    action: str
    generation: int

@dataclass(frozen=True)
class AnnotationEscapeEvent:
    overlay: object
    generation: int

@dataclass(frozen=True)
class RecordingStopEvent:
    token: object
    phase: str

@dataclass(frozen=True)
class PauseResultEvent:
    token: object

ACTION_METHODS = {
    "record": "handle_record_hotkey",
    "pause": "handle_pause_hotkey",
    "screenshot": "handle_screenshot_hotkey",
    "show_recorder": "show_recorder_window",
    "show_latest_recording": "show_latest_recording",
    "show_panel": "show_from_tray",
    "open_settings": "open_settings_window",
    "tray_start": "start_recording",
    "tray_stop": "stop_recording",
    "exit_app": "exit_app",
}
RESULT_METHODS = {
    "tray_ready": "finish_tray_setup",
    "device_probe_finished": "finish_device_refresh",
    "problem_log_size": "apply_problem_log_size",
    "problem_log_cleanup_finished": "finish_problem_log_cleanup",
    "orphan_scan_finished": "finish_orphan_scan",
    "screenshot_finished": "_finish_screenshot_capture",
    "screenshot_snapshot_ready": "_handle_screenshot_snapshot_ready",
    "screenshot_hotkey_captured": "_finish_screenshot_hotkey_capture",
}

def report_error(owner, context, error):
    """Diagnostics are best effort; never abort action delivery."""
    try:
        owner.log_exception(context, error)
    except Exception:
        return False
    return True

def generation_current(owner, generation):
    return not getattr(owner, "_exiting", False) and (
        generation is None or (
            getattr(owner, "_hotkey_registrations_enabled", True)
            and not getattr(owner, "screenshot_hotkey_capture_active", False)
            and generation == getattr(owner, "hotkey_registration_generation", None)
        )
    )

def dispatch_one(owner, action):
    """Return False after exit; unknown messages are intentionally ignored."""
    if isinstance(action, PauseResultEvent):
        owner._deliver_pause_event(action)
        return True
    if isinstance(action, RecordingStopEvent):
        owner._deliver_recording_stop_event(action)
        return True
    if isinstance(action, AnnotationEscapeEvent):
        overlay = getattr(owner, "annotation_overlay", None)
        if (not getattr(owner, "_exiting", False)
                and overlay is action.overlay
                and not getattr(overlay, "_destroyed", False)
                and getattr(overlay, "pen_active", False)
                and getattr(overlay, "_pen_generation", 0) == action.generation):
            overlay.put_down_pencil()
        return True
    if isinstance(action, HotkeyEvent):
        if not generation_current(owner, action.generation):
            return True
        action = action.action
    if isinstance(action, str):
        method = ACTION_METHODS.get(action)
        if method:
            getattr(owner, method)()
            return action != "exit_app"
        if action == "escape":
            overlay = getattr(owner, "annotation_overlay", None)
            if overlay is not None:
                overlay.put_down_pencil()
    elif isinstance(action, tuple) and action and isinstance(action[0], str):
        method = RESULT_METHODS.get(action[0])
        if method:
            getattr(owner, method)(*action[1:])
    return True

def drain(owner, limit=20):
    """GUI-only bounded FIFO pump; failure in one event cannot strand others."""
    for _ in range(limit):
        if getattr(owner, "_exiting", False) or not getattr(owner, "running", True):
            break
        try:
            action = owner.hotkey_action_queue.get_nowait()
        except Empty:
            break
        try:
            if not dispatch_one(owner, action):
                break
        except Exception as exc:
            report_error(owner, "process_hotkey_action", exc)
            if action == "exit_app":
                break
