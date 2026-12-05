"""Regression checks for source inventory, trim, UI dispatch and timer."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock, patch

from screen_recorder import shared
from screen_recorder.app import ScreenRecorderProWin11
from screen_recorder.media_export import VideoMetadata, build_trim_command


class InventoryTests(unittest.TestCase):
    def test_only_runtime_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            allowed = ["main.py", "ZeTer Screen Recorder.py", "screen_recorder/app.py",
                       "screen_recorder/mixins/new.py"]
            excluded = ["work/baseline/main.py", ".venv/lib/foo.py", "verify_project.py",
                        "screen_recorder/__pycache__/bogus.py", ".release/main.py"]
            for name in allowed + excluded:
                p = root / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("pass", encoding="utf-8")
            with patch.object(shared, "get_source_snapshot_root", return_value=root):
                manifest = shared.write_modular_source_manifest(root / "manifest.json")
                shared.write_modular_source_snapshot(root / "snapshot.txt")
            self.assertEqual(set(allowed), {x["path"] for x in manifest["files"]})
            text = (root / "snapshot.txt").read_text(encoding="utf-8")
            for name in allowed:
                self.assertIn("# FILE: " + name, text)
            for name in excluded:
                self.assertNotIn("# FILE: " + name, text)


class TrimTests(unittest.TestCase):
    def test_actual_codec_and_duration(self):
        for codec in ("h264", "hevc"):
            with self.subTest(codec=codec):
                m = VideoMetadata.from_probe({"format":{"duration":"10"},
                                              "streams":[{"codec_name":codec}]})
                c = build_trim_command("ffmpeg", Path("input.mp4"), Path("out.mp4"), m, 2, 3, 39600)
                self.assertEqual(c[c.index("-t")+1], "5.0")
                self.assertEqual("-tag:v" in c, codec == "hevc")

    def test_invalid_metadata_and_boundaries(self):
        for value in ("N/A", "nan", "inf", "0", "-1"):
            with self.subTest(value=value), self.assertRaises((ValueError, KeyError)):
                VideoMetadata.from_probe({"format":{"duration":value},"streams":[{"codec_name":"h264"}]})
        for head, tail in ((5,5), (-1,0), (float("nan"),0)):
            with self.assertRaises(ValueError):
                build_trim_command("ffmpeg", Path("a.mp4"), Path("b.mp4"), VideoMetadata(10,"h264"),head,tail,39600)

    def test_probe_not_called_on_ui_thread_and_failure_has_no_export(self):
        app = object.__new__(ScreenRecorderProWin11)
        app.root = Mock()
        callbacks = []
        app.root.after.side_effect = lambda ms, cb: callbacks.append(cb)
        app.status_var = Mock()
        app._last_output_or_warn = lambda: Path("example.mp4")
        app.get_video_metadata = Mock(side_effect=ValueError("probe failed"))
        app.log_exception = Mock()
        app._run_export_in_thread = Mock()
        workers = []
        def thread(*args, target, **kwargs):
            return SimpleNamespace(start=lambda: workers.append(target))
        with patch("screen_recorder.mixins.file_tools.threading.Thread", side_effect=thread), \
             patch("screen_recorder.mixins.file_tools.messagebox.showerror") as error:
            app.trim_last_output_dialog()
            app.get_video_metadata.assert_not_called()
            self.assertEqual(len(workers), 1)
            app.trim_last_output_dialog()
            self.assertEqual(len(workers), 1)
            workers[0]()
            callbacks.pop(0)()
            error.assert_called_once()
            app._run_export_in_thread.assert_not_called()
            self.assertFalse(app._trim_probe_in_progress)


class TimerTests(unittest.TestCase):
    def test_wait_for_media_progress_without_fake_time(self):
        app = object.__new__(ScreenRecorderProWin11)
        app.recorded_seconds = 5
        app.is_recording = True
        app.is_paused = False
        app.segment_started_at = 10
        app.current_segment_media_seconds = 0
        app.running = False
        app.timer_var = Mock()
        app.update_timer()
        app.timer_var.set.assert_called_with("00:00:05")
        app.current_segment_media_seconds = 1.1
        app.update_timer()
        app.timer_var.set.assert_called_with("00:00:06")


    def test_idle_timer_stays_zero_after_save(self):
        app = object.__new__(ScreenRecorderProWin11)
        app.recorded_seconds = 6.233
        app.is_recording = app.is_finalizing = app.is_paused = False
        app.segment_started_at = None
        app.running = False
        app.timer_var = Mock()
        app.update_timer()
        app.timer_var.set.assert_called_once_with("00:00:00")


class ShutdownTests(unittest.TestCase):
    def test_gui_does_not_wait_for_cleanup_and_destroy_runs_after_completion(self):
        app = MagicMock()
        app._exiting = app.is_recording = app.is_starting = app.is_finalizing = False
        app.is_paused = app.is_pause_transitioning = False
        app.gui_thread_ident = threading.get_ident()
        app.process = app.tray_icon = app.finalize_thread = app.post_diagnostics_thread = None
        app.screenshot_prepare_thread = None
        app.screenshot_thread = Mock()
        app.screenshot_thread.is_alive.return_value = True
        app.exit_app = ScreenRecorderProWin11.exit_app.__get__(app)
        app._finish_exit_ui = ScreenRecorderProWin11._finish_exit_ui.__get__(app)
        callbacks, workers = [], []
        app.root.after.side_effect = lambda ms, cb: callbacks.append(cb)
        with patch("screen_recorder.mixins.lifecycle.threading.Thread",
                   side_effect=lambda *a, target, **kw: SimpleNamespace(start=lambda: workers.append(target))):
            self.assertEqual(app.exit_app(), "break")
            self.assertTrue(app._exiting)
            app.screenshot_thread.join.assert_not_called()
            app.force_shutdown_child_processes.assert_not_called()
            app.root.destroy.assert_not_called()
            self.assertEqual(len(workers), 1)
            app.exit_app()
            self.assertEqual(len(workers), 1)
            callbacks.pop(0)()
            app.root.destroy.assert_not_called()
            workers[0]()
            app.screenshot_thread.join.assert_called_once_with(timeout=2.0)
            app.force_shutdown_child_processes.assert_called_once()
            callbacks.pop(0)()
            app.root.destroy.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
