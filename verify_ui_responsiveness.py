import queue
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from screen_recorder.app import ScreenRecorderProWin11


class DeviceRefresh(unittest.TestCase):
    def setUp(self):
        self.app = object.__new__(ScreenRecorderProWin11)
        self.app.running = True
        self.app._exiting = self.app.is_recording = self.app.is_starting = self.app.is_finalizing = False
        self.app.device_probe_active = ()
        self.app.device_probe_pending = set()
        self.app.device_probe_notice = set()
        self.app.device_probe_generation = 0
        self.app.hotkey_action_queue = queue.Queue()
        self.app.is_audio_settings_visible = Mock(return_value=False)
        self.app.apply_audio_device_results = Mock()
        self.app.apply_webcam_device_results = Mock()
        self.app.log_exception = Mock()

    def test_device_probe_is_shared_and_apply_waits_for_gui(self):
        started = threading.Event()
        release = threading.Event()
        worker_threads = []
        gui_thread = threading.get_ident()

        def listing():
            worker_threads.append(threading.get_ident())
            started.set()
            release.wait(2)
            return '"test mic" (audio)\n"test camera" (video)'

        self.app.get_dshow_device_listing = Mock(side_effect=listing)
        self.app.get_wasapi_audio_devices = Mock(return_value=([], []))
        try:
            self.app.request_device_refresh("audio", "webcam")
            self.assertTrue(started.wait(1), "worker did not begin while caller was available")
            self.app.refresh_audio_devices(silent=False)
            self.app.apply_audio_device_results.assert_not_called()
        finally:
            release.set()
        event, *args = self.app.hotkey_action_queue.get(timeout=2)
        self.assertEqual(event, "device_probe_finished")
        self.assertNotEqual(worker_threads, [gui_thread])
        self.app.finish_device_refresh(*args)
        self.app.get_dshow_device_listing.assert_called_once()
        self.app.apply_audio_device_results.assert_called_once_with(("test mic",), (), (), silent=False)
        self.app.apply_webcam_device_results.assert_called_once_with(("test camera",), silent=True)

    def test_finished_probe_is_ignored_after_close(self):
        self.app.device_probe_generation = 1
        self.app.device_probe_active = ("audio",)
        self.app._exiting = True
        self.app.finish_device_refresh(1, {"audio": (("test mic",), (), ())})
        self.app.apply_audio_device_results.assert_not_called()

    def test_bad_device_probe_does_not_apply_an_empty_list(self):
        app = self.app
        app.device_probe_active = ("audio",)
        app.device_probe_notice.add("audio")
        app.status_var = Mock()
        app.diagnostic_log = Mock()
        app.ffmpeg_path = "ffmpeg"
        app.unregister_child_process = Mock()
        process = Mock(returncode=2, stdout=None, stderr=None)
        process.communicate.return_value = ("", "driver failure")
        process.poll.return_value = 2
        app.start_managed_process = Mock(return_value=process)
        app.device_refresh_worker(0, ("audio",))
        _event, *args = app.hotkey_action_queue.get_nowait()
        app.finish_device_refresh(*args)
        app.apply_audio_device_results.assert_not_called()
        app.status_var.set.assert_called_once_with("Не удалось обновить список устройств.")
        app.unregister_child_process.assert_called_once_with(process)

    def test_close_reaps_the_running_device_probe(self):
        app = self.app
        app.ffmpeg_path = "ffmpeg"
        app.child_processes_lock = threading.RLock()
        app.child_processes = set()
        app._process_meta = {}
        app._process_seq = 0
        app.diagnostic_log = Mock()
        entered = threading.Event()
        children = []
        outcome = []

        def start(_command, **kwargs):
            process = ScreenRecorderProWin11.start_managed_process(
                app, [sys.executable, "-c", "import time; time.sleep(20)"], **kwargs,
            )
            children.append(process)
            entered.set()
            return process

        app.start_managed_process = start
        thread = threading.Thread(target=lambda: outcome.append(app.run_device_probe("dshow")))
        thread.start()
        try:
            self.assertTrue(entered.wait(2))
            self.assertIn(children[0], app.child_processes)
            app._exiting = True
        finally:
            app.force_shutdown_child_processes()
            thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertIsNotNone(children[0].poll())
        self.assertFalse(app.child_processes)
        self.assertEqual(outcome, [None])
        self.assertIsNone(app.run_device_probe("wasapi"))
        self.assertEqual(len(children), 1)

    def test_partial_audio_probe_keeps_current_selection(self):
        app = self.app
        app.device_probe_active = ("audio",)
        app.get_dshow_device_listing = Mock(return_value='"test mic" (audio)')
        app.get_wasapi_audio_devices = Mock(return_value=None)
        app.device_refresh_worker(0, ("audio",))
        _event, *args = app.hotkey_action_queue.get_nowait()
        app.finish_device_refresh(*args)
        app.apply_audio_device_results.assert_not_called()

    def test_exit_one_needs_evidence_of_device_enumeration(self):
        self.assertFalse(self.app.device_probe_reported_list("dshow", "Error initializing device driver"))
        self.assertTrue(self.app.device_probe_reported_list("dshow", '[dshow @ handle] "Mic" (audio)'))
        self.assertTrue(self.app.device_probe_reported_list("dshow", "Could not enumerate audio devices"))


