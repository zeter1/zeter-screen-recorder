"""Next v82 RED: managed Popen logging/ownership. Spawn and diagnostics are mocked."""
import unittest
from unittest.mock import Mock
import verify_preflight_v81 as v81

class ManagedPopenRepros(unittest.TestCase):
    def owner(self):
        a=v81.ManagedRunRepros.owner(self)
        a._spawn_owned_process=Mock(return_value=Mock(pid=1234))
        return a

    def test_start_diagnostic_failure_does_not_skip_spawn(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("start diagnostic")
        result=None
        try: result=a.start_managed_process(["ffmpeg","-version"])
        except OSError: pass
        a._spawn_owned_process.assert_called_once()
        self.assertIs(result,a._spawn_owned_process.return_value)

    def test_start_ffmpeg_log_failure_does_not_skip_spawn(self):
        a=self.owner()
        a.append_ffmpeg_problem_log.side_effect=OSError("ffmpeg log")
        result=None
        try: result=a.start_managed_process(["ffmpeg","-version"])
        except OSError: pass
        a._spawn_owned_process.assert_called_once()
        self.assertIs(result,a._spawn_owned_process.return_value)

    def test_started_logger_failure_does_not_lose_child_reference(self):
        a=self.owner()
        a.diagnostic_log.side_effect=[None,OSError("started logger")]
        result=None
        try: result=a.start_managed_process(["ffmpeg","-version"])
        except OSError: pass
        a._spawn_owned_process.assert_called_once()
        self.assertIs(result,a._spawn_owned_process.return_value)

    def test_command_formatting_failure_does_not_skip_spawn(self):
        a=self.owner()
        a.command_to_log_text.side_effect=ValueError("command formatting")
        result=None
        try: result=a.start_managed_process(["ffmpeg","-version"])
        except ValueError: pass
        a._spawn_owned_process.assert_called_once()
        self.assertIs(result,a._spawn_owned_process.return_value)

    def test_stream_formatting_failure_does_not_skip_spawn(self):
        a=self.owner()
        a.stream_to_log_text.side_effect=ValueError("stream formatting")
        result=None
        try: result=a.start_managed_process(["ffmpeg","-version"])
        except ValueError: pass
        a._spawn_owned_process.assert_called_once()
        self.assertIs(result,a._spawn_owned_process.return_value)

    def test_failed_spawn_diagnostic_preserves_primary_error(self):
        a=self.owner()
        original=PermissionError("spawn failure")
        a._spawn_owned_process.side_effect=original
        a.diagnostic_log.side_effect=[None,OSError("failure logger")]
        seen=None
        try: a.start_managed_process(["ffmpeg","-version"])
        except Exception as exc: seen=exc
        self.assertIs(seen,original)

    def test_failed_spawn_ffmpeg_log_preserves_primary_error(self):
        a=self.owner()
        original=PermissionError("spawn failure")
        a._spawn_owned_process.side_effect=original
        a.append_ffmpeg_problem_log.side_effect=[None,OSError("failure logger")]
        seen=None
        try: a.start_managed_process(["ffmpeg","-version"])
        except Exception as exc: seen=exc
        self.assertIs(seen,original)

    def test_failed_spawn_problem_log_preserves_primary_error(self):
        a=self.owner()
        original=PermissionError("spawn failure")
        a._spawn_owned_process.side_effect=original
        a.append_problem_error.side_effect=OSError("failure logger")
        seen=None
        try: a.start_managed_process(["ffmpeg","-version"])
        except Exception as exc: seen=exc
        self.assertIs(seen,original)

    def test_control_success_keeps_metadata_and_returns_owned_child(self):
        a=self.owner()
        command=["ffmpeg","-version"]
        result=a.start_managed_process(command,expected_returncodes=(0,1),stdin=None)
        a._spawn_owned_process.assert_called_once()
        args=a._spawn_owned_process.call_args.args
        self.assertEqual(args[0],command)
        self.assertIn("stdin",args[1])
        self.assertNotIn("expected_returncodes",args[1])
        self.assertEqual(args[2]["expected_returncodes"],(0,1))
        self.assertEqual(args[2]["process_log_id"],123)
        self.assertEqual(args[2]["command"],"synthetic command")
        self.assertIs(result,a._spawn_owned_process.return_value)

class RegistryRepros(unittest.TestCase):
    def owner(self):
        import threading
        a=v81.ManagedRunRepros.owner(self)
        a.child_processes_lock=threading.Lock()
        a.child_processes=set()
        a._process_meta={}
        a._process_shutdown_started=False
        return a

    def register_fixture(self,a):
        child=Mock(pid=42)
        child.poll.return_value=None
        metadata={"process_log_id":4,"command":"fixture","expected_returncodes":(0,)}
        a.child_processes.add(child)
        a._process_meta[id(child)]=metadata
        return child,metadata

    def test_unregister_live_child_keeps_ownership_and_metadata(self):
        a=self.owner()
        child,meta=self.register_fixture(a)
        a.unregister_child_process(child)
        self.assertIn(child,a.child_processes)
        self.assertIs(a._process_meta[id(child)],meta)
        self.assertFalse(any(c.args[0]=="subprocess_popen_finish" for c in a.diagnostic_log.call_args_list))

    def test_poll_failure_keeps_ownership_even_if_logger_broken(self):
        a=self.owner()
        child,meta=self.register_fixture(a)
        child.poll.side_effect=OSError("poll failed")
        a.log_exception.side_effect=OSError("logger")
        a.unregister_child_process(child)
        self.assertIn(child,a.child_processes)
        self.assertIs(a._process_meta[id(child)],meta)

    def test_registry_failure_does_not_escape_via_optional_logger(self):
        a=self.owner()
        child,meta=self.register_fixture(a)
        child.poll.return_value=0
        a._process_registry=Mock(side_effect=OSError("registry"))
        a.log_exception.side_effect=OSError("logger")
        try: a.unregister_child_process(child)
        except OSError: self.fail("secondary logger escaped")
        self.assertIn(child,a.child_processes)
        self.assertIs(a._process_meta[id(child)],meta)

    def test_control_exited_child_releases_ownership_and_emits_finish_once(self):
        a=self.owner()
        child,meta=self.register_fixture(a)
        child.poll.return_value=0
        a.unregister_child_process(child)
        a.unregister_child_process(child)
        self.assertNotIn(child,a.child_processes)
        self.assertNotIn(id(child),a._process_meta)
        finish=[c for c in a.diagnostic_log.call_args_list if c.args[0]=="subprocess_popen_finish"]
        self.assertEqual(len(finish),1)
        self.assertEqual(finish[0].args[1]["returncode"],0)
        self.assertTrue(finish[0].args[1]["expected_returncode"])


class ManagedPopenControls(unittest.TestCase):
    def owner(self):
        return ManagedPopenRepros.owner(self)

    def test_log_id_failure_preserves_spawn_and_metadata(self):
        a=self.owner()
        a._next_process_log_id.side_effect=OSError("log id")
        child=a.start_managed_process(["ffmpeg","-version"])
        self.assertIs(child,a._spawn_owned_process.return_value)
        meta=a._spawn_owned_process.call_args.args[2]
        self.assertIsNone(meta["process_log_id"])
        self.assertEqual(meta["name"],"ffmpeg")

    def test_classifier_failure_preserves_handle(self):
        a=self.owner()
        a.is_ffmpeg_related_command.side_effect=OSError("classification")
        self.assertIs(a.start_managed_process(["ffmpeg","-version"]),a._spawn_owned_process.return_value)
        a._spawn_owned_process.assert_called_once()

    def test_invalid_expected_codes_preserve_original_default(self):
        a=self.owner()
        a.start_managed_process(["ffmpeg","-version"],expected_returncodes=("bad",))
        self.assertEqual(a._spawn_owned_process.call_args.args[2]["expected_returncodes"],(0,))

    def test_all_loggers_fail_but_spawn_once_and_deliver_handle(self):
        a=self.owner()
        for name in ("diagnostic_log","append_ffmpeg_problem_log","append_problem_error","log_exception"):
            getattr(a,name).side_effect=OSError(name)
        child=a.start_managed_process(["ffmpeg","-version"])
        self.assertIs(child,a._spawn_owned_process.return_value)
        a._spawn_owned_process.assert_called_once()

    def test_all_loggers_fail_but_original_spawn_failure_survives(self):
        a=self.owner()
        for name in ("diagnostic_log","append_ffmpeg_problem_log","append_problem_error","log_exception"):
            getattr(a,name).side_effect=OSError(name)
        error=PermissionError("primary spawn failure")
        a._spawn_owned_process.side_effect=error
        with self.assertRaises(PermissionError) as ctx:
            a.start_managed_process(["ffmpeg","-version"])
        self.assertIs(ctx.exception,error)
        a._spawn_owned_process.assert_called_once()

    def test_independent_ffmpeg_log_attempt_after_start_event_failure(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("diagnostic")
        a.start_managed_process(["ffmpeg","-version"])
        a.append_ffmpeg_problem_log.assert_called_once()
        self.assertEqual(a.append_ffmpeg_problem_log.call_args.args[0],"Popen start")

    def test_independent_error_log_after_both_start_and_failure_event_errors(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("diagnostic")
        a.append_ffmpeg_problem_log.side_effect=OSError("ffmpeg log")
        a._spawn_owned_process.side_effect=PermissionError("spawn")
        with self.assertRaises(PermissionError):
            a.start_managed_process(["ffmpeg","-version"])
        a.append_problem_error.assert_called_once()
        self.assertEqual(a.append_problem_error.call_args.args[0],"subprocess_popen_failed")

    def test_explicit_cwd_and_pipe_parameters_are_preserved(self):
        import subprocess
        a=self.owner()
        command=["ffmpeg","-version"]
        a.start_managed_process(command,cwd="fixture",stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL,text=True,encoding="utf-8",creationflags=7,
                                expected_returncodes=(0,1))
        args=a._spawn_owned_process.call_args.args
        self.assertIs(args[0],command)
        self.assertEqual(args[1],dict(cwd="fixture",stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL,text=True,encoding="utf-8",creationflags=7))
        self.assertEqual(args[2]["expected_returncodes"],(0,1))

    def test_finish_event_failure_does_not_restore_released_registry(self):
        a=RegistryRepros.owner(self)
        child,meta=RegistryRepros.register_fixture(self,a)
        child.poll.return_value=0
        a.diagnostic_log.side_effect=OSError("finish")
        a.log_exception.side_effect=OSError("fallback")
        a.unregister_child_process(child)
        self.assertNotIn(child,a.child_processes)
        self.assertNotIn(id(child),a._process_meta)

    def test_poll_failure_then_exit_can_retry_release(self):
        a=RegistryRepros.owner(self)
        child,meta=RegistryRepros.register_fixture(self,a)
        child.poll.side_effect=[OSError("poll"),None,7]
        for i in range(2):
            a.unregister_child_process(child)
            self.assertIn(child,a.child_processes)
            self.assertIs(a._process_meta[id(child)],meta)
        a.unregister_child_process(child)
        self.assertNotIn(child,a.child_processes)
        self.assertNotIn(id(child),a._process_meta)
        finish=next(c for c in a.diagnostic_log.call_args_list if c.args[0]=="subprocess_popen_finish")
        self.assertEqual(finish.args[1]["returncode"],7)
        self.assertEqual(finish.kwargs["level"],"WARN")

    def test_registry_retry_after_failure(self):
        a=RegistryRepros.owner(self)
        child,meta=RegistryRepros.register_fixture(self,a)
        child.poll.return_value=0
        original=a._process_registry
        a._process_registry=Mock(side_effect=OSError("registry"))
        a.unregister_child_process(child)
        self.assertIn(child,a.child_processes)
        a._process_registry=original
        a.unregister_child_process(child)
        self.assertFalse(a.child_processes)
        self.assertFalse(a._process_meta)

    def real_owner(self,folder):
        a=v81.ManagedRunControls.real_owner(self,folder)
        del a._spawn_owned_process
        # The real method must be bound, not an inherited mock.
        self.assertNotIsInstance(a._spawn_owned_process,Mock)
        return a

    def close_child(self,a,process):
        if process is not None:
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)
            a.unregister_child_process(process)
            for stream in (process.stdin,process.stdout,process.stderr):
                if stream is not None: stream.close()

    def test_real_child_is_delivered_after_started_logger_failure_and_owned(self):
        import sys,subprocess,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            process=None
            try:
                process=a.start_managed_process([sys.executable,"-c","import sys; sys.stdin.read(); print('fixture')"],
                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                       creationflags=a.creation_flags(),expected_returncodes=(0,))
                self.assertIn(process,a.child_processes)
                meta=a._process_meta[id(process)]
                self.assertEqual(meta["expected_returncodes"],(0,))
                self.assertIsNone(process.poll())
                a.unregister_child_process(process)
                self.assertIn(process,a.child_processes)
                self.assertIs(a._process_meta[id(process)],meta)
                out,err=process.communicate(input="done",timeout=5)
                self.assertEqual(out.strip(),"fixture")
                self.assertEqual(process.returncode,0)
                a.unregister_child_process(process)
                self.assertFalse(a.child_processes)
                self.assertFalse(a._process_meta)
            finally:
                self.close_child(a,process)
                for child in list(a.child_processes): self.close_child(a,child)

    def test_real_nonzero_exit_classifies_expected_return_code(self):
        import sys,subprocess,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            a.diagnostic_log.side_effect=None
            process=None
            try:
                process=a.start_managed_process([sys.executable,"-c","raise SystemExit(7)"],
                        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                        creationflags=a.creation_flags(),expected_returncodes=(7,))
                process.communicate(timeout=5)
                a.unregister_child_process(process)
                self.assertEqual(process.returncode,7)
                self.assertFalse(a.child_processes)
                self.assertFalse(a._process_meta)
                finish=next(c for c in a.diagnostic_log.call_args_list if c.args[0]=="subprocess_popen_finish")
                self.assertTrue(finish.args[1]["expected_returncode"])
                self.assertEqual(finish.kwargs["level"],"INFO")
            finally:
                self.close_child(a,process)
                for child in list(a.child_processes): self.close_child(a,child)

    def test_real_shutdown_gate_rejects_spawn_before_os_process(self):
        import sys,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from screen_recorder.mixins import processes
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            a._process_shutdown_started=True
            with patch.object(processes.subprocess,"Popen") as popen:
                with self.assertRaisesRegex(RuntimeError,"registry is shutting down"):
                    a.start_managed_process([sys.executable,"-c","raise AssertionError('must not run')"])
                popen.assert_not_called()
            self.assertFalse(a.child_processes)
            self.assertFalse(a._process_meta)

    def test_real_missing_executable_preserves_os_error_and_empty_registry(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            with self.assertRaises(FileNotFoundError):
                a.start_managed_process([str(Path(td)/"does-not-exist.exe")])
            self.assertFalse(a.child_processes)
            self.assertFalse(a._process_meta)

    def test_real_shutdown_terminates_registered_synthetic_child(self):
        import sys,subprocess,tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            process=None
            try:
                process=a.start_managed_process([sys.executable,"-c","import time; time.sleep(20)"],
                        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                        creationflags=a.creation_flags())
                self.assertIn(process,a.child_processes)
                # The child is owned exclusively by this isolated test.
                a.force_shutdown_child_processes()
                self.assertTrue(a._process_shutdown_started)
                self.assertIsNotNone(process.poll())
                self.assertFalse(a.child_processes)
                self.assertFalse(a._process_meta)
            finally:
                self.close_child(a,process)
                for child in list(a.child_processes): self.close_child(a,child)


if __name__=="__main__":
    unittest.main(verbosity=2)
