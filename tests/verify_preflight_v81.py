"""Future preflight/space-check REDs: no real FFmpeg, capture, or user directories."""
from pathlib import Path, PureWindowsPath
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import verify_maintenance_v65 as baseline
import screen_recorder.mixins.instant_buffer as instant
import screen_recorder.mixins.ffmpeg_support as ff

class PreflightFailureRepros(unittest.TestCase):
    def owner(self):
        a=baseline.Preflight.owner(self)
        a._exiting=False
        a._ddagrab_warm_done=False
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"","")
        a.ffmpeg_supports_encoder_option=Mock(return_value=False)
        a.command_to_log_text=Mock(return_value="synthetic command")
        return a

    def disk_owner(self, root):
        a=self.owner()
        a.output_folder=Mock()
        a.output_folder.get.return_value=str(root/"output")
        a.video_bitrate_var=Mock()
        a.video_bitrate_var.get.return_value="16"
        a.audio_bitrate_var=Mock()
        a.audio_bitrate_var.get.return_value="192"
        a.get_recording_temp_root=Mock(return_value=root/"temp")
        a.root=Mock()
        return a

    def test_preflight_start_logger_failure_does_not_skip_version_probe(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        try: a.preflight_worker()
        except OSError: pass
        self.assertIs(a._ffmpeg_ok_cache, True)
        a.run_managed_process.assert_called_once()

    def test_one_encoder_probe_failure_does_not_skip_other_encoder(self):
        a=self.owner()
        def encoder(name):
            if name=="h264_nvenc":
                raise OSError("first encoder probe")
            return False
        a.ffmpeg_supports_encoder.side_effect=encoder
        a.preflight_worker()
        a.ffmpeg_supports_encoder.assert_any_call("hevc_nvenc")

    def test_warmup_start_logger_failure_does_not_skip_process(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        result=None
        try: result=a.warm_ddagrab_capture()
        except OSError: pass
        a.run_managed_process.assert_called_once()
        self.assertIs(result, True)

    def test_warmup_finish_logger_failure_does_not_change_success(self):
        a=self.owner()
        a.diagnostic_log.side_effect=[None,OSError("finish logger"),None]
        result=a.warm_ddagrab_capture()
        a.run_managed_process.assert_called_once()
        self.assertIs(result, True)

    def test_warmup_failure_does_not_skip_wasapi_probe(self):
        a=self.owner()
        a.ffmpeg_supports_filter.return_value=True
        a.warm_ddagrab_capture=Mock(side_effect=OSError("warmup"))
        try: a.preflight_worker()
        except OSError: pass
        a.ffmpeg_supports_input_format.assert_called_once_with("wasapi")

    def test_preflight_thread_start_and_logger_failure_returns_false(self):
        a=self.owner()
        a.log_exception.side_effect=OSError("logger")
        thread=Mock()
        thread.start.side_effect=RuntimeError("thread start")
        with patch.object(ff.threading,"Thread",return_value=thread):
            outcome=None
            try: outcome=a._ensure_preflight_worker()
            except OSError: pass
        self.assertIsNone(a._preflight_thread)
        self.assertIs(outcome, False)

    def test_output_folder_failure_and_logger_failure_still_warns(self):
        with tempfile.TemporaryDirectory() as td:
            a=self.disk_owner(Path(td))
            a.log_exception.side_effect=OSError("logger")
            with patch.object(instant,"resolve_recording_output_folder",side_effect=PermissionError("fixture")),patch.object(instant,"messagebox") as dialogs:
                outcome=None
                try: outcome=a.check_disk_space_or_warn()
                except OSError: pass
                dialogs.showerror.assert_called_once()
            self.assertIs(outcome,False)

    def test_known_low_volume_is_not_hidden_by_other_volume_failure(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            a=self.disk_owner(root)
            output=root/"output"
            temp=root/"temp"
            original_resolve=Path.resolve
            def resolve(path,*args,**kwargs):
                if path==temp:
                    return PureWindowsPath("C:/synthetic-temp")
                if path==output:
                    return PureWindowsPath("D:/synthetic-output")
                return original_resolve(path,*args,**kwargs)
            with patch.object(instant,"resolve_recording_output_folder",return_value=output),patch.object(Path,"resolve",resolve),patch.object(instant.shutil,"disk_usage",side_effect=[SimpleNamespace(free=1),PermissionError("other volume")]),patch.object(instant,"messagebox") as dialogs:
                dialogs.askyesno.return_value=False
                result=a.check_disk_space_or_warn()
                dialogs.askyesno.assert_called_once()
            self.assertFalse(result)

    def test_unknown_disk_space_logger_failure_does_not_raise(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            a=self.disk_owner(root)
            a.diagnostic_log.side_effect=OSError("logger")
            with patch.object(instant,"resolve_recording_output_folder",return_value=root/"output"),patch.object(instant.shutil,"disk_usage",side_effect=PermissionError("fixture")),patch.object(instant,"messagebox"):
                outcome=None
                try: outcome=a.check_disk_space_or_warn()
                except OSError: pass
            self.assertIs(outcome,True)

    def test_control_nonzero_version_skips_capabilities(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],1,"","failed")
        a.preflight_worker()
        self.assertIs(a._ffmpeg_ok_cache,False)
        a.ffmpeg_supports_encoder.assert_not_called()
        a.ffmpeg_supports_input_format.assert_not_called()

class ManagedRunRepros(unittest.TestCase):
    def owner(self):
        a = PreflightFailureRepros.owner(self)
        del a.run_managed_process
        a.subprocess_cwd = Mock(return_value=None)
        a._next_process_log_id = Mock(return_value=123)
        a.is_expected_ffmpeg_device_probe_command = Mock(return_value=False)
        a.is_ffmpeg_related_command = Mock(return_value=True)
        a.stream_to_log_text = Mock(return_value="fixture")
        a._safe_log_value = Mock(side_effect=lambda value, **kw: value)
        a.append_ffmpeg_problem_log = Mock()
        a.append_problem_error = Mock()
        a._run_owned_process = Mock(return_value=subprocess.CompletedProcess(["ffmpeg"],0,"ok",""))
        return a

    def test_managed_run_start_logger_failure_does_not_skip_execution(self):
        a = self.owner()
        a.diagnostic_log.side_effect = OSError("logger")
        result = None
        try: result = a.run_managed_process(["ffmpeg","-version"])
        except OSError: pass
        a._run_owned_process.assert_called_once()
        self.assertIs(result,a._run_owned_process.return_value)

    def test_managed_run_finish_logger_failure_preserves_result(self):
        a = self.owner()
        a.diagnostic_log.side_effect = [None,OSError("finish"),None]
        result = None
        try: result = a.run_managed_process(["ffmpeg","-version"])
        except OSError: pass
        self.assertIs(result,a._run_owned_process.return_value)
        a._run_owned_process.assert_called_once()

    def test_managed_run_ffmpeg_log_failure_preserves_result(self):
        a = self.owner()
        a.append_ffmpeg_problem_log.side_effect = OSError("log")
        result = None
        try: result = a.run_managed_process(["ffmpeg","-version"])
        except OSError: pass
        self.assertIs(result,a._run_owned_process.return_value)
        a._run_owned_process.assert_called_once()

    def test_managed_run_timeout_preserves_original_exception(self):
        a = self.owner()
        original = subprocess.TimeoutExpired(["ffmpeg"],5)
        a._run_owned_process.side_effect = original
        a.diagnostic_log.side_effect = [None,OSError("timeout logger")]
        seen = None
        try: a.run_managed_process(["ffmpeg","-version"])
        except Exception as exc: seen = exc
        self.assertIs(seen,original)

    def test_managed_run_failure_preserves_original_exception(self):
        a = self.owner()
        original = PermissionError("spawn failure")
        a._run_owned_process.side_effect = original
        a.append_ffmpeg_problem_log.side_effect = OSError("secondary")
        seen = None
        try: a.run_managed_process(["ffmpeg","-version"])
        except Exception as exc: seen = exc
        self.assertIs(seen,original)

    def test_managed_run_formatting_failure_is_not_execution_failure(self):
        a = self.owner()
        a.command_to_log_text.side_effect = ValueError("formatting")
        result = None
        try: result = a.run_managed_process(["ffmpeg","-version"])
        except ValueError: pass
        self.assertIs(result,a._run_owned_process.return_value)
        a._run_owned_process.assert_called_once()

    def test_real_preflight_wrapper_survives_logging_failure(self):
        a = self.owner()
        a.diagnostic_log.side_effect = OSError("logger")
        try: a.preflight_worker()
        except OSError: pass
        self.assertIs(a._ffmpeg_ok_cache, True)
        a._run_owned_process.assert_called_once()
        a.ffmpeg_supports_input_format.assert_called_once_with("wasapi")


class PreflightShutdownRepros(unittest.TestCase):
    def owner(self):
        return PreflightFailureRepros.owner(self)

    def test_worker_after_shutdown_does_not_probe(self):
        a = self.owner()
        a._exiting = True
        a.preflight_worker()
        a.run_managed_process.assert_not_called()
        self.assertIsNone(a._ffmpeg_ok_cache)

    def test_shutdown_during_version_failure_does_not_publish_false(self):
        a = self.owner()
        def stopped(*args,**kwargs):
            a._exiting = True
            raise RuntimeError("shutdown")
        a.run_managed_process.side_effect=stopped
        a.preflight_worker()
        self.assertIsNone(a._ffmpeg_ok_cache)
        a.ffmpeg_supports_encoder.assert_not_called()

    def test_shutdown_during_encoder_probe_stops_later_probes(self):
        a = self.owner()
        def stopped(name):
            a.running=False
            return False
        a.ffmpeg_supports_encoder.side_effect=stopped
        a.preflight_worker()
        a.ffmpeg_supports_encoder.assert_called_once_with("h264_nvenc")
        a.ffmpeg_supports_filter.assert_not_called()
        a.ffmpeg_supports_input_format.assert_not_called()

    def test_warmup_after_shutdown_does_not_claim_attempt(self):
        a = self.owner()
        a._exiting=True
        self.assertFalse(a.warm_ddagrab_capture())
        self.assertFalse(a._ddagrab_warm_done)
        a.run_managed_process.assert_not_called()


class PreflightControls(unittest.TestCase):
    def owner(self):
        return PreflightFailureRepros.owner(self)

    def test_independent_option_probes_after_failure(self):
        a = self.owner()
        a.ffmpeg_supports_encoder.return_value=True
        def option(encoder, name):
            if (encoder,name)==("h264_nvenc","spatial-aq"):
                raise OSError("first option")
            return True
        a.ffmpeg_supports_encoder_option.side_effect=option
        a.preflight_worker()
        self.assertEqual(a.ffmpeg_supports_encoder_option.call_count,4)
        a.ffmpeg_supports_encoder_option.assert_any_call("h264_nvenc","temporal-aq")
        a.ffmpeg_supports_encoder_option.assert_any_call("hevc_nvenc","spatial-aq")
        a.ffmpeg_supports_encoder_option.assert_any_call("hevc_nvenc","temporal-aq")

    def test_probe_order_preserves_both_encoders_before_options(self):
        a = self.owner()
        order=[]
        a.ffmpeg_supports_encoder.side_effect=lambda name: order.append(name) or True
        a.ffmpeg_supports_encoder_option.side_effect=lambda encoder,option: order.append((encoder,option))
        a.preflight_worker()
        self.assertEqual(order,["h264_nvenc","hevc_nvenc",
                                ("h264_nvenc","spatial-aq"),("h264_nvenc","temporal-aq"),
                                ("hevc_nvenc","spatial-aq"),("hevc_nvenc","temporal-aq")])

    def test_failed_filter_does_not_skip_wasapi(self):
        a = self.owner()
        a.ffmpeg_supports_filter.side_effect=OSError("filter")
        a.warm_ddagrab_capture=Mock()
        a.preflight_worker()
        a.warm_ddagrab_capture.assert_not_called()
        a.ffmpeg_supports_input_format.assert_called_once_with("wasapi")
        self.assertIs(a._ffmpeg_ok_cache, True)

    def test_warmup_attempt_is_one_shot_after_process_failure(self):
        a = self.owner()
        a.run_managed_process.side_effect=OSError("process")
        a.diagnostic_log.side_effect=OSError("logger")
        a.log_exception.side_effect=OSError("fallback logger")
        self.assertFalse(a.warm_ddagrab_capture())
        self.assertTrue(a._ddagrab_warm_done)
        self.assertFalse(a.warm_ddagrab_capture())
        a.run_managed_process.assert_called_once()

    def test_warmup_nonzero_not_success(self):
        a = self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],1,"","failed")
        self.assertFalse(a.warm_ddagrab_capture())
        self.assertTrue(a._ddagrab_warm_done)
        a.run_managed_process.assert_called_once()

    def test_warmup_command_logging_failure_still_attempts_process(self):
        a = self.owner()
        a.command_to_log_text.side_effect=ValueError("command formatting")
        self.assertTrue(a.warm_ddagrab_capture())
        command=a.run_managed_process.call_args.args[0]
        self.assertIn("ddagrab=framerate=60:draw_mouse=0:output_idx=0:dup_frames=1",command)
        self.assertEqual(a.run_managed_process.call_args.kwargs["timeout"],6)

    def test_shutdown_while_version_succeeds_does_not_publish_stale_true(self):
        a = self.owner()
        a._ffmpeg_ok_cache=False
        def stop(*args,**kwargs):
            a._exiting=True
            return subprocess.CompletedProcess(["ffmpeg"],0,"","")
        a.run_managed_process.side_effect=stop
        a.preflight_worker()
        self.assertIs(a._ffmpeg_ok_cache,False)
        a.ffmpeg_supports_encoder.assert_not_called()

    def test_shutdown_during_warmup_logging_does_not_consume_attempt(self):
        a = self.owner()
        def shutdown(*args,**kw):
            a._process_shutdown_started=True
        a.diagnostic_log.side_effect=shutdown
        self.assertFalse(a.warm_ddagrab_capture())
        a.run_managed_process.assert_not_called()
        self.assertFalse(a._ddagrab_warm_done)

    def test_stale_true_cache_is_replaced_by_real_nonzero_version(self):
        a = self.owner()
        a._ffmpeg_ok_cache=True
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],1,"","failed")
        a.preflight_worker()
        self.assertIs(a._ffmpeg_ok_cache,False)
        a.ffmpeg_supports_filter.assert_not_called()

    def test_constructor_failure_with_logger_failure_is_retryable(self):
        a = self.owner()
        a.log_exception.side_effect=OSError("logger")
        thread=Mock()
        with patch.object(ff.threading,"Thread",side_effect=[RuntimeError("constructor"),thread]) as factory:
            self.assertFalse(a._ensure_preflight_worker())
            self.assertIsNone(a._preflight_thread)
            self.assertTrue(a._ensure_preflight_worker())
            self.assertIs(a._preflight_thread,thread)
            self.assertTrue(a._ensure_preflight_worker())
            self.assertEqual(factory.call_count,2)
            thread.start.assert_called_once()

    def test_shutdown_rejects_thread_creation(self):
        for state in ("_exiting","running","_process_shutdown_started"):
            with self.subTest(state=state):
                a = self.owner()
                setattr(a,state,state!="running")
                with patch.object(ff.threading,"Thread") as thread:
                    self.assertFalse(a._ensure_preflight_worker())
                    thread.assert_not_called()

    def test_failed_version_with_both_loggers_broken_is_not_success(self):
        a = self.owner()
        a.run_managed_process.side_effect=subprocess.TimeoutExpired(["ffmpeg"],5)
        a.diagnostic_log.side_effect=OSError("logger")
        a.log_exception.side_effect=OSError("fallback")
        a.preflight_worker()
        self.assertIs(a._ffmpeg_ok_cache,False)
        a.ffmpeg_supports_encoder.assert_not_called()

    def test_real_thread_deduplication_and_retry(self):
        import threading
        a = self.owner()
        entered, release = threading.Event(),threading.Event()
        def work():
            entered.set()
            release.wait(5)
        a.preflight_worker=Mock(side_effect=work)
        try:
            self.assertTrue(a._ensure_preflight_worker())
            thread=a._preflight_thread
            self.assertTrue(entered.wait(2))
            self.assertTrue(a._ensure_preflight_worker())
            self.assertIs(a._preflight_thread,thread)
        finally:
            release.set()
            a._preflight_thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(a._ensure_preflight_worker())
        a._preflight_thread.join(5)
        self.assertIsNot(a._preflight_thread,thread)
        self.assertEqual(a.preflight_worker.call_count,2)

    def disk_owner(self, root):
        return PreflightFailureRepros.disk_owner(self,root)

    def test_temp_root_failure_still_checks_output_and_warns(self):
        with tempfile.TemporaryDirectory() as td:
            a=self.disk_owner(Path(td))
            output=Path(td)/"output"
            a.get_recording_temp_root.side_effect=PermissionError("temp")
            with patch.object(instant,"resolve_recording_output_folder",return_value=output),patch.object(instant.shutil,"disk_usage",return_value=SimpleNamespace(free=1)) as usage,patch.object(instant,"messagebox") as dialogs:
                dialogs.askyesno.return_value=False
                self.assertFalse(a.check_disk_space_or_warn())
                usage.assert_called_once_with(output)
                self.assertIn("Не удалось проверить",dialogs.askyesno.call_args.args[1])
                self.assertIn("временные сегменты",dialogs.askyesno.call_args.args[1])

    def test_failed_first_same_volume_check_retries_second(self):
        with tempfile.TemporaryDirectory() as td:
            a=self.disk_owner(Path(td))
            output=Path(td)/"output"
            with patch.object(instant,"resolve_recording_output_folder",return_value=output),patch.object(instant.shutil,"disk_usage",side_effect=[PermissionError("temp"),SimpleNamespace(free=1)]) as usage,patch.object(instant,"messagebox") as dialogs:
                dialogs.askyesno.return_value=False
                self.assertFalse(a.check_disk_space_or_warn())
                self.assertEqual(usage.call_count,2)
                dialogs.askyesno.assert_called_once()

    def test_successful_same_volume_is_checked_once(self):
        with tempfile.TemporaryDirectory() as td:
            a=self.disk_owner(Path(td))
            with patch.object(instant,"resolve_recording_output_folder",return_value=Path(td)/"output"),patch.object(instant.shutil,"disk_usage",return_value=SimpleNamespace(free=10**12)) as usage,patch.object(instant,"messagebox") as dialogs:
                self.assertTrue(a.check_disk_space_or_warn())
                usage.assert_called_once()
                dialogs.askyesno.assert_not_called()

    def test_low_space_override_requires_user_confirmation(self):
        with tempfile.TemporaryDirectory() as td:
            a=self.disk_owner(Path(td))
            with patch.object(instant,"resolve_recording_output_folder",return_value=Path(td)/"output"),patch.object(instant.shutil,"disk_usage",return_value=SimpleNamespace(free=0)),patch.object(instant,"messagebox") as dialogs:
                dialogs.askyesno.return_value=True
                self.assertTrue(a.check_disk_space_or_warn())
                dialogs.askyesno.assert_called_once()


