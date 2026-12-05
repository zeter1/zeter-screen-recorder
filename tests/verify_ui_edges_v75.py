import io
import queue
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from verify_webcam_v74 import preview
from screen_recorder.components.annotation_overlay import AnnotationOverlay as A

class WebcamEdges(unittest.TestCase):
    def test_timeout_during_conversion_does_not_publish_late_frame(self):
        w,_=preview()
        p=w.app.start_managed_process.return_value
        p.stdout=io.BytesIO(bytes(12))
        p.poll.side_effect=[None,0]
        entered=threading.Event()
        unblock=threading.Event()
        def convert(*args):
            entered.set()
            unblock.wait(3)
            return object()
        def terminate(*args,**kwargs):
            unblock.set()
        w.app.terminate_process_tree.side_effect=terminate
        try:
            with patch("screen_recorder.components.webcam_preview.Image.frombytes",side_effect=convert), patch("screen_recorder.components.webcam_preview.time.monotonic",side_effect=lambda:20 if entered.is_set() else 0):
                self.assertFalse(w.capture_loop_ffmpeg())
            self.assertTrue(entered.is_set())
            self.assertTrue(w.frame_queue.empty())
            self.assertIn("тайм-аут",w.status_queue.get_nowait())
        finally:
            unblock.set()
            if w.ffmpeg_reader: w.ffmpeg_reader.join(2)

    def test_failed_stdout_close_retains_owner(self):
        w,_=preview()
        p=w.app.start_managed_process.return_value
        p.stdout=Mock()
        p.stdout.read.return_value=b"x"
        p.stdout.close.side_effect=OSError("close failed")
        p.poll.return_value=1
        self.assertFalse(w.capture_loop_ffmpeg())
        self.assertTrue(w.has_pending_resources())
        self.assertIs(w.ffmpeg_process,p)
        self.assertIn("close failed",w.status_queue.get_nowait())

    def test_failed_stdout_close_after_reader_start_failure_retains_owner(self):
        w,_=preview()
        p=w.app.start_managed_process.return_value
        p.stdout=Mock()
        p.stdout.close.side_effect=OSError("close failed")
        p.poll.return_value=1
        with patch("screen_recorder.components.webcam_preview.threading.Thread.start",side_effect=RuntimeError("start")):
            self.assertFalse(w.capture_loop_ffmpeg())
        self.assertIs(w.ffmpeg_process,p)
        self.assertTrue(w.has_pending_resources())

    def test_late_stdout_close_success_clears_pending_owner(self):
        w,_=preview()
        p=w.app.start_managed_process.return_value
        p.stdout=Mock()
        p.stdout.read.return_value=b"x"
        p.poll.return_value=0
        entered=threading.Event()
        unblock=threading.Event()
        def close():
            entered.set()
            unblock.wait(3)
        p.stdout.close.side_effect=close
        try:
            with patch("screen_recorder.components.webcam_preview.time.monotonic",side_effect=lambda:20 if entered.is_set() else 0):
                self.assertFalse(w.capture_loop_ffmpeg())
            self.assertTrue(entered.is_set())
            self.assertTrue(w.has_pending_resources())
        finally:
            unblock.set()
            if w.ffmpeg_reader: w.ffmpeg_reader.join(2)
        self.assertFalse(w.has_pending_resources())

    def test_late_stdout_close_failure_remains_owned_even_after_exit(self):
        w,_=preview()
        p=w.app.start_managed_process.return_value
        p.stdout=Mock()
        p.stdout.read.return_value=b"x"
        p.poll.return_value=0
        entered=threading.Event()
        unblock=threading.Event()
        def close():
            entered.set()
            unblock.wait(3)
            raise OSError("late close")
        p.stdout.close.side_effect=close
        try:
            with patch("screen_recorder.components.webcam_preview.time.monotonic",side_effect=lambda:20 if entered.is_set() else 0):
                self.assertFalse(w.capture_loop_ffmpeg())
            self.assertTrue(w.has_pending_resources())
        finally:
            unblock.set()
            if w.ffmpeg_reader: w.ffmpeg_reader.join(2)
        self.assertTrue(w.has_pending_resources())
        self.assertIs(w.ffmpeg_stdout,p.stdout)
        w.app.log_exception.assert_called()

def overlay():
    a=object.__new__(A)
    a.root=Mock()
    a.app=Mock()
    a.app.annotation_overlay=a
    a.app.running=True
    a._destroyed=False
    a._rect_lock=threading.Lock()
    a.bubble_rect=(0,0,0,0)
    a.toolbar_rect=(0,0,0,0)
    a.overlay=a.input_blocker=a.toolbar=a.bubble=a.bubble_label=a.canvas=None
    a.pen_active=False
    a.mouse_is_down=False
    a.last_x=a.last_y=None
    a._esc_hotkey_handle=None
    a._topmost_job=a._rect_job=a._toolbar_hide_job=a._toolbar_layout_job=a._toolbar_settle_job=a._bubble_feedback_job=None
    a.toolbar_visible=False
    a.bubble_hidden_for_toolbar=False
    a.toolbar_pinned=a.bubble_hover=a.toolbar_hover=False
    a.update_record_controls=Mock()
    a.update_tool_controls=Mock()
    return a

