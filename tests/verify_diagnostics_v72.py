import io
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock
from screen_recorder import diagnostic_analysis as da, diagnostic_rules as dr

class VisualDiagnostics(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.video = self.root / "fixture.mp4"
        self.video.touch()
        self.owner = Mock()
        self.owner.recording_effective_fps = 60
        self.owner.last_video_timing_summary = {}
        self.owner.session_frame_content_path = None
        self.owner.session_auto_stutter_path = None
        self.owner.classify_visual_motion_window.side_effect = dr.classify_visual_motion_window
        self.owner.summarize_visual_diagnostic_coverage.side_effect = dr.summarize_visual_diagnostic_coverage
        self.owner._summary_stat_max.return_value = None

    def analyze(self, raw, code=0, **kwargs):
        process = Mock()
        process.stdout = io.BytesIO(raw)
        process.wait.return_value = code
        process.poll.return_value = code
        self.owner.start_managed_process.return_value = process
        result = da.analyze_visual_frame_cadence(self.owner, self.video, effective_fps=60, **kwargs)
        self.assertTrue(process.stdout.closed)
        self.owner.unregister_child_process.assert_called_once_with(process)
        return result

    def test_partial_frame_is_not_success(self):
        result = self.analyze(bytes(14400) * 2 + b"x")
        self.assertNotEqual(result["status"], "ok")

    def test_empty_decode_is_not_success(self):
        result = self.analyze(b"")
        self.assertNotEqual(result["status"], "ok")

    def test_failed_log_does_not_change_decode_result(self):
        self.owner.append_ffmpeg_problem_log.side_effect = OSError("disk full")
        result = self.analyze(bytes(14400) * 2)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["analyzed_frame_count"], 2)

    def test_nonzero_decoder_exit_survives_logging_failure(self):
        self.owner.append_ffmpeg_problem_log.side_effect = OSError("disk full")
        result = self.analyze(bytes(14400), code=1)
        self.assertEqual(result["status"], "ffmpeg_error")
        self.assertEqual(result["returncode"], 1)

    def test_background_cannot_write_current_session_candidate_path(self):
        current = self.root / "current.json"
        current.write_text("current", encoding="utf-8")
        self.owner.session_auto_stutter_path = current
        previous = self.root / "previous.json"
        result = self.analyze(bytes(14400) * 2, frame_content_path=previous,
                              update_shared_state=False)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(current.read_text(encoding="utf-8"), "current")
        self.assertTrue(previous.is_file())

    def test_missing_evidence_is_not_a_positive(self):
        result = da.build_automatic_smoothness_verdict(self.owner, {}, {}, {}, {})
        self.assertFalse(any("PTS/DTS" in p or "dup/drop" in p or "progress" in p
                             for p in result["positives"]), result)

    def test_normal_static_frames_are_not_a_decode_error(self):
        result = self.analyze(bytes(14400) * 20)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["exact_duplicate_like_percent"], 100)
        self.assertFalse(result["suspected_freeze_candidates"])

    def test_detached_uses_own_timing_not_active_fps(self):
        self.owner.recording_effective_fps = 144
        process = Mock()
        process.stdout = io.BytesIO(bytes(14400) * 2)
        process.wait.return_value = process.poll.return_value = 0
        self.owner.start_managed_process.return_value = process
        result = da.analyze_visual_frame_cadence(
            self.owner, self.video, timing_summary={"reported_avg_frame_rate": 24},
            update_shared_state=False)
        self.assertEqual(result["fps_used_for_estimated_timestamps"], 24)

    def test_pre_cancel_does_not_launch_decoder(self):
        cancel = threading.Event()
        cancel.set()
        result = da.analyze_visual_frame_cadence(self.owner, self.video, cancel_event=cancel)
        self.assertEqual(result["status"], "cancelled")
        self.owner.start_managed_process.assert_not_called()

    def test_known_zero_metrics_remain_positive(self):
        result = da.build_automatic_smoothness_verdict(
            self.owner, {"timing_health": {"status": "ok"}}, {},
            {"total_dup_frames_across_segments": 0,
             "total_drop_frames_across_segments": 0,
             "possible_progress_stalls_count": 0}, {})
        self.assertEqual(len(result["positives"]), 3)
        self.assertFalse(result["warnings"])

    def test_decoder_error_takes_precedence_over_truncated_frame(self):
        result = self.analyze(bytes(14400) + b"x", code=9)
        self.assertEqual(result["status"], "ffmpeg_error")
        self.assertEqual(result["returncode"], 9)

    def test_explicit_background_paths_survive_repeated_session_changes(self):
        old_frame = self.root / "old-frame.json"
        old_auto = self.root / "old-auto.json"
        for i in range(25):
            with self.subTest(i=i):
                active_frame = self.root / f"active-frame-{i}.json"
                active_auto = self.root / f"active-auto-{i}.json"
                active_frame.write_text("frame", encoding="utf-8")
                active_auto.write_text("auto", encoding="utf-8")
                self.owner.session_frame_content_path = active_frame
                self.owner.session_auto_stutter_path = active_auto
                self.owner.unregister_child_process.reset_mock()
                result = self.analyze(bytes(14400) * 2, frame_content_path=old_frame,
                                      auto_stutter_path=old_auto, update_shared_state=False)
                self.assertEqual(result["status"], "ok")
                self.assertEqual(active_frame.read_text(encoding="utf-8"), "frame")
                self.assertEqual(active_auto.read_text(encoding="utf-8"), "auto")
        self.assertTrue(old_frame.is_file())
        self.assertTrue(old_auto.is_file())


if __name__ == "__main__":
    unittest.main(verbosity=2)
