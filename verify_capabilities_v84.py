"""v84 capability parsing/cache RED; no real FFmpeg, no physical devices."""
import subprocess,unittest
from unittest.mock import Mock
import verify_preflight_v81 as v81

class CapabilityRepros(unittest.TestCase):
    def owner(self):
        a=v81.PreflightFailureRepros.owner(self)
        for name in ("ffmpeg_supports_encoder","ffmpeg_supports_encoder_option","ffmpeg_supports_filter","ffmpeg_supports_input_format"):
            delattr(a,name)
        a._encoder_support_cache={}
        a._encoder_option_support_cache={}
        a._filter_support_cache={}
        a._input_format_support_cache={}
        return a

    def result(self,a,text,code=0,stderr=""):
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],code,text,stderr)

    def test_nonzero_encoder_listing_not_support_or_cache(self):
        a=self.owner();self.result(a," V....D h264_nvenc NVIDIA NVENC H.264",1)
        self.assertFalse(a.ffmpeg_supports_encoder("h264_nvenc"))
        self.assertNotIn("h264_nvenc",a._encoder_support_cache)

    def test_nonzero_option_help_not_support_or_cache(self):
        a=self.owner();self.result(a,"  -spatial-aq <boolean> E..V....... fixture",1)
        self.assertFalse(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))
        self.assertNotIn(("h264_nvenc","spatial-aq"),a._encoder_option_support_cache)

    def test_nonzero_filter_listing_not_support_or_cache(self):
        a=self.owner();self.result(a," .. ddagrab |->V Desktop Duplication",1)
        self.assertFalse(a.ffmpeg_supports_filter("ddagrab"))
        self.assertNotIn("ddagrab",a._filter_support_cache)

    def test_nonzero_device_listing_not_support_or_cache(self):
        a=self.owner();self.result(a," D  wasapi Windows audio",1)
        self.assertFalse(a.ffmpeg_supports_input_format("wasapi"))
        self.assertNotIn("wasapi",a._input_format_support_cache)

    def test_encoder_name_suffix_or_description_not_support(self):
        a=self.owner();self.result(a,"Encoders:\n V....D h264_nvenc_extra Other\n V....D other references h264_nvenc")
        self.assertFalse(a.ffmpeg_supports_encoder("h264_nvenc"))

    def test_filter_name_suffix_or_description_not_support(self):
        a=self.owner();self.result(a,"Filters:\n .. ddagrab_extra |->V Other\n .. other |->V mentions ddagrab")
        self.assertFalse(a.ffmpeg_supports_filter("ddagrab"))

    def test_output_only_device_is_not_input(self):
        a=self.owner();self.result(a,"Devices:\n  E wasapi Output only")
        self.assertFalse(a.ffmpeg_supports_input_format("wasapi"))

    def test_device_name_in_error_text_not_input(self):
        a=self.owner();self.result(a,"Devices:\n D dshow DirectShow",0,"unknown input format: wasapi")
        self.assertFalse(a.ffmpeg_supports_input_format("wasapi"))

    def test_transient_encoder_probe_failure_can_retry(self):
        a=self.owner();a.run_managed_process.side_effect=[OSError("probe"),subprocess.CompletedProcess(["ffmpeg"],0," V....D h264_nvenc fixture","")]
        self.assertFalse(a.ffmpeg_supports_encoder("h264_nvenc"))
        self.assertNotIn("h264_nvenc",a._encoder_support_cache)
        self.assertTrue(a.ffmpeg_supports_encoder("h264_nvenc"))
        self.assertEqual(a.run_managed_process.call_count,2)

    def test_transient_option_probe_failure_can_retry(self):
        a=self.owner();a.run_managed_process.side_effect=[OSError("probe"),subprocess.CompletedProcess(["ffmpeg"],0,"  -spatial-aq <boolean> E..V....... fixture","")]
        self.assertFalse(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))
        self.assertNotIn(("h264_nvenc","spatial-aq"),a._encoder_option_support_cache)
        self.assertTrue(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))

    def test_transient_filter_probe_failure_can_retry(self):
        a=self.owner();a.run_managed_process.side_effect=[OSError("probe"),subprocess.CompletedProcess(["ffmpeg"],0," .. ddagrab |->V fixture","")]
        self.assertFalse(a.ffmpeg_supports_filter("ddagrab"))
        self.assertNotIn("ddagrab",a._filter_support_cache)
        self.assertTrue(a.ffmpeg_supports_filter("ddagrab"))

    def test_transient_device_probe_failure_can_retry(self):
        a=self.owner();a.run_managed_process.side_effect=[OSError("probe"),subprocess.CompletedProcess(["ffmpeg"],0," D  wasapi fixture","")]
        self.assertFalse(a.ffmpeg_supports_input_format("wasapi"))
        self.assertNotIn("wasapi",a._input_format_support_cache)
        self.assertTrue(a.ffmpeg_supports_input_format("wasapi"))

    def test_control_actual_listing_shapes(self):
        a=self.owner()
        self.result(a,"Encoders:\n V....D h264_nvenc           NVIDIA NVENC H.264 encoder (codec h264)")
        self.assertTrue(a.ffmpeg_supports_encoder("h264_nvenc"))
        self.result(a,"Encoder h264_nvenc [NVIDIA NVENC H.264 encoder]:\n  -spatial-aq        <boolean>    E..V....... set to 1 to enable Spatial AQ (default false)")
        self.assertTrue(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))
        self.result(a,"Filters:\n .. ddagrab           |->V       Grab Windows Desktop images using Desktop Duplication API")
        self.assertTrue(a.ffmpeg_supports_filter("ddagrab"))
        self.result(a,"Devices:\n D  dshow           DirectShow capture")
        self.assertTrue(a.ffmpeg_supports_input_format("dshow"))

    def test_control_successful_negative_cache(self):
        a=self.owner()
        self.result(a,"Encoders:\n V....D libx264 fixture")
        self.assertFalse(a.ffmpeg_supports_encoder("h264_nvenc"))
        self.assertFalse(a._encoder_support_cache["h264_nvenc"])
        self.assertFalse(a.ffmpeg_supports_encoder("h264_nvenc"))
        a.run_managed_process.assert_called_once()

