"""Restart admission faults, no capture or real devices."""
import queue
import threading
import unittest
from unittest.mock import Mock, patch
import verify_pause_launch_v97 as pause
import verify_stop_launch_v95 as launch
import verify_worker_handoff_v94 as handoff

class RestartLaunch(unittest.TestCase):
    def setUp(self):
        pause.PauseLaunch.setUp(self)
        a=self.app
        a.automatic_segment_restart_generation=3
        a.automatic_segment_restart_thread=None
        a.automatic_segment_restart_poll_job=None
        a.automatic_segment_restart_result_queue=queue.Queue(maxsize=8)
        a.recording_failure_reason=None
        a.append_problem_error=Mock()
        a.start_new_segment=Mock(side_effect=self.start)
        a.segment_index=1
        a.capture_recovery_segments={a.segments[0]:{}}
        self.details={"trigger":"synthetic"}
        self.stop_states=[]
        a.stop_recording.side_effect=lambda:self.stop_states.append(
            (a.is_pause_transitioning,a.process,list(a.segments)))
        self.finish=Mock(wraps=a._finish_automatic_segment_restart)
        a._finish_automatic_segment_restart=self.finish

    def start(self):
        a=self.app
        a.segment_index+=1
        a.segments.append("new-segment.mkv")

    def invoke(self,modes=("normal",)):
        try:
            with patch(launch.THREAD_PATH,side_effect=launch.StopLaunch.factory(self,modes)):
                result=self.app.request_automatic_segment_restart("video_stall",self.details)
        except Exception as exc:
            self.fail("restart escaped: "+repr(exc))
        for t in self.threads:
            t.join(5)
            self.assertFalse(t.is_alive())
        return result

    def success(self):
        a=self.app
        self.assertTrue(a.is_pause_transitioning)
        self.assertEqual(self.details,{"trigger":"synthetic"})
        self.assertEqual(a.automatic_segment_restart_generation,4)
        self.assertIsNotNone(a.automatic_segment_restart_poll_job)
        self.assertEqual(len(a.root.pending),1)
        a.stop_current_segment.assert_called_once()
        self.assertEqual(len(self.worker_threads),1)
        self.assertNotEqual(self.worker_threads[0],self.gui)
        a.commit_current_segment_duration.assert_called_once()
        a.cancel_recording_watchdog.assert_called_once()
        a.start_new_segment.assert_not_called()
        a.root.deliver_current()
        self.finish.assert_called_once()
        a.start_new_segment.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)
        self.assertIsNone(a.automatic_segment_restart_thread)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.assertEqual(a.capture_recovery_segments[self.segments[0]]["resume_segment_path"],a.segments[-1])
        a.schedule_recording_watchdog.assert_called_once()
        a.stop_recording.assert_not_called()

    def salvage(self):
        a=self.app
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_pause_transitioning or a.is_paused)
        self.assertIs(a.process,self.process)
        self.assertEqual(a.segments,self.segments)
        self.assertEqual(a.segment_started_at,1.0)
        self.assertIsNone(a.automatic_segment_restart_thread)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        a.stop_current_segment.assert_not_called()
        a.commit_current_segment_duration.assert_not_called()
        a.start_new_segment.assert_not_called()
        a.stop_recording.assert_called_once()
        self.assertEqual(self.stop_states,[(False,self.process,self.segments)])
        self.assertTrue(a.recording_failure_reason)
        self.assertFalse(a._stop_after_transition_requested)
        self.assertIsNone(a._pending_auto_stop_generation)
        self.finish.assert_called_once()
        self.assertFalse(self.finish.call_args.args[0])

    def test_constructor_transient(self):
        self.assertTrue(self.invoke(("constructor","normal")))
        self.assertEqual(self.attempts,["constructor","normal"])
        self.success()

    def test_start_transient(self):
        self.assertTrue(self.invoke(("reject","normal")))
        self.assertEqual(self.attempts,["reject","normal"])
        self.success()

    def test_exception_after_entry_never_retries(self):
        self.assertTrue(self.invoke(("entered","normal")))
        self.assertEqual(self.attempts,["entered"])
        self.success()

    def test_revoked_late_attempt_inert(self):
        self.assertTrue(self.invoke(("late","normal")))
        self.late[0]()
        self.assertEqual(self.attempts,["late","normal"])
        self.success()

    def test_permanent_constructor_failure_salvages(self):
        self.assertFalse(self.invoke(("constructor",)))
        self.assertEqual(self.attempts,["constructor","constructor"])
        self.salvage()

    def test_permanent_start_failure_salvages(self):
        self.assertFalse(self.invoke(("reject",)))
        self.assertEqual(self.attempts,["reject","reject"])
        self.salvage()

    def test_late_targets_after_total_failure_inert(self):
        self.assertFalse(self.invoke(("late",)))
        self.assertEqual(len(self.late),2)
        for cb in self.late:cb()
        self.salvage()

    def test_scheduler_rejection_prevents_worker(self):
        self.app.root.after=Mock(side_effect=OSError("scheduler rejected"))
        self.assertFalse(self.invoke())
        self.assertEqual(self.attempts,[])
        self.salvage()

    def test_enqueue_then_raise_scheduler_callback_inert(self):
        a=self.app
        after=a.root.after
        def fail(*args):
            after(*args)
            raise OSError("scheduler rejected")
        a.root.after=fail
        self.assertFalse(self.invoke())
        self.assertEqual(self.attempts,[])
        a.root.deliver_current()
        self.salvage()

    def test_cancel_failure_late_callback_inert(self):
        a=self.app
        a.root.after_cancel=Mock(side_effect=OSError("cancel rejected"))
        self.assertFalse(self.invoke(("reject",)))
        a.root.deliver_current()
        self.salvage()

    def test_diagnostic_failure_does_not_skip_launch(self):
        a=self.app
        a.diagnostic_log.side_effect=OSError("diagnostic")
        a.log_exception.side_effect=OSError("logger")
        self.assertTrue(self.invoke())
        self.success()

    def test_cancel_watchdog_failure_does_not_skip_launch(self):
        self.app.cancel_recording_watchdog.side_effect=OSError("cancel")
        self.assertTrue(self.invoke())
        self.success()

    def test_feedback_failure_isolated(self):
        a=self.app
        a.set_pause_button.side_effect=OSError("widget")
        a.log_exception.side_effect=OSError("logger")
        self.assertTrue(self.invoke())
        a.stop_button.configure.assert_called_with(state="disabled")
        a.set_rec_state.assert_called_with("saving")
        self.success()

    def test_queue_drain_failure_salvages_without_worker(self):
        self.app.automatic_segment_restart_result_queue.get_nowait=Mock(side_effect=OSError("queue"))
        self.assertFalse(self.invoke())
        self.assertEqual(self.attempts,[])
        self.salvage()

    def test_deferred_stop_exit_timer_coalesced_after_launch_failure(self):
        a=self.app
        def feedback(*args):
            a._stop_after_transition_requested=True
            a._exit_after_finalize=True
            a._pending_auto_stop_generation=1
            a._auto_stop_after_id=None
        a.set_rec_state.side_effect=feedback
        self.assertFalse(self.invoke(("reject",)))
        self.salvage()
        self.assertTrue(a._exit_after_finalize)

    def test_shutdown_disallows_launch(self):
        a=self.app
        a.running=False
        a._exiting=True
        self.assertFalse(self.invoke())
        self.assertEqual(self.attempts,[])
        self.assertFalse(a.is_pause_transitioning)
        a.stop_current_segment.assert_not_called()

    def test_replacement_during_feedback_disallows_launch(self):
        a=self.app
        def status(*args):
            a.recording_session_id="replacement"
            a.automatic_segment_restart_generation=8
            a.is_pause_transitioning=False
        a.status_var.set.side_effect=status
        self.assertFalse(self.invoke())
        self.assertEqual(self.attempts,[])
        self.assertFalse(a.is_pause_transitioning)
        self.assertEqual(a.automatic_segment_restart_generation,8)
        a.stop_current_segment.assert_not_called()
        a.stop_recording.assert_not_called()

    def test_initial_poll_armed_before_thread_construction(self):
        a=self.app
        factory=launch.StopLaunch.factory(self,("normal",))
        def construct(*args,**kwargs):
            self.assertIsNotNone(a.automatic_segment_restart_poll_job)
            return factory(*args,**kwargs)
        with patch(launch.THREAD_PATH,side_effect=construct):
            self.assertTrue(a.request_automatic_segment_restart("video_stall",self.details))
        a.automatic_segment_restart_thread.join(5)
        self.success()

    def test_control_normal(self):
        self.assertTrue(self.invoke())
        self.success()

    def test_control_duplicate_request(self):
        self.assertTrue(self.invoke())
        self.assertFalse(self.app.request_automatic_segment_restart("video_stall",{}))
        self.success()

    def test_control_stale_queue_drained(self):
        a=self.app
        a.automatic_segment_restart_result_queue.put_nowait({"restart_generation":3})
        self.assertTrue(self.invoke())
        self.success()

if __name__=="__main__":
    unittest.main(verbosity=2)
