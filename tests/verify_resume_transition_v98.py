"""Resume transition completion fault injection; no live capture."""
import unittest
from unittest.mock import Mock
import verify_pause_handoff_v96 as pause

class ResumeTransition(unittest.TestCase):
    def setUp(self):
        pause.PauseHandoff.setUp(self)
        a=self.app
        a.is_paused=True
        a.segment_started_at=None
        a._auto_stop_after_id=88
        a.recording_watchdog_job=None
        a.process=None
        self.original=list(a.segments)
        a.annotation_overlay=Mock()
        self.start_calls=[]
        self.stop_states=[]
        a.start_new_segment=Mock(side_effect=self.start)
        a.stop_recording=Mock(side_effect=lambda:self.stop_states.append(
            (a.is_paused,a.is_pause_transitioning,list(a.segments),a.process)))
        self.new_process=object()

    def start(self):
        a=self.app
        self.start_calls.append((a.is_paused,a.is_pause_transitioning))
        a.segments.append("synthetic-resumed.mkv")
        a.segment_started_at=2.0
        a.process=self.new_process

    def invoke(self):
        try:
            self.app.resume_recording()
        except Exception as exc:
            self.fail("resume escaped: "+repr(exc))

    def fail_start(self):
        raise OSError("primary startup error")

    def active(self):
        a=self.app
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_paused or a.is_pause_transitioning)
        self.assertEqual(self.start_calls,[(True,True)])
        a.start_new_segment.assert_called_once()
        self.assertEqual(a.segments,self.original+["synthetic-resumed.mkv"])
        self.assertIs(a.process,self.new_process)

    def resumed(self):
        a=self.app
        self.active()
        self.assertEqual(a._auto_stop_after_id,88)
        a.schedule_recording_watchdog.assert_called_once()
        a.set_rec_state.assert_called_with("recording")
        a.stop_button.configure.assert_called_with(state="normal")
        self.showerror.assert_not_called()
        a.stop_recording.assert_not_called()

    def paused_failure(self):
        a=self.app
        self.assertTrue(a.is_recording and a.is_paused)
        self.assertFalse(a.is_pause_transitioning)
        self.assertEqual(a.segments,self.original)
        self.assertIsNone(a.process)
        self.assertIsNone(a.segment_started_at)
        a.start_new_segment.assert_called_once()
        a.schedule_recording_watchdog.assert_not_called()
        a.stop_recording.assert_not_called()
        self.assertEqual(a._auto_stop_after_id,88)
        self.assertEqual(a.set_pause_button.call_args.args[0],"normal")
        a.stop_button.configure.assert_called_with(state="normal")
        self.showerror.assert_called_once()
        self.assertIn("primary startup error",self.showerror.call_args.args[1])

    def stopped(self,success=True):
        a=self.app
        a.stop_recording.assert_called_once()
        self.assertFalse(a._stop_after_transition_requested)
        self.assertIsNone(a._pending_auto_stop_generation)
        self.assertFalse(a.is_pause_transitioning)
        self.assertEqual(self.stop_states,[(not success,False,
            self.original+["synthetic-resumed.mkv"] if success else self.original,
            self.new_process if success else None)])
        a.schedule_recording_watchdog.assert_not_called()
        self.showerror.assert_not_called()
        a.start_new_segment.assert_called_once()

    def test_deferred_stop_after_success(self):
        a=self.app
        def start():
            self.start()
            a._stop_after_transition_requested=True
        a.start_new_segment.side_effect=start
        self.invoke()
        self.stopped()

    def test_exit_intent_after_success(self):
        a=self.app
        def start():
            self.start()
            a._exit_after_finalize=True
        a.start_new_segment.side_effect=start
        self.invoke()
        self.stopped()
        self.assertTrue(a._exit_after_finalize)

    def test_stop_and_auto_stop_after_success_coalesce(self):
        a=self.app
        def start():
            self.start()
            a._stop_after_transition_requested=True
            a._pending_auto_stop_generation=1
            a._auto_stop_after_id=None
        a.start_new_segment.side_effect=start
        self.invoke()
        self.stopped()

    def test_stop_and_auto_stop_after_failure_coalesce(self):
        a=self.app
        def start():
            a._stop_after_transition_requested=True
            a._pending_auto_stop_generation=1
            a._auto_stop_after_id=None
            self.fail_start()
        a.start_new_segment.side_effect=start
        self.invoke()
        self.stopped(False)

    def test_exit_after_failure_without_retry_timer(self):
        a=self.app
        def start():
            a._exit_after_finalize=True
            self.fail_start()
        a.start_new_segment.side_effect=start
        self.invoke()
        self.stopped(False)
        self.assertTrue(a._exit_after_finalize)

    def test_requested_log_failure_does_not_skip_start(self):
        a=self.app
        a.diagnostic_log.side_effect=OSError("diagnostic")
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.resumed()

    def test_failed_start_logger_failure_preserves_primary_error(self):
        a=self.app
        a.start_new_segment.side_effect=self.fail_start
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.paused_failure()

    def test_failed_start_logger_failure_keeps_deferred_stop(self):
        a=self.app
        def start():
            a._stop_after_transition_requested=True
            self.fail_start()
        a.start_new_segment.side_effect=start
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.stopped(False)

    def test_diagnostic_reentry_cannot_start_second_segment(self):
        a=self.app
        def log(*args,**kwargs):
            a.diagnostic_log.side_effect=None
            a.resume_recording()
        a.diagnostic_log.side_effect=log
        self.invoke()
        self.resumed()

    def test_admission_feedback_failure_isolated(self):
        a=self.app
        def button(state,*args):
            if state=="disabled":
                raise OSError("button")
        a.set_pause_button.side_effect=button
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.resumed()
        a.stop_button.configure.assert_any_call(state="disabled")
        a.annotation_overlay.update_record_controls.assert_called_once()

    def test_success_watchdog_failure_still_restores_controls(self):
        self.app.schedule_recording_watchdog.side_effect=OSError("watchdog")
        self.app.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.resumed()

    def test_success_feedback_failure_isolated(self):
        a=self.app
        def button(state,*args):
            if state=="normal":
                raise OSError("button")
        a.set_pause_button.side_effect=button
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.resumed()
        a.status_var.set.assert_called()

    def test_failure_dialog_error_does_not_escape(self):
        a=self.app
        a.start_new_segment.side_effect=self.fail_start
        self.showerror.side_effect=OSError("dialog")
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.paused_failure()

    def test_failure_feedback_error_isolated(self):
        a=self.app
        def button(state,*args):
            if state=="normal":
                raise OSError("button")
        a.set_pause_button.side_effect=button
        a.start_new_segment.side_effect=self.fail_start
        self.invoke()
        self.paused_failure()

    def test_no_resume_after_shutdown(self):
        a=self.app
        a.running=False
        a._exiting=True
        self.invoke()
        a.start_new_segment.assert_not_called()
        self.assertTrue(a.is_paused)
        self.assertFalse(a.is_pause_transitioning)

    def test_stale_admission_does_not_start_new_session(self):
        a=self.app
        def status(*args):
            a.recording_session_id="replacement"
            a.is_pause_transitioning=False
        a.status_var.set.side_effect=status
        self.invoke()
        a.start_new_segment.assert_not_called()
        self.assertTrue(a.is_paused)
        self.assertFalse(a.is_pause_transitioning)

    def test_stale_completion_does_not_overwrite_new_session(self):
        a=self.app
        def start():
            a.recording_session_id="replacement"
            a.is_pause_transitioning=True
        a.start_new_segment.side_effect=start
        self.invoke()
        self.assertTrue(a.is_paused and a.is_pause_transitioning)
        a.schedule_recording_watchdog.assert_not_called()
        a.stop_recording.assert_not_called()
        a.set_rec_state.assert_not_called()

    def test_success_feedback_reentry_does_not_overwrite_finalizing_state(self):
        a=self.app
        def button(state,*args):
            if state=="normal":
                a.is_finalizing=True
        a.set_pause_button.side_effect=button
        self.invoke()
        self.active()
        self.assertTrue(a.is_finalizing)
        a.stop_button.configure.assert_called_once_with(state="disabled")
        a.set_rec_state.assert_not_called()

    def test_control_normal_resume(self):
        self.invoke()
        self.resumed()

    def test_control_failed_resume(self):
        self.app.start_new_segment.side_effect=self.fail_start
        self.invoke()
        self.paused_failure()

    def test_control_pending_auto_stop_success(self):
        a=self.app
        a._pending_auto_stop_generation=1
        a._auto_stop_after_id=None
        self.invoke()
        self.stopped()

    def test_control_deferred_stop_failure(self):
        a=self.app
        a._stop_after_transition_requested=True
        a.start_new_segment.side_effect=self.fail_start
        self.invoke()
        self.stopped(False)

if __name__=="__main__":
    unittest.main(verbosity=2)
