"""v83 RED: primary result vs cleanup failures, only mocked child processes."""
import subprocess
import unittest
from unittest.mock import Mock,patch
from screen_recorder.mixins import processes
import verify_managed_popen_v82 as v82

class CleanupRepros(unittest.TestCase):
    def owner(self):
        a=v82.RegistryRepros.owner(self)
        del a._run_owned_process
        child,meta=v82.RegistryRepros.register_fixture(self,a)
        a._spawn_owned_process=Mock(return_value=child)
        child.stdin=Mock()
        child.stdout=Mock()
        child.stderr=Mock()
        child.communicate.return_value=("fixture","")
        child.returncode=0
        child.poll.return_value=0
        return a,child,meta

    def test_run_timeout_preserves_primary_error_when_terminate_raises(self):
        a,child,meta=self.owner()
        original=subprocess.TimeoutExpired(["fixture"],1)
        child.communicate.side_effect=original
        child.poll.return_value=None
        a.terminate_process_tree=Mock(side_effect=OSError("cleanup"))
        seen=None
        try: a._run_owned_process(["fixture"],timeout=1)
        except Exception as exc: seen=exc
        self.assertIs(seen,original)
        self.assertIn(child,a.child_processes)

    def test_run_success_poll_error_does_not_replace_result(self):
        a,child,meta=self.owner()
        child.poll.side_effect=OSError("poll")
        a.log_exception.side_effect=OSError("logger")
        result=None
        try: result=a._run_owned_process(["fixture"])
        except OSError: pass
        self.assertIsInstance(result,subprocess.CompletedProcess)
        self.assertEqual(result.returncode,0)
        self.assertIn(child,a.child_processes)

    def test_run_success_failed_first_pipe_close_attempts_all_and_keeps_result(self):
        a,child,meta=self.owner()
        child.stdin.close.side_effect=OSError("stdin")
        result=None
        try: result=a._run_owned_process(["fixture"])
        except OSError: pass
        child.stdout.close.assert_called_once()
        child.stderr.close.assert_called_once()
        self.assertIsInstance(result,subprocess.CompletedProcess)
        self.assertEqual(result.stdout,"fixture")
        self.assertNotIn(child,a.child_processes)

    def test_run_failure_failed_close_does_not_mask_primary_error(self):
        a,child,meta=self.owner()
        original=PermissionError("communicate")
        child.communicate.side_effect=original
        child.stdin.close.side_effect=OSError("close")
        a.terminate_process_tree=Mock()
        seen=None
        try: a._run_owned_process(["fixture"])
        except Exception as exc: seen=exc
        self.assertIs(seen,original)
        child.stdout.close.assert_called_once()
        child.stderr.close.assert_called_once()

    def test_run_check_error_remains_called_process_error_after_cleanup_failure(self):
        a,child,meta=self.owner()
        child.returncode=child.poll.return_value=7
        child.stdout.close.side_effect=OSError("close")
        a.terminate_process_tree=Mock()
        seen=None
        try: a._run_owned_process(["fixture"],check=True)
        except Exception as exc: seen=exc
        self.assertIsInstance(seen,subprocess.CalledProcessError)
        self.assertEqual(seen.returncode,7)
        child.stderr.close.assert_called_once()

    def test_shutdown_continues_to_other_children_if_error_logger_raises(self):
        a,child,meta=self.owner()
        other=Mock(pid=77)
        a.child_processes.add(other)
        a.terminate_process_tree=Mock(side_effect=[OSError("terminate"),None])
        a.log_exception.side_effect=OSError("logger")
        try: a.force_shutdown_child_processes()
        except OSError: pass
        self.assertEqual(a.terminate_process_tree.call_count,2)
        self.assertTrue(a._process_shutdown_started)

    def test_remaining_children_logging_failure_does_not_abort_shutdown(self):
        a,child,meta=self.owner()
        a.terminate_process_tree=Mock()
        a.diagnostic_log.side_effect=OSError("logger")
        a.log_exception.side_effect=OSError("fallback")
        try: a.force_shutdown_child_processes()
        except OSError: self.fail("diagnostic aborts shutdown")
        self.assertTrue(a._process_shutdown_started)
        self.assertIn(child,a.child_processes)

    def test_late_registration_returns_owned_child_when_cleanup_and_logging_fail(self):
        a,child,meta=self.owner()
        a.child_processes.clear()
        a._process_shutdown_started=True
        a.terminate_process_tree=Mock(side_effect=OSError("cleanup"))
        a.log_exception.side_effect=OSError("logger")
        result=None
        try: result=a.register_child_process(child)
        except OSError: pass
        self.assertIs(result,child)
        self.assertIn(child,a.child_processes)

    def test_termination_diagnostic_failure_keeps_live_child_without_secondary_error(self):
        a,child,meta=self.owner()
        child.poll.return_value=None
        child.terminate.side_effect=OSError("terminate")
        child.wait.side_effect=subprocess.TimeoutExpired(["fixture"],1)
        child.kill.side_effect=OSError("kill")
        a.diagnostic_log.side_effect=OSError("logger")
        a.log_exception.side_effect=OSError("fallback")
        with patch.object(processes.subprocess,"run",return_value=Mock(returncode=1)) as taskkill:
            try: a.terminate_process_tree(child)
            except OSError: self.fail("diagnostic aborts cleanup")
        self.assertIn(child,a.child_processes)
        self.assertIs(a._process_meta[id(child)],meta)

    def test_control_normal_run_returns_result_releases_registry_and_closes_pipes(self):
        a,child,meta=self.owner()
        result=a._run_owned_process(["fixture"])
        self.assertEqual(result.returncode,0)
        self.assertEqual(result.stdout,"fixture")
        self.assertNotIn(child,a.child_processes)
        self.assertNotIn(id(child),a._process_meta)
        for stream in (child.stdin,child.stdout,child.stderr):
            stream.close.assert_called_once()

