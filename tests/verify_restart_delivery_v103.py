"""v103 restart delivery faults; only synthetic media and GUI scheduler."""
import threading
import unittest
from unittest.mock import Mock
import verify_restart_launch_v100 as launch
import verify_restart_poll_v101 as poll

class RestartDelivery(unittest.TestCase):
    def setUp(self):
        launch.RestartLaunch.setUp(self)
        self.a = self.app
        self.a._deliver_screenshot_fallback = Mock()

    def start(self):
        launch.RestartLaunch.start(self)

    def verify_complete(self, ok=True, error=None):
        a = self.a
        self.finish.assert_called_once()
        self.assertEqual(self.finish.call_args.args[0], ok)
        self.assertEqual(self.finish.call_args.args[3], error)
        self.assertFalse(a.is_pause_transitioning)
        self.assertIsNone(a.automatic_segment_restart_thread)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        a.stop_current_segment.assert_called_once()
        self.assertEqual(a.root.worker_attempts, [])
        if ok:
            a.start_new_segment.assert_called_once()
            a.stop_recording.assert_not_called()
        else:
            a.start_new_segment.assert_not_called()
            a.stop_recording.assert_called_once()

    def publish_rejected(self, close_error=None):
        a = self.a
        q = a.automatic_segment_restart_result_queue
        q.put_nowait = Mock(side_effect=OSError("permanent publication rejection"))
        if close_error:
            a.stop_current_segment.side_effect = OSError(close_error)
            a.log_exception.side_effect = OSError("logger")
        self.assertTrue(launch.RestartLaunch.invoke(self))
        self.assertEqual(q.put_nowait.call_count, 3)
        self.assertEqual(q.qsize(), 0)
        self.finish.assert_not_called()
        a.root.deliver_current()
        a.process_hotkey_actions()
        self.verify_complete(not close_error, close_error)
        a.process_hotkey_actions()
        self.finish.assert_called_once()

    def test_permanent_publication_success(self):
        self.publish_rejected()

    def test_permanent_publication_preserves_error(self):
        self.publish_rejected("primary close failure")

    def test_control_normal(self):
        self.assertTrue(launch.RestartLaunch.invoke(self))
        self.a.root.deliver_current()
        self.verify_complete()
        self.a.process_hotkey_actions()
        self.finish.assert_called_once()

class RestartScheduler(unittest.TestCase):
    def setUp(self):
        poll.RestartPoll.setUp(self)
        self.app._deliver_screenshot_fallback = Mock()

    def start(self):
        launch.RestartLaunch.start(self)

    def finish_worker(self):
        poll.RestartPoll.finish_worker(self)

    def test_recurring_scheduler_total_rejection(self):
        a = poll.RestartPoll.begin(self)
        after = a.root.after
        def schedule(delay, callback, *args):
            if delay == 100:
                raise OSError("permanent restart poll rejection")
            return after(delay, callback, *args)
        a.root.after = Mock(side_effect=schedule)
        a.root.deliver_current()
        self.assertEqual(a.root.after.call_count, 2)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.finish.assert_not_called()
        a._stop_after_transition_requested = True
        a._exit_after_finalize = True
        self.finish_worker()
        self.assertEqual(a.automatic_segment_restart_result_queue.qsize(), 1)
        a.process_hotkey_actions()
        self.finish.assert_called_once()
        a.start_new_segment.assert_called_once()
        a.stop_recording.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)
        self.assertTrue(a._exit_after_finalize)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.assertEqual(a.root.worker_attempts, [])
        a.process_hotkey_actions()
        self.finish.assert_called_once()
        a.stop_recording.assert_called_once()

    def test_control_recurring(self):
        a = poll.RestartPoll.begin(self)
        a.root.deliver_current()
        self.finish_worker()
        a.root.deliver_current()
        self.finish.assert_called_once()
        a.start_new_segment.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)


