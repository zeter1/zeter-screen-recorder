import queue
import unittest
from unittest.mock import MagicMock, Mock, patch

from screen_recorder.app import ScreenRecorderProWin11
from screen_recorder.components.annotation_overlay import AnnotationOverlay


class RecorderRedesign(unittest.TestCase):
    def test_dock_stays_inside_monitor_and_clear_of_button(self):
        cases = [
            ((1864, 22, 36, 36), (480, 48), (0, 0, 1920, 1040), (1376, 16)),
            ((22, 980, 36, 36), (480, 48), (0, 0, 1920, 1040), (66, 974)),
            ((302, 100, 36, 36), (500, 48), (0, 0, 640, 480), (70, 144)),
            ((-66, 25, 36, 36), (480, 48), (-1920, 0, 0, 1040), (-554, 19)),
        ]
        for bubble, toolbar_size, work_area, expected in cases:
            with self.subTest(bubble=bubble):
                position, clear = AnnotationOverlay.toolbar_position(bubble, toolbar_size, work_area)
                self.assertTrue(clear)
                self.assertEqual(position, expected)

    def test_result_waits_until_screenshot_picker_closes(self):
        app = MagicMock()
        app.running = True
        app._exiting = False
        app._screenshot_in_progress = True
        app._screenshot_restore_main_window = app._screenshot_restore_settings_window = False
        app.annotation_overlay = None
        ScreenRecorderProWin11.show_recording_result(app, None, 0, "Controlled save failure")
        app.show_latest_recording.assert_not_called()
        self.assertIs(app.show_result_after_screenshot, True)
        app._screenshot_in_progress = False
        ScreenRecorderProWin11._restore_ui_after_screenshot(app)
        ScreenRecorderProWin11._restore_ui_after_screenshot(app)
        app.show_latest_recording.assert_called_once()

    def test_microphone_check_uses_the_selected_wasapi_device(self):
        app = MagicMock()
        app.build_audio_input_args.side_effect = RuntimeError("controlled unavailable input")
        ScreenRecorderProWin11.audio_meter_loop(app, "mic", "WASAPI input: Desk mic", 3)
        app.build_audio_input_args.assert_called_once_with("mic_wasapi_device", "Desk mic", for_meter=True)
        app.meter_queue.put.assert_called_once_with((3, "mic", None))
        app.start_managed_process.assert_not_called()

    def test_system_sound_check_reads_coreaudio_without_ffmpeg_wasapi(self):
        app = MagicMock()
        app.running = app.audio_meters_running = True
        app.audio_meter_generation = 3
        app.should_capture_system_audio_with_python_loopback.return_value = True

        def finish_sample():
            app.audio_meters_running = False
            return 0.1

        with patch("screen_recorder.mixins.audio_devices.default_render_peak_reader") as reader, \
             patch("screen_recorder.mixins.audio_devices.time.sleep"):
            reader.return_value.__enter__.return_value = finish_sample
            ScreenRecorderProWin11.audio_meter_loop(app, "system", "playback", 3)
        app.meter_queue.put.assert_called_once_with((3, "system", 66))
        app.start_managed_process.assert_not_called()

    def test_old_sound_check_cannot_clear_current_level(self):
        app = object.__new__(ScreenRecorderProWin11)
        app.running = False
        app.audio_meter_generation = 5
        app.meter_queue = queue.Queue()
        app.mic_level_var, app.mic_level_text = Mock(), Mock()
        app.meter_queue.put((5, "mic", 68))
        app.meter_queue.put((4, "mic", 0))
        app.update_audio_levels_from_queue()
        app.mic_level_var.set.assert_called_once_with(68)
        app.mic_level_text.set.assert_called_once_with("68%")

    def test_selecting_area_does_not_start_recording(self):
        overlay = object.__new__(AnnotationOverlay)
        overlay.app = Mock()
        overlay.app.is_recording = False
        overlay.bubble = overlay.toolbar = None
        calls = []
        overlay.root = Mock()
        overlay.root.after.side_effect = lambda _delay, fn: calls.append(fn)
        overlay.app.select_capture_region.side_effect = lambda on_done: on_done((720, 10, 800, 600))
        overlay.select_region_from_toolbar()
        for callback in calls:
            callback()
        overlay.app.start_recording.assert_not_called()
        overlay.app.select_recording_area.assert_called_once()

    def test_gdi_monitor_selection_excludes_other_displays(self):
        app = object.__new__(ScreenRecorderProWin11)
        app.capture_region = None
        app.monitor_index_var = Mock()
        app.monitor_index_var.get.return_value = "2"
        app.get_monitor_rects = lambda: [(-1600, 0, 1600, 900), (0, 0, 1920, 1080)]
        app.get_virtual_screen_rect = lambda: (-1600, 0, 3520, 1080)
        self.assertEqual(app.build_capture_crop_prefix("gdigrab"), "crop=1920:1080:1600:0,")
        self.assertEqual(app.build_capture_crop_prefix("ddagrab"), "")


if __name__ == "__main__":
    unittest.main()
