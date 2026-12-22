import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
import verify_settings_recovery as existing
from screen_recorder.app import ScreenRecorderProWin11
from screen_recorder.mixins.settings import SettingsMixin

class SaveHarness(SettingsMixin):
    initializing = False
    def __getattr__(self, name):
        if name.endswith("_var") or name == "output_folder":
            return SimpleNamespace(get=lambda: "100", set=lambda value: None)
        raise AttributeError(name)

class AuditSettings(unittest.TestCase):
    def setUp(self):
        self.fixture = existing.SettingsRecovery()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.app = SaveHarness()
        self.app.settings = {}
        self.app.diagnostic_log = self.fixture.app.diagnostic_log
        self.app.log_exception = Mock()
        self.app.schedule_save_settings = Mock()

    def test_empty_primary_recovers_existing_backup(self):
        f = self.fixture
        good = {"mic_volume": 40, "fps": "120"}
        f.write(f.primary, {})
        f.write(f.backup, good)
        original = f.backup.read_bytes()
        self.assertEqual(f.app.load_settings(), good)
        self.app.save_settings()
        self.assertEqual(f.backup.read_bytes(), original)

    def test_empty_primary_cannot_overwrite_backup_on_save(self):
        f = self.fixture
        f.write(f.primary, {})
        f.write(f.backup, {"mic_volume": 42})
        original = f.backup.read_bytes()
        self.app.save_settings()
        self.assertEqual(f.backup.read_bytes(), original)

    def test_boolean_types_and_safe_cleanup(self):
        data = self.fixture.app.normalize_loaded_settings({
            "startup_tray": "false", "cursor_visible": "0",
            "problem_logs_cleanup_on_start": {"invalid": True},
            "problem_logs_keep_successful": None, "countdown_enabled": "true",
        })
        self.assertIs(data["startup_tray"], False)
        self.assertIs(data["cursor_visible"], False)
        self.assertIs(data["problem_logs_cleanup_on_start"], False)
        self.assertIs(data["problem_logs_keep_successful"], True)
        self.assertIs(data["countdown_enabled"], True)

    def test_invalid_boolean_primary_does_not_replace_backup(self):
        f = self.fixture
        f.write(f.primary, {"startup_tray": "false"})
        f.write(f.backup, {"startup_tray": False, "mic_volume": 40})
        original = f.backup.read_bytes()
        self.app.save_settings()
        self.assertEqual(f.backup.read_bytes(), original)

    def test_invalid_known_values_and_unknown_preserved(self):
        data = self.fixture.app.normalize_loaded_settings({
            "fps": [], "format": "webm", "encoder": {},
            "audio_bitrate": "-bad", "output_folder": ["invalid"],
            "monitor_index": "-2", "mic_device": None,
            "cursor_highlight_size": 999, "floating_panel_x": {},
            "floating_panel_y": -50, "custom": {"nested": [1, False]},
        })
        self.assertEqual(data["fps"], "60")
        self.assertEqual(data["format"], "mkv")
        self.assertEqual(data["audio_bitrate"], "192k")
        self.assertEqual(data["monitor_index"], "1")
        self.assertEqual(data["cursor_highlight_size"], 200)
        self.assertNotIn("floating_panel_x", data)
        self.assertEqual(data["floating_panel_y"], -50)
        self.assertEqual(data["custom"], {"nested": [1, False]})

    def test_disabled_record_hotkey_and_malformed_numeric_settings(self):
        data = self.fixture.app.normalize_loaded_settings({
            "hotkey": "", "mic_volume": True, "cursor_highlight_size": False,
            "video_bitrate": [99], "fps": -1,
            "problem_logs_retention_days": {"invalid": 1},
            "problem_logs_error_retention_days": [1],
        })
        self.assertEqual(data["hotkey"], "")
        self.assertEqual(data["mic_volume"], 100)
        self.assertEqual(data["cursor_highlight_size"], 70)
        self.assertEqual(data["video_bitrate"], "16")
        self.assertEqual(data["fps"], "60")
        self.assertEqual(data["problem_logs_retention_days"], "0")
        self.assertEqual(data["problem_logs_error_retention_days"], "0")

    def test_partial_primary_keeps_richer_backup(self):
        f = self.fixture
        f.write(f.primary, {"mic_volume": 30})
        f.write(f.backup, {"mic_volume": 40, "fps": "120"})
        original = f.backup.read_bytes()
        self.app.save_settings()
        self.assertEqual(f.backup.read_bytes(), original)

    def test_geometry_persisted_independently_and_nul_is_rejected(self):
        self.app.settings = {"floating_panel_x": {}, "floating_panel_y": -50,
                             "screenshot_toolbar_x": -20, "screenshot_toolbar_y": 80}
        self.app.save_settings()
        data = json.loads(self.fixture.primary.read_text(encoding="utf-8"))
        self.assertNotIn("floating_panel_x", data)
        self.assertEqual(data["floating_panel_y"], -50)
        self.assertEqual(data["screenshot_toolbar_x"], -20)
        self.assertEqual(data["screenshot_toolbar_y"], 80)
        loaded = self.fixture.app.normalize_loaded_settings({"output_folder": "bad" + chr(0) + "path"})
        self.assertNotIn(chr(0), loaded["output_folder"])

    def test_unknown_survives_save_and_screenshot_reset(self):
        self.app.settings = {"custom_future": {"a": [1, 2]},
                             "screenshot_draw_color": "#00c7be",
                             "screenshot_draw_size": 18,
                             "screenshot_arrow_size": 12}
        self.app.reset_all_settings()
        self.app.save_settings()
        data = json.loads(self.fixture.primary.read_text(encoding="utf-8"))
        self.assertEqual(data["custom_future"], {"a": [1, 2]})
        self.assertEqual(data["screenshot_draw_color"], "#ff3b30")
        self.assertEqual(data["screenshot_draw_size"], 5)
        self.assertEqual(data["screenshot_arrow_size"], 4)

