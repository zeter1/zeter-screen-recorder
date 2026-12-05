"""v85 lifecycle RED; countdown fake Tk widgets and controlled clock only."""
import unittest
from unittest.mock import Mock,patch
import verify_save_safety as baseline
import screen_recorder.mixins.instant_buffer as instant

class TimerRepros(unittest.TestCase):
    def owner(self):
        a=baseline.AutoStopSafety().app()
        a.is_pause_transitioning=False
        a.running=True
        a._exiting=False
        a.log_exception=Mock()
        a.status_var=Mock()
        a.stop_recording=Mock()
        a.root=Mock()
        a.auto_stop_minutes_var=Mock()
        a.auto_stop_minutes_var.get.return_value="1"
        return a

    def test_same_generation_callback_delivered_once(self):
        a=self.owner()
        a._auto_stop_trigger(3)
        a._auto_stop_trigger(3)
        a.stop_recording.assert_called_once()

    def test_callback_after_exit_does_not_stop(self):
        a=self.owner()
        a._exiting=True
        a._auto_stop_trigger(3)
        a.stop_recording.assert_not_called()

    def test_callback_after_running_false_does_not_stop(self):
        a=self.owner()
        a.running=False
        a._auto_stop_trigger(3)
        a.stop_recording.assert_not_called()

    def test_pending_delivery_then_duplicate_does_not_stop_twice(self):
        a=self.owner()
        a.is_pause_transitioning=True
        a._auto_stop_trigger(3)
        self.assertEqual(a._pending_auto_stop_generation,3)
        a.stop_recording.assert_not_called()
        a.is_pause_transitioning=False
        self.assertTrue(a.finish_pending_auto_stop())
        a._auto_stop_trigger(3)
        self.assertFalse(a.finish_pending_auto_stop())
        a.stop_recording.assert_called_once()

    def test_callback_rechecks_generation_after_status_trace(self):
        a=self.owner()
        a.status_var.set.side_effect=lambda *args:a.cancel_auto_stop()
        a._auto_stop_trigger(3)
        a.stop_recording.assert_not_called()

    def test_pending_after_running_false_dropped(self):
        a=self.owner()
        a.is_pause_transitioning=True
        a._auto_stop_trigger(3)
        a.is_pause_transitioning=False
        a.running=False
        self.assertFalse(a.finish_pending_auto_stop())
        a.stop_recording.assert_not_called()

    def test_failed_scheduler_does_not_leave_deliverable_callback(self):
        a=self.owner()
        captured=[]
        def fail(delay,callback):
            captured.append(callback)
            raise RuntimeError("after failed")
        a.root.after.side_effect=fail
        a.schedule_auto_stop()
        self.assertIsNone(a._auto_stop_after_id)
        self.assertEqual(len(captured),1)
        captured[0]()
        a.stop_recording.assert_not_called()

    def test_schedule_failure_is_observable(self):
        a=self.owner()
        a.root.after.side_effect=RuntimeError("after failed")
        a.schedule_auto_stop()
        self.assertIsNone(a._auto_stop_after_id)
        a.log_exception.assert_called()

    def test_cancel_failure_is_observable_and_invalidates_callback(self):
        a=self.owner()
        a.root.after_cancel.side_effect=RuntimeError("cancel failed")
        a.cancel_auto_stop()
        self.assertIsNone(a._auto_stop_after_id)
        a._auto_stop_trigger(3)
        a.stop_recording.assert_not_called()
        a.log_exception.assert_called()

    def test_control_stale_timer_keeps_new_owner(self):
        a=self.owner()
        a._auto_stop_generation=4
        a._auto_stop_after_id="new timer"
        a._auto_stop_trigger(3)
        self.assertEqual(a._auto_stop_after_id,"new timer")
        a.stop_recording.assert_not_called()