class PidFallbackRepros(unittest.TestCase):
    def owner(self):
        return CleanupRepros.owner(self)

    def test_exit_after_wait_failure_skips_pid_based_fallback(self):
        a,child,meta=self.owner()
        child.poll.side_effect=[None,0,0,0,0]
        child.wait.side_effect=subprocess.TimeoutExpired(["fixture"],1)
        with patch.object(processes.subprocess,"run",return_value=Mock(returncode=0)) as taskkill:
            a.terminate_process_tree(child)
            taskkill.assert_not_called()
        self.assertNotIn(child,a.child_processes)

    def test_unknown_poll_skips_pid_based_fallback_and_retains_owner(self):
        a,child,meta=self.owner()
        child.poll.side_effect=OSError("poll")
        child.wait.side_effect=subprocess.TimeoutExpired(["fixture"],1)
        a.log_exception.side_effect=OSError("logger")
        with patch.object(processes.subprocess,"run",return_value=Mock(returncode=1)) as taskkill:
            try: a.terminate_process_tree(child)
            except OSError: pass
            taskkill.assert_not_called()
        self.assertIn(child,a.child_processes)
        self.assertIs(a._process_meta[id(child)],meta)

    def test_final_poll_failure_does_not_escape_or_release_owner(self):
        a,child,meta=self.owner()
        def poll():
            if child.wait.call_count>=2:raise OSError("final poll")
            return None
        child.poll.side_effect=poll
        child.wait.side_effect=subprocess.TimeoutExpired(["fixture"],1)
        with patch.object(processes.subprocess,"run",return_value=Mock(returncode=1)):
            try: a.terminate_process_tree(child)
            except OSError:self.fail("final poll escaped")
        self.assertIn(child,a.child_processes)
        self.assertIs(a._process_meta[id(child)],meta)


