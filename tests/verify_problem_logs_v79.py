"""Future v79 RED only. All workers, dialogs and I/O fault injection mocked."""
import queue
import unittest
from unittest.mock import Mock, patch
import screen_recorder.mixins.problem_logs as mod

class ProblemLogLifecycleRepros(unittest.TestCase):
    def make_app(self):
        a=object.__new__(mod.ProblemLogsMixin)
        a._exiting=False
        a.running=True
        a.is_starting=a.is_recording=a.is_finalizing=False
        a.problem_log_size_pending=False
        a._problem_log_cleanup_token=None
        a._problem_log_cleanup_thread=None
        a.problem_logs_status_var=Mock()
        a.settings_notebook=Mock()
        a.settings_logs_tab="logs-tab"
        a.settings_notebook.select.return_value="logs-tab"
        a.should_write_problem_logs=Mock(return_value=True)
        a.get_problem_logs_retention_days=Mock(return_value=120)
        a.get_problem_logs_error_retention_days=Mock(return_value=120)
        a.log_exception=Mock()
        a.hotkey_action_queue=queue.Queue()
        return a

    def test_size_status_failure_does_not_leave_pending(self):
        a=self.make_app()
        a.problem_logs_status_var.set.side_effect=[None,RuntimeError("status failure")]
        with patch.object(mod.threading,"Thread") as thread:
            try: a.update_problem_logs_status_text()
            except RuntimeError: pass
        self.assertFalse(a.problem_log_size_pending)
        thread.assert_not_called()

    def test_size_thread_start_failure_does_not_leave_pending(self):
        a=self.make_app()
        with patch.object(mod.threading,"Thread") as thread:
            thread.return_value.start.side_effect=RuntimeError("thread start failure")
            try: a.update_problem_logs_status_text()
            except RuntimeError: pass
        self.assertFalse(a.problem_log_size_pending)

    def test_size_worker_logger_failure_delivers_terminal_result(self):
        a=self.make_app()
        fake_dir=Mock()
        fake_dir.is_dir.side_effect=OSError("cannot read log directory")
        a.log_exception.side_effect=OSError("diagnostic write failed")
        with patch.object(mod,"LOGS_DIR",fake_dir):
            try: a.measure_problem_log_size()
            except OSError: pass
        self.assertFalse(a.hotkey_action_queue.empty(),"size worker must deliver terminal result")

    def test_cleanup_thread_constructor_failure_releases_token(self):
        a=self.make_app()
        with patch.object(mod.threading,"Thread",side_effect=RuntimeError("constructor failed")), patch.object(mod,"messagebox"):
            try: a.start_problem_log_cleanup(reason="manual")
            except RuntimeError: pass
        self.assertIsNone(a._problem_log_cleanup_token)
        self.assertIsNone(a._problem_log_cleanup_thread)

    def test_cleanup_worker_logger_failure_delivers_error_result(self):
        a=self.make_app()
        token=object()
        a.cleanup_problem_logs=Mock(side_effect=OSError("cleanup failed"))
        a.log_exception.side_effect=OSError("diagnostic write failed")
        try: a.problem_log_cleanup_worker(token,"manual",False,(120,120))
        except OSError: pass
        self.assertFalse(a.hotkey_action_queue.empty(),"cleanup worker must deliver terminal result")
        action,observed,reason,stats=a.hotkey_action_queue.get_nowait()
        self.assertEqual(action,"problem_log_cleanup_finished")
        self.assertIs(observed,token)
        self.assertEqual(reason,"manual")
        self.assertGreater(stats["errors"],0)

    def test_cleanup_completion_refresh_failure_preserves_warning(self):
        a=self.make_app()
        token=object()
        a._problem_log_cleanup_token=token
        a._problem_log_cleanup_thread=Mock()
        a.update_problem_logs_status_text=Mock(side_effect=RuntimeError("status refresh failed"))
        with patch.object(mod,"messagebox") as dialogs:
            try: a.finish_problem_log_cleanup(token,"manual",{"errors":1})
            except RuntimeError: pass
        self.assertIsNone(a._problem_log_cleanup_token)
        self.assertIsNone(a._problem_log_cleanup_thread)
        dialogs.showwarning.assert_called_once()

from pathlib import Path
import tempfile
import threading
from screen_recorder import gui_dispatch