class CountdownRepros(unittest.TestCase):
    def owner(self):
        a=TimerRepros.owner(self)
        a.countdown_enabled_var=Mock()
        a.countdown_enabled_var.get.return_value=True
        a.cancel_start_requested=False
        return a

    def clock(self):
        value=[0.0]
        def now():
            value[0]+=0.4
            return value[0]
        return now

    def run_countdown(self,a,top,label,seconds=3):
        with patch.object(instant.tk,"Toplevel",return_value=top) as create,patch.object(instant.tk,"Label",return_value=label),patch.object(instant.time,"perf_counter",side_effect=self.clock()),patch.object(instant.time,"sleep"):
            a.run_start_countdown(seconds)
        return create

    def widgets(self):
        top=Mock()
        top.winfo_screenwidth.return_value=1920
        top.winfo_screenheight.return_value=1080
        top.winfo_width.return_value=100
        top.winfo_height.return_value=80
        return top,Mock()

    def test_creation_setup_failure_destroys_owned_window(self):
        a=self.owner(); top,label=self.widgets()
        top.geometry.side_effect=RuntimeError("geometry")
        self.run_countdown(a,top,label)
        top.destroy.assert_called_once()

    def test_label_failure_destroys_window_even_if_logger_broken(self):
        a=self.owner(); top,label=self.widgets()
        label.config.side_effect=RuntimeError("config")
        a.log_exception.side_effect=OSError("logger")
        try:self.run_countdown(a,top,label)
        except OSError:pass
        top.destroy.assert_called_once()

    def test_update_failure_ends_countdown_instead_of_next_number(self):
        a=self.owner(); top,label=self.widgets()
        top.update.side_effect=RuntimeError("destroyed")
        self.run_countdown(a,top,label)
        top.destroy.assert_called_once()
        top.update.assert_called_once()
        label.config.assert_called_once_with(text="3")

    def test_already_cancelled_never_creates_countdown_window(self):
        a=self.owner(); top,label=self.widgets()
        a.cancel_start_requested=True
        create=self.run_countdown(a,top,label)
        create.assert_not_called()

    def test_cancelled_by_update_never_configures_next_number(self):
        a=self.owner(); top,label=self.widgets()
        top.update.side_effect=lambda: setattr(a,"cancel_start_requested",True)
        self.run_countdown(a,top,label)
        label.config.assert_called_once_with(text="3")
        top.destroy.assert_called_once()

    def test_destroy_failure_does_not_escape_via_logger(self):
        a=self.owner(); top,label=self.widgets()
        top.destroy.side_effect=RuntimeError("destroy")
        a.log_exception.side_effect=OSError("logger")
        try:self.run_countdown(a,top,label,seconds=1)
        except OSError:self.fail("secondary log failure escaped")
        top.destroy.assert_called_once()

    def test_control_disabled_countdown_no_window(self):
        a=self.owner(); top,label=self.widgets()
        a.countdown_enabled_var.get.return_value=False
        create=self.run_countdown(a,top,label)
        create.assert_not_called()

class AdditionalTimerRepros(unittest.TestCase):
    def owner(self):
        return TimerRepros.owner(self)

    def test_schedule_after_shutdown_does_not_register_callback(self):
        a=self.owner()
        a._exiting=True
        a.schedule_auto_stop()
        a.root.after.assert_not_called()
        self.assertIsNone(a._auto_stop_after_id)

    def test_scheduler_reentrant_cancel_does_not_restore_stale_id(self):
        a=self.owner()
        def reenter(delay,callback):
            a.cancel_auto_stop()
            return "stale"
        a.root.after.side_effect=reenter
        a.schedule_auto_stop()
        self.assertIsNone(a._auto_stop_after_id)
        a.root.after_cancel.assert_any_call("stale")

    def test_status_trace_enters_transition_defers_stop(self):
        a=self.owner()
        a.status_var.set.side_effect=lambda *args:setattr(a,"is_pause_transitioning",True)
        a._auto_stop_trigger(3)
        a.stop_recording.assert_not_called()
        self.assertEqual(a._pending_auto_stop_generation,3)
        a.status_var.set.side_effect=None
        a.is_pause_transitioning=False
        self.assertTrue(a.finish_pending_auto_stop())
        a.stop_recording.assert_called_once()

    def test_cancel_during_countdown_layout_skips_first_update(self):
        helper=CountdownRepros()
        a=helper.owner(); top,label=helper.widgets()
        top.update_idletasks.side_effect=lambda:setattr(a,"cancel_start_requested",True)
        helper.run_countdown(a,top,label)
        top.destroy.assert_called_once()
        top.update.assert_not_called()
        label.config.assert_not_called()

