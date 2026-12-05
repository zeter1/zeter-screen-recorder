"""Regression checks: real Tk scales and slow startup filesystem operations.

No application constructor, hooks, tray, capture or real user settings.
"""
import gc
import queue
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from screen_recorder.app import ScreenRecorderProWin11


class ScaleInteraction(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.geometry('420x90+10000+10000')
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.app = object.__new__(ScreenRecorderProWin11)
        self.value = tk.IntVar(self.root, 50)
        self.scale = ttk.Scale(self.root, from_=0, to=200, variable=self.value)
        self.scale.pack(fill='x', padx=15, pady=20)
        self.app._install_scale_click_to_position(self.scale, self.value, 0, 200)
        self.root.update()

    def tearDown(self):
        # Tk variables and registered callbacks must be released on this owner thread,
        # before later tests start workers that might otherwise trigger cyclic GC.
        self.scale.destroy()
        self.root.destroy()
        self.assertEqual(self.errors, [])
        self.scale = None
        self.value = None
        self.app = None
        self.root = None
        gc.collect()

    def pointer(self, event, x):
        y = int(self.scale.winfo_height() / 2)
        self.scale.event_generate(event, x=int(x), y=y)
        self.root.update()

    def test_drag_from_thumb_continues_changing_value(self):
        x, _y = self.scale.coords()
        self.pointer('<ButtonPress-1>', x)
        self.pointer('<B1-Motion>', self.scale.coords(160)[0])
        self.pointer('<ButtonRelease-1>', self.scale.coords(160)[0])
        self.assertAlmostEqual(self.value.get(), 160, delta=2)

    def test_disabled_scale_rejects_click_and_drag(self):
        self.scale.state(['disabled'])
        self.pointer('<ButtonPress-1>', self.scale.coords(160)[0])
        self.pointer('<B1-Motion>', self.scale.coords(180)[0])
        self.pointer('<ButtonRelease-1>', self.scale.coords(180)[0])
        self.assertEqual(self.value.get(), 50)

    def test_click_at_real_track_endpoints(self):
        for expected in (0, 200):
            self.pointer('<ButtonPress-1>', self.scale.coords(expected)[0])
            self.pointer('<ButtonRelease-1>', self.scale.coords(expected)[0])
            self.assertEqual(self.value.get(), expected)

    def test_keyboard_still_works(self):
        self.scale.event_generate('<<NextChar>>')
        self.root.update()
        self.assertGreater(self.value.get(), 50)


def make_app():
    app = object.__new__(ScreenRecorderProWin11)
    app.running = True
    app._exiting = app.is_recording = app.is_starting = app.is_finalizing = False
    app.gui_thread_ident = threading.get_ident()
    app.hotkey_action_queue = queue.Queue()
    app.settings = {}
    app.current_session_log_dir = app.temp_dir = None
    app.should_write_problem_logs = Mock(return_value=True)
    app._read_problem_log_setting = Mock(return_value=True)
    app.get_problem_logs_retention_days = Mock(return_value=120)
    app.get_problem_logs_error_retention_days = Mock(return_value=120)
    app.update_problem_logs_status_text = Mock()
    app.log_exception = Mock()
    app.diagnostic_log = Mock()
    app.status_var = Mock()
    return app


class StartupFilesystem(unittest.TestCase):
    def test_runtime_metadata_is_collected_once_without_stale_ffmpeg_path(self):
        app = make_app()
        with patch('screen_recorder.mixins.problem_logs.platform.processor', return_value='test CPU') as cpu, \
             patch('screen_recorder.mixins.problem_logs.shutil.which', return_value='ffmpeg') as lookup:
            first = app.collect_basic_runtime_info()
            first['processor'] = 'changed by caller'
            app.ffmpeg_path = 'new-ffmpeg'
            second = app.collect_basic_runtime_info()
        cpu.assert_called_once()
        lookup.assert_called_once()
        self.assertEqual(second['processor'], 'test CPU')
        self.assertEqual(second['ffmpeg_path'], 'new-ffmpeg')

    def test_slow_log_cleanup_returns_to_event_loop(self):
        app = make_app()
        release = threading.Event()
        workers = []
        def cleanup(**kwargs):
            workers.append(threading.get_ident())
            release.wait(.4)
            return {'deleted': 0, 'errors': 0, 'freed_mb': 0., 'kept': 1}
        app.cleanup_problem_logs = Mock(side_effect=cleanup)
        started = time.perf_counter()
        try:
            app.cleanup_problem_logs_on_start()
            elapsed = time.perf_counter() - started
            self.assertLess(elapsed, .15, 'startup cleanup blocks caller')
            app.cleanup_problem_logs_on_start()  # only one owner
        finally:
            release.set()
        action, *args = app.hotkey_action_queue.get(timeout=2)
        self.assertEqual(action, 'problem_log_cleanup_finished')
        self.assertNotEqual(workers, [threading.get_ident()])
        app.cleanup_problem_logs.assert_called_once()
        app._exiting = True
        with patch('screen_recorder.mixins.problem_logs.messagebox.showinfo') as dialog:
            app.finish_problem_log_cleanup(*args)
        dialog.assert_not_called()
        app.update_problem_logs_status_text.assert_not_called()

    def test_slow_orphan_scan_returns_and_result_after_close_is_ignored(self):
        app = make_app()
        release = threading.Event()
        workers = []
        def select(folder):
            workers.append(threading.get_ident())
            release.wait(.4)
            return (folder / 'segment_0001.mkv',)
        app.select_recovery_segments = Mock(side_effect=select)
        app.start_orphan_recovery = Mock()
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            sessions = base / 'recording_temp'
            (sessions / 'old_session').mkdir(parents=True)
            app.output_folder = Mock()
            app.output_folder.get.return_value = str(base / 'output')
            with patch('screen_recorder.mixins.finalize.TEMP_RECORDINGS_DIR', sessions), \
                 patch('screen_recorder.mixins.finalize.DATA_DIR', base), \
                 patch('screen_recorder.mixins.finalize.messagebox.askyesno', return_value=False):
                started = time.perf_counter()
                try:
                    app.recover_orphan_segments()
                    self.assertLess(time.perf_counter() - started, .15, 'orphan scan blocks caller')
                    app.recover_orphan_segments()
                finally:
                    release.set()
                action, *args = app.hotkey_action_queue.get(timeout=2)
                self.assertEqual(action, 'orphan_scan_finished')
                self.assertNotEqual(workers, [threading.get_ident()])
                app.select_recovery_segments.assert_called_once()
                app._exiting = True
                with patch('screen_recorder.mixins.finalize.messagebox.askyesno') as dialog:
                    app.finish_orphan_scan(*args)
                dialog.assert_not_called()
                app.start_orphan_recovery.assert_not_called()

    def test_cleanup_keeps_active_and_foreign_files(self):
        app = make_app()
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            active = base / '2020-01-01_00-00-00'
            old = base / '2020-01-02_00-00-00'
            active.mkdir()
            old.mkdir()
            (active / 'events.txt').write_text('active')
            (old / 'events.txt').write_text('closed')
            foreign = base / 'manual_notes.md'
            foreign.write_text('keep')
            app.current_session_log_dir = active
            app._problem_log_item_age_days = Mock(return_value=200)
            with patch('screen_recorder.mixins.problem_logs.LOGS_DIR', base):
                stats = app.cleanup_problem_logs(retention_days=(120, 120), stop_if_busy=True)
            self.assertEqual(stats['deleted'], 1)
            self.assertEqual(stats['errors'], 0)
            self.assertTrue(active.is_dir())
            self.assertTrue(foreign.is_file())
            self.assertFalse(old.exists())

    def test_cleanup_rechecks_recording_after_slow_size_calculation(self):
        app = make_app()
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            old = base / '2020-01-01_00-00-00'
            old.mkdir()
            (old / 'events.txt').write_text('keep during recording')
            app._problem_log_item_age_days = Mock(return_value=200)
            def size(_path):
                app.is_recording = True
                return 10
            app._path_size_bytes = size
            with patch('screen_recorder.mixins.problem_logs.LOGS_DIR', base):
                stats = app.cleanup_problem_logs(retention_days=(120, 120), stop_if_busy=True)
            self.assertTrue(stats['cancelled'])
            self.assertEqual(stats['deleted'], 0)
            self.assertTrue(old.is_dir())


class PreflightInteraction(unittest.TestCase):
    def setUp(self):
        self.app = make_app()
        app = self.app
        app.capture_source = 'monitor'
        app._pending_region = None
        app._ffmpeg_ok_cache = None
        app._preflight_thread = Mock()
        app._preflight_thread.is_alive.return_value = True
        app.start_background_preparation = Mock()
        app.start_button = Mock()
        app.stop_button = Mock()
        app.set_settings_window_enabled = Mock()
        app.root = Mock()
        app.exit_app = Mock()
        app.start_new_segment = Mock()

    def test_pending_probe_does_not_block_or_accept_duplicate_start(self):
        app = self.app
        started = time.perf_counter()
        app.start_recording()
        self.assertLess(time.perf_counter() - started, .15)
        self.assertTrue(app.is_starting)
        app.start_recording()
        app.start_background_preparation.assert_called_once()
        app.start_new_segment.assert_not_called()
        app.root.after.assert_called_once()
        request = app._recording_preflight_request
        app._stop_after_start_requested = True
        app.poll_recording_preflight(request)
        self.assertFalse(app.is_starting)
        app.set_settings_window_enabled.assert_called_with(True)
        app.start_new_segment.assert_not_called()

    def test_exit_during_probe_and_late_poll(self):
        app = self.app
        app.start_recording()
        request = app._recording_preflight_request
        app.cancel_start_requested = True
        app.poll_recording_preflight(request)
        app.poll_recording_preflight(request)
        self.assertFalse(app.is_starting)
        app.root.after_idle.assert_called_once_with(app.exit_app)
        app.start_new_segment.assert_not_called()

    def test_completed_probe_continues_on_gui_once(self):
        app = self.app
        app.start_recording()
        request = app._recording_preflight_request
        app._preflight_thread.is_alive.return_value = False
        app.start_recording = Mock()
        app.poll_recording_preflight(request)
        app.poll_recording_preflight(request)
        self.assertFalse(app.is_starting)
        app.start_recording.assert_called_once_with(_preflight_ready=True)


if __name__ == '__main__':
    unittest.main()