class TrayStartup(unittest.TestCase):
    def test_minimize_waits_without_hiding_before_windows_confirms(self):
        app = object.__new__(ScreenRecorderProWin11)
        app._exiting = False
        app.root = Mock()
        app.status_var = Mock()
        app.show_annotation_overlay = Mock()
        app.stop_inline_audio_check = Mock()
        app.tray_icon = None
        app.tray_available = Mock(return_value=True)
        app.create_tray_image = Mock()
        with patch("screen_recorder.mixins.tray_startup.pystray.Icon") as icon, \
             patch("screen_recorder.mixins.tray_startup.threading.Thread"):
            self.assertTrue(app.minimize_to_tray())
            app.root.withdraw.assert_not_called()
            app.finish_tray_setup(object(), True)
            app.root.withdraw.assert_not_called()
            app.finish_tray_setup(icon.return_value, True)
        app.root.withdraw.assert_called_once()
        self.assertTrue(app.tray_confirmed)

    def test_timed_out_icon_cannot_hide_window_and_next_request_can_retry(self):
        app = object.__new__(ScreenRecorderProWin11)
        app._exiting = app.started_from_windows_startup = False
        app.root = Mock()
        app.root.state.return_value = "normal"
        app.status_var = Mock()
        app.diagnostic_log = Mock()
        app.show_annotation_overlay = Mock()
        app.stop_inline_audio_check = Mock()
        app.tray_icon = None
        app.tray_available = Mock(return_value=True)
        app.create_tray_image = Mock()
        icons = [Mock(), Mock()]
        with patch("screen_recorder.mixins.tray_startup.pystray.Icon", side_effect=icons), \
             patch("screen_recorder.mixins.tray_startup.threading.Thread"):
            app.minimize_to_tray()
            app.on_tray_setup_timeout(icons[0])
            app.root.iconify.assert_called_once()
            self.assertIsNone(app.tray_icon)
            app.minimize_to_tray()
            app.finish_tray_setup(icons[0], True)
            app.root.withdraw.assert_not_called()
            app.finish_tray_setup(icons[1], True)
        app.root.withdraw.assert_called_once()


class ThemeTile(unittest.TestCase):
    def test_theme_tiles_keep_controls_small_and_cards_fast(self):
        """ttk берёт размер картинки как естественный размер элемента.

        Поэтому плитка кнопок и меток должна оставаться высотой 22 px, иначе
        кнопки вырастают. У карточек размер задают контент и сетка: там крупная
        плитка ускоряет отрисовку и ничего не увеличивает.
        """
        from screen_recorder.components import recorder_theme

        self.assertLessEqual(recorder_theme.THEME_TILE_HEIGHT, 22)
        center = recorder_theme.THEME_CARD_TILE - 2 * recorder_theme.THEME_TILE_MAX_BORDER
        self.assertGreaterEqual(center, 40)