class RestartOwnership(unittest.TestCase):
    setUp = RestartDelivery.setUp
    start = RestartDelivery.start
    verify_complete = RestartDelivery.verify_complete

    def begin_completed(self):
        self.assertTrue(launch.RestartLaunch.invoke(self))
        self.finish.assert_not_called()
        return self.a.root.pending[0][1]

    def test_pump_claims_before_specialized_poll_once(self):
        old = self.begin_completed()
        self.a.process_hotkey_actions()
        self.verify_complete()
        old()
        self.a.process_hotkey_actions()
        self.finish.assert_called_once()

    def test_three_enqueue_then_raise_deliver_once(self):
        q = self.a.automatic_segment_restart_result_queue
        put = q.put_nowait
        def fail(value):
            put(value)
            raise OSError("enqueue then reject")
        q.put_nowait = Mock(side_effect=fail)
        old = self.begin_completed()
        self.assertEqual(q.put_nowait.call_count, 3)
        self.assertEqual(q.qsize(), 3)
        self.a.process_hotkey_actions()
        self.verify_complete()
        old()
        self.a.process_hotkey_actions()
        self.finish.assert_called_once()

    def assert_replacement_inert(self, field, value):
        old = self.begin_completed()
        a = self.a
        setattr(a, field, value)
        handle = a.root.after(50, lambda: None)
        a.automatic_segment_restart_poll_job = handle
        old()
        a.process_hotkey_actions()
        self.finish.assert_not_called()
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        self.assertIsNone(vars(a).get("_restart_delivery"))

    def test_replacement_session_rejects_pending(self):
        self.assert_replacement_inert("recording_session_id", "new-session")

    def test_replacement_generation_rejects_pending(self):
        self.assert_replacement_inert("automatic_segment_restart_generation", 5)

    def test_replacement_queue_rejects_pending(self):
        import queue
        self.assert_replacement_inert("automatic_segment_restart_result_queue", queue.Queue())

    def test_foreign_thread_cannot_claim(self):
        old = self.begin_completed()
        a = self.a
        handle = a.automatic_segment_restart_poll_job
        errors = []
        def foreign():
            try:
                a._deliver_restart_fallback()
                a._poll_automatic_segment_restart_result(4)
            except Exception as exc:
                errors.append(repr(exc))
        worker = threading.Thread(target=foreign)
        worker.start()
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, [])
        self.finish.assert_not_called()
        self.assertEqual(a.automatic_segment_restart_poll_job, handle)
        a.root.deliver_current()
        self.verify_complete()

    def test_cancel_reentry_and_failure_leave_old_callback_inert(self):
        old = self.begin_completed()
        a = self.a
        def cancel(handle):
            old()
            raise OSError("cancel rejected")
        a.root.after_cancel = Mock(side_effect=cancel)
        a.log_exception.side_effect = OSError("logger")
        a.process_hotkey_actions()
        self.verify_complete()
        old()
        self.finish.assert_called_once()

    def test_shutdown_rejects_pending(self):
        old = self.begin_completed()
        a = self.a
        a.running = False
        a._exiting = True
        old()
        a._deliver_restart_fallback()
        self.finish.assert_not_called()
        self.assertIsNone(vars(a).get("_restart_delivery"))

    def test_no_delivery_before_publication_attempt_returns(self):
        a = self.a
        q = a.automatic_segment_restart_result_queue
        put = q.put_nowait
        entered = threading.Event()
        release = threading.Event()
        def blocked(value):
            put(value)
            entered.set()
            if not release.wait(5):
                raise OSError("fixture timeout")
        q.put_nowait = Mock(side_effect=blocked)
        self.assertTrue(a.request_automatic_segment_restart("video_stall", self.details))
        worker = a.automatic_segment_restart_thread
        try:
            self.assertTrue(entered.wait(2))
            a.root.deliver_current()
            a.process_hotkey_actions()
            self.finish.assert_not_called()
        finally:
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        a.process_hotkey_actions()
        self.verify_complete()


class RestartCombined(unittest.TestCase):
    setUp = RestartScheduler.setUp
    start = RestartScheduler.start
    finish_worker = RestartScheduler.finish_worker

    def test_both_transports_rejected_explicit_gui_pump(self):
        a = poll.RestartPoll.begin(self)
        a.root.after = Mock(side_effect=OSError("all after calls rejected"))
        q = a.automatic_segment_restart_result_queue
        q.put_nowait = Mock(side_effect=OSError("queue rejected"))
        a.root.deliver_current()
        self.assertEqual(a.root.after.call_count, 2)
        self.finish.assert_not_called()
        self.finish_worker()
        self.assertEqual(q.put_nowait.call_count, 3)
        a.process_hotkey_actions()
        self.finish.assert_called_once()
        a.start_new_segment.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)
        self.assertIsNone(a.automatic_segment_restart_poll_job)
        self.assertEqual(a.root.worker_attempts, [])
        a.process_hotkey_actions()
        self.finish.assert_called_once()


if __name__ == "__main__":
    unittest.main(verbosity=2)
