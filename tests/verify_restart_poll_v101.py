"""Automatic restart recurring GUI poll faults. Synthetic operations only."""
import queue
import threading
import unittest
from unittest.mock import Mock
import verify_restart_launch_v100 as launch

class RestartPoll(unittest.TestCase):
    def setUp(self):
        launch.RestartLaunch.setUp(self)
        self.release = threading.Event()
        self.entered = threading.Event()
        self.worker = None
        self.addCleanup(self.finish_worker)
        def close():
            self.entered.set()
            if not self.release.wait(5):
                raise RuntimeError("fixture timeout")
        self.app.stop_current_segment.side_effect = close

    def start(self):
        launch.RestartLaunch.start(self)

    def deliver(self):
        try:
            self.app.root.deliver_current()
        except Exception as exc:
            self.fail('GUI callback escaped: ' + repr(exc))

    def begin(self):
        a = self.app
        self.assertTrue(a.request_automatic_segment_restart("video_stall", self.details))
        self.worker = a.automatic_segment_restart_thread
        self.assertTrue(self.entered.wait(2))
        self.assertEqual(len(a.root.pending), 1)
        return a

    def finish_worker(self):
        self.release.set()
        if self.worker is not None:
            self.worker.join(5)
            self.assertFalse(self.worker.is_alive())

    def recur(self):
        a = self.begin()
        self.deliver()
        self.assertEqual(len(a.root.pending), 1)
        self.assertIsNotNone(a.automatic_segment_restart_poll_job)
        return a, a.root.pending[0][1]

    def success(self):
        a = self.app
        self.finish_worker()
        self.deliver()
        self.finish.assert_called_once()
        a.start_new_segment.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.assertEqual(a.root.pending, [])
        self.assertEqual(a.root.worker_attempts, [])
        a.stop_recording.assert_not_called()

    def test_stale_generation_cannot_clear_current_handle(self):
        a = self.begin()
        handle = a.automatic_segment_restart_poll_job
        a._poll_automatic_segment_restart_result(3)
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        self.success()

    def test_duplicate_recurring_callback_inert(self):
        a, old = self.recur()
        self.deliver()
        handle = a.automatic_segment_restart_poll_job
        pending = list(a.root.pending)
        old()
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        self.assertEqual(a.root.pending, pending)
        self.success()

    def test_late_callback_after_completion_inert(self):
        a, old = self.recur()
        self.success()
        old()
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.assertEqual(a.root.pending, [])
        self.finish.assert_called_once()

    def test_stale_recurring_generation_inert(self):
        a, old = self.recur()
        a.automatic_segment_restart_generation += 1
        a.automatic_segment_restart_poll_job = a.root.after(50, lambda: None)
        handle = a.automatic_segment_restart_poll_job
        old()
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        self.finish.assert_not_called()

    def test_stale_recurring_session_inert(self):
        a, old = self.recur()
        a.recording_session_id = "replacement"
        a.automatic_segment_restart_poll_job = a.root.after(50, lambda: None)
        handle = a.automatic_segment_restart_poll_job
        old()
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        self.finish.assert_not_called()

    def test_stale_recurring_queue_inert(self):
        a, old = self.recur()
        q = a.automatic_segment_restart_result_queue = queue.Queue()
        q.put_nowait({"restart_generation":4,"recording_session_id":a.recording_session_id,
                      "stop_ok":True,"reason_kind":"synthetic","details":{}})
        a.automatic_segment_restart_poll_job = a.root.after(50, lambda: None)
        handle = a.automatic_segment_restart_poll_job
        old()
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        self.assertEqual(q.qsize(), 1)
        self.finish.assert_not_called()

    def test_scheduler_transient_failure_retried(self):
        a = self.begin()
        after = a.root.after
        a.root.after = Mock(side_effect=[OSError("schedule"), None])
        def schedule(*args):
            if a.root.after.call_count == 1:
                raise OSError("schedule")
            return after(*args)
        a.root.after.side_effect = schedule
        self.deliver()
        self.assertEqual(a.root.after.call_count, 2)
        self.success()

    def test_scheduler_enqueue_then_raise_is_revoked(self):
        a = self.begin()
        after = a.root.after
        def schedule(*args):
            handle = after(*args)
            if a.root.after.call_count == 1:
                raise OSError("schedule after enqueue")
            return handle
        a.root.after = Mock(side_effect=schedule)
        self.deliver()
        self.assertEqual(a.root.after.call_count, 2)
        self.success()

    def test_total_scheduler_failure_preserves_pending_intent(self):
        a = self.begin()
        a._stop_after_transition_requested = True
        a._exit_after_finalize = True
        a.root.after = Mock(side_effect=OSError("schedule"))
        a.log_exception.side_effect = OSError("logger")
        self.deliver()
        self.assertEqual(a.root.after.call_count, 2)
        self.assertTrue(a.is_pause_transitioning)
        self.assertTrue(a._stop_after_transition_requested)
        self.assertTrue(a._exit_after_finalize)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.finish.assert_not_called()
        a.stop_recording.assert_not_called()

    def test_queue_read_transient_failure_retried(self):
        a = self.begin()
        q = a.automatic_segment_restart_result_queue
        get = q.get_nowait
        def read():
            if q.get_nowait.call_count == 1:
                raise OSError("queue read")
            return get()
        q.get_nowait = Mock(side_effect=read)
        a.log_exception.side_effect = OSError("logger")
        self.deliver()
        self.success()

    def test_malformed_result_ignored(self):
        a = self.begin()
        q = a.automatic_segment_restart_result_queue
        q.put_nowait(None)
        q.put_nowait({"restart_generation":"not-an-int"})
        self.success()

    def test_valid_result_not_lost_on_later_read_failure(self):
        a = self.begin()
        self.finish_worker()
        q = a.automatic_segment_restart_result_queue
        get = q.get_nowait
        def read():
            if q.get_nowait.call_count > 1:
                raise OSError("queue read")
            return get()
        q.get_nowait = Mock(side_effect=read)
        self.success()

    def test_shutdown_callback_preserves_deferred_intent(self):
        a, old = self.recur()
        a._stop_after_transition_requested = True
        a._exit_after_finalize = True
        a.running = False
        a._exiting = True
        old()
        self.assertTrue(a.is_pause_transitioning)
        self.assertTrue(a._stop_after_transition_requested)
        self.assertTrue(a._exit_after_finalize)
        self.finish.assert_not_called()

    def test_control_normal_recurring(self):
        self.recur()
        self.success()

    def test_control_stale_queue_result(self):
        a = self.begin()
        a.automatic_segment_restart_result_queue.put_nowait({"restart_generation":3})
        self.success()

    def test_control_deferred_stop_delivered_once(self):
        a, _ = self.recur()
        a._stop_after_transition_requested = True
        self.finish_worker()
        self.deliver()
        self.finish.assert_called_once()
        a.start_new_segment.assert_called_once()
        a.stop_recording.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)

if __name__ == "__main__":
    unittest.main(verbosity=2)

