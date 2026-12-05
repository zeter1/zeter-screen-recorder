"""Settings loading regressions; use a source-only copy, never real user state."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from screen_recorder import shared
from screen_recorder.app import ScreenRecorderProWin11
from screen_recorder.mixins import settings as settings_module
from screen_recorder.mixins.settings import SettingsMixin


class SettingsRecovery(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="recorder_settings_")
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.primary = self.folder / "settings.json"
        self.backup = self.folder / "settings.backup.json"
        self.appdata = self.folder / "old_appdata"
        self.legacy = self.appdata / settings_module.APP_NAME / "settings.json"
        self.legacy.parent.mkdir(parents=True)
        self.events = []
        self.app = object.__new__(SettingsMixin)
        self.app.diagnostic_log = lambda *args, **kw: self.events.append(args)
        for name, value in (("SETTINGS_DIR", self.folder), ("SETTINGS_PATH", self.primary),
                            ("SETTINGS_BACKUP_PATH", self.backup)):
            patcher = patch.object(settings_module, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = patch.dict(settings_module.os.environ, {"APPDATA": str(self.appdata)})
        patcher.start()
        self.addCleanup(patcher.stop)

    @staticmethod
    def write(path, value):
        path.write_text(json.dumps(value), encoding="utf-8")

    def test_one_invalid_volume_does_not_break_startup_or_reset_other_settings(self):
        for value in (None, "damaged", {}, [], float("inf"), float("nan")):
            for key in ("mic_volume", "system_volume"):
                with self.subTest(value=value, key=key):
                    data = {"mic_volume": 75, "system_volume": 125, "hotkey": "ctrl+shift+r"}
                    data[key] = value
                    self.write(self.primary, data)
                    original = self.primary.read_bytes()
                    loaded = self.app.load_settings()
                    # These are the exact numeric conversions performed by app startup.
                    self.assertEqual(int(loaded[key]), 100)
                    other_key = "system_volume" if key == "mic_volume" else "mic_volume"
                    self.assertEqual(loaded[other_key], data[other_key])
                    self.assertEqual(loaded["hotkey"], data["hotkey"])
                    self.assertEqual(self.primary.read_bytes(), original)

    def test_volume_bounds_and_compatible_numeric_values(self):
        for value, expected in ((-30, 0), (350, 200), (0, 0), (200, 200), ("125", 125), (75.8, 75)):
            with self.subTest(value=value):
                self.write(self.primary, {"mic_volume": value, "system_volume": value})
                data = self.app.load_settings()
                self.assertEqual(data["mic_volume"], expected)
                self.assertEqual(data["system_volume"], expected)

    def test_numeric_fields_canonicalize_accepted_values(self):
        parse = settings_module.parse_setting_number
        for key, raw, expected in (
            ("auto_stop_minutes", "1,5", "1.5"),
            ("auto_stop_minutes", "0", "0"),
            ("auto_stop_minutes", "inf", None),
            ("auto_stop_minutes", "", None),
            ("problem_logs_retention_days", "-1", None),
            ("problem_logs_retention_days", "3651", None),
            ("problem_logs_retention_days", "3650", "3650"),
            ("problem_logs_error_retention_days", "0", "0"),
            ("problem_logs_error_retention_days", "1,5", None),
            ("problem_logs_max_file_mb", ",5", "0.5"),
            ("problem_logs_max_file_mb", "1,5", "1.5"),
            ("problem_logs_max_file_mb", "1e1", "10"),
            ("problem_logs_max_file_mb", "nan", None),
        ):
            with self.subTest(key=key, raw=raw):
                self.assertEqual(parse(key, raw), expected)

    def test_old_invalid_limits_load_safely_without_rewriting_source(self):
        self.write(self.primary, {
            "auto_stop_minutes": "ошибка",
            "problem_logs_retention_days": -1,
            "problem_logs_error_retention_days": 30.0,
            "problem_logs_max_file_mb": ",5",
            "monitor_index": "2",
        })
        original = self.primary.read_bytes()
        self.assertEqual(self.app.load_settings(), {
            "auto_stop_minutes": "0",
            "problem_logs_retention_days": "0",
            "problem_logs_error_retention_days": "30",
            "problem_logs_max_file_mb": "5",
            "monitor_index": "2",
        })
        self.assertEqual(self.primary.read_bytes(), original)

    def test_existing_retention_does_not_expire_protected_logs(self):
        for raw, effective in (("0.4", "0"), (-1, "0"), (3651, "3650"), ("0", "0"), ("не число", "120")):
            with self.subTest(raw=raw):
                self.write(self.primary, {
                    "problem_logs_retention_days": raw,
                    "problem_logs_error_retention_days": raw,
                })
                self.assertEqual(self.app.load_settings(), {
                    "problem_logs_retention_days": effective,
                    "problem_logs_error_retention_days": effective,
                })

    def test_invalid_legacy_root_is_not_published(self):
        for value in ([], [1], None, 100, "text"):
            with self.subTest(value=value):
                self.write(self.legacy, value)
                old = self.legacy.read_bytes()
                self.assertEqual(self.app.load_settings(), {})
                self.assertFalse(self.primary.exists())
                self.assertEqual(self.legacy.read_bytes(), old)

    def test_bad_primary_recovers_backup_and_preserves_backup(self):
        self.primary.write_text("{broken", encoding="utf-8")
        self.write(self.backup, {"mic_volume": 25, "system_volume": 150, "custom": "keep"})
        old_backup = self.backup.read_bytes()
        data = self.app.load_settings()
        self.assertEqual(data, {"mic_volume": 25, "system_volume": 150, "custom": "keep"})
        self.assertEqual(json.loads(self.primary.read_text()), data)
        self.assertEqual(self.backup.read_bytes(), old_backup)

    def test_legacy_migration_validates_fields_before_publish(self):
        self.write(self.legacy, {"mic_volume": None, "system_volume": 60, "custom": "keep"})
        old = self.legacy.read_bytes()
        data = self.app.load_settings()
        self.assertEqual(data, {"mic_volume": 100, "system_volume": 60, "custom": "keep"})
        self.assertEqual(json.loads(self.primary.read_text()), data)
        self.assertEqual(self.legacy.read_bytes(), old)

    def test_failed_legacy_migration_is_not_reported_as_persisted(self):
        self.write(self.legacy, {"mic_volume": 40, "custom": "keep"})
        original = self.legacy.read_bytes()
        with patch.object(settings_module, "atomic_write_text", side_effect=PermissionError("controlled lock")):
            loaded = self.app.load_settings()
        self.assertEqual(loaded, {"mic_volume": 40, "custom": "keep"})
        self.assertFalse(self.primary.exists())
        self.assertEqual(self.legacy.read_bytes(), original)
        events = [event[0] for event in self.events]
        self.assertIn("settings_legacy_migration_failed", events)
        self.assertNotIn("settings_migrated_from_appdata", events)
        self.assertEqual(self.app.load_settings(), loaded)
        self.assertEqual(json.loads(self.primary.read_text()), loaded)

    def test_missing_settings_does_not_create_state(self):
        self.assertEqual(self.app.load_settings(), {})
        self.assertFalse(self.primary.exists())
        self.assertFalse(self.backup.exists())

    def test_failed_backup_restore_keeps_data_and_next_load_recovers(self):
        self.primary.write_text("{broken", encoding="utf-8")
        self.write(self.backup, {"mic_volume": None, "system_volume": 70, "custom": "keep"})
        primary_before = self.primary.read_bytes()
        backup_before = self.backup.read_bytes()
        with patch.object(settings_module, "atomic_write_text", side_effect=PermissionError("controlled file lock")):
            loaded = self.app.load_settings()
        self.assertEqual(loaded, {"mic_volume": 100, "system_volume": 70, "custom": "keep"})
        self.assertEqual(self.primary.read_bytes(), primary_before)
        self.assertEqual(self.backup.read_bytes(), backup_before)
        self.assertIn("settings_backup_restore_failed", [event[0] for event in self.events])
        self.assertEqual(self.app.load_settings(), loaded)
        self.assertEqual(json.loads(self.primary.read_text()), loaded)
        self.assertEqual(self.backup.read_bytes(), backup_before)

    def test_save_preserves_good_backup_when_primary_volume_is_invalid(self):
        class SaveHarness(SettingsMixin):
            initializing = False

            def __getattr__(self, name):
                if name.endswith("_var") or name == "output_folder":
                    return SimpleNamespace(get=lambda: "100")
                raise AttributeError(name)

        app = SaveHarness()
        app.settings = {}
        app.diagnostic_log = self.app.diagnostic_log
        errors = []
        app.log_exception = lambda *args: errors.append(args)
        for volume in (None, "invalid", 250, 75):
            with self.subTest(volume=volume):
                self.write(self.backup, {"mic_volume": 40, "system_volume": 60})
                old_backup = self.backup.read_bytes()
                self.write(self.primary, {"mic_volume": volume, "system_volume": 60})
                old_primary = self.primary.read_bytes()
                app.save_settings()
                self.assertFalse(errors)
                self.assertEqual(json.loads(self.primary.read_text())["mic_volume"], 100)
                self.assertEqual(self.backup.read_bytes(), old_primary if volume == 75 else old_backup)


class SettingsApplication(unittest.TestCase):
    def setUp(self):
        self.app = object.__new__(ScreenRecorderProWin11)
        self.app.root = Mock()
        self.app.log_exception = Mock()
        self.app.output_folder = Mock()
        self.app.format_var = Mock()
        self.app.format_var.get.return_value = "mkv"

    def test_blank_output_uses_default_folder_at_save_time(self):
        self.app.output_folder.get.return_value = " "
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(shared, "default_recording_output_folder", return_value=directory):
                result = self.app.make_output_path_at_save_time()
            self.assertEqual(result.parent, Path(directory))
            self.assertEqual(result.suffix, ".mkv")

    def test_unwritable_output_blocks_recording_before_probing_temp_folder(self):
        self.app.get_recording_temp_root = Mock()
        with tempfile.TemporaryDirectory() as directory:
            self.app.output_folder.get.return_value = directory
            with patch.object(shared.tempfile, "TemporaryFile", side_effect=PermissionError), \
                 patch.object(shared.messagebox, "showerror") as warning:
                self.assertFalse(self.app.check_disk_space_or_warn())
            warning.assert_called_once()
            self.app.get_recording_temp_root.assert_not_called()
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_duplicate_hotkey_checks_all_actions_and_modifier_order(self):
        self.app.hotkey_var = SimpleNamespace(get=lambda: "ctrl+shift+r")
        self.app.pause_hotkey_var = SimpleNamespace(get=lambda: "ctrl+alt+p")
        self.app.screenshot_hotkey_var = SimpleNamespace(get=lambda: "f10")
        for action, candidate in (
            ("record", " F10 "),
            ("pause", "Shift + Control + R"),
            ("screenshot", "alt+ctrl+p"),
            ("pause", ""),
        ):
            with self.subTest(action=action, candidate=candidate):
                self.assertTrue(self.app.hotkey_validation_error(action, candidate))
        self.assertEqual(self.app.hotkey_validation_error("record", "f9"), "")

    def test_hotkey_alias_cannot_register_the_same_physical_keys_twice(self):
        self.app.hotkey_var = SimpleNamespace(get=lambda: "ctrl+shift+r")
        self.app.pause_hotkey_var = SimpleNamespace(get=lambda: "ctrl+alt+space")
        self.app.screenshot_hotkey_var = SimpleNamespace(get=lambda: "f10")
        self.assertTrue(self.app.hotkey_validation_error("record", "alt + ctrl + spacebar"))

    def test_hotkey_with_any_ctrl_overlaps_left_ctrl_but_sides_are_distinct(self):
        self.app.hotkey_var = SimpleNamespace(get=lambda: "left ctrl+shift+r")
        self.app.pause_hotkey_var = SimpleNamespace(get=lambda: "f7")
        self.app.screenshot_hotkey_var = SimpleNamespace(get=lambda: "f10")
        self.assertTrue(self.app.hotkey_validation_error("pause", "ctrl+shift+r"))
        self.assertEqual(self.app.hotkey_validation_error("pause", "right ctrl+shift+r"), "")


if __name__ == "__main__":
    unittest.main()