class AdditionalCapabilityRepros(unittest.TestCase):
    def owner(self):
        return CapabilityRepros.owner(self)

    def probes(self,a):
        return [
            (lambda:a.ffmpeg_supports_encoder("h264_nvenc"),a._encoder_support_cache,"h264_nvenc"," V....D h264_nvenc fixture"),
            (lambda:a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"),a._encoder_option_support_cache,("h264_nvenc","spatial-aq"),"  -spatial-aq <boolean> E..V....... fixture"),
            (lambda:a.ffmpeg_supports_filter("ddagrab"),a._filter_support_cache,"ddagrab"," .. ddagrab |->V fixture"),
            (lambda:a.ffmpeg_supports_input_format("wasapi"),a._input_format_support_cache,"wasapi"," D  wasapi fixture"),
        ]

    def test_empty_success_is_unknown_not_cached(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"","")
        for probe,cache,key,_ in self.probes(a):
            self.assertFalse(probe())
            self.assertNotIn(key,cache)

    def test_malformed_success_is_unknown_not_cached(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"unexpected output","")
        for probe,cache,key,_ in self.probes(a):
            self.assertFalse(probe())
            self.assertNotIn(key,cache)

    def test_shutdown_before_worker_probe_does_not_run_or_cache(self):
        a=self.owner()
        a._process_shutdown_started=True
        for probe,cache,key,_ in self.probes(a):
            self.assertFalse(probe())
            self.assertNotIn(key,cache)
        a.run_managed_process.assert_not_called()

    def test_shutdown_during_probe_does_not_publish_result(self):
        a=self.owner()
        for probe,cache,key,line in self.probes(a):
            a._exiting=False
            def result(*args,**kwargs):
                a._exiting=True
                return subprocess.CompletedProcess(["ffmpeg"],0,line,"")
            a.run_managed_process.side_effect=result
            self.assertFalse(probe())
            self.assertNotIn(key,cache)

    def test_wrong_encoder_help_does_not_claim_support(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,
            "Encoder hevc_nvenc [fixture]:\n  -spatial-aq <boolean> E..V....... fixture","")
        self.assertFalse(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))
        self.assertNotIn(("h264_nvenc","spatial-aq"),a._encoder_option_support_cache)

    def test_generic_help_option_not_avoption(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"  -spatial-aq generic usage","")
        self.assertFalse(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))
        self.assertNotIn(("h264_nvenc","spatial-aq"),a._encoder_option_support_cache)

    def test_output_only_device_success_caches_false(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"Devices:\n  E wasapi output only","")
        self.assertFalse(a.ffmpeg_supports_input_format("wasapi"))
        self.assertIs(a._input_format_support_cache.get("wasapi"),False)