class AudioMetersVisibility(unittest.TestCase):
    """Индикаторы уровня работают, пока их видно, и не мешают записи."""

    def make_app(self, *, state="normal", viewable=True, recording=False,
                 starting=False, finalizing=False, settings_audio=False, exiting=False):
        app = object.__new__(ScreenRecorderProWin11)
        app.running = True
        app._exiting = exiting
        app.is_recording = recording
        app.is_starting = starting
        app.is_finalizing = finalizing
        app.root = Mock()
        app.root.state.return_value = state
        app.root.winfo_viewable.return_value = viewable
        app.is_audio_settings_visible = Mock(return_value=settings_audio)
        app.audio_meters_running = False
        app.audio_meter_threads = {}
        app.schedule_meter_restart = Mock()
        app.stop_audio_meters = Mock()
        return app

    def test_visible_main_window_shows_levels_without_any_button(self):
        app = self.make_app()
        self.assertTrue(app.audio_meters_visible())

    def test_hidden_window_and_tray_have_no_levels(self):
        hidden = self.make_app(state="withdrawn", viewable=False)
        self.assertFalse(hidden.audio_meters_visible())
        iconified = self.make_app(state="iconic", viewable=False)
        self.assertFalse(iconified.audio_meters_visible())

    def test_settings_audio_tab_works_even_when_main_window_hidden(self):
        app = self.make_app(state="withdrawn", viewable=False, settings_audio=True)
        self.assertTrue(app.audio_meters_visible())

    def test_floating_panel_grace_keeps_levels_running(self):
        """Панель показывает уровни, поэтому после наведения они ещё работают."""
        import time as time_module

        app = self.make_app(state="withdrawn", viewable=False)
        self.assertFalse(app.audio_meters_visible())
        app._audio_meters_grace_until = time_module.monotonic() + 30
        self.assertTrue(app.audio_meters_visible())
        app._audio_meters_grace_until = time_module.monotonic() - 1
        self.assertFalse(app.audio_meters_visible())

    def test_touch_audio_meters_starts_levels_and_respects_recording(self):
        app = self.make_app(state="withdrawn", viewable=False)
        app.start_audio_meters = Mock()
        app.touch_audio_meters()
        app.start_audio_meters.assert_called_once()

        recording = self.make_app(recording=True)
        recording.start_audio_meters = Mock()
        recording.touch_audio_meters()
        recording.start_audio_meters.assert_not_called()

    def test_recording_never_runs_level_meters(self):
        app = self.make_app(recording=True)
        app.audio_meters_running = True
        self.assertFalse(app.audio_meters_visible())
        app.sync_audio_meters()
        app.stop_audio_meters.assert_called_once()
        app.schedule_meter_restart.assert_not_called()

    def test_sync_starts_meters_only_when_visible(self):
        app = self.make_app()
        app.sync_audio_meters()
        app.schedule_meter_restart.assert_called_once()
        app.stop_audio_meters.assert_not_called()

        hidden = self.make_app(state="withdrawn", viewable=False)
        hidden.audio_meters_running = True
        hidden.sync_audio_meters()
        hidden.schedule_meter_restart.assert_not_called()
        hidden.stop_audio_meters.assert_called_once()

    def test_sync_does_not_stop_already_stopped_meters(self):
        """Скрытое окно не должно дёргать stop на каждом тике обновления уровней."""
        app = self.make_app(state="withdrawn", viewable=False)
        app.audio_meters_running = False
        app.sync_audio_meters()
        app.stop_audio_meters.assert_not_called()

    def test_device_lists_refresh_panel_comboboxes_too(self):
        """Список устройств обновляется и в главном окне, и на плавающей панели."""
        app = object.__new__(ScreenRecorderProWin11)
        main_combo = Mock()
        panel_combo = Mock()
        app.main_audio_combos = {"mic": main_combo}
        app.extra_audio_combos = {"mic": panel_combo}
        app.mic_audio_devices = ["Не записывать", "Микрофон"]
        app.system_audio_devices = ["Не записывать"]
        app.refresh_main_audio_choices()
        main_combo.configure.assert_called_once_with(values=app.mic_audio_devices)
        panel_combo.configure.assert_called_once_with(values=app.mic_audio_devices)

    def test_sync_does_not_restart_running_meters(self):
        app = self.make_app()
        app.audio_meters_running = True
        app.sync_audio_meters()
        app.schedule_meter_restart.assert_not_called()
        app.stop_audio_meters.assert_not_called()


