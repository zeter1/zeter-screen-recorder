"""Fault injection at GUI restart completion, never live capture."""
import unittest
from unittest.mock import Mock
import verify_resume_transition_v98 as resume

class RestartCompletion(unittest.TestCase):
    def setUp(self):
        resume.ResumeTransition.setUp(self)
        a=self.app
        a.is_paused=False
        a.is_pause_transitioning=True
        a.automatic_segment_restart_thread=object()
        a.automatic_segment_restart_generation=3
        a.capture_recovery_segments={self.original[0]:{}}
        a.segment_index=1
        a.recording_failure_reason=None
        a.append_problem_error=Mock()
        a.start_new_segment.side_effect=self.start
        self.details={"trigger":"synthetic"}
        self.stop_states=[]
        a.stop_recording.side_effect=lambda:self.stop_states.append(
            (a.is_paused,a.is_pause_transitioning,list(a.segments),a.process))

    def start(self):
        resume.ResumeTransition.start(self)
        self.app.segment_index+=1

    def fail_start(self):
        raise OSError("primary startup error")

    def invoke(self,ok=True,error=None,kind="video_stall"):
        try:
            self.app._finish_automatic_segment_restart(ok,kind,self.details,error)
        except Exception as exc:
            self.fail("completion escaped: "+repr(exc))

    def completed(self):
        a=self.app
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_paused or a.is_pause_transitioning)
        self.assertIsNone(a.automatic_segment_restart_thread)
        self.assertEqual(self.details,{"trigger":"synthetic"})

    def success(self):
        a=self.app
        self.completed()
        a.start_new_segment.assert_called_once()
        self.assertEqual(self.start_calls,[(False,True)])
        self.assertEqual(a.segments,self.original+["synthetic-resumed.mkv"])
        self.assertIs(a.process,self.new_process)
        self.assertEqual(a.capture_recovery_segments[self.original[0]]["resume_segment_path"],a.segments[-1])
        a.schedule_recording_watchdog.assert_called_once()
        a.stop_button.configure.assert_called_with(state="normal")
        a.set_rec_state.assert_called_with("recording")
        a.status_var.set.assert_called()
        a.stop_recording.assert_not_called()
        a.append_problem_error.assert_not_called()

    def salvage(self,reason="primary close failure",started=False):
        a=self.app
        self.completed()
        self.assertIn(reason,a.recording_failure_reason)
        self.assertEqual(self.stop_states,[(False,False,self.original,None)])
        a.stop_recording.assert_called_once()
        a.schedule_recording_watchdog.assert_not_called()
        a.append_problem_error.assert_called_once()
        self.assertIn(reason,a.append_problem_error.call_args.args[1])
        self.assertFalse(a._stop_after_transition_requested)
        self.assertIsNone(a._pending_auto_stop_generation)
        self.assertEqual(a.start_new_segment.call_count,int(started))
        self.assertEqual(a.segments,self.original)

    def test_close_failure_diagnostic_rejected(self):
        a=self.app
        a.diagnostic_log.side_effect=OSError("diagnostic")
        a.log_exception.side_effect=OSError("logger")
        self.invoke(False,"primary close failure")
        self.salvage()

    def test_close_failure_problem_log_rejected(self):
        a=self.app
        a.append_problem_error.side_effect=OSError("problem log")
        a.log_exception.side_effect=OSError("logger")
        self.invoke(False,"primary close failure")
        self.salvage()

    def test_start_failure_logger_rejected(self):
        a=self.app
        a.start_new_segment.side_effect=self.fail_start
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.salvage("primary startup error",True)

    def test_close_failure_pending_timer_and_stop_coalesce(self):
        a=self.app
        a._stop_after_transition_requested=True
        a._pending_auto_stop_generation=1
        a._auto_stop_after_id=None
        self.invoke(False,"primary close failure")
        self.salvage()

    def test_start_failure_pending_timer_coalesces(self):
        a=self.app
        a._pending_auto_stop_generation=1
        a._auto_stop_after_id=None
        a.start_new_segment.side_effect=self.fail_start
        self.invoke()
        self.salvage("primary startup error",True)

    def test_success_exit_intent_without_retry_timer(self):
        a=self.app
        a._exit_after_finalize=True
        self.invoke()
        self.completed()
        a.stop_recording.assert_called_once()
        self.assertTrue(a._exit_after_finalize)
        self.assertEqual(self.stop_states,[(False,False,a.segments,self.new_process)])
        a.schedule_recording_watchdog.assert_not_called()

    def test_success_pending_stop_and_timer_coalesce(self):
        a=self.app
        a._stop_after_transition_requested=True
        a._pending_auto_stop_generation=1
        a._auto_stop_after_id=None
        self.invoke()
        self.completed()
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._pending_auto_stop_generation)
        self.assertFalse(a._stop_after_transition_requested)
        a.schedule_recording_watchdog.assert_not_called()

    def test_success_diagnostic_failure_restores_controls(self):
        a=self.app
        a.diagnostic_log.side_effect=OSError("diagnostic")
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.success()

    def test_success_watchdog_failure_restores_controls(self):
        a=self.app
        a.schedule_recording_watchdog.side_effect=OSError("watchdog")
        a.log_exception.side_effect=OSError("logger")
        self.invoke()
        self.success()

    def test_success_feedback_failure_isolated(self):
        a=self.app
        a.set_pause_button.side_effect=OSError("button")
        self.invoke()
        self.success()

    def test_duplicate_completion_does_not_restart_twice(self):
        self.invoke()
        self.invoke()
        self.success()

    def test_reentrant_completion_during_start_is_inert(self):
        a=self.app
        def start():
            a.start_new_segment.side_effect=self.start
            self.invoke()
            self.start()
        a.start_new_segment.side_effect=start
        self.invoke()
        self.success()

    def test_success_stale_session_not_overwritten(self):
        a=self.app
        replacement_thread=object()
        def start():
            a.recording_session_id="replacement"
            a.automatic_segment_restart_generation+=1
            a.automatic_segment_restart_thread=replacement_thread
            a.is_pause_transitioning=True
            a._stop_after_transition_requested=True
        a.start_new_segment.side_effect=start
        self.invoke()
        self.assertTrue(a.is_pause_transitioning)
        self.assertTrue(a._stop_after_transition_requested)
        self.assertIs(a.automatic_segment_restart_thread,replacement_thread)
        a.schedule_recording_watchdog.assert_not_called()
        a.stop_recording.assert_not_called()
        a.set_rec_state.assert_not_called()

    def test_failure_stale_session_not_overwritten(self):
        a=self.app
        def log(*args,**kwargs):
            a.recording_session_id="replacement"
            a.automatic_segment_restart_generation+=1
            a.is_pause_transitioning=True
            a._stop_after_transition_requested=True
        a.diagnostic_log.side_effect=log
        self.invoke(False,"primary close failure")
        self.assertTrue(a.is_pause_transitioning)
        self.assertTrue(a._stop_after_transition_requested)
        a.stop_recording.assert_not_called()

    def test_no_completion_after_shutdown(self):
        a=self.app
        a.running=False
        a._exiting=True
        handle=a.automatic_segment_restart_thread
        self.invoke()
        a.start_new_segment.assert_not_called()
        a.stop_recording.assert_not_called()
        self.assertIs(a.automatic_segment_restart_thread,handle)

    def test_stale_success_feedback_cannot_overwrite_finalizing_state(self):
        a=self.app
        a.set_pause_button.side_effect=lambda *_:setattr(a,"is_finalizing",True)
        self.invoke()
        self.completed()
        self.assertTrue(a.is_finalizing)
        a.stop_button.configure.assert_not_called()
        a.set_rec_state.assert_not_called()

    def test_failure_feedback_stop_does_not_duplicate_stop(self):
        a=self.app
        def status(*args):
            a.stop_recording()
            a.is_finalizing=True
        a.status_var.set.side_effect=status
        self.invoke(False,"primary close failure")
        self.salvage()

    def test_control_success(self):
        self.invoke()
        self.success()

    def test_control_close_failure(self):
        self.invoke(False,"primary close failure")
        self.salvage()

    def test_control_start_failure(self):
        self.app.start_new_segment.side_effect=self.fail_start
        self.invoke()
        self.salvage("primary startup error",True)

    def test_control_pending_auto_stop_success(self):
        a=self.app
        a._pending_auto_stop_generation=1
        a._auto_stop_after_id=None
        self.invoke()
        self.completed()
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._pending_auto_stop_generation)
        a.schedule_recording_watchdog.assert_not_called()

    def test_control_coreaudio_rollover(self):
        self.invoke(kind="coreaudio_wav_size_guard")
        self.success()

if __name__=="__main__":
    unittest.main(verbosity=2)