class ProblemLogLifecycleControls(unittest.TestCase):
    def make_app(self):
        return ProblemLogLifecycleRepros.make_app(self)

    def test_initial_status_failure_does_not_claim(self):
        a = self.make_app()
        a.problem_logs_status_var.set.side_effect = RuntimeError("initial status")
        with patch.object(mod.threading, "Thread") as thread:
            with self.assertRaises(RuntimeError):
                a.update_problem_logs_status_text()
        self.assertFalse(a.problem_log_size_pending)
        thread.assert_not_called()

    def test_size_constructor_and_logger_failure_retry(self):
        a = self.make_app()
        a.log_exception.side_effect = OSError("logger")
        with patch.object(mod.threading, "Thread", side_effect=RuntimeError("constructor")):
            a.update_problem_logs_status_text()
        self.assertFalse(a.problem_log_size_pending)
        self.assertIsNone(a._problem_log_size_token)
        with patch.object(mod.threading, "Thread") as thread:
            a.update_problem_logs_status_text()
            thread.return_value.start.assert_called_once()
        self.assertTrue(a.problem_log_size_pending)

    def test_size_start_and_status_retry_failure(self):
        a = self.make_app()
        a.log_exception.side_effect = OSError("logger")
        a.problem_logs_status_var.set.side_effect = [None, None, RuntimeError("failure status")]
        with patch.object(mod.threading, "Thread") as thread:
            thread.return_value.start.side_effect = RuntimeError("start")
            a.update_problem_logs_status_text()
        self.assertFalse(a.problem_log_size_pending)
        self.assertIsNone(a._problem_log_size_token)
        self.assertEqual(a.log_exception.call_count, 2)

    def test_size_success_real_worker_and_gui_queue(self):
        a = self.make_app()
        owner = threading.get_ident()
        def status(_text):
            self.assertEqual(threading.get_ident(), owner)
        a.problem_logs_status_var.set.side_effect = status
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "file").write_bytes(b"abc")
            (root / "folder").mkdir()
            (root / "folder" / "data").write_bytes(b"defgh")
            with patch.object(mod, "LOGS_DIR", root):
                a.update_problem_logs_status_text()
                action = a.hotkey_action_queue.get(timeout=3)
                self.assertEqual(action[:3], ("problem_log_size", 2, 8))
                self.assertIs(action[3], a._problem_log_size_token)
                a.hotkey_action_queue.put(action)
                gui_dispatch.drain(a)
        self.assertFalse(a.problem_log_size_pending)
        self.assertIsNone(a._problem_log_size_token)
        self.assertIn("2", a.problem_logs_status_var.set.call_args.args[0])

    def test_size_worker_unexpected_error_is_terminal(self):
        a = self.make_app()
        token = object()
        a._problem_log_size_token = token
        a.problem_log_size_pending = True
        root = Mock()
        root.is_dir.side_effect = RuntimeError("unexpected")
        a.log_exception.side_effect = OSError("logger")
        with patch.object(mod, "LOGS_DIR", root):
            a.measure_problem_log_size(token)
        self.assertEqual(a.hotkey_action_queue.queue[0], ("problem_log_size", 0, None, token))
        gui_dispatch.drain(a)
        self.assertFalse(a.problem_log_size_pending)
        self.assertNotIn("0.00", a.problem_logs_status_var.set.call_args.args[0])

    def test_size_gui_failure_releases_owner(self):
        a = self.make_app()
        token = object()
        a._problem_log_size_token = token
        a.problem_log_size_pending = True
        a.problem_logs_status_var.set.side_effect = RuntimeError("status")
        a.hotkey_action_queue.put(("problem_log_size", 3, 10, token))
        gui_dispatch.drain(a)
        self.assertFalse(a.problem_log_size_pending)
        self.assertIsNone(a._problem_log_size_token)
        a.log_exception.assert_called_once()

    def test_size_duplicate_and_stale_results(self):
        a = self.make_app()
        with patch.object(mod.threading, "Thread") as thread:
            a.update_problem_logs_status_text()
            old = a._problem_log_size_token
            a.update_problem_logs_status_text()
            self.assertEqual(thread.call_count, 1)
            a.apply_problem_log_size(1, 10, old)
            a.update_problem_logs_status_text()
            new = a._problem_log_size_token
            self.assertIsNot(old, new)
            a.problem_logs_status_var.reset_mock()
            a.apply_problem_log_size(99, 99, old)
            a.apply_problem_log_size(99, 99)
            self.assertIs(a._problem_log_size_token, new)
            self.assertTrue(a.problem_log_size_pending)
            a.problem_logs_status_var.set.assert_not_called()
            a.apply_problem_log_size(2, 20, new)
            a.apply_problem_log_size(99, 99, new)
            a.problem_logs_status_var.set.assert_called_once()
            self.assertFalse(a.problem_log_size_pending)

    def test_size_500_replacement_cycles(self):
        a = self.make_app()
        with patch.object(mod.threading, "Thread") as thread:
            old = object()
            for i in range(500):
                a.update_problem_logs_status_text()
                token = a._problem_log_size_token
                a.apply_problem_log_size(100, 100, old)
                self.assertIs(a._problem_log_size_token, token)
                self.assertTrue(a.problem_log_size_pending)
                a.apply_problem_log_size(i, i, token)
                self.assertFalse(a.problem_log_size_pending)
                old = token
            self.assertEqual(thread.call_count, 500)

    def test_size_shutdown_rejects_new_work(self):
        a = self.make_app()
        a._exiting = True
        with patch.object(mod.threading, "Thread") as thread:
            a.update_problem_logs_status_text()
        thread.assert_not_called()
        a.problem_logs_status_var.set.assert_not_called()

    def test_size_shutdown_during_pending_status(self):
        a = self.make_app()
        def status(_text):
            if a.problem_log_size_pending:
                a._exiting = True
        a.problem_logs_status_var.set.side_effect = status
        with patch.object(mod.threading, "Thread") as thread:
            a.update_problem_logs_status_text()
        thread.assert_not_called()
        self.assertFalse(a.problem_log_size_pending)
        self.assertIsNone(a._problem_log_size_token)

    def test_size_late_result_during_shutdown(self):
        a = self.make_app()
        token = object()
        a._problem_log_size_token = token
        a.problem_log_size_pending = True
        a.running = False
        a.apply_problem_log_size(10, 100, token)
        self.assertFalse(a.problem_log_size_pending)
        a.problem_logs_status_var.set.assert_not_called()

    def test_cleanup_failed_start_and_logger_retry(self):
        a = self.make_app()
        a.log_exception.side_effect = OSError("logger")
        with patch.object(mod.threading, "Thread") as thread, patch.object(mod, "messagebox") as dialogs:
            thread.return_value.start.side_effect = RuntimeError("start")
            a.start_problem_log_cleanup()
            dialogs.showerror.assert_called_once()
            self.assertIsNone(a._problem_log_cleanup_token)
            self.assertIsNone(a._problem_log_cleanup_thread)
            thread.return_value.start.side_effect = None
            a.start_problem_log_cleanup()
            self.assertIsNotNone(a._problem_log_cleanup_token)

    def test_cleanup_auto_start_failure_has_no_dialog(self):
        a = self.make_app()
        with patch.object(mod.threading, "Thread", side_effect=RuntimeError("constructor")), patch.object(mod, "messagebox") as dialogs:
            a.start_problem_log_cleanup(reason="auto_start")
        self.assertIsNone(a._problem_log_cleanup_token)
        dialogs.showerror.assert_not_called()

    def test_cleanup_busy_and_shutdown_gates(self):
        for name, value in (("is_starting", True), ("is_recording", True),
                            ("is_finalizing", True), ("_exiting", True), ("running", False)):
            with self.subTest(name=name):
                a = self.make_app()
                setattr(a, name, value)
                with patch.object(mod.threading, "Thread") as thread:
                    a.start_problem_log_cleanup()
                thread.assert_not_called()
                self.assertIsNone(a._problem_log_cleanup_token)

    def test_cleanup_worker_snapshot_and_duplicate_real_thread(self):
        a = self.make_app()
        started = threading.Event()
        release = threading.Event()
        main_id = threading.get_ident()
        observed = []
        def cleanup(**kwargs):
            observed.append((threading.get_ident(), kwargs))
            started.set()
            if not release.wait(3):
                raise TimeoutError("test release")
            return {"errors": 0, "deleted": 0}
        a.cleanup_problem_logs = Mock(side_effect=cleanup)
        a.update_problem_logs_status_text = Mock()
        with patch.object(mod, "messagebox") as dialogs:
            a.start_problem_log_cleanup(reason="manual", delete_all=True)
            worker = a._problem_log_cleanup_thread
            try:
                self.assertTrue(started.wait(3))
                token = a._problem_log_cleanup_token
                a.get_problem_logs_retention_days.return_value = 10
                for _ in range(20):
                    a.start_problem_log_cleanup()
                self.assertIs(a._problem_log_cleanup_token, token)
                self.assertIs(a._problem_log_cleanup_thread, worker)
            finally:
                release.set()
                worker.join(3)
            self.assertFalse(worker.is_alive())
            self.assertEqual(len(observed), 1)
            self.assertNotEqual(observed[0][0], main_id)
            self.assertEqual(observed[0][1], dict(reason="manual", delete_all=True,
                                                  retention_days=(120, 120), stop_if_busy=True))
            gui_dispatch.drain(a)
            dialogs.showinfo.assert_called_once()
            self.assertIsNone(a._problem_log_cleanup_token)
            self.assertIsNone(a._problem_log_cleanup_thread)

    def test_cleanup_stale_duplicate_and_none_tokens(self):
        a = self.make_app()
        a.update_problem_logs_status_text = Mock()
        token = object()
        a._problem_log_cleanup_token = token
        a._problem_log_cleanup_thread = Mock()
        with patch.object(mod, "messagebox") as dialogs:
            a.finish_problem_log_cleanup(object(), "manual", {"errors": 1})
            a.finish_problem_log_cleanup(None, "manual", {"errors": 1})
            self.assertIs(a._problem_log_cleanup_token, token)
            a.update_problem_logs_status_text.assert_not_called()
            a.finish_problem_log_cleanup(token, "manual", {"errors": 1})
            a.finish_problem_log_cleanup(token, "manual", {"errors": 1})
            a.finish_problem_log_cleanup(None, "manual", {"errors": 1})
            dialogs.showwarning.assert_called_once()
            dialogs.showinfo.assert_not_called()

    def test_cleanup_refresh_and_logger_failure_still_warns(self):
        a = self.make_app()
        token = object()
        a._problem_log_cleanup_token = token
        a.update_problem_logs_status_text = Mock(side_effect=RuntimeError("status"))
        a.log_exception.side_effect = OSError("logger")
        a.cleanup_problem_logs = Mock(side_effect=OSError("cleanup"))
        a.problem_log_cleanup_worker(token, "manual", False, (120, 120))
        with patch.object(mod, "messagebox") as dialogs:
            gui_dispatch.drain(a)
        dialogs.showwarning.assert_called_once()
        dialogs.showinfo.assert_not_called()
        self.assertIsNone(a._problem_log_cleanup_token)

    def test_cleanup_shutdown_during_refresh_no_dialog(self):
        a = self.make_app()
        token = object()
        a._problem_log_cleanup_token = token
        def close():
            a._exiting = True
            a.running = False
        a.update_problem_logs_status_text = Mock(side_effect=close)
        with patch.object(mod, "messagebox") as dialogs:
            a.finish_problem_log_cleanup(token, "manual", {"errors": 1})
        self.assertEqual(dialogs.mock_calls, [])
        self.assertIsNone(a._problem_log_cleanup_token)

    def test_cleanup_cancel_and_error_are_not_success(self):
        for stats, expected in (({"cancelled": True}, "showinfo"),
                                ({"cancelled": True, "errors": 1}, "showwarning")):
            a = self.make_app()
            a.update_problem_logs_status_text = Mock()
            token = object()
            a._problem_log_cleanup_token = token
            with patch.object(mod, "messagebox") as dialogs:
                a.finish_problem_log_cleanup(token, "manual", stats)
                self.assertEqual(dialogs.mock_calls[0][0], expected)
                self.assertEqual(len(dialogs.mock_calls), 1)
                self.assertNotIn("Удалено объектов", dialogs.mock_calls[0].args[1])

    def test_cleanup_synthetic_active_and_recording_start_guards(self):
        a = self.make_app()
        a.diagnostic_log = Mock()
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            active = root / "2020-01-01_00-00-00"
            old = root / "2020-01-02_00-00-00"
            for folder in (active, old):
                folder.mkdir()
                (folder / "test.txt").write_bytes(b"fixture")
            a.current_session_log_dir = active
            def size(_path):
                a.is_recording = True
                return 7
            a._path_size_bytes = Mock(side_effect=size)
            with patch.object(mod, "LOGS_DIR", root):
                stats = a.cleanup_problem_logs(retention_days=(1, 1), stop_if_busy=True)
            self.assertTrue(stats["cancelled"])
            self.assertEqual(stats["deleted"], 0)
            self.assertTrue(active.exists())
            self.assertTrue(old.exists())


    def test_idle_untagged_size_result_is_ignored(self):
        a = self.make_app()
        a.apply_problem_log_size(99, 99)
        a.problem_logs_status_var.set.assert_not_called()

    def test_cleanup_rechecks_state_after_settings_snapshot(self):
        a = self.make_app()
        def settings():
            a.is_recording = True
            return 120
        a.get_problem_logs_retention_days.side_effect = settings
        with patch.object(mod.threading, "Thread") as thread:
            a.start_problem_log_cleanup()
        thread.assert_not_called()
        self.assertIsNone(a._problem_log_cleanup_token)


if __name__=="__main__":
    unittest.main(verbosity=2)