class CapabilityControls(unittest.TestCase):
    def owner(self):
        return CapabilityRepros.owner(self)

    def test_gui_miss_schedules_preflight_without_sync_process(self):
        a=self.owner()
        a.is_gui_thread.return_value=True
        a._ensure_preflight_worker=Mock(return_value=True)
        for probe,cache,key,_ in AdditionalCapabilityRepros.probes(self,a):
            self.assertFalse(probe())
            self.assertNotIn(key,cache)
        a.run_managed_process.assert_not_called()
        self.assertEqual(a._ensure_preflight_worker.call_count,4)

    def test_all_cached_positive_and_negative_results_are_reused(self):
        a=self.owner()
        for probe,cache,key,_ in AdditionalCapabilityRepros.probes(self,a):
            for value in (True,False):
                cache[key]=value
                self.assertIs(probe(),value)
        a.run_managed_process.assert_not_called()

    def test_successful_negative_filter_option_and_device_are_cached(self):
        a=self.owner()
        tests=[
            (lambda:a.ffmpeg_supports_filter("ddagrab"),a._filter_support_cache,"ddagrab","Filters:\n .. scale V->V fixture"),
            (lambda:a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"),a._encoder_option_support_cache,("h264_nvenc","spatial-aq"),"Encoder h264_nvenc [fixture]:\n  -preset <int> E..V....... fixture"),
            (lambda:a.ffmpeg_supports_input_format("wasapi"),a._input_format_support_cache,"wasapi","Devices:\n D  dshow fixture"),
        ]
        for probe,cache,key,output in tests:
            a.run_managed_process.reset_mock()
            a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,output,"")
            self.assertFalse(probe())
            self.assertIs(cache[key],False)
            self.assertFalse(probe())
            a.run_managed_process.assert_called_once()

    def test_nonzero_and_empty_results_retry_then_positive_cache(self):
        a=self.owner()
        for probe,cache,key,line in AdditionalCapabilityRepros.probes(self,a):
            a.run_managed_process.reset_mock()
            a.run_managed_process.side_effect=[
                subprocess.CompletedProcess(["ffmpeg"],1,line,""),
                subprocess.CompletedProcess(["ffmpeg"],0,"",""),
                subprocess.CompletedProcess(["ffmpeg"],0,line,""),
            ]
            self.assertFalse(probe())
            self.assertNotIn(key,cache)
            self.assertFalse(probe())
            self.assertNotIn(key,cache)
            self.assertTrue(probe())
            self.assertIs(cache[key],True)
            self.assertTrue(probe())
            self.assertEqual(a.run_managed_process.call_count,3)

    def test_failure_diagnostics_are_best_effort(self):
        a=self.owner()
        a.log_exception.side_effect=OSError("fallback logger")
        a.run_managed_process.side_effect=PermissionError("probe failed")
        for probe,cache,key,_ in AdditionalCapabilityRepros.probes(self,a):
            self.assertFalse(probe())
            self.assertNotIn(key,cache)
        self.assertEqual(a.log_exception.call_count,4)

    def test_device_flag_variants_aliases_and_exact_name(self):
        for flag,expected in (("D",True),("D.",True),("DE",True),("E",False),(".E",False)):
            with self.subTest(flag=flag):
                a=self.owner()
                a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,
                    "Devices:\r\n "+flag+"  wasapi,alias fixture\r\n D  wasapi_extra another", "")
                self.assertIs(a.ffmpeg_supports_input_format("wasapi"),expected)
                self.assertIs(a.ffmpeg_supports_input_format("alias"),expected)
                self.assertFalse(a.ffmpeg_supports_input_format("was"))

    def test_filter_flag_variants_and_case_normalization(self):
        for flags in ("..","TS","TSC","..."):
            with self.subTest(flags=flags):
                a=self.owner()
                a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,
                    "Filters:\r\n "+flags+" ddagrab |->V fixture\r\n","")
                self.assertTrue(a.ffmpeg_supports_filter("DDAGRAB"))
                self.assertIs(a._filter_support_cache["ddagrab"],True)

    def test_encoder_flags_and_option_prefix_exact(self):
        a=self.owner()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"Encoders:\n VFSXBD h264_nvenc fixture","")
        self.assertTrue(a.ffmpeg_supports_encoder("H264_NVENC"))
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,
            "Encoder h264_nvenc [fixture]:\n  -spatial-aq-extra <boolean> E..V....... fixture","")
        self.assertFalse(a.ffmpeg_supports_encoder_option("H264_NVENC","--SPATIAL-AQ"))
        self.assertIs(a._encoder_option_support_cache[("h264_nvenc","spatial-aq")],False)

    def test_structured_listing_on_stderr_remains_supported(self):
        a=self.owner()
        for probe,cache,key,line in AdditionalCapabilityRepros.probes(self,a):
            a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,"",line)
            self.assertTrue(probe())
            self.assertIs(cache[key],True)

    def test_legacy_missing_option_cache_and_invalid_keys(self):
        a=self.owner()
        del a._encoder_option_support_cache
        self.assertFalse(a.ffmpeg_supports_encoder_option(None,"spatial-aq"))
        self.assertFalse(a.ffmpeg_supports_encoder_option("h264_nvenc",""))
        a.run_managed_process.assert_not_called()
        a.run_managed_process.return_value=subprocess.CompletedProcess(["ffmpeg"],0,
            "  -spatial-aq <boolean> E..V....... fixture","")
        self.assertTrue(a.ffmpeg_supports_encoder_option("h264_nvenc","spatial-aq"))

    def test_shutdown_preserves_cached_values_without_new_queries(self):
        a=self.owner()
        a._exiting=True
        for probe,cache,key,_ in AdditionalCapabilityRepros.probes(self,a):
            cache[key]=True
            self.assertFalse(probe())
            self.assertIs(cache[key],True)
        a.run_managed_process.assert_not_called()

    def test_actual_ffmpeg_introspection_matches_listing_tokens(self):
        import shutil,tempfile
        from pathlib import Path
        import verify_managed_popen_v82 as v82
        executable=shutil.which("ffmpeg")
        self.assertIsNotNone(executable,"FFmpeg is required for this regression")
        with tempfile.TemporaryDirectory() as td:
            a=v82.ManagedPopenControls().real_owner(Path(td))
            for method in ("ffmpeg_supports_encoder","ffmpeg_supports_encoder_option",
                           "ffmpeg_supports_filter","ffmpeg_supports_input_format"):
                if method in vars(a):
                    delattr(a,method)
                self.assertNotIsInstance(getattr(a,method),Mock)
            a.ffmpeg_path=executable
            a.running=True
            a._exiting=False
            a.is_gui_thread=Mock(return_value=False)
            a._encoder_support_cache={}
            a._encoder_option_support_cache={}
            a._filter_support_cache={}
            a._input_format_support_cache={}
            def listing(*args):
                result=subprocess.run([executable,"-hide_banner",*args],capture_output=True,
                    text=True,encoding="utf-8",errors="replace",timeout=8)
                self.assertEqual(result.returncode,0)
                return [line.split() for line in (result.stdout+"\n"+result.stderr).splitlines()]
            try:
                enc=listing("-encoders")
                for name in ("h264_nvenc","hevc_nvenc","libx264","not_a_real_encoder"):
                    expected=any(len(row)>=2 and len(row[0])==6 and row[0][0] in "VAS" and row[1]==name for row in enc)
                    self.assertIs(a.ffmpeg_supports_encoder(name),expected)
                    self.assertIs(a._encoder_support_cache[name],expected)
                filters=listing("-filters")
                for name in ("ddagrab","scale","not_a_real_filter"):
                    expected=any(len(row)>=3 and row[1]==name and "->" in row[2] for row in filters)
                    self.assertIs(a.ffmpeg_supports_filter(name),expected)
                    self.assertIs(a._filter_support_cache[name],expected)
                devices=listing("-devices")
                for name in ("wasapi","dshow","lavfi","not_a_real_device"):
                    expected=any(len(row)>=2 and row[0] in ("D","D.","DE") and name in row[1].split(",") for row in devices)
                    self.assertIs(a.ffmpeg_supports_input_format(name),expected)
                    self.assertIs(a._input_format_support_cache[name],expected)
                for encoder in ("h264_nvenc","hevc_nvenc"):
                    if a._encoder_support_cache[encoder]:
                        options=listing("-h",f"encoder={encoder}")
                        for name in ("spatial-aq","temporal-aq","not_a_real_option"):
                            expected=any(len(row)>=3 and row[0]=="-"+name and row[1].startswith("<") for row in options)
                            self.assertIs(a.ffmpeg_supports_encoder_option(encoder,name),expected)
                            self.assertIs(a._encoder_option_support_cache[(encoder,name)],expected)
                self.assertFalse(a.ffmpeg_supports_encoder_option("not_a_real_encoder","spatial-aq"))
                self.assertNotIn(("not_a_real_encoder","spatial-aq"),a._encoder_option_support_cache)
                self.assertFalse(a.child_processes)
            finally:
                for process in list(a.child_processes):
                    a.terminate_process_tree(process)

if __name__=="__main__":
    unittest.main(verbosity=2)