class RecentRecordings(unittest.TestCase):
    """История вкладки «Последние записи»: удалённый файл не пропадает из списка."""

    def make_app(self, folder):
        app = object.__new__(ScreenRecorderProWin11)
        app.log_exception = Mock()
        app.root = Mock()
        app.output_folder = Mock()
        app.output_folder.get.return_value = str(folder)
        app.recent_recordings = Mock()
        app.recent_recordings.get_children.return_value = []
        app.recent_recordings.selection.return_value = ()
        app.recent_recordings.insert.return_value = "row-1"
        app._recent_recording_paths = {}
        app._recent_history_loaded = False
        app.recent_history = []
        app.result_available = False
        app.recent_hint = Mock()
        for attr in ("result_indicator", "result_badge", "result_summary", "result_metadata",
                     "open_video_button", "recent_open_button", "recent_reveal_button",
                     "recent_delete_button", "recent_forget_button"):
            setattr(app, attr, Mock())
        return app

    def test_deleted_file_stays_in_history_marked_missing(self):
        import json
        import tempfile
        from pathlib import Path

        import screen_recorder.mixins.ui_recordings as ui_module

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            history_path = base / "recent.json"
            video = base / "clip.mp4"
            video.write_bytes(b"x" * 32)
            app = self.make_app(base)
            with patch.object(ui_module, "RECENT_RECORDINGS_PATH", history_path):
                app.register_recent_recording(video, 5)
                video.unlink()
                app.refresh_recent_recordings()
                saved = json.loads(history_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved), 1, "удалённый файл должен остаться в истории")
            values = app.recent_recordings.insert.call_args.kwargs["values"]
            self.assertIn("удалён", values[0])
            self.assertEqual(app.recent_recordings.insert.call_args.kwargs["tags"], ("missing",))

    def test_forget_removes_entry_from_history(self):
        import json
        import tempfile
        from pathlib import Path

        import screen_recorder.mixins.ui_recordings as ui_module

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            history_path = base / "recent.json"
            video = base / "clip.mp4"
            video.write_bytes(b"x")
            app = self.make_app(base)
            with patch.object(ui_module, "RECENT_RECORDINGS_PATH", history_path):
                app.register_recent_recording(video, 5)
                app._forget_recent_path(video)
                saved = json.loads(history_path.read_text(encoding="utf-8"))
            self.assertEqual(saved, [])

    def test_delete_requires_confirmation_and_removes_file(self):
        import tempfile
        from pathlib import Path

        import screen_recorder.mixins.ui_recordings as ui_module

        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            history_path = base / "recent.json"
            video = base / "clip.mp4"
            video.write_bytes(b"x")
            app = self.make_app(base)
            app.recent_recordings.get_children.return_value = ["row-1"]
            app.recent_recordings.selection.return_value = ("row-1",)
            app._recent_recording_paths = {"row-1": video}
            with patch.object(ui_module, "RECENT_RECORDINGS_PATH", history_path), \
                 patch.object(ui_module.messagebox, "askyesno", return_value=False):
                app.register_recent_recording(video, 5)
                app.delete_selected_recent_recording()
                self.assertTrue(video.exists(), "без подтверждения файл не удаляется")
            with patch.object(ui_module, "RECENT_RECORDINGS_PATH", history_path), \
                 patch.object(ui_module.messagebox, "askyesno", return_value=True), \
                 patch.object(ui_module, "recycle_recording", side_effect=lambda p, identity, formats: p.unlink()) as recycle:
                app.delete_selected_recent_recording()
                recycle.assert_called_once()
                self.assertFalse(video.exists(), "после подтверждения файл удалён")


class AreaSelectionAutoStart(unittest.TestCase):
    """«Записать область» с панели: после выделения запись стартует сама."""

    def make_app(self):
        app = object.__new__(ScreenRecorderProWin11)
        app.running = True
        app._exiting = False
        app.is_recording = app.is_starting = app.is_finalizing = False
        app.capture_selection_active = False
        app._screenshot_in_progress = False
        app.capture_source = "monitor"
        app._pending_region = None
        app.annotation_overlay = None
        app.root = Mock()
        app.root.state.return_value = "withdrawn"
        app.stop_inline_audio_check = Mock()
        app.diagnostic_log = Mock()
        app.start_recording = Mock()
        app.show_recording_setup = Mock()
        app.show_recorder_window = Mock()
        app.use_area_source = lambda: setattr(app, "capture_source", "area")
        return app

    def test_panel_area_selection_starts_recording(self):
        app = self.make_app()
        app.select_capture_region = Mock(side_effect=lambda on_done: on_done((10, 20, 300, 200)))
        app.select_recording_area(start_after_select=True)
        self.assertEqual(app._pending_region, (10, 20, 300, 200))
        self.assertEqual(app.capture_source, "area")
        app.start_recording.assert_called_once()
        app.show_recorder_window.assert_not_called()

    def test_main_window_area_selection_only_prepares(self):
        app = self.make_app()
        app.select_capture_region = Mock(side_effect=lambda on_done: on_done((10, 20, 300, 200)))
        app.select_recording_area()
        app.start_recording.assert_not_called()
        app.show_recorder_window.assert_called_once()

    def test_cancelled_selection_does_not_start_recording(self):
        app = self.make_app()
        app.select_capture_region = Mock(side_effect=lambda on_done: on_done(None))
        app.select_recording_area(start_after_select=True)
        app.start_recording.assert_not_called()
        app.show_recorder_window.assert_called_once()


if __name__ == "__main__":
    unittest.main()
