"""Recording worker-to-GUI handoff. No actual Tk, capture, or devices."""
import queue
import threading
import unittest
from unittest.mock import Mock
import verify_recording_publication as publication


class Scheduler:
    def __init__(self, reject_worker):
        self.gui = threading.get_ident()
        self.reject_worker = reject_worker
        self.worker_attempts = []
        self.pending = []
        self.serial = 0

    def after(self, delay, callback, *args):
        if threading.get_ident() != self.gui:
            self.worker_attempts.append(callback)
            if self.reject_worker:
                raise RuntimeError("foreign thread may not call Tk")
        self.serial += 1
        self.pending.append((self.serial, lambda: callback(*args)))
        return self.serial

    def after_cancel(self, handle):
        self.pending = [(k, cb) for k, cb in self.pending if k != handle]

    def deliver_current(self):
        items, self.pending = self.pending, []
        for _, cb in items:
            cb()


class BrokenQueue(queue.Queue):
    def __init__(self, enqueue_before_raise=False):
        super().__init__()
        self.enqueue_before_raise = enqueue_before_raise

    def put_nowait(self, value):
        if self.enqueue_before_raise:
            super().put_nowait(value)
        raise RuntimeError("injected result queue failure")


class WorkerHandoff(unittest.TestCase):
    def setUp(self):
        publication.RecordingPublication.setUp(self)
        a = self.app
        a.running = True
        a._exiting = False
        a.is_finalizing = True
        a.is_recording = True
        a.is_paused = False
        a.is_pause_transitioning = False
        a.hotkey_action_queue = queue.Queue()
        a.hotkey_poll_job = None
        a.get_ffprobe_path = lambda: "mock-ffprobe"
        a.log_exception = Mock()
        a.stop_cursor_highlight_overlay = Mock()
        self.deliveries = []
        a._finish_stop_recording = Mock(side_effect=lambda *result: self.deliveries.append((threading.get_ident(), result)))

    def worker(self, strict=True):
        a = self.app
        a.root = Scheduler(strict)
        errors = []
        def execute():
            try:
                a._stop_recording_worker(False)
            except Exception as exc:
                errors.append(repr(exc))
        t = threading.Thread(target=execute)
        t.start()
        t.join(5)
        self.assertFalse(t.is_alive(), "synthetic worker did not finish")
        self.assertEqual(errors, [])
        self.assertTrue(a.stopped)

    def pump(self):
        self.app.root.deliver_current()
        self.app.process_hotkey_actions()

    def success(self):
        a = self.app
        self.assertTrue(a.output_path.is_file())
        self.assertEqual(a.output_path.read_bytes(), b"new video")
        self.assertEqual(self.deliveries, [(threading.get_ident(), (True, None, None))])

    def fail_validation(self):
        self.app.validate_final_timing_summary = Mock(side_effect=RuntimeError("bad timing"))

    def failure(self):
        a = self.app
        self.assertFalse(a.output_path.exists())
        self.assertTrue(a.segments[0].is_file())
        self.assertEqual(len(self.deliveries), 1)
        ident, result = self.deliveries[0]
        self.assertEqual(ident, threading.get_ident())
        self.assertFalse(result[0])
        self.assertIn("bad timing", result[1])

    def test_worker_must_not_call_tk(self):
        self.worker()
        self.assertEqual(self.app.root.worker_attempts, [], "worker made Tk scheduling calls")

    def test_success_delivered_despite_worker_tk_rejection(self):
        self.worker()
        self.pump()
        self.success()

    def test_failure_delivered_despite_worker_tk_rejection(self):
        self.fail_validation()
        self.worker()
        self.pump()
        self.failure()

    def test_queue_rejection_has_gui_fallback(self):
        self.app.hotkey_action_queue = BrokenQueue()
        self.worker()
        self.pump()
        self.success()

    def test_enqueue_then_raise_has_one_terminal_delivery(self):
        self.app.hotkey_action_queue = BrokenQueue(True)
        self.worker()
        self.pump()
        self.pump()
        self.success()

    def test_stale_worker_result_cannot_finish_other_session(self):
        self.worker(strict=False)
        self.app.recording_session_id = "other-session"
        self.app.is_finalizing = True
        self.pump()
        self.app._finish_stop_recording.assert_not_called()
        self.app.stop_cursor_highlight_overlay.assert_not_called()

    def test_shutdown_invalidates_delayed_overlay_action(self):
        self.worker(strict=False)
        self.app.running = False
        self.app._exiting = True
        self.pump()
        self.app.stop_cursor_highlight_overlay.assert_not_called()

    def test_control_success_delivered_on_gui_with_permissive_scheduler(self):
        self.worker(strict=False)
        self.assertEqual(self.deliveries, [])
        self.pump()
        self.success()

    def test_control_real_validation_failure_on_gui(self):
        self.fail_validation()
        self.worker(strict=False)
        self.pump()
        self.failure()


    def test_shutdown_invalidates_terminal_delivery(self):
        self.worker(strict=False)
        self.app.running = False
        self.app._exiting = True
        self.pump()
        self.app._finish_stop_recording.assert_not_called()

    def test_queue_and_logger_failure_keep_terminal_result(self):
        self.app.hotkey_action_queue = BrokenQueue()
        self.app.log_exception.side_effect = OSError("logger")
        self.worker()
        self.pump()
        self.success()

    def test_overlay_handler_failure_cannot_strand_completion(self):
        self.app.stop_cursor_highlight_overlay.side_effect = OSError("overlay")
        self.worker(strict=False)
        try:
            self.pump()
        except OSError as exc:
            self.fail("overlay escaped: " + repr(exc))
        self.success()

    def test_replayed_queued_events_deliver_once(self):
        a = self.app
        self.worker()
        events = []
        while not a.hotkey_action_queue.empty():
            events.append(a.hotkey_action_queue.get_nowait())
        self.assertEqual(len(events), 2)
        for event in events + events:
            a.hotkey_action_queue.put_nowait(event)
        self.pump()
        self.success()
        a.stop_cursor_highlight_overlay.assert_called_once()

    def test_control_no_completion_before_gui_pump(self):
        self.worker(strict=False)
        self.app._finish_stop_recording.assert_not_called()
        self.pump()
        self.success()



if __name__ == "__main__":
    unittest.main(verbosity=2)
