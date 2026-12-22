"""UI boundaries using synthetic clocks and local fixtures only. Run via scripts/check_project.py."""
import subprocess
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import verify_stop_launch_v95 as launch
from screen_recorder.components.thumbnails import read_poster


class Dashboard(unittest.TestCase):
    def setUp(self):
        launch.StopLaunch.setUp(self)
        a = self.app
        del a.cancel_auto_stop, a.set_rec_state
        a.rec_indicator_var = Mock()
        a.auto_stop_minutes_var = Mock()
        a.auto_stop_minutes_var.get.return_value = "2"
        a._auto_stop_after_id = None
        a._trial_requesting = True
        a.root.after = Mock(wraps=a.root.after)
        a.recording_start_requested_perf = 12.5

    def test_trial_pause_resume_then_normal_and_stale(self):
        a = self.app
        a.stop_recording = Mock()
        with patch("screen_recorder.mixins.instant_buffer.time.perf_counter", return_value=8.0) as clock:
            a.schedule_auto_stop()
            a._trial_requesting = False
            self.assertEqual(a.root.after.call_args.args[0], 5000)
            first = a.root.pending[0][1]
            clock.return_value = 10.0
            a.is_pause_transitioning = True
            a.set_rec_state("saving")
            a.is_pause_transitioning = False
            a.is_paused = True
            a.set_rec_state("paused")
            self.assertFalse(a.root.pending)
            clock.return_value = 42.0
            first()
            a.stop_recording.assert_not_called()
            a.is_paused = False
            a.set_rec_state("recording")
            self.assertEqual(a.root.after.call_args.args[0], 3000)
            stale = a.root.pending[0][1]
            a.set_rec_state("saving")
            a.set_rec_state("ready")
            a.recording_session_id = "next"
            a.schedule_auto_stop()
            self.assertEqual(a.root.after.call_args.args[0], 120000)
            stale()
            a.stop_recording.assert_not_called()
            a.root.deliver_current()
            a.stop_recording.assert_called_once()
            a.auto_stop_minutes_var.set.assert_not_called()

    def test_async_trial_matches_only_the_original_click(self):
        a = self.app
        a._trial_requesting = False
        a.is_recording = False
        a.capture_selection_active = False
        a.capture_source = "monitor"
        a.start_recording = lambda: setattr(a, "is_starting", True)
        a.start_trial()
        a.is_starting, a.is_recording = False, True
        a.schedule_auto_stop()
        self.assertEqual(a.root.after.call_args.args[0], 5000)
        a.cancel_auto_stop()
        a.is_recording = False
        a.start_trial()
        a.is_starting, a.is_recording = False, True
        a.recording_start_requested_perf = 18.5
        a.schedule_auto_stop()
        self.assertEqual(a.root.after.call_args.args[0], 120000)

    def test_failed_stop_does_not_loop_after_trial(self):
        a = self.app
        a.schedule_auto_stop()
        a._trial_requesting = False
        with patch(launch.THREAD_PATH, side_effect=launch.StopLaunch.factory(self, ["reject"])):
            with patch("screen_recorder.mixins.instant_buffer.time.perf_counter", return_value=a._trial_tick + 6):
                a.root.deliver_current()
        self.assertEqual(self.attempts, ["reject", "reject"])
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_finalizing)
        self.assertIsNone(a._auto_stop_after_id)
        self.assertFalse(a.root.pending)

    def test_failure_display_resets_only_for_new_source(self):
        a = self.app
        a.live_audio_tracks = {"mic": object()}
        a.recording_failure_reason = "Микрофон записан не полностью"
        a.status_var.get.return_value = "Микрофон недоступен. Запись видео продолжается."
        a.audio_issues = {}
        a.audio_warning = Mock()
        a.annotation_overlay = Mock()
        a.show_audio_issue()
        self.assertIn("mic", a.audio_issues)
        a.refresh_audio_issues()
        self.assertIn("mic", a.audio_issues)
        a.live_audio_tracks = {"mic": object()}
        a.refresh_audio_issues()
        self.assertFalse(a.audio_issues)
        self.assertEqual(a.recording_failure_reason, "Микрофон записан не полностью")
        a.annotation_overlay.show_audio_issue.assert_called_with("")

    def test_preview_cancel_during_launch_logging_blocks_popen(self):
        a = self.app
        a.is_recording = False
        a.ffmpeg_path = "ffmpeg"
        a.child_processes_lock = threading.Lock()
        a.child_processes = set()
        a._process_meta = {}
        a._process_seq = 0
        path = self.folder / "Проверка отмены.mp4"
        path.write_bytes(b"fixture" * 10)
        job = SimpleNamespace(cancelled=threading.Event())

        def diagnostic(event, *args, **kwargs):
            if event == "subprocess_popen_start":
                a.is_starting = True
                job.cancelled.set()

        a.diagnostic_log = diagnostic
        a.append_ffmpeg_problem_log = Mock()
        with patch("screen_recorder.mixins.processes.subprocess.Popen") as popen:
            popen.return_value.poll.return_value = 0
            self.assertEqual(read_poster(a, job, path), b"")
            self.assertTrue(job.cancelled.is_set())
            popen.assert_not_called()
        self.assertFalse(a.child_processes)

    def test_preview_cancel_has_no_second_child_or_stale_result(self):
        a = self.app
        a.is_recording = False
        a.ffmpeg_path = "ffmpeg"
        path = self.folder / "Проверка 1.mp4"
        path.write_bytes(b"fixture" * 10)
        job = SimpleNamespace(cancelled=threading.Event())
        child = Mock()
        child.poll.side_effect = [None, 1]
        def starting(timeout):
            a.is_starting = True
            raise subprocess.TimeoutExpired("synthetic", timeout)
        child.communicate.side_effect = starting
        a.start_managed_process = Mock(return_value=child)
        a.terminate_process_tree = Mock()
        a.unregister_child_process = Mock()
        self.assertEqual(read_poster(a, job, path), b"")
        self.assertEqual(read_poster(a, job, path), b"")
        a.start_managed_process.assert_called_once()
        a.terminate_process_tree.assert_called_once()
        a.unregister_child_process.assert_called_once_with(child)
        self.assertTrue(path.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)