class TimerControls(unittest.TestCase):
    def owner(self):
        return TimerRepros.owner(self)

    def test_schedule_comma_minutes_preserves_delay_and_delivers_once(self):
        a=self.owner()
        a.auto_stop_minutes_var.get.return_value="1,5"
        a.root.after.return_value="new timer"
        a.schedule_auto_stop()
        a.root.after_cancel.assert_called_once_with("timer")
        self.assertEqual(a.root.after.call_args.args[0],90000)
        self.assertEqual(a._auto_stop_after_id,"new timer")
        callback=a.root.after.call_args.args[1]
        callback()
        callback()
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._auto_stop_after_id)

    def test_invalid_or_disabled_duration_does_not_schedule(self):
        for value in ("0","-1","bad","nan","inf",""):
            with self.subTest(value=value):
                a=self.owner()
                a.auto_stop_minutes_var.get.return_value=value
                a.schedule_auto_stop()
                self.assertIsNone(a._auto_stop_after_id)
                a.root.after.assert_not_called()

    def test_cancel_and_logger_failure_drop_old_callback(self):
        a=self.owner()
        a.root.after_cancel.side_effect=RuntimeError("cancel")
        a.log_exception.side_effect=OSError("logger")
        a.cancel_auto_stop()
        a._auto_stop_trigger(3)
        self.assertIsNone(a._auto_stop_after_id)
        a.stop_recording.assert_not_called()

    def test_status_and_logger_failure_still_delivers_stop(self):
        a=self.owner()
        a.status_var.set.side_effect=RuntimeError("status")
        a.log_exception.side_effect=OSError("logger")
        a._auto_stop_trigger(3)
        a._auto_stop_trigger(3)
        a.stop_recording.assert_called_once()

    def test_inactive_or_finalizing_drops_callback(self):
        for field,value in (("is_recording",False),("is_finalizing",True),("_process_shutdown_started",True)):
            a=self.owner()
            setattr(a,field,value)
            a._auto_stop_trigger(3)
            a.stop_recording.assert_not_called()
            self.assertIsNone(a._auto_stop_after_id)

    def test_pending_preserved_while_transition_active_then_consumed(self):
        a=self.owner()
        a.is_pause_transitioning=True
        a._auto_stop_trigger(3)
        a._auto_stop_trigger(3)
        for i in range(10):
            self.assertFalse(a.finish_pending_auto_stop())
            self.assertEqual(a._pending_auto_stop_generation,3)
        a.is_pause_transitioning=False
        self.assertTrue(a.finish_pending_auto_stop())
        self.assertFalse(a.finish_pending_auto_stop())
        a.stop_recording.assert_called_once()

    def test_pending_cancel_does_not_affect_new_generation(self):
        a=self.owner()
        a.is_pause_transitioning=True
        a._auto_stop_trigger(3)
        a.cancel_auto_stop()
        a.root.after.return_value="new timer"
        a.schedule_auto_stop()
        a.is_pause_transitioning=False
        self.assertFalse(a.finish_pending_auto_stop())
        a._auto_stop_trigger(3)
        self.assertEqual(a._auto_stop_after_id,"new timer")
        a.root.after.call_args.args[1]()
        a.stop_recording.assert_called_once()

    def test_stop_failure_not_retried_by_duplicate_callback(self):
        a=self.owner()
        error=OSError("stop failed")
        a.stop_recording.side_effect=error
        with self.assertRaises(OSError) as ctx:
            a._auto_stop_trigger(3)
        self.assertIs(ctx.exception,error)
        a._auto_stop_trigger(3)
        a.stop_recording.assert_called_once()

    def test_countdown_normal_sequence_and_optional_alpha_failure(self):
        helper=CountdownRepros()
        a=helper.owner();top,label=helper.widgets()
        def attributes(name,value):
            if name=="-alpha":raise RuntimeError("alpha unsupported")
        top.attributes.side_effect=attributes
        helper.run_countdown(a,top,label)
        self.assertEqual([c.kwargs["text"] for c in label.config.call_args_list],["3","2","1"])
        top.destroy.assert_called_once()
        a.log_exception.assert_called()

    def test_countdown_shutdown_cancels_start_without_creating_window(self):
        helper=CountdownRepros()
        a=helper.owner();top,label=helper.widgets()
        a.running=False
        create=helper.run_countdown(a,top,label)
        create.assert_not_called()
        self.assertTrue(a.cancel_start_requested)

    def test_countdown_failed_destroy_attempts_hide(self):
        helper=CountdownRepros()
        a=helper.owner();top,label=helper.widgets()
        top.destroy.side_effect=RuntimeError("destroy")
        top.withdraw.side_effect=RuntimeError("withdraw")
        a.log_exception.side_effect=OSError("logger")
        helper.run_countdown(a,top,label,seconds=1)
        top.destroy.assert_called_once()
        top.withdraw.assert_called_once()

    def test_real_hidden_tk_timer_delivery_and_cancel(self):
        import tkinter as tk
        root=tk.Tk()
        root.withdraw()
        a=self.owner()
        a.root=root
        a._auto_stop_after_id=None
        a.auto_stop_minutes_var=tk.StringVar(root,value="0.000001")
        a.status_var=tk.StringVar(root,value="")
        try:
            a.schedule_auto_stop()
            first=a._auto_stop_after_id
            self.assertIsNotNone(first)
            a.cancel_auto_stop()
            root.update()
            a.stop_recording.assert_not_called()
            a.schedule_auto_stop()
            root.update()
            root.update()
            a.stop_recording.assert_called_once()
            self.assertIsNone(a._auto_stop_after_id)
        finally:
            a.cancel_auto_stop()
            root.destroy()

    def test_real_hidden_tk_status_trace_cancels_delivery(self):
        import tkinter as tk
        root=tk.Tk()
        root.withdraw()
        a=self.owner()
        a.root=root
        a._auto_stop_after_id=None
        a.auto_stop_minutes_var=tk.StringVar(root,value="0.000001")
        a.status_var=tk.StringVar(root,value="")
        trace=a.status_var.trace_add("write",lambda *args:a.cancel_auto_stop())
        try:
            a.schedule_auto_stop()
            root.update()
            a.stop_recording.assert_not_called()
            self.assertIsNone(a._auto_stop_after_id)
        finally:
            a.status_var.trace_remove("write",trace)
            a.cancel_auto_stop()
            root.destroy()

    def test_real_hidden_countdown_window_destroyed_after_layout_cancel(self):
        import tkinter as tk
        root=tk.Tk()
        root.withdraw()
        top=tk.Toplevel(root)
        top.withdraw()
        helper=CountdownRepros()
        a=helper.owner()
        a.root=root
        a.countdown_enabled_var=tk.BooleanVar(root,value=True)
        root.after_idle(lambda:setattr(a,"cancel_start_requested",True))
        try:
            with patch.object(instant.tk,"Toplevel",return_value=top),patch.object(instant.time,"perf_counter",side_effect=helper.clock()),patch.object(instant.time,"sleep"):
                a.run_start_countdown()
            self.assertTrue(a.cancel_start_requested)
            self.assertFalse(top.winfo_exists())
            self.assertTrue(root.winfo_exists())
        finally:
            root.destroy()

    def test_real_hidden_countdown_window_destroyed_on_normal_completion(self):
        import tkinter as tk
        root=tk.Tk()
        root.withdraw()
        top=tk.Toplevel(root)
        top.withdraw()
        helper=CountdownRepros()
        a=helper.owner()
        a.root=root
        a.countdown_enabled_var=tk.BooleanVar(root,value=True)
        try:
            with patch.object(instant.tk,"Toplevel",return_value=top),patch.object(instant.time,"perf_counter",side_effect=helper.clock()),patch.object(instant.time,"sleep"):
                a.run_start_countdown(seconds=1)
            self.assertFalse(a.cancel_start_requested)
            self.assertFalse(top.winfo_exists())
            self.assertTrue(root.winfo_exists())
        finally:
            root.destroy()

if __name__=="__main__":
    unittest.main(verbosity=2)
