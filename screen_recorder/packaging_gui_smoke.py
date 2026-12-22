"""Opt-in isolated GUI/desktop smoke. Desktop mode uses real hotkey hooks and tray; no capture."""
from __future__ import annotations

import json
import ctypes
import threading
import time
import os
import atexit
from pathlib import Path
import tkinter as tk

from . import shared as s
from .app import ScreenRecorderProWin11
from .mixins.settings import build_default_settings


MARKER = "screen-recorder-packaging-gui-smoke-v1"
DESKTOP_MARKER = "screen-recorder-packaging-desktop-smoke-v1"


def run_packaging_gui_smoke(*, desktop=False) -> int:
    root_dir = s.APP_DIR.resolve()
    marker = root_dir / ".screen-recorder-qa"
    # Fail closed: never run the test mode against a user's existing data directory.
    try:
        if marker.read_text(encoding="utf-8").strip() != (DESKTOP_MARKER if desktop else MARKER):
            return 31
        if not all(Path(p).resolve().is_relative_to(root_dir) for p in
                   (s.DATA_DIR, s.SETTINGS_DIR, s.SETTINGS_PATH, s.LOGS_DIR,
                    s.TEMP_RECORDINGS_DIR, s.RECENT_RECORDINGS_PATH)):
            return 32
        if s.SETTINGS_PATH.exists() or s.SETTINGS_BACKUP_PATH.exists() or s.RECENT_RECORDINGS_PATH.exists():
            return 33
        output = root_dir / "gui_qa_output"
        output.mkdir(exist_ok=False)
        (output / "fixture.mp4").write_bytes(b"GUI history fixture only")
    except (OSError, ValueError):
        return 34

    guard = None
    if desktop:
        if os.name != "nt":
            return 36
        guard = s.SingleInstanceGuard()
        if not guard.acquire() or not guard.mutex_handle:
            return 37
        atexit.register(guard.release)
    calls = []

    class SmokeApp(ScreenRecorderProWin11):
        # The real widget/layout implementations are used. Only external side
        # effects are disabled, including old AppData migration.
        def load_settings(self):
            data = build_default_settings(resolve_folder=False)
            data.update(output_folder=str(output), startup_tray=False, hotkey="",
                        screenshot_hotkey="", mic_device=s.NO_AUDIO, system_device=s.NO_AUDIO,
                        problem_logs_cleanup_on_start=False, problem_logs_enabled=False)
            if desktop:
                data.update(hotkey="ctrl+alt+shift+f11", pause_hotkey="ctrl+alt+shift+f12",
                            screenshot_hotkey="ctrl+alt+shift+f10")
            return data

        def sync_startup_tray_setting(self, *args, **kwargs): return True
        def cleanup_stale_ffmpeg_processes_from_previous_runs(self, *args, **kwargs): return None
        def schedule_audio_device_refresh(self, *args, **kwargs): return None
        def request_device_refresh(self, *args, **kwargs): return None
        def start_background_preparation(self, *args, **kwargs): return None
        def start_audio_meters(self, *args, **kwargs): return None
        def sync_audio_meters(self, *args, **kwargs): return None
        def register_hotkey(self, *args, **kwargs):
            return super().register_hotkey(*args, **kwargs) if desktop else None
        def schedule_startup_hotkey_recovery(self, *args, **kwargs): return None
        def _remove_registered_hotkeys(self, *args, **kwargs):
            return super()._remove_registered_hotkeys(*args, **kwargs) if desktop else None
        def start_minimal_panel_mode(self, *args, **kwargs): return None
        def recover_orphan_segments(self, *args, **kwargs): return None
        def cleanup_problem_logs_on_start(self, *args, **kwargs): return None
        def ensure_tray_icon(self, *args, **kwargs):
            return super().ensure_tray_icon(*args, **kwargs) if desktop else False
        # The real hotkey handlers dispatch to these no-capture endpoints.
        def start_recording(self): calls.append("record")
        def stop_recording(self): calls.append("stop")
        def toggle_pause(self): calls.append("pause")
        def take_screenshot(self): calls.append("screenshot")
        def show_annotation_overlay(self, *args, **kwargs): return None
        def _open_live_track(self, spec):
            raise AssertionError("A GUI smoke check cannot access an audio device")

    errors = []
    observed = {}
    settings_checks = {}
    root = tk.Tk()
    root.withdraw()
    app = None
    finished = False

    def close():
        nonlocal finished
        if finished:
            return
        finished = True
        if app is None:
            root.destroy()
        else:
            app.exit_app()

    def callback_error(exc_type, exc, tb):
        errors.append(repr(exc))
        close()

    root.report_callback_exception = callback_error

    def exercise_settings():
        # Real Tk widgets, no clicks on external actions or real device capture.
        assert app.settings_tab_builders, "Expected lazy tabs before search"
        app.settings_search_var.set("битрейт")
        app._apply_settings_search()
        assert not app.settings_tab_builders
        assert app.settings_search_matches and app.settings_search_matches[0][1] == "video"
        settings_checks["lazy_tabs_and_video_priority"] = True
        app.activate_settings_search_result()
        root.update_idletasks()
        assert app.settings_selected_key == "video" and not app.settings_search_var.get()
        settings_checks["search_activation"] = True
        app.settings_search_var.set("несуществующийпараметр999")
        app._apply_settings_search()
        assert not app.settings_search_matches
        app.clear_settings_search()
        assert not app.settings_search_matches
        settings_checks["no_results_and_clear"] = True
        app.open_settings_section("controls")
        root.update_idletasks()
        assert app.screenshot_hotkey_combo.instate(("readonly",))
        app.set_settings_window_enabled(False)
        assert app.screenshot_hotkey_combo.instate(("disabled",))
        assert app.hotkey_combo.instate(("disabled",))
        assert not app.settings_search_entry.instate(("disabled",))
        app.set_settings_window_enabled(True)
        assert app.screenshot_hotkey_combo.instate(("readonly",))
        assert not app.hotkey_combo.instate(("disabled",))
        settings_checks["recording_lock_and_readonly"] = True
        app.open_settings_section("logs")
        root.update_idletasks()
        value = app.problem_logs_retention_days_var
        old = value.get()
        draft = str(app.retention_entry.cget("textvariable"))
        root.setvar(draft, "99999")
        app.commit_settings_retention()
        assert value.get() == old and app.retention_entry.cget("style") == "Error.TEntry"
        accepted = "17" if old != "17" else "18"
        root.setvar(draft, accepted)
        assert value.get() == old
        app.commit_settings_retention()
        assert value.get() == accepted
        app.save_settings()
        saved = json.loads(s.SETTINGS_PATH.read_text(encoding="utf-8"))
        assert saved["problem_logs_retention_days"] == accepted
        root.setvar(draft, old)
        app.commit_settings_retention()
        app.save_settings()
        assert json.loads(s.SETTINGS_PATH.read_text(encoding="utf-8"))["problem_logs_retention_days"] == old
        settings_checks["invalid_draft_deferred_commit_and_disk"] = True

    def exercise_audio_controls():
        from .components.annotation_overlay import AnnotationOverlay
        from .components.live_audio import LiveAudioTrack
        panel = AnnotationOverlay(app, initialize=False)
        try:
            panel.create_toolbar()  # stays withdrawn, no bubble or hooks
            app.is_recording = True
            app.live_audio_tracks = {}
            app.set_settings_window_enabled(False)
            panel.update_record_controls()
            for source in ("mic", "system"):
                track = LiveAudioTrack(output / "unused.wav", source)
                track.set_enabled(False)
                app.live_audio_tracks[source] = track
                device = getattr(app, source + "_device_var")
                assert device.get() == s.NO_AUDIO
                for combo in (panel.panel_audio_combos[source], app.main_audio_combos[source]):
                    assert combo.instate(("disabled",))
                switch = panel.panel_audio_switches[source]
                assert not switch.instate(("disabled",))
                assert not app.main_audio_switches[source].instate(("disabled",))
                switch.invoke()
                assert device.get() != s.NO_AUDIO and app.main_audio_toggles[source].get()
                getattr(app, source + "_level_text").set("64%")
                assert getattr(panel, source + "_meter_text").get() == "64%"
                app.main_audio_switches[source].invoke()
                assert not panel.panel_audio_toggles[source].get()
                assert getattr(panel, source + "_meter_text").get() == "выкл."
                assert device.get() == s.NO_AUDIO
            app.is_finalizing = True
            panel.update_record_controls()
            assert panel.panel_audio_switches["mic"].instate(("disabled",))
        finally:
            app.live_audio_tracks = None
            app.is_recording = app.is_finalizing = False
            app.set_settings_window_enabled(True)
            released = panel.destroy()
            assert released

    def check_history():
        try:
            if app._recent_scan_busy:
                root.after(50, check_history)
                return
            assert app.recordings_tab.winfo_ismapped()
            paths = [Path(p).name for p in app._recent_recording_paths.values()]
            assert paths == ["fixture.mp4"], paths
            assert app.result_more_menu.entrycget(4, "label") == "Точная обрезка (MP4)"
            observed["history"] = paths
            observed["precise_trim_menu"] = True
            app.show_recording_tab("settings")
            root.update_idletasks()
            assert app.settings_page.winfo_ismapped()
            observed["settings"] = True
            if not desktop:
                exercise_settings()
                exercise_audio_controls()
            app.show_recording_tab("setup")
            root.update_idletasks()
            assert app.main_content.winfo_ismapped()
            observed["setup"] = True
            if desktop:
                assert app.register_hotkey(source="packaging_desktop_smoke")
                assert app.hotkey_handle is not None and app.pause_hotkey_handle is not None
                assert app._is_screenshot_hotkey_registered()
                observed["hotkeys_registered"] = True
                root.after(100, lambda: send_key(0))
            else:
                close()
        except Exception as exc:
            errors.append(repr(exc))
            close()

    def send_key(index, attempts=0):
        if finished:
            return
        try:
            if index == 3:
                assert calls == ["record", "screenshot"], calls
                root.attributes("-topmost", False)
                observed["hotkey_callbacks"] = dict(app.hotkey_callback_counts)
                app.minimize_to_tray()
                root.after(100, wait_tray)
                return
            root.deiconify()
            root.attributes("-topmost", True)
            root.lift()
            root.focus_force()
            root.update_idletasks()
            user32 = ctypes.windll.user32
            user32.GetForegroundWindow.restype = ctypes.c_void_p
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            foreground = user32.GetForegroundWindow()
            pid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_ulong)]
            user32.GetWindowThreadProcessId(foreground, ctypes.byref(pid))
            if not foreground or pid.value != os.getpid():
                if attempts < 8:
                    root.after(150, lambda: send_key(index, attempts+1))
                    return
                errors.append("QA window did not get foreground; key injection NOT_VERIFIED")
                app.minimize_to_tray()
                root.after(100, wait_tray)
                return
            if any(user32.GetAsyncKeyState(vk) & 0x8000 for vk in (0x10,0x11,0x12)):
                errors.append("Modifier currently held; key injection NOT_VERIFIED")
                app.minimize_to_tray()
                root.after(100, wait_tray)
                return
            vks = [0x11, 0x12, 0x10, (0x7A, 0x7B, 0x79)[index]]
            action = ("record", "pause", "screenshot")[index]
            before = int(getattr(app, "hotkey_callback_counts", {}).get(action, 0))
            def inject():
                held = []
                try:
                    for vk in vks:
                        user32.keybd_event(vk,user32.MapVirtualKeyW(vk,0),0,0)
                        held.append(vk)
                        time.sleep(.04)
                    time.sleep(.1)
                finally:
                    for vk in reversed(held):
                        user32.keybd_event(vk,user32.MapVirtualKeyW(vk,0),2,0)
                        time.sleep(.02)
            worker = threading.Thread(target=inject, name="qa_key_injection")
            worker.start()
            deadline = time.monotonic()+3
            def check():
                if finished:
                    return
                try:
                    if worker.is_alive() or int(getattr(app,"hotkey_callback_counts",{}).get(action,0)) <= before:
                        if time.monotonic() > deadline:
                            raise RuntimeError(f"No real callback for {action}")
                        root.after(50,check)
                        return
                    if action == "record":
                        assert calls == ["record"], calls
                    elif action == "pause":
                        assert "Пауза доступна только во время записи" in app.status_var.get()
                    else:
                        assert calls == ["record","screenshot"], calls
                    root.after(200,lambda:send_key(index+1))
                except Exception as exc:
                    errors.append(repr(exc))
                    close()
            root.after(400,check)
        except Exception as exc:
            errors.append(repr(exc))
            close()

    def wait_tray():
        if finished:
            return
        try:
            if not app.tray_confirmed:
                root.after(100,wait_tray)
                return
            assert app.tray_registered_in_windows(app.tray_icon)
            assert root.state()=="withdrawn",root.state()
            observed["tray_registered_and_minimized"] = True
            # Invoke the actual menu item's callback (not a physical mouse click).
            app.tray_icon.menu.items[0](app.tray_icon)
            root.after(250,check_restored)
        except Exception as exc:
            errors.append(repr(exc))
            close()

    def check_restored():
        try:
            assert root.state()!="withdrawn" and root.winfo_viewable()
            observed["tray_menu_restored_window"]=True
        except Exception as exc:
            errors.append(repr(exc))
        close()

    def begin():
        try:
            root.deiconify()
            root.attributes("-alpha", 1.0)
            root.update_idletasks()
            assert app.start_button.winfo_exists()
            assert root.winfo_viewable()
            observed["main_window"] = True
            app.show_recording_tab("recordings")
            root.after(50, check_history)
        except Exception as exc:
            errors.append(repr(exc))
            close()

    def timeout():
        errors.append("GUI smoke deadline")
        close()

    try:
        app = SmokeApp(root)
        root.after(300, begin)
        root.after(15000, timeout)
        root.mainloop()
    except Exception as exc:
        errors.append(repr(exc))
        try:
            root.destroy()
        except tk.TclError:
            pass
    finally:
        if app is not None:
            app.force_shutdown_child_processes()
    if desktop and app is not None:
        if app.tray_thread is not None:
            app.tray_thread.join(timeout=3)
        released = all(getattr(app,key,None) is None for key in
            ("hotkey_handle","pause_hotkey_handle","screenshot_hotkey_handle","screenshot_hotkey_backup_handle"))
        tray_stopped = not (app.tray_thread and app.tray_thread.is_alive())
        observed["hotkeys_released"] = released
        observed["tray_thread_stopped"] = tray_stopped
        if not released or not tray_stopped:
            errors.append("Desktop integration cleanup failed")
    if guard is not None:
        guard.release()
    report = {"build":s.APP_BUILD, "checks":observed, "settings_checks":settings_checks, "errors":errors,
              "audio_controls_checked": not desktop and not errors and bool(observed.get("setup")),
              "owned_children_remaining":len(app.child_processes) if app else None,
              "scope":("Real Windows keyboard hook and tray registration/menu callback; synthetic key events; no device capture, no registry writes"
                       if desktop else "Real Tk tabs and history worker; global hooks, tray, device capture, autorun, migration and preflight disabled")}
    (root_dir/"gui_smoke_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    return 0 if (not errors and len(observed)==(11 if desktop else 5)
                 and (desktop or len(settings_checks)==5)
                 and report["owned_children_remaining"]==0) else 35