class AnnotationEdges(unittest.TestCase):
    def test_empty_rect_does_not_block_origin(self):
        a=overlay()
        self.assertFalse(a.is_inside_controls_cached(0,0))

    def test_rect_excludes_right_bottom_edges(self):
        a=overlay()
        a.toolbar_rect=(-30,-20,10,20)
        self.assertTrue(a.is_inside_controls_cached(-30,-20))
        self.assertTrue(a.is_inside_controls_cached(9,19))
        self.assertFalse(a.is_inside_controls_cached(10,19))
        self.assertFalse(a.is_inside_controls_cached(9,20))

    def test_crossing_controls_does_not_draw_bridge(self):
        a=overlay()
        a.canvas=Mock()
        a.canvas.winfo_rootx.return_value=0
        a.canvas.winfo_rooty.return_value=0
        a.pen_active=True
        a.pen_color="yellow"
        a.pen_width=5
        a.toolbar_rect=(10,0,20,20)
        def event(x,y): return SimpleNamespace(x=x,y=y,x_root=x,y_root=y)
        a.start_draw_event(event(2,5))
        a.move_draw_event(event(12,5))
        a.move_draw_event(event(25,5))
        a.canvas.create_line.assert_not_called()
        a.move_draw_event(event(30,5))
        a.canvas.create_line.assert_called_once()
        self.assertEqual(a.canvas.create_line.call_args.args,(25,5,30,5))

    def test_destroy_cancels_settle_and_stale_periodic_callbacks(self):
        a=overlay()
        a._toolbar_settle_job="settle"
        a.bubble_rect=(1,1,20,20)
        a.toolbar_rect=(2,2,30,30)
        a.destroy()
        a.root.after_cancel.assert_any_call("settle")
        self.assertIsNone(a._toolbar_settle_job)
        a.root.after.reset_mock()
        a.update_control_rects()
        a.keep_controls_on_top()
        a.root.after.assert_not_called()
        self.assertEqual(a.bubble_rect,(0,0,0,0))
        self.assertEqual(a.toolbar_rect,(0,0,0,0))

    def test_stale_webcam_command_does_not_toggle_new_overlay(self):
        a=overlay()
        a.toggle_webcam_preview_from_toolbar()
        cb=a.root.after.call_args.args[1]
        a.destroy()
        a.app.annotation_overlay=object()
        cb()
        a.app.toggle_webcam_preview.assert_not_called()

    def test_recording_reset_hides_layer_even_when_clear_fails(self):
        a=overlay()
        a.pen_active=True
        a.input_blocker=Mock()
        a.overlay=Mock()
        a.clear=Mock(side_effect=RuntimeError("canvas failed"))
        a.show_bubble_only=Mock()
        a.reset_after_recording_stopped()
        self.assertFalse(a.pen_active)
        a.input_blocker.withdraw.assert_called_once()
        a.overlay.withdraw.assert_called_once()
        a.update_record_controls.assert_called_once()

    def test_hide_layer_attempts_both_when_first_withdraw_fails(self):
        a=overlay()
        a.input_blocker=Mock()
        a.overlay=Mock()
        a.input_blocker.withdraw.side_effect=RuntimeError("withdraw failed")
        with self.assertRaises(RuntimeError):
            a.hide_layer()
        a.overlay.withdraw.assert_called_once()

    def test_reentrant_destroy_does_not_schedule_new_topmost_job(self):
        a=overlay()
        a.update_record_controls.side_effect=a.destroy
        a.keep_controls_on_top()
        a.root.after.assert_not_called()

    def test_current_webcam_callback_still_runs(self):
        a=overlay()
        a.toggle_webcam_preview_from_toolbar()
        a.root.after.call_args.args[1]()
        a.app.toggle_webcam_preview.assert_called_once()

    def test_reset_logger_failure_does_not_skip_other_operations(self):
        a=overlay()
        a.input_blocker=Mock()
        a.overlay=Mock()
        a.clear=Mock(side_effect=RuntimeError("clear"))
        a.app.log_exception.side_effect=OSError("log")
        a.show_bubble_only=Mock()
        a.reset_after_recording_stopped()
        a.input_blocker.withdraw.assert_called_once()
        a.overlay.withdraw.assert_called_once()
        a.show_bubble_only.assert_called_once()
        a.update_record_controls.assert_called_once()

    def test_destroyed_toolbar_callbacks_do_not_recreate_ui(self):
        a=overlay()
        a.create_toolbar=Mock()
        a.destroy()
        a.root.reset_mock()
        a.show_toolbar()
        a.schedule_toolbar_hide()
        a.hide_toolbar_if_not_hovered()
        a.place_toolbar_near_bubble()
        a.settle_toolbar_layout()
        a.apply_toolbar_layout()
        a.create_toolbar.assert_not_called()
        a.root.after.assert_not_called()
        a.root.after_idle.assert_not_called()

if __name__=="__main__":
    unittest.main(verbosity=2)
