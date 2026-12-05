"""Annotation toolbar regressions; no actual recording or global hooks."""
import unittest
from unittest.mock import Mock
from verify_ui_edges_v75 import overlay

class RemainingAnnotationRepros(unittest.TestCase):
    def make_panel(self):
        a=overlay()
        a.app._exiting=False
        a.app.recording_session_id="session-1"
        a.app.is_paused=False
        a.app.is_recording=False
        a.app.is_starting=False
        a.app.is_finalizing=False
        a.app.is_pause_transitioning=False
        a.app.start_recording=Mock()
        a.app.stop_recording=Mock()
        a.app.toggle_pause=Mock()
        a.show_toolbar=Mock()
        a.update_control_rects_now=Mock()
        return a

    def test_failed_clear_still_terminates_current_stroke(self):
        a=self.make_panel()
        a.pen_active=a.mouse_is_down=True
        a.last_x,a.last_y=10,20
        a.canvas=Mock()
        a.canvas.delete.side_effect=RuntimeError("controlled delete failure")
        try:
            a.clear_drawings()
        except RuntimeError:
            pass
        self.assertFalse(a.mouse_is_down)
        self.assertIsNone(a.last_x)
        self.assertIsNone(a.last_y)

    def test_stop_request_hides_blocker_before_deferred_stop(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.pen_active=a.mouse_is_down=True
        a.overlay=Mock()
        a.input_blocker=Mock()
        a.stop_recording_from_toolbar()
        self.assertFalse(a.pen_active)
        a.input_blocker.withdraw.assert_called()
        a.app.stop_recording.assert_not_called()

    def test_failed_stop_scheduler_does_not_leave_interception(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.pen_active=True
        a.input_blocker=Mock()
        a.overlay=Mock()
        a.root.after.side_effect=RuntimeError("controlled scheduler failure")
        try:
            a.stop_recording_from_toolbar()
        except RuntimeError:
            pass
        self.assertFalse(a.pen_active)
        a.input_blocker.withdraw.assert_called()

    def test_start_callback_drops_replaced_owner(self):
        a=self.make_panel()
        a.toggle_recording_from_toolbar()
        callback=a.root.after.call_args.args[1]
        a._destroyed=True
        a.app.annotation_overlay=object()
        callback()
        a.app.start_recording.assert_not_called()

    def test_pause_callback_drops_replaced_owner(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.toggle_recording_pause_from_toolbar()
        callback=a.root.after.call_args.args[1]
        a._destroyed=True
        a.app.annotation_overlay=object()
        callback()
        a.app.toggle_pause.assert_not_called()

    def test_stale_autohide_callback_keeps_new_job(self):
        a=self.make_panel()
        a.hide_toolbar=Mock()
        a.root.after.side_effect=["job1","job2"]
        a.schedule_toolbar_hide()
        stale=a.root.after.call_args.args[1]
        a.root.after_cancel.side_effect=RuntimeError("controlled cancel failure")
        a.schedule_toolbar_hide()
        self.assertEqual(a._toolbar_hide_job,"job2")
        stale()
        self.assertEqual(a._toolbar_hide_job,"job2")
        a.hide_toolbar.assert_not_called()

class ToolbarActionEdges(unittest.TestCase):
    make_panel = RemainingAnnotationRepros.make_panel

    def test_start_delivered_once_and_duplicate_click_coalesced(self):
        a=self.make_panel()
        a.toggle_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        a.toggle_recording_from_toolbar()
        a.root.after.assert_called_once()
        a.app.start_recording.assert_not_called()
        cb()
        cb()
        a.app.start_recording.assert_called_once()
        self.assertIsNone(a._toolbar_record_action)

    def test_start_dropped_if_other_session_started(self):
        a=self.make_panel()
        a.toggle_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        a.app.recording_session_id="session-2"
        cb()
        a.app.start_recording.assert_not_called()

    def test_current_pause_and_resume_each_delivered_once(self):
        a=self.make_panel()
        a.app.is_recording=True
        for paused in (False,True):
            a.app.is_paused=paused
            a.app.toggle_pause.reset_mock()
            a.toggle_recording_pause_from_toolbar()
            cb=a.root.after.call_args.args[1]
            cb()
            cb()
            a.app.toggle_pause.assert_called_once()

    def test_pause_drops_changed_state_or_session(self):
        for field,value in (("is_paused",True),("recording_session_id","session-2"),
                            ("is_pause_transitioning",True),("is_finalizing",True),
                            ("is_recording",False),("is_starting",True)):
            with self.subTest(field=field):
                a=self.make_panel()
                a.app.is_recording=True
                a.toggle_recording_pause_from_toolbar()
                cb=a.root.after.call_args.args[1]
                setattr(a.app,field,value)
                cb()
                a.app.toggle_pause.assert_not_called()

    def test_shutdown_rejects_queue_and_delivery(self):
        a=self.make_panel()
        a.toggle_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        a.app._exiting=True
        cb()
        a.root.after.reset_mock()
        a.toggle_recording_from_toolbar()
        a.root.after.assert_not_called()
        a.app.start_recording.assert_not_called()

    def test_stop_supersedes_pause_even_if_cancel_fails(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.toggle_recording_pause_from_toolbar()
        pause=a.root.after.call_args.args[1]
        a.root.after_cancel.side_effect=OSError("cannot cancel")
        a.stop_recording_from_toolbar()
        stop=a.root.after.call_args.args[1]
        pause()
        self.assertEqual(a._toolbar_record_action[0],"stop")
        a.toggle_recording_pause_from_toolbar()
        stop()
        stop()
        a.app.toggle_pause.assert_not_called()
        a.app.stop_recording.assert_called_once()

    def test_old_stop_cannot_stop_next_session(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.stop_recording_from_toolbar()
        old=a.root.after.call_args.args[1]
        a.app.recording_session_id="session-2"
        a.stop_recording_from_toolbar()
        current=a.root.after.call_args.args[1]
        old()
        a.app.stop_recording.assert_not_called()
        self.assertEqual(a._toolbar_record_action[1],"session-2")
        current()
        a.app.stop_recording.assert_called_once()

    def test_stop_while_pause_transition_still_delivered(self):
        a=self.make_panel()
        a.app.is_recording=a.app.is_pause_transitioning=True
        a.stop_recording_from_toolbar()
        a.root.after.call_args.args[1]()
        a.app.stop_recording.assert_called_once()

    def test_stop_scheduler_failure_retry_and_status_failure(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.pen_active=True
        a.input_blocker=Mock()
        a.root.after.side_effect=OSError("scheduler")
        a.app.log_exception.side_effect=OSError("logger")
        a.app.status_var.set.side_effect=OSError("status")
        a.stop_recording_from_toolbar()
        self.assertIsNone(a._toolbar_record_action)
        self.assertFalse(a.pen_active)
        a.input_blocker.withdraw.assert_called_once()
        a.update_record_controls.assert_called()
        a.root.after.side_effect=None
        a.stop_recording_from_toolbar()
        a.root.after.call_args.args[1]()
        a.app.stop_recording.assert_called_once()

    def test_failed_action_not_replayed_and_retry_allowed(self):
        a=self.make_panel()
        a.app.start_recording.side_effect=RuntimeError("start")
        a.toggle_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        cb()
        cb()
        self.assertIsNone(a._toolbar_record_action)
        a.app.start_recording.assert_called_once()
        a.app.log_exception.assert_called()
        a.app.start_recording.side_effect=None
        a.toggle_recording_from_toolbar()
        a.root.after.call_args.args[1]()
        self.assertEqual(a.app.start_recording.call_count,2)

    def test_stop_cancels_layer_show_and_prevents_pending_reactivation(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.pen_active=True
        a.input_blocker=Mock()
        a.overlay=Mock()
        a._layer_show_pending=True
        a._layer_show_job="layer"
        a._pen_generation=15
        a.stop_recording_from_toolbar()
        a.root.after_cancel.assert_any_call("layer")
        self.assertFalse(a._layer_show_pending)
        self.assertEqual(a._pen_generation,16)
        a.create_overlay=Mock()
        a.toggle_pencil()
        self.assertFalse(a.pen_active)
        a.create_overlay.assert_not_called()

    def test_failed_withdraw_destroy_does_not_skip_stop(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.pen_active=True
        a.input_blocker=Mock()
        a.input_blocker.withdraw.side_effect=OSError("withdraw")
        a.input_blocker.destroy.side_effect=OSError("destroy")
        a.input_blocker.winfo_exists.return_value=True
        a.overlay=Mock()
        a.stop_recording_from_toolbar()
        self.assertIsNotNone(a.input_blocker)
        self.assertFalse(a.pen_active)
        a.overlay.withdraw.assert_called_once()
        a.root.after.call_args.args[1]()
        a.app.stop_recording.assert_called_once()

    def test_destroy_cancels_pending_action_and_stale_delivery(self):
        a=self.make_panel()
        a.toggle_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        job=a._toolbar_record_job
        a.root.after_cancel.side_effect=OSError("cancel")
        a.destroy()
        a.root.after_cancel.assert_any_call(job)
        cb()
        a.app.start_recording.assert_not_called()
        self.assertIsNone(a._toolbar_record_action)

    def test_pause_does_not_restore_destroyed_panel_after_app_action(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.app.toggle_pause.side_effect=lambda:setattr(a,"_destroyed",True)
        a.toggle_recording_pause_from_toolbar()
        a.root.after.call_args.args[1]()
        a.show_toolbar.assert_not_called()

    def test_current_autohide_delivered_once_and_hover_cancels(self):
        a=self.make_panel()
        a.hide_toolbar=Mock()
        a.schedule_toolbar_hide()
        cb=a.root.after.call_args.args[1]
        cb()
        cb()
        a.hide_toolbar.assert_called_once()
        self.assertIsNone(a._toolbar_hide_job)
        a.hide_toolbar.reset_mock()
        a.schedule_toolbar_hide()
        old=a.root.after.call_args.args[1]
        a.root.after_cancel.side_effect=OSError("cancel")
        a.on_toolbar_enter()
        a.on_toolbar_leave()
        new=a.root.after.call_args.args[1]
        old()
        a.hide_toolbar.assert_not_called()
        new()
        a.hide_toolbar.assert_called_once()

    def test_autohide_scheduler_failure_then_retry(self):
        a=self.make_panel()
        a.hide_toolbar=Mock()
        a.schedule_toolbar_hide()
        stale=a.root.after.call_args.args[1]
        a.root.after.side_effect=OSError("after")
        a.schedule_toolbar_hide()
        stale()
        self.assertIsNone(a._toolbar_hide_job)
        a.hide_toolbar.assert_not_called()
        a.root.after.side_effect=None
        a.schedule_toolbar_hide()
        a.root.after.call_args.args[1]()
        a.hide_toolbar.assert_called_once()

    def test_clear_failure_with_bad_diagnostics_still_ends_stroke(self):
        a=self.make_panel()
        a.pen_active=a.mouse_is_down=True
        a.last_x,a.last_y=1,2
        a.clear=Mock(side_effect=RuntimeError("delete"))
        a.app.log_exception.side_effect=OSError("log")
        a.app.status_var.set.side_effect=OSError("status")
        a.clear_drawings()
        self.assertTrue(a.pen_active)
        self.assertFalse(a.mouse_is_down)
        self.assertIsNone(a.last_x)

    def test_reentrant_start_cannot_queue_duplicate(self):
        a=self.make_panel()
        a.app.start_recording.side_effect=a.toggle_recording_from_toolbar
        a.toggle_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        cb()
        a.root.after.assert_called_once()
        a.app.start_recording.assert_called_once()
        self.assertIsNone(a._toolbar_record_running)

    def test_stale_stop_drops_replaced_owner_even_without_destroy(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.stop_recording_from_toolbar()
        cb=a.root.after.call_args.args[1]
        a.app.annotation_overlay=object()
        cb()
        a.app.stop_recording.assert_not_called()

    def test_autohide_drops_replaced_owner(self):
        a=self.make_panel()
        a.hide_toolbar=Mock()
        a.schedule_toolbar_hide()
        cb=a.root.after.call_args.args[1]
        a.app.annotation_overlay=object()
        cb()
        a.hide_toolbar.assert_not_called()

    def test_stop_state_change_before_schedule_restores_controls(self):
        a=self.make_panel()
        a.app.is_recording=True
        a.update_control_rects_now.side_effect=lambda:setattr(a.app,"recording_session_id","session-2")
        a.stop_recording_from_toolbar()
        a.root.after.assert_not_called()
        a.update_record_controls.assert_called()
        self.assertIsNone(a._toolbar_record_action)

    def test_stress_stale_action_and_hide_callbacks(self):
        a=self.make_panel()
        a.hide_toolbar=Mock()
        a.root.after_cancel.side_effect=OSError("cancel")
        for i in range(500):
            a.app.recording_session_id=f"old-{i}"
            a.toggle_recording_from_toolbar()
            old_action=a.root.after.call_args.args[1]
            a.schedule_toolbar_hide()
            old_hide=a.root.after.call_args.args[1]
            a.app.recording_session_id=f"new-{i}"
            a.toggle_recording_from_toolbar()
            new_action=a.root.after.call_args.args[1]
            a.schedule_toolbar_hide()
            new_hide=a.root.after.call_args.args[1]
            old_action()
            old_hide()
            new_action()
            new_hide()
            new_action()
            new_hide()
            self.assertIsNone(a._toolbar_record_action)
            self.assertIsNone(a._toolbar_hide_job)
        self.assertEqual(a.app.start_recording.call_count,500)
        self.assertEqual(a.hide_toolbar.call_count,500)

class RealTkStop(unittest.TestCase):
    def test_actual_offscreen_layers_hide_before_mock_stop_delivery(self):
        import tkinter as tk
        from screen_recorder.components.annotation_overlay import AnnotationOverlay
        root=tk.Tk()
        root.withdraw()
        a=None
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        try:
            app=Mock()
            app.root=root
            app._exiting=False
            app.running=True
            app.is_recording=True
            app.is_starting=app.is_finalizing=app.is_paused=app.is_pause_transitioning=False
            app.recording_session_id="tk-fixture"
            app.get_virtual_screen_rect.return_value=(10000,10000,120,80)
            a=AnnotationOverlay(app,initialize=False)
            app.annotation_overlay=a
            a.install_escape_shortcut=Mock()
            a.make_window_not_recorded=Mock(return_value=True)
            a.toggle_pencil()
            root.after(550,root.quit)
            root.mainloop()
            self.assertTrue(a.pen_active,app.log_exception.call_args_list)
            self.assertFalse(a._layer_show_pending)
            self.assertNotEqual(a.input_blocker.state(),"withdrawn")
            a.stop_recording_from_toolbar()
            self.assertEqual(a.input_blocker.state(),"withdrawn")
            self.assertEqual(a.overlay.state(),"withdrawn")
            self.assertFalse(a.pen_active)
            app.stop_recording.assert_not_called()
            root.after(50,root.quit)
            root.mainloop()
            app.stop_recording.assert_called_once()
            self.assertEqual(errors,[])
        finally:
            if a is not None: a.destroy()
            root.destroy()

if __name__=="__main__":
    unittest.main(verbosity=2)
