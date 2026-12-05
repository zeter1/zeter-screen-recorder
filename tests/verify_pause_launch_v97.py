"""Pause launch transaction fault injection; synthetic segment operations only."""
import threading
import unittest
from unittest.mock import Mock, patch
import verify_pause_handoff_v96 as pause
import verify_stop_launch_v95 as launch

THREAD_PATH=launch.THREAD_PATH

class PauseLaunch(unittest.TestCase):
    def setUp(self):
        pause.PauseHandoff.setUp(self)
        a=self.app
        a.pause_transition_thread=None
        a._pause_delivery=None
        a.recording_watchdog_job=42
        a._auto_stop_after_id=88
        a.process=object()
        self.process=a.process
        self.segments=list(a.segments)
        self.threads=[]
        self.attempts=[]
        self.late=[]
        a.annotation_overlay=Mock()
        self.worker_threads=[]
        a.stop_current_segment.side_effect=lambda:self.worker_threads.append(threading.get_ident())

    def invoke(self,modes):
        try:
            with patch(THREAD_PATH,side_effect=launch.StopLaunch.factory(self,modes)):
                self.app.pause_recording()
        except Exception as exc:
            self.fail("pause request escaped: "+repr(exc))
        for t in self.threads:
            t.join(5)
            self.assertFalse(t.is_alive())

    def pump(self):
        pause.PauseHandoff.pump(self)

    def succeeded(self):
        a=self.app
        self.assertTrue(a.is_pause_transitioning)
        self.assertFalse(a.is_paused)
        self.assertEqual(self.finished,[])
        a.stop_current_segment.assert_called_once()
        self.assertEqual(len(self.worker_threads),1)
        self.assertNotEqual(self.worker_threads[0],self.gui)
        self.pump()
        pause.PauseHandoff.succeeded(self)
        self.assertIsNone(a._pause_delivery)
        a.cancel_recording_watchdog.assert_called_once()
        self.assertEqual(a.root.worker_attempts,[])

    def retryable(self):
        a=self.app
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_paused or a.is_pause_transitioning or a.is_finalizing)
        self.assertIs(a.process,self.process)
        self.assertEqual(a.segments,self.segments)
        self.assertEqual(a.segment_started_at,1.0)
        self.assertIsNone(a.pause_transition_thread)
        self.assertIsNone(a._pause_delivery)
        a.stop_current_segment.assert_not_called()
        a.commit_current_segment_duration.assert_not_called()
        a.cancel_recording_watchdog.assert_not_called()
        self.assertEqual(a.recording_watchdog_job,42)
        self.assertEqual(a._auto_stop_after_id,88)
        a.set_rec_state.assert_called_with("recording")
        a.set_pause_button.assert_called()
        self.assertEqual(a.set_pause_button.call_args.args[0],"normal")
        a.stop_button.configure.assert_called_with(state="normal")
        self.assertEqual(self.finished,[])
        self.showerror.assert_not_called()

    def test_constructor_transient(self):
        self.invoke(["constructor","normal"])
        self.assertEqual(self.attempts,["constructor","normal"])
        self.succeeded()

    def test_start_transient(self):
        self.invoke(["reject","normal"])
        self.assertEqual(self.attempts,["reject","normal"])
        self.succeeded()

    def test_exception_after_entry_never_retries(self):
        self.invoke(["entered","normal"])
        self.assertEqual(self.attempts,["entered"])
        self.succeeded()

    def test_revoked_late_attempt_cannot_close_segment(self):
        self.invoke(["late","normal"])
        self.assertEqual(self.attempts,["late","normal"])
        self.late[0]()
        self.succeeded()

    def test_permanent_constructor_failure(self):
        self.invoke(["constructor"])
        self.assertEqual(self.attempts,["constructor","constructor"])
        self.retryable()

    def test_permanent_start_failure(self):
        self.invoke(["reject"])
        self.assertEqual(self.attempts,["reject","reject"])
        self.retryable()

    def test_late_targets_after_total_failure_are_inert(self):
        self.invoke(["late"])
        self.assertEqual(len(self.late),2)
        for cb in self.late:cb()
        self.retryable()

    def test_manual_retry_after_total_failure(self):
        self.invoke(["reject"])
        self.retryable()
        self.invoke(["normal"])
        self.succeeded()

    def test_requested_log_failure_does_not_skip_pause(self):
        self.app.diagnostic_log.side_effect=OSError("log")
        self.app.log_exception.side_effect=OSError("logger")
        self.invoke(["normal"])
        self.succeeded()

    def test_feedback_failure_does_not_skip_other_feedback(self):
        a=self.app
        a.set_pause_button.side_effect=OSError("widget")
        a.log_exception.side_effect=OSError("logger")
        self.invoke(["normal"])
        a.stop_button.configure.assert_called_with(state="disabled")
        a.set_rec_state.assert_called_with("saving")
        self.succeeded()

    def test_cancel_failure_does_not_skip_worker(self):
        self.app.cancel_recording_watchdog.side_effect=OSError("cancel")
        self.invoke(["normal"])
        self.succeeded()

    def test_restore_state_trace_cannot_reenter_pause(self):
        a=self.app
        observed=[]
        def state(value):
            if value=="recording":
                observed.append(a.is_pause_transitioning)
                a.pause_recording()
        a.set_rec_state.side_effect=state
        self.invoke(["reject"])
        self.retryable()
        self.assertEqual(observed,[False])
        self.assertEqual(len(self.attempts),2)

    def test_restore_feedback_error_does_not_strand_state(self):
        a=self.app
        def configure(**kwargs):
            if kwargs["state"]=="normal":
                raise OSError("restore")
        a.stop_button.configure.side_effect=configure
        a.log_exception.side_effect=OSError("logger")
        self.invoke(["reject"])
        self.retryable()

    def test_previous_thread_handle_preserved(self):
        a=self.app
        previous=object()
        a.pause_transition_thread=previous
        self.invoke(["reject"])
        self.assertIs(a.pause_transition_thread,previous)
        self.assertFalse(a.is_pause_transitioning)
        a.stop_current_segment.assert_not_called()

    def test_consumed_watchdog_rearmed_once(self):
        a=self.app
        def status(message):
            if a.is_pause_transitioning:
                a.recording_watchdog_job=None
        a.status_var.set.side_effect=status
        self.invoke(["reject"])
        self.assertFalse(a.is_pause_transitioning)
        a.schedule_recording_watchdog.assert_called_once()
        a.cancel_recording_watchdog.assert_not_called()

    def test_absent_watchdog_not_spuriously_rearmed(self):
        a=self.app
        a.recording_watchdog_job=None
        self.invoke(["reject"])
        self.assertFalse(a.is_pause_transitioning)
        a.schedule_recording_watchdog.assert_not_called()

    def test_deferred_stop_after_launch_failure(self):
        a=self.app
        def feedback(value):
            if value=="saving":
                a._stop_after_transition_requested=True
        a.set_rec_state.side_effect=feedback
        a.stop_recording.side_effect=lambda:self.assertFalse(a.is_pause_transitioning)
        self.invoke(["reject"])
        a.stop_recording.assert_called_once()
        self.assertFalse(a._stop_after_transition_requested)
        a.stop_current_segment.assert_not_called()

    def test_pending_auto_stop_after_launch_failure(self):
        a=self.app
        def feedback(value):
            if value=="saving":
                a._pending_auto_stop_generation=1
                a._auto_stop_after_id=None
        a.set_rec_state.side_effect=feedback
        self.invoke(["reject"])
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._pending_auto_stop_generation)
        a.stop_current_segment.assert_not_called()

    def test_deferred_stop_and_auto_stop_coalesce(self):
        a=self.app
        def feedback(value):
            if value=="saving":
                a._stop_after_transition_requested=True
                a._pending_auto_stop_generation=1
                a._auto_stop_after_id=None
        a.set_rec_state.side_effect=feedback
        self.invoke(["reject"])
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._pending_auto_stop_generation)
        self.assertFalse(a._stop_after_transition_requested)

    def test_exit_intent_preserved_on_failed_launch(self):
        self.app._exit_after_finalize=True
        self.invoke(["reject"])
        self.assertFalse(self.app.is_pause_transitioning)
        self.assertTrue(self.app._exit_after_finalize)

    def test_control_normal(self):
        self.invoke(["normal"])
        self.succeeded()

    def test_control_duplicate_pause_during_transition(self):
        self.invoke(["normal"])
        self.app.pause_recording()
        self.succeeded()

    def test_control_worker_failure_not_launch_retry(self):
        a=self.app
        a.stop_current_segment.side_effect=OSError("primary close failure")
        self.invoke(["normal"])
        self.assertEqual(self.attempts,["normal"])
        self.pump()
        pause.PauseHandoff.failed(self,"primary close failure")
        a.stop_current_segment.assert_called_once()

if __name__=="__main__":
    unittest.main(verbosity=2)
