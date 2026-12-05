"""Fault-injection for recording save diagnostics; synthetic bytes only."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import verify_recording_publication as publication


class WorkerDiagnostics(unittest.TestCase):
    def setUp(self):
        publication.RecordingPublication.setUp(self)
        self.app.get_ffprobe_path = lambda: "mock-ffprobe"
        self.app.problem_log_event = Mock()
        self.app._finish_stop_recording = Mock()
        self.app.diagnostic_log = Mock()
        self.app.log_exception = Mock()

    def event_failure(self, event):
        def log(name, *args, **kwargs):
            if name == event:
                raise OSError("diagnostic: " + name)
        self.app.diagnostic_log.side_effect = log

    def invoke(self):
        try:
            publication.RecordingPublication.run_worker(self)
        except (OSError, RuntimeError) as exc:
            self.fail("worker escaped: " + repr(exc))

    def saved(self):
        a = self.app
        self.assertTrue(a.stopped)
        self.assertTrue(a.output_path.is_file(), "validated video was not published")
        self.assertEqual(a.output_path.read_bytes(), b"new video")
        self.assertEqual(a.segments[0].read_bytes(), b"original segment")
        self.assertIsNone(a.pending_output_path)
        self.assertIsNone(a.incomplete_output_path)
        a._finish_stop_recording.assert_called_once_with(True, None, None)

    def fail_validation(self):
        self.app.validate_final_timing_summary = Mock(side_effect=RuntimeError("bad timing"))
        self.app.output_path.write_bytes(b"existing destination")

    def rejected(self):
        a = self.app
        self.assertTrue(a.stopped)
        self.assertEqual(a.output_path.read_bytes(), b"existing destination")
        self.assertEqual(a.segments[0].read_bytes(), b"original segment")
        self.assertEqual(a.pending_output_path.read_bytes(), b"new video")
        a._finish_stop_recording.assert_called_once()
        ok, error, debug = a._finish_stop_recording.call_args.args
        self.assertFalse(ok)
        self.assertIn("bad timing", error)

    def test_initial_log_failure_does_not_skip_stop(self):
        self.event_failure("stop_recording_worker_start")
        self.invoke()
        self.saved()

    def test_initial_log_and_exception_logger_both_fail(self):
        self.event_failure("stop_recording_worker_start")
        self.app.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.saved()

    def test_final_log_failure_does_not_skip_success_delivery(self):
        self.event_failure("stop_recording_worker_finish")
        self.invoke()
        self.saved()

    def test_final_embed_failure_does_not_skip_success_delivery(self):
        self.app.embed_recording_log_in_diagnostics = Mock(side_effect=OSError("embed"))
        self.invoke()
        self.saved()
        self.assertTrue(any(c.args[0] == "stop_recording_worker_finish" for c in self.app.diagnostic_log.call_args_list))

    def test_overlay_schedule_failure_with_broken_logger(self):
        a = self.app
        put = a.hotkey_action_queue.put_nowait
        def schedule(event):
            if event.phase == "overlay":
                raise RuntimeError("overlay queue")
            put(event)
        a.hotkey_action_queue.put_nowait = schedule
        a.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.saved()

    def test_no_ffprobe_warning_diagnostic_failure(self):
        a = self.app
        a.get_ffprobe_path = lambda: None
        a.log_video_timing_summary = Mock(return_value=None)
        self.event_failure("final_timing_validation_skipped_no_ffprobe")
        self.invoke()
        self.saved()
        a.problem_log_event.assert_called_once()

    def test_no_ffprobe_warning_problem_log_failure(self):
        a = self.app
        a.get_ffprobe_path = lambda: None
        a.log_video_timing_summary = Mock(return_value=None)
        a.problem_log_event.side_effect = OSError("problem log")
        self.invoke()
        self.saved()

    def test_post_save_report_and_logger_failure_preserve_success(self):
        self.app.write_pending_post_diagnostics_report = Mock(side_effect=OSError("report"))
        self.app.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.saved()

    def test_failure_logger_does_not_skip_quarantine_or_delivery(self):
        self.fail_validation()
        self.app.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.rejected()
        self.assertEqual(self.app.incomplete_output_path, self.app.pending_output_path)

    def test_quarantine_log_failure_preserves_primary_error(self):
        self.fail_validation()
        self.event_failure("incomplete_output_quarantined")
        self.invoke()
        self.rejected()
        self.assertEqual(self.app.incomplete_output_path, self.app.pending_output_path)
        self.assertIn(str(self.app.incomplete_output_path), self.app._finish_stop_recording.call_args.args[1])

    def test_quarantine_failure_preserves_primary_error_and_candidate(self):
        self.fail_validation()
        self.app.quarantine_incomplete_output = Mock(side_effect=PermissionError("quarantine unavailable"))
        self.invoke()
        self.rejected()

    def test_published_video_cleanup_and_logger_failure_preserve_success(self):
        self.app.log_exception.side_effect = OSError("logger")
        with patch.object(Path, "rmdir", side_effect=PermissionError("stage directory busy")):
            self.invoke()
        self.saved()

    def test_final_log_failure_does_not_skip_failure_delivery(self):
        self.fail_validation()
        self.event_failure("stop_recording_worker_finish")
        self.invoke()
        self.rejected()

    def test_control_success(self):
        self.invoke()
        self.saved()

    def test_control_real_validation_failure(self):
        self.fail_validation()
        self.invoke()
        self.rejected()
        self.assertEqual(self.app.incomplete_output_path, self.app.pending_output_path)

    def test_control_summary_diagnostic_failure_already_isolated(self):
        self.app.write_ai_problem_summary = Mock(side_effect=OSError("summary"))
        self.invoke()
        self.saved()


if __name__ == "__main__":
    unittest.main(verbosity=2)