class AuditRegion(unittest.TestCase):
    def setUp(self):
        self.app = object.__new__(ScreenRecorderProWin11)
        self.app.get_selected_monitor_rect_for_ddagrab = lambda: (0, 0, 1920, 1080)
        self.app.get_virtual_screen_rect = lambda: (0, 0, 1920, 1080)
        self.app.get_monitor_rects = lambda: [(0, 0, 1920, 1080)]
        self.app.log_exception = Mock()

    def test_invalid_region_fails_closed_for_both_backends(self):
        for region in [(2000,100,320,240), (1919,100,20,20), (None,0,50,50),
                       (1,2,3), (), (0,0,0,100), "bad"]:
            self.app.capture_region = region
            with self.subTest(region=region, backend="ddagrab"):
                with self.assertRaises(ValueError):
                    self.app.build_ddagrab_source_expression(144, False, 0)
            with self.subTest(region=region, backend="gdigrab"):
                with self.assertRaises(ValueError):
                    self.app.build_capture_crop_prefix("gdigrab")

    def test_valid_and_full_capture_unchanged(self):
        self.app.capture_region = (100,100,641,481)
        self.assertIn("video_size=640x480:offset_x=100:offset_y=100",
                      self.app.build_ddagrab_source_expression(144,False,0))
        self.assertEqual(self.app.build_capture_crop_prefix("gdigrab"), "crop=640:480:100:100,")
        self.app.capture_region = None
        self.assertNotIn("video_size", self.app.build_ddagrab_source_expression(144,False,0))
        self.assertEqual(self.app.build_capture_crop_prefix("gdigrab"), "")

class AuditLoopbackAnchor(unittest.TestCase):
    def samples(self, shift=0.52):
        rows = []
        for i, t in enumerate((0.472222, 0.986111, 1.5, 2.013889, 2.527778, 3.041667)):
            anchor = 1000.35 + (shift if i == 0 else (i % 3 - 1) * 0.008)
            now = anchor + t
            rows.append(dict(recording_session_id="session", segment_path="segment.mp4",
                             capture_backend="ddagrab", ffmpeg_pid=123,
                             perf_counter=now, elapsed_from_ffmpeg_launch_seconds=now-1000,
                             frame=round(t*72), out_time_seconds=t, speed=0.98,
                             progress="continue"))
        return rows

    def refine(self, samples):
        first = samples[0]["perf_counter"] - samples[0]["out_time_seconds"]
        return ScreenRecorderProWin11.refine_loopback_video_anchor(
            first, samples, "segment.mp4", "session", 123, 72)

    def test_buffered_first_progress_refines_audio_anchor(self):
        anchor, source = self.refine(self.samples())
        self.assertAlmostEqual(anchor, 1000.35, delta=0.02)
        self.assertEqual(source, "ffmpeg_stable_startup_progress_estimate")

    def test_steady_start_is_not_adjusted(self):
        rows = self.samples(0.025)
        anchor, source = self.refine(rows)
        self.assertAlmostEqual(anchor, 1000.375)
        self.assertEqual(source, "ffmpeg_first_real_frame_estimate")

    def test_unreliable_and_foreign_samples_are_rejected(self):
        for kind in ("short", "wrong_segment", "wrong_pid", "wrong_session",
                     "wrong_backend", "audio_ahead", "unstable"):
            rows = self.samples()
            if kind == "short":
                rows = rows[:3]
            else:
                for i, row in enumerate(rows[1:]):
                    if kind == "wrong_segment": row["segment_path"] = "other.mp4"
                    elif kind == "wrong_pid": row["ffmpeg_pid"] = 456
                    elif kind == "wrong_session": row["recording_session_id"] = "other"
                    elif kind == "wrong_backend": row["capture_backend"] = "gdigrab"
                    elif kind == "audio_ahead": row["out_time_seconds"] += 0.4
                    elif kind == "unstable": row["perf_counter"] += i * 0.13
            with self.subTest(kind=kind):
                anchor, source = self.refine(rows)
                self.assertAlmostEqual(anchor, 1000.87)
                self.assertEqual(source, "ffmpeg_first_real_frame_estimate")

if __name__ == "__main__":
    unittest.main(verbosity=2)