class ManagedRunControls(unittest.TestCase):
    def owner(self):
        return ManagedRunRepros.owner(self)

    def test_nonzero_result_remains_nonzero_with_logging_failure(self):
        a = self.owner()
        a._run_owned_process.return_value=subprocess.CompletedProcess(["ffmpeg"],17,"","fixture")
        a.diagnostic_log.side_effect=OSError("logger")
        a.log_exception.side_effect=OSError("fallback")
        result=a.run_managed_process(["ffmpeg","-version"],expected_returncodes=(0,))
        self.assertEqual(result.returncode,17)
        a._run_owned_process.assert_called_once()
        self.assertNotIn("expected_returncodes",a._run_owned_process.call_args.kwargs)

    def test_expected_nonzero_device_probe_result_and_event(self):
        a = self.owner()
        a._run_owned_process.return_value=subprocess.CompletedProcess(["ffmpeg"],1,"","fixture")
        result=a.run_managed_process(["ffmpeg","-devices"],expected_returncodes=(1,))
        self.assertEqual(result.returncode,1)
        finish=next(c for c in a.diagnostic_log.call_args_list if c.args[0]=="subprocess_run_finish")
        self.assertTrue(finish.args[1]["expected_returncode"])
        self.assertEqual(finish.kwargs["level"],"INFO")

    def test_device_probe_normalization_failure_does_not_leak_raw_stderr(self):
        a = self.owner()
        a.is_expected_ffmpeg_device_probe_command.return_value=True
        a.normalize_expected_ffmpeg_probe_stderr=Mock(side_effect=OSError("normalize"))
        a.expected_ffmpeg_probe_note=Mock(return_value="fixture")
        a._run_owned_process.return_value=subprocess.CompletedProcess(["ffmpeg"],1,"","private fixture")
        result=a.run_managed_process(["ffmpeg","-devices"],expected_returncodes=(1,))
        self.assertEqual(result.stderr,"private fixture")
        self.assertNotIn("private fixture",a.append_ffmpeg_problem_log.call_args.kwargs["stderr"])
        self.assertIn("omitted",a.append_ffmpeg_problem_log.call_args.kwargs["stderr"])

    def test_failed_diagnostic_still_attempts_independent_ffmpeg_log(self):
        a = self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        a.run_managed_process(["ffmpeg","-version"])
        a.append_ffmpeg_problem_log.assert_called_once()
        self.assertEqual(a.append_ffmpeg_problem_log.call_args.args[0],"subprocess.run finish")

    def test_timeout_attempts_problem_log_even_after_other_log_failures(self):
        a = self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        a.append_ffmpeg_problem_log.side_effect=OSError("ffmpeg log")
        original=subprocess.TimeoutExpired(["ffmpeg"],5)
        a._run_owned_process.side_effect=original
        with self.assertRaises(subprocess.TimeoutExpired) as ctx:
            a.run_managed_process(["ffmpeg","-version"])
        self.assertIs(ctx.exception,original)
        a.append_problem_error.assert_called_once()

    def real_owner(self, folder):
        import threading
        a=self.owner()
        del a._run_owned_process
        del a._next_process_log_id
        a.subprocess_cwd.return_value=str(folder)
        a.child_processes_lock=threading.Lock()
        a.child_processes=set()
        a._process_meta={}
        a._process_seq=0
        a._process_shutdown_started=False
        a.is_ffmpeg_related_command.return_value=False
        a.diagnostic_log.side_effect=OSError("logger")
        a.log_exception.side_effect=OSError("fallback")
        return a

    def test_real_owned_synthetic_child_result_and_release(self):
        import sys
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            try:
                result=a.run_managed_process([sys.executable,"-c","print('fixture')"],capture_output=True,text=True,timeout=5,creationflags=a.creation_flags())
                self.assertEqual(result.stdout.strip(),"fixture")
                self.assertEqual(result.returncode,0)
                self.assertFalse(a.child_processes)
            finally:
                for process in list(a.child_processes):
                    a.terminate_process_tree(process)

    def test_real_owned_synthetic_child_timeout_and_release(self):
        import sys
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            try:
                with self.assertRaises(subprocess.TimeoutExpired):
                    a.run_managed_process([sys.executable,"-c","import time; time.sleep(5)"],capture_output=True,timeout=0.15,creationflags=a.creation_flags())
                self.assertFalse(a.child_processes)
            finally:
                for process in list(a.child_processes):
                    a.terminate_process_tree(process)

    def test_shutdown_gate_remains_authoritative_despite_logger_failure(self):
        import sys
        with tempfile.TemporaryDirectory() as td:
            a=self.real_owner(Path(td))
            a._process_shutdown_started=True
            with self.assertRaisesRegex(RuntimeError,"registry is shutting down"):
                a.run_managed_process([sys.executable,"-c","raise AssertionError('must not run')"],timeout=5)
            self.assertFalse(a.child_processes)


if __name__=="__main__":
    unittest.main(verbosity=2)
