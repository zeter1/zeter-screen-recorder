"""Fault-injection for stop launch. Synthetic files, no native capture or Tk."""
import threading
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import verify_worker_handoff_v94 as handoff

REAL_THREAD = threading.Thread
THREAD_PATH = "screen_recorder.mixins.recording_control.threading.Thread"

class StopLaunch(unittest.TestCase):
    def setUp(self):
        handoff.WorkerHandoff.setUp(self)
        a = self.app
        a.is_finalizing = False
        a.is_starting = False
        a._recording_stop_delivery = None
        a._exit_after_finalize = False
        a.finalize_thread = None
        a.root = handoff.Scheduler(True)
        self.destination = a.output_path
        a.output_path = None
        a.recording_save_hevc = False
        a.recording_audio_bitrate = "192k"
        a.recording_stop_requested_perf = None
        a.make_output_path_at_save_time = Mock(return_value=self.destination)
        a.audio_bitrate_var = Mock(get=Mock(return_value="128k"))
        a.normalize_audio_bitrate_value = lambda v:v
        a.should_use_hevc = Mock(return_value=True)
        a.collect_settings_snapshot = Mock(return_value={})
        for name in ("cancel_auto_stop","cancel_recording_watchdog","start_button","stop_button",
                     "set_pause_button","set_settings_window_enabled","set_rec_state","status_var",
                     "schedule_recording_watchdog"):
            setattr(a,name,Mock())
        a._auto_stop_after_id = 88
        a._auto_stop_generation = 3
        a.recording_watchdog_job = 42
        a.diagnostic_log = Mock()
        a.stop_current_segment = Mock(side_effect=lambda:setattr(a,"stopped",True))
        old_merge=a.merge_segments
        a.merge_segments=Mock(side_effect=old_merge)
        a.process=object()
        self.process=a.process
        self.threads=[]
        self.attempts=[]
        self.late=[]
    def factory(self, modes):
        def construct(*args, **kwargs):
            mode=modes[min(len(self.attempts),len(modes)-1)]
            self.attempts.append(mode)
            if mode=="constructor":
                raise RuntimeError("thread construction failed")
            target=kwargs["target"]
            call_args=kwargs.get("args",())
            if mode=="reject":
                def start():
                    raise RuntimeError("thread start failed")
                return SimpleNamespace(start=start)
            if mode=="late":
                def start():
                    self.late.append(lambda:target(*call_args))
                    raise RuntimeError("start rejected with delayed target")
                return SimpleNamespace(start=start)
            t=REAL_THREAD(target=target,args=call_args,daemon=True)
            self.threads.append(t)
            if mode=="entered":
                def start():
                    REAL_THREAD.start(t)
                    t.join(5)
                    raise RuntimeError("start raised after worker entry")
                return SimpleNamespace(start=start,join=t.join,is_alive=t.is_alive)
            return t
        return construct
    def invoke(self, modes=None):
        a=self.app
        try:
            if modes is None:
                a.stop_recording()
            else:
                with patch(THREAD_PATH,side_effect=self.factory(modes)):
                    a.stop_recording()
        except Exception as exc:
            self.fail("stop request escaped: "+repr(exc))
        for t in self.threads:
            t.join(5)
            self.assertFalse(t.is_alive())
    def pump(self):
        self.app.process_hotkey_actions()
    def saved(self,paused=False):
        a=self.app
        self.assertTrue(a.is_finalizing)
        self.assertTrue(a.output_path.is_file())
        self.assertEqual(a.output_path.read_bytes(),b"new video")
        self.assertEqual(a.segments[0].read_bytes(),b"original segment")
        a.merge_segments.assert_called_once()
        self.assertEqual(a.stop_current_segment.call_count,0 if paused else 1)
        a._finish_stop_recording.assert_not_called()
        self.pump()
        a._finish_stop_recording.assert_called_once_with(True,None,None)
        self.assertEqual(self.deliveries,[(threading.get_ident(),(True,None,None))])
        a.cancel_auto_stop.assert_called_once()
        a.cancel_recording_watchdog.assert_called_once()
        self.assertIsNone(a._recording_stop_delivery)
        self.assertEqual(a.root.worker_attempts,[])
    def retryable(self,paused=False):
        a=self.app
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_finalizing)
        self.assertEqual(a.is_paused,paused)
        self.assertIs(a.process,self.process)
        self.assertIsNone(a.finalize_thread)
        self.assertIsNone(a._recording_stop_delivery)
        self.assertIsNone(a.output_path)
        self.assertIsNone(a.recording_stop_requested_perf)
        self.assertFalse(a.recording_save_hevc)
        self.assertEqual(a.recording_audio_bitrate,"192k")
        self.assertFalse(self.destination.exists())
        self.assertEqual(a.segments[0].read_bytes(),b"original segment")
        a.stop_current_segment.assert_not_called()
        a.merge_segments.assert_not_called()
        a._finish_stop_recording.assert_not_called()
        a.cancel_auto_stop.assert_not_called()
        a.cancel_recording_watchdog.assert_not_called()
        self.assertEqual((a._auto_stop_generation,a._auto_stop_after_id),(3,88))
        a.stop_button.configure.assert_called_with(state="normal")
        self.assertEqual(a.set_pause_button.call_args.args[0],"normal")
        a.set_rec_state.assert_called_with("paused" if paused else "recording")
        a.set_settings_window_enabled.assert_called_with(False)
    def test_constructor_transient(self):
        self.invoke(["constructor","normal"])
        self.assertEqual(self.attempts,["constructor","normal"])
        self.saved()
    def test_start_transient(self):
        self.invoke(["reject","normal"])
        self.assertEqual(self.attempts,["reject","normal"])
        self.saved()
    def test_start_failure_after_entry_not_retried(self):
        self.invoke(["entered","normal"])
        self.assertEqual(self.attempts,["entered"])
        self.saved()
    def test_delayed_failed_attempt_cannot_write_again(self):
        self.invoke(["late","normal"])
        self.assertEqual(self.attempts,["late","normal"])
        self.assertEqual(len(self.late),1)
        self.late[0]()
        self.saved()
    def test_permanent_constructor_failure_is_retryable(self):
        self.invoke(["constructor"])
        self.assertEqual(len(self.attempts),2)
        self.retryable()
    def test_permanent_start_failure_is_retryable(self):
        self.invoke(["reject"])
        self.assertEqual(len(self.attempts),2)
        self.retryable()
    def test_paused_failure_is_retryable(self):
        self.app.is_paused=True
        self.invoke(["reject"])
        self.retryable(paused=True)
    def test_late_attempt_after_total_failure_is_inert(self):
        self.invoke(["late"])
        self.assertEqual(len(self.late),2)
        for cb in self.late:cb()
        self.retryable()
    def test_manual_retry_after_total_failure(self):
        self.invoke(["reject"])
        self.retryable()
        self.invoke()
        self.app.finalize_thread.join(5)
        self.saved()
    def test_requested_log_failure_does_not_skip_worker(self):
        def log(name,*args,**kwargs):
            if name=="stop_recording_requested":raise OSError("log")
        self.app.diagnostic_log.side_effect=log
        self.app.log_exception.side_effect=OSError("logger")
        self.invoke(["normal"])
        self.saved()
    def test_feedback_failure_does_not_skip_worker(self):
        self.app.start_button.configure.side_effect=RuntimeError("widget")
        self.app.log_exception.side_effect=OSError("logger")
        self.invoke(["normal"])
        self.saved()
        self.app.stop_button.configure.assert_called_with(state="disabled")
        self.app.status_var.set.assert_called()
    def test_status_failure_does_not_skip_worker(self):
        self.app.status_var.set.side_effect=RuntimeError("status")
        self.invoke(["normal"])
        self.saved()
    def test_cancel_failure_does_not_skip_worker(self):
        self.app.cancel_auto_stop.side_effect=RuntimeError("cancel")
        self.invoke(["normal"])
        self.saved()
    def test_exit_intent_preserved_on_failed_launch(self):
        self.app._exit_after_finalize=True
        self.invoke(["reject"])
        self.retryable()
        self.assertTrue(self.app._exit_after_finalize)
    def test_control_normal(self):
        self.invoke(["normal"])
        self.saved()
    def test_control_paused(self):
        self.app.is_paused=True
        self.invoke(["normal"])
        self.saved(paused=True)
    def test_control_duplicate_stop_while_running(self):
        self.invoke(["normal"])
        self.app.stop_recording()
        self.saved()

    def test_snapshot_failure_leaves_recording_retryable(self):
        a=self.app
        a.should_use_hevc.side_effect=RuntimeError("snapshot")
        self.invoke(["normal"])
        self.assertEqual(self.attempts,[])
        self.assertTrue(a.is_recording)
        self.assertFalse(a.is_finalizing)
        self.assertIsNone(a.output_path)
        self.assertIsNone(a.finalize_thread)
        a.cancel_auto_stop.assert_not_called()
        a.cancel_recording_watchdog.assert_not_called()
        a.stop_current_segment.assert_not_called()
        a.status_var.set.assert_called_once()

    def test_restore_state_trace_observes_recording_and_cannot_reenter_stop(self):
        a=self.app
        observed=[]
        def state(value):
            if value=="recording":
                observed.append(a.is_finalizing)
                a.stop_recording()
        a.set_rec_state.side_effect=state
        self.invoke(["reject"])
        self.retryable()
        self.assertEqual(observed,[False])
        self.assertEqual(len(self.attempts),2)

    def test_restore_feedback_error_keeps_retryable_state(self):
        a=self.app
        def configure(**kwargs):
            if kwargs["state"]=="normal":
                raise OSError("restore")
        a.stop_button.configure.side_effect=configure
        a.log_exception.side_effect=OSError("logger")
        self.invoke(["reject"])
        self.retryable()

    def test_previous_thread_handle_preserved_after_failed_launch(self):
        a=self.app
        previous=object()
        a.finalize_thread=previous
        self.invoke(["constructor"])
        self.assertIs(a.finalize_thread,previous)
        self.assertFalse(a.is_finalizing)
        self.assertIs(a.process,self.process)
        a.stop_current_segment.assert_not_called()

    def test_consumed_watchdog_during_feedback_is_restored_once(self):
        a=self.app
        def status(message):
            if a.is_finalizing:
                a.recording_watchdog_job=None
        a.status_var.set.side_effect=status
        self.invoke(["reject"])
        self.retryable()
        a.schedule_recording_watchdog.assert_called_once()

    def test_watchdog_triggered_stop_failure_does_not_loop(self):
        a=self.app
        a.recording_watchdog_job=None
        a.recording_failure_reason="process died"
        self.invoke(["reject"])
        self.retryable()
        a.schedule_recording_watchdog.assert_not_called()

    def test_transition_started_during_snapshot_defers_stop(self):
        a=self.app
        def snapshot():
            a.is_pause_transitioning=True
            return True
        a.should_use_hevc.side_effect=snapshot
        self.invoke(["normal"])
        self.assertEqual(self.attempts,[])
        self.assertTrue(a._stop_after_transition_requested)
        self.assertFalse(a.is_finalizing)
        self.assertTrue(a.is_recording)
        a.stop_current_segment.assert_not_called()
        a.cancel_auto_stop.assert_not_called()

    def test_start_raised_with_live_entered_worker_preserves_handle(self):
        a=self.app
        entered=threading.Event()
        release=threading.Event()
        def stop_segment():
            entered.set()
            if not release.wait(5):
                raise RuntimeError("test release timeout")
            a.stopped=True
        a.stop_current_segment.side_effect=stop_segment
        threads=[]
        handles=[]
        def factory(**kwargs):
            t=REAL_THREAD(target=kwargs["target"],args=kwargs["args"],daemon=True)
            threads.append(t)
            def start():
                REAL_THREAD.start(t)
                if not entered.wait(3):
                    raise AssertionError("worker did not enter")
                raise RuntimeError("start raised with live worker")
            handle=SimpleNamespace(start=start,join=t.join,is_alive=t.is_alive)
            handles.append(handle)
            return handle
        try:
            with patch(THREAD_PATH,side_effect=factory):
                try:
                    a.stop_recording()
                except Exception as exc:
                    self.fail("live worker launch escaped: "+repr(exc))
                self.assertEqual(len(handles),1)
                self.assertIs(a.finalize_thread,handles[0])
                self.assertTrue(a.finalize_thread.is_alive())
                a.stop_recording()
                self.assertEqual(len(handles),1)
        finally:
            release.set()
            for t in threads:t.join(5)
        self.saved()


if __name__=="__main__":
    unittest.main(verbosity=2)