class CleanupControls(unittest.TestCase):
    def owner(self):
        return CleanupRepros.owner(self)

    def test_live_confirmed_pid_fallback_still_attempted_then_release(self):
        a,child,meta=self.owner()
        child.poll.side_effect=[None,None,0,0,0]
        child.wait.side_effect=[subprocess.TimeoutExpired(["fixture"],1),0]
        with patch.object(processes.subprocess,"run",return_value=Mock(returncode=0)) as taskkill:
            a.terminate_process_tree(child)
            taskkill.assert_called_once()
            self.assertEqual(taskkill.call_args.args[0],["taskkill","/PID","42","/T","/F"])
        self.assertNotIn(child,a.child_processes)

    def test_exited_process_does_not_attempt_termination(self):
        a,child,meta=self.owner()
        with patch.object(processes.subprocess,"run") as taskkill:
            a.terminate_process_tree(child)
            taskkill.assert_not_called()
        child.terminate.assert_not_called()
        child.kill.assert_not_called()
        self.assertNotIn(child,a.child_processes)

    def test_wait_success_avoids_pid_fallback_and_releases(self):
        a,child,meta=self.owner()
        child.poll.side_effect=[None,0]
        child.wait.return_value=0
        with patch.object(processes.subprocess,"run") as taskkill:
            a.terminate_process_tree(child)
            taskkill.assert_not_called()
        child.terminate.assert_called_once()
        self.assertNotIn(child,a.child_processes)

    def test_poll_unknown_then_exited_skips_fallback(self):
        a,child,meta=self.owner()
        child.poll.side_effect=[OSError("initial poll"),0,0]
        child.wait.side_effect=subprocess.TimeoutExpired(["fixture"],1)
        with patch.object(processes.subprocess,"run") as taskkill:
            a.terminate_process_tree(child)
            taskkill.assert_not_called()
        self.assertNotIn(child,a.child_processes)

    def test_failed_unregistration_attempt_does_not_mask_result_or_skip_pipe_close(self):
        a,child,meta=self.owner()
        a.unregister_child_process=Mock(side_effect=OSError("registry"))
        a.log_exception.side_effect=OSError("logger")
        result=a._run_owned_process(["fixture"])
        self.assertEqual(result.returncode,0)
        self.assertIn(child,a.child_processes)
        for stream in (child.stdin,child.stdout,child.stderr):stream.close.assert_called_once()

    def test_unconfirmed_child_pipes_not_closed(self):
        a,child,meta=self.owner()
        child.poll.return_value=None
        child.communicate.side_effect=subprocess.TimeoutExpired(["fixture"],1)
        a.terminate_process_tree=Mock()
        with self.assertRaises(subprocess.TimeoutExpired):
            a._run_owned_process(["fixture"])
        self.assertIn(child,a.child_processes)
        for stream in (child.stdin,child.stdout,child.stderr):stream.close.assert_not_called()

    def test_normal_late_registration_returns_child(self):
        a,child,meta=self.owner()
        a._process_shutdown_started=True
        a.terminate_process_tree=Mock()
        self.assertIs(a.register_child_process(child),child)
        a.terminate_process_tree.assert_called_once_with(child,name="late_registration")

    def test_check_false_preserves_nonzero_and_closes_all(self):
        a,child,meta=self.owner()
        child.returncode=child.poll.return_value=13
        child.stderr.close.side_effect=OSError("close")
        result=a._run_owned_process(["fixture"])
        self.assertEqual(result.returncode,13)
        self.assertNotIn(child,a.child_processes)
        for stream in (child.stdin,child.stdout,child.stderr):stream.close.assert_called_once()

    # v82's real_owner calls self.owner(); supply the actual App-shaped fixture.
    def real_app(self,folder):
        return v82.ManagedPopenControls().real_owner(folder)

    def close_children(self,a,children):
        for process in children:
            if process.poll() is None:process.kill()
            process.wait(timeout=5)
            a.unregister_child_process(process)
            for stream in (process.stdin,process.stdout,process.stderr):
                if stream is not None:stream.close()

    def test_real_input_capture_output_and_check_success(self):
        import sys,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_app(Path(td))
            try:
                result=a.run_managed_process([sys.executable,"-c","import sys; print(sys.stdin.read())"],
                    input="fixture",capture_output=True,text=True,timeout=5,check=True,creationflags=a.creation_flags())
                self.assertEqual(result.stdout.strip(),"fixture")
                self.assertEqual(result.returncode,0)
                self.assertFalse(a.child_processes)
            finally:self.close_children(a,list(a.child_processes))

    def test_real_check_true_preserves_nonzero_error_and_releases_child(self):
        import sys,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_app(Path(td))
            try:
                with self.assertRaises(subprocess.CalledProcessError) as ctx:
                    a.run_managed_process([sys.executable,"-c","raise SystemExit(7)"],
                        check=True,capture_output=True,timeout=5,creationflags=a.creation_flags())
                self.assertEqual(ctx.exception.returncode,7)
                self.assertFalse(a.child_processes)
            finally:self.close_children(a,list(a.child_processes))

    def test_real_timeout_with_broken_logger_retains_original_error_no_owned_child(self):
        import sys,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_app(Path(td))
            try:
                with self.assertRaises(subprocess.TimeoutExpired):
                    a.run_managed_process([sys.executable,"-c","import time; time.sleep(20)"],
                        capture_output=True,timeout=0.15,creationflags=a.creation_flags())
                self.assertFalse(a.child_processes)
            finally:self.close_children(a,list(a.child_processes))

    def test_real_shutdown_continues_after_one_injected_failure(self):
        import sys,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_app(Path(td))
            children=[]
            try:
                for i in range(2):
                    children.append(a.start_managed_process([sys.executable,"-c","import time; time.sleep(20)"],
                        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=a.creation_flags()))
                terminate=a.terminate_process_tree
                def fail_one(process,**kwargs):
                    if process is children[0]:raise OSError("injected termination failure")
                    return terminate(process,**kwargs)
                a.terminate_process_tree=Mock(side_effect=fail_one)
                a.force_shutdown_child_processes()
                self.assertTrue(a._process_shutdown_started)
                self.assertEqual(a.terminate_process_tree.call_count,2)
                self.assertEqual(a.child_processes,{children[0]})
                self.assertIsNone(children[0].poll())
                self.assertIsNotNone(children[1].poll())
            finally:self.close_children(a,children)


if __name__=="__main__":
    unittest.main(verbosity=2)
