"""Toolbar interaction regressions; run in an isolated source copy (agents/VERIFICATION_EXECUTION.md)."""
from pathlib import Path
from types import SimpleNamespace
import tkinter as tk
from tkinter import ttk
import unittest
from unittest.mock import Mock, patch

from screen_recorder import shared
from screen_recorder.components.annotation_overlay import AnnotationOverlay
from screen_recorder.components.recorder_theme import configure_recorder_styles
from screen_recorder.mixins.ui import UiMixin


class ToolbarTools(unittest.TestCase):
    def setUp(self):
        root_path = Path(__file__).resolve().parent
        for path in (shared.APP_DIR, shared.DATA_DIR, shared.SETTINGS_PATH,
                     shared.LOGS_DIR, shared.TEMP_RECORDINGS_DIR):
            self.assertTrue(Path(path).resolve().is_relative_to(root_path))
        self.root = tk.Tk()
        self.root.withdraw()
        UiMixin.setup_styles(SimpleNamespace(root=self.root))
        self.errors = []
        self.root.report_callback_exception = lambda *error: self.errors.append(error)
        self.app = SimpleNamespace(
            root=self.root, rec_indicator_var=tk.StringVar(self.root, 'Готово к записи'),
            timer_var=tk.StringVar(self.root, '00:00:00'), status_var=tk.StringVar(self.root),
            is_recording=False, is_paused=False, is_starting=False, is_finalizing=False,
            is_pause_transitioning=False, webcam_preview=None,
            show_recorder_window=Mock(), open_settings_window=Mock(), log_exception=Mock(),
            toggle_webcam_preview=Mock(),
            get_virtual_screen_rect=lambda: (10000, 10000, 200, 100),
        )
        self.app._install_scale_click_to_position = lambda *a, **k: UiMixin._install_scale_click_to_position(self.app, *a, **k)
        with patch.object(AnnotationOverlay, 'create_bubble'), \
             patch.object(AnnotationOverlay, 'update_control_rects'), \
             patch.object(AnnotationOverlay, 'keep_controls_on_top'):
            self.panel = AnnotationOverlay(self.app)
        self.panel.install_escape_shortcut = Mock()  # Never register a global hook.
        self.panel.make_window_not_recorded = Mock()
        # Real production layers, bounded offscreen geometry, no hooks/capture.
        self.panel.create_overlay()
        self.panel.create_input_blocker()
        self.panel.create_toolbar()
        self.panel.toolbar.geometry('+10000+10000')
        self.panel.toolbar.deiconify()
        self.panel.toggle_toolbar_tools()
        self.root.update()

    def settle_pencil(self):
        # Let the normal Tk event loop process Map/Configure and bounded after.
        self.root.after(600, self.root.quit)
        self.root.mainloop()
        self.assertTrue(self.panel.pen_active, self.app.log_exception.call_args_list)
        self.assertFalse(self.panel._layer_show_pending)
        self.assertNotEqual(self.panel.input_blocker.state(), 'withdrawn')

    def tearDown(self):
        self.panel.destroy()
        self.root.destroy()
        self.assertEqual(self.errors, [])

    def test_selecting_color_does_not_start_intercepting_mouse(self):
        self.panel.set_color('red')
        self.assertFalse(self.panel.pen_active)
        self.assertEqual(self.panel.input_blocker.state(), 'withdrawn')

    def test_pencil_off_and_escape_preserve_lines_for_resume(self):
        button = getattr(self.panel, 'pencil_button', None)
        self.assertIsNotNone(button, 'Drawing needs an explicit pencil control')
        button.invoke()
        self.settle_pencil()
        line = self.panel.canvas.create_line(5, 5, 80, 40)
        button.invoke()
        self.assertFalse(self.panel.pen_active)
        self.assertEqual(self.panel.input_blocker.state(), 'withdrawn')
        self.assertEqual(self.panel.overlay.state(), 'withdrawn')
        self.assertEqual(self.panel.canvas.find_all(), (line,))
        button.invoke()
        self.settle_pencil()
        self.panel.handle_escape_key()
        self.assertFalse(self.panel.pen_active)
        self.assertEqual(self.panel.canvas.find_all(), (line,))

    def test_clear_erases_lines_without_leaving_pencil_mode(self):
        self.panel.pen_active = True
        self.panel.mouse_is_down = True
        self.panel.last_x = self.panel.last_y = 20
        self.panel.canvas.create_line(5, 5, 80, 40)
        clear = getattr(self.panel, 'toolbar_clear_button', None)
        self.assertIsNotNone(clear, 'Clear needs its own drawing-only action')
        clear.invoke()
        self.assertTrue(self.panel.pen_active)
        self.assertFalse(self.panel.mouse_is_down)
        self.assertIsNone(self.panel.last_x)
        self.assertEqual(self.panel.canvas.find_all(), ())

    def test_main_window_remains_reachable_during_all_recording_states(self):
        for state in ('is_recording', 'is_starting', 'is_finalizing', 'is_pause_transitioning'):
            with self.subTest(state=state):
                setattr(self.app, state, True)
                self.panel.update_record_controls()
                self.assertEqual(self.panel.toolbar_window_button.winfo_manager(), 'pack')
                self.panel.toolbar_window_button.invoke()
                setattr(self.app, state, False)
        self.assertEqual(self.app.show_recorder_window.call_count, 4)

    def test_webcam_switch_reflects_open_failure_and_external_close(self):
        variable = getattr(self.panel, 'webcam_var', None)
        self.assertIsNotNone(variable, 'Webcam state must come from the preview owner')
        self.panel.update_record_controls()
        self.assertFalse(variable.get())
        self.app.webcam_preview = SimpleNamespace(is_open=lambda: True)
        self.panel.update_record_controls()
        self.assertTrue(variable.get())
        self.app.webcam_preview = None
        self.panel.update_record_controls()
        self.assertFalse(variable.get())

    def test_thickness_drag_and_keyboard_change_actual_pen_width(self):
        scale = self.panel.width_scale
        x, y = scale.coords(5)
        scale.event_generate('<ButtonPress-1>', x=int(x), y=int(y))
        x, y = scale.coords(14)
        scale.event_generate('<B1-Motion>', x=int(x), y=int(y))
        scale.event_generate('<ButtonRelease-1>', x=int(x), y=int(y))
        self.root.update()
        self.assertAlmostEqual(self.panel.pen_width, 14, delta=1)
        scale.event_generate('<<NextChar>>')
        self.root.update()
        self.assertGreater(self.panel.pen_width, 14)

    def test_failed_transparency_can_be_reported_and_retried(self):
        self.panel.overlay.destroy()
        self.panel.overlay = None
        with patch.object(tk.Toplevel, 'wm_attributes', side_effect=tk.TclError('controlled transparency failure')):
            self.panel.pencil_button.invoke()
        self.assertFalse(self.panel.pen_active)
        self.assertIsNone(self.panel.overlay)
        self.assertTrue(self.app.status_var.get())
        self.app.log_exception.assert_called_once()

        with patch.object(self.panel, 'create_overlay', wraps=self.panel.create_overlay) as create:
            self.panel.pencil_button.invoke()
        create.assert_called_once()
        self.settle_pencil()


if __name__ == '__main__':
    unittest.main()
