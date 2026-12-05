"""Restart worker publication faults; synthetic media operations only."""
import queue
import threading
import unittest
from unittest.mock import Mock, patch
import verify_restart_launch_v100 as launch


class RestartWorker(unittest.TestCase):
    def setUp(self):
        launch.RestartLaunch.setUp(self)
        self.q = self.app.automatic_segment_restart_result_queue
        self.put = self.q.put_nowait
        self.get = self.q.get_nowait

    def start(self):
        launch.RestartLaunch.start(self)

    def invoke(self):
        self.escaped = []
        with patch.object(threading, "excepthook",
                          side_effect=lambda args: self.escaped.append(args.exc_value)):
            self.assertTrue(launch.RestartLaunch.invoke(self))
        self.assertEqual(self.app.root.worker_attempts, [])
        self.app.stop_current_segment.assert_called_once()

    def success(self):
        launch.RestartLaunch.success(self)
        self.assertEqual(self.escaped, [])
        self.app._poll_automatic_segment_restart_result(4)
        self.finish.assert_called_once()

    def failed_close(self, message):
        a = self.app
        a.root.deliver_current()
        self.finish.assert_called_once()
        self.assertFalse(self.finish.call_args.args[0])
        self.assertEqual(self.finish.call_args.args[3], message)
        a.start_new_segment.assert_not_called()
        a.stop_recording.assert_called_once()
        self.assertFalse(a.is_pause_transitioning)
        self.assertEqual(self.escaped, [])
        self.assertEqual(a.root.worker_attempts, [])

    def inject_put(self, failures):
        calls = iter(failures)
        def put(value):
            mode = next(calls, "normal")
            if mode == "error":
                raise OSError("publish rejected")
            if mode == "full":
                raise queue.Full
            if mode == "after":
                self.put(value)
                raise OSError("publish after enqueue")
            return self.put(value)
        self.q.put_nowait = Mock(side_effect=put)

    def fill_during_close(self):
        def close():
            self.worker_threads.append(threading.get_ident())
            for i in range(8):
                self.put({"restart_generation": 3, "id": i})
        self.app.stop_current_segment.side_effect = close

    def test_control_normal(self):
        self.invoke()
        self.success()

    def test_control_full_stale_queue(self):
        self.fill_during_close()
        self.invoke()
        self.success()

    def test_control_stop_failure(self):
        self.app.stop_current_segment.side_effect = OSError("primary close")
        self.invoke()
        self.failed_close("primary close")

    def test_transient_publication_failure(self):
        self.inject_put(["error"])
        self.invoke()
        self.success()

    def test_transient_publication_and_logger_failure(self):
        self.inject_put(["error"])
        self.app.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.success()

    def test_full_then_transient_publication_failure(self):
        self.fill_during_close()
        self.inject_put(["full", "error"])
        self.invoke()
        self.success()

    def test_full_then_empty_eviction_race(self):
        self.inject_put(["full"])
        self.invoke()
        self.success()

    def test_full_then_transient_eviction_failure(self):
        self.fill_during_close()
        def get():
            if threading.get_ident() != self.gui and not getattr(self, "failed_get", False):
                self.failed_get = True
                raise OSError("eviction failed")
            return self.get()
        self.q.get_nowait = Mock(side_effect=get)
        self.invoke()
        self.success()

    def test_enqueue_then_raise_not_double_delivered(self):
        self.inject_put(["after"])
        self.invoke()
        self.success()

    def test_failed_close_diagnostic_preserves_primary_error(self):
        self.app.stop_current_segment.side_effect = OSError("primary close")
        self.app.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.failed_close("primary close")

    def test_failed_commit_diagnostic_preserves_primary_error(self):
        self.app.commit_current_segment_duration.side_effect = OSError("primary commit")
        self.app.log_exception.side_effect = OSError("logger")
        self.invoke()
        self.failed_close("primary commit")

    def test_failed_close_transient_publication(self):
        self.app.stop_current_segment.side_effect = OSError("primary close")
        self.inject_put(["error"])
        self.invoke()
        self.failed_close("primary close")


if __name__ == "__main__":
    unittest.main(verbosity=2)
