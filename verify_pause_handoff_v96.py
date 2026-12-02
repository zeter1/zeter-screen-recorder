"""Pause worker handoff fault injection, no capture or real devices."""
import queue
import threading
import unittest
from unittest.mock import Mock, patch
import verify_worker_handoff_v94 as handoff
from screen_recorder.app import ScreenRecorderProWin11

class PauseHandoff(unittest.TestCase):
    def setUp(self):
        a=self.app=object.__new__(ScreenRecorderProWin11)
        a.running=a.is_recording=True
        a._exiting=a.is_starting=a.is_finalizing=a.is_paused=a.is_pause_transitioning=False
        a.recording_session_id="pause-test"
        a.recorded_seconds=2.0
        a.segments=["synthetic-segment.mkv"]
        a.segment_started_at=1.0
        a.root=handoff.Scheduler(True)
        a.hotkey_action_queue=queue.Queue()
        a.hotkey_poll_job=None
        a.annotation_overlay=None
        a._stop_after_transition_requested=False
        a._exit_after_finalize=False
        a._auto_stop_generation=1
        a._pending_auto_stop_generation=None
        a._auto_stop_after_id=None
        self.gui=threading.get_ident()
        self.finished=[]
        for name in ("diagnostic_log","log_exception","stop_current_segment","commit_current_segment_duration",
                     "cancel_recording_watchdog","schedule_recording_watchdog","set_pause_button","stop_button",
                     "set_rec_state","status_var"):
            setattr(a,name,Mock())
        a.stop_recording=Mock()
        original=a._finish_pause_recording
        def finish(*args):
            self.finished.append((threading.get_ident(),args))
            original(*args)
        a._finish_pause_recording=Mock(side_effect=finish)
        self.dialog=patch("screen_recorder.mixins.recording_control.messagebox.showerror")
        self.showerror=self.dialog.start()
        self.addCleanup(self.dialog.stop)

    def launch(self, strict=True):
        a=self.app
        a.root.reject_worker=strict
        a.pause_recording()
        a.pause_transition_thread.join(5)
        self.assertFalse(a.pause_transition_thread.is_alive())
        self.assertEqual(a.stop_current_segment.call_count,1)
        self.assertTrue(a.is_pause_transitioning)
        self.assertFalse(a.is_paused)
        self.assertEqual(self.finished,[])

    def pump(self):
        self.app.root.deliver_current()
        self.app.process_hotkey_actions()

    def succeeded(self):
        a=self.app
        self.assertEqual(self.finished,[(self.gui,(True,None))])
        self.assertTrue(a.is_paused)
        self.assertFalse(a.is_pause_transitioning)
        a.commit_current_segment_duration.assert_called_once()
        self.assertEqual(a.commit_current_segment_duration.call_args.kwargs,{"reason":"pause"})
        a.schedule_recording_watchdog.assert_not_called()
        self.showerror.assert_not_called()

    def failed(self, reason):
        a=self.app
        self.assertEqual(self.finished,[(self.gui,(False,reason))])
        self.assertFalse(a.is_paused or a.is_pause_transitioning)
        a.schedule_recording_watchdog.assert_called_once()
        self.showerror.assert_called_once()

    def test_worker_must_not_call_tk(self):
        self.launch()
        self.assertEqual(self.app.root.worker_attempts,[])

    def test_success_survives_tk_rejection(self):
        self.launch()
        self.pump()
        self.succeeded()

    def test_failure_survives_tk_rejection(self):
        self.app.stop_current_segment.side_effect=OSError("close failed")
        self.launch()
        self.pump()
        self.failed("close failed")
        self.app.commit_current_segment_duration.assert_not_called()

    def test_failure_preserves_reason_when_logging_raises(self):
        a=self.app
        a.stop_current_segment.side_effect=OSError("primary close failure")
        a.log_exception.side_effect=OSError("logger")
        # Capture an escaping thread error without printing unhandled traceback.
        errors=[]
        with patch("threading.excepthook",side_effect=lambda args:errors.append(str(args.exc_value))):
            self.launch(strict=False)
        self.pump()
        self.failed("primary close failure")
        self.assertEqual(errors,[])

    def test_queue_rejection_fallback(self):
        self.app.hotkey_action_queue=handoff.BrokenQueue()
        self.launch()
        self.pump()
        self.succeeded()

    def test_queue_rejection_and_logger_failure(self):
        a=self.app
        a.hotkey_action_queue=handoff.BrokenQueue()
        a.log_exception.side_effect=OSError("logger")
        errors=[]
        with patch("threading.excepthook",side_effect=lambda args:errors.append(str(args.exc_value))):
            self.launch()
        self.pump()
        self.succeeded()
        self.assertEqual(errors,[])

    def test_enqueue_then_raise_delivers_once(self):
        self.app.hotkey_action_queue=handoff.BrokenQueue(True)
        self.launch()
        self.pump()
        self.pump()
        self.succeeded()

    def test_replayed_delivery_is_inert(self):
        a=self.app
        self.launch(strict=False)
        # Replay the exact callback/event that originally held the result.
        callbacks=list(a.root.pending)
        events=[]
        while not a.hotkey_action_queue.empty():
            events.append(a.hotkey_action_queue.get_nowait())
        for event in events+events:
            a.hotkey_action_queue.put_nowait(event)
        self.assertTrue(callbacks or events)
        self.pump()
        for _,cb in callbacks:cb()
        self.pump()
        self.succeeded()

    def test_stale_session_cannot_finish_current_transition(self):
        a=self.app
        self.launch(strict=False)
        a.recording_session_id="new-session"
        self.pump()
        self.assertEqual(self.finished,[])
        self.assertTrue(a.is_pause_transitioning)
        self.assertFalse(a.is_paused)

    def test_shutdown_invalidates_pending_delivery(self):
        a=self.app
        self.launch(strict=False)
        a.running=False
        a._exiting=True
        self.pump()
        self.assertEqual(self.finished,[])
        self.assertFalse(a.is_paused)

    def test_deferred_stop_delivered_once_after_pause(self):
        a=self.app
        self.launch()
        a._stop_after_transition_requested=True
        self.pump()
        self.pump()
        self.assertTrue(a.is_paused)
        self.assertFalse(a.is_pause_transitioning)
        a.stop_recording.assert_called_once()
        self.assertFalse(a._stop_after_transition_requested)

    def test_pending_auto_stop_delivered_once_after_pause(self):
        a=self.app
        self.launch()
        a._pending_auto_stop_generation=1
        self.pump()
        self.pump()
        self.assertTrue(a.is_paused)
        self.assertFalse(a.is_pause_transitioning)
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._pending_auto_stop_generation)

    def test_control_success_permissive_scheduler(self):
        self.launch(strict=False)
        self.pump()
        self.succeeded()

    def test_control_failure_permissive_scheduler(self):
        self.app.stop_current_segment.side_effect=OSError("close failed")
        self.launch(strict=False)
        self.pump()
        self.failed("close failed")

    def test_control_no_early_completion(self):
        self.launch(strict=False)
        self.assertEqual(self.finished,[])
        self.assertTrue(self.app.is_pause_transitioning)
        self.pump()
        self.succeeded()

if __name__=="__main__":
    unittest.main(verbosity=2)
