"""Synthetic capture, sound and GUI latency regressions. No desktop or device input."""
import cmath
import io
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from screen_recorder.app import ScreenRecorderProWin11 as App
from screen_recorder.mixins.recording_control import _RecordingStopDelivery, _recording_identity
from screen_recorder.shared import NO_AUDIO
from verify_capture_recovery import harness, checked


class Capture(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="тест v105 ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        a = self.a = harness(self.folder, shutil.which("ffmpeg") or "ffmpeg")
        a.gui_thread_ident = threading.get_ident()
        a.running = a.is_recording = True
        a.is_paused = a.is_finalizing = a.is_starting = a.is_pause_transitioning = a._exiting = False
        a.recording_capture_recovery_attempts = 0
        a.process = SimpleNamespace(pid=123, poll=lambda: None)
        a.segments = [self.folder / "segment_0001.mp4"]
        a.segment_started_at = 100
        a.current_capture_access_lost = None
        a.current_segment_last_video_frame_advance_perf = 101
        a.current_segment_last_video_frame_value = 30
        a.current_segment_last_video_frame_out_time_seconds = 1
        a.current_segment_media_seconds = 19.9
        a.status_var = Mock()
        a.rec_indicator_var = Mock()
        a.schedule_recording_watchdog = Mock()
        a.request_automatic_segment_restart = Mock()
        a.stop_recording = Mock()
        a.hotkey_action_queue = queue.Queue()
        a.current_python_loopback_recorder = None
        a.current_session_log_dir = None

    def tick(self):
        with patch("screen_recorder.mixins.processes.time.perf_counter", return_value=120):
            self.a._recording_watchdog_tick()

    def test_gdi_stalled_despite_advancing_audio(self):
        a = self.a
        a.recording_capture_backend = "gdigrab"
        self.tick()
        a.request_automatic_segment_restart.assert_called_once()
        a.request_automatic_segment_restart.reset_mock()
        a.current_segment_last_video_frame_advance_perf = 119.9
        self.tick()
        a.request_automatic_segment_restart.assert_not_called()
        a.current_segment_last_video_frame_advance_perf = 101
        a.recording_capture_recovery_attempts = a.MAX_CAPTURE_RECOVERY_ATTEMPTS
        self.tick()
        a.stop_recording.assert_called_once()

    def test_fatal_audio_noticed_once_while_video_is_healthy(self):
        a = self.a
        a.current_segment_last_video_frame_advance_perf = 119.9
        finished = threading.Event()
        a.current_python_loopback_recorder = SimpleNamespace(finished=finished, error=OSError("lost"))
        self.tick()
        self.assertFalse(a.recording_failure_reason)
        finished.set()
        self.tick()
        self.tick()
        self.assertIn("звук", a.recording_failure_reason.lower())
        a.status_var.set.assert_called_once()
        a.stop_recording.assert_not_called()
        a.request_automatic_segment_restart.assert_not_called()

    def test_stderr_open_or_write_failure_still_drains_and_recognizes_signal(self):
        a = self.a
        data = b"x"*4089 + b"DXGI_ERROR_ACCESS_LOST" + b"y"*100000
        for fail_open in (True, False):
            with self.subTest(fail_open=fail_open):
                f = Mock()
                f.write.side_effect = OSError("full")
                f.__enter__ = Mock(return_value=f)
                f.__exit__ = Mock(return_value=False)
                proc = SimpleNamespace(pid=123, stderr=io.BytesIO(data))
                with patch("builtins.open", side_effect=OSError("denied") if fail_open else None, return_value=f):
                    t = a.start_ffmpeg_stderr_reader(proc, "log", a.segments[0], "ddagrab", 1)
                    t.join(2)
                self.assertFalse(t.is_alive())
                self.assertTrue(proc.stderr.closed or proc.stderr.tell() == len(data))
                self.assertIsNotNone(a._consume_current_capture_signal(proc))
                self.assertLessEqual(f.write.call_count, 1)

    def test_old_stderr_does_not_replace_current_error(self):
        a = self.a
        a.current_ffmpeg_stderr_tail = "current"
        p = SimpleNamespace(pid=99, stderr=io.BytesIO(b"old error" * 10000))
        t = a.start_ffmpeg_stderr_reader(p, self.folder / "previous.log", a.segments[0], "ddagrab", 0)
        t.join(2)
        self.assertFalse(t.is_alive())
        self.assertEqual(p.stderr.tell(), 90000)
        self.assertEqual(a.current_ffmpeg_stderr_tail, "current")

    def test_unconfirmed_stop_never_starts_assembly(self):
        a = self.a
        p = a.process
        p.stdin = io.BytesIO()
        p.wait = Mock(side_effect=subprocess.TimeoutExpired("synthetic", 30))
        a.terminate_process_tree = Mock()
        a.is_finalizing = True
        a.output_path = self.folder / "never.mp4"
        a.incomplete_output_path = None
        a.prepare_recording_output = Mock(side_effect=AssertionError("writer still active"))
        a._recording_stop_delivery = _RecordingStopDelivery(a.recording_session_id)
        for key in ("stop_recording_performance_sampler", "write_ai_problem_summary", "embed_recording_log_in_diagnostics"):
            setattr(a, key, Mock())
        a._stop_recording_worker(False)
        a.prepare_recording_output.assert_not_called()
        self.assertIs(a.process, p)
        self.assertFalse(a._recording_stop_delivery.pending["finished"][0])

    def test_coalesce_level_burst_and_ignore_stale_generations(self):
        a = self.a
        a.is_recording = False  # Preview queue, independent of recording tracks.
        a.running = False
        a.meter_queue = queue.Queue()
        a.audio_meter_generation = 3
        for key in ("mic_level_var", "mic_level_text", "system_level_var", "system_level_text"):
            setattr(a, key, Mock())
        for i in range(500):
            a.meter_queue.put((3, "mic", i % 100))
            a.meter_queue.put((3, "system", None))
        a.meter_queue.put((2, "mic", 0))
        a.update_audio_levels_from_queue()
        a.mic_level_var.set.assert_called_once_with(99)
        a.system_level_text.set.assert_called_once_with("—")

    def test_missing_and_short_required_audio_cannot_pass_silently(self):
        a = self.a
        a.recording_settings_snapshot = {"mic_device": "test", "system_device": NO_AUDIO}
        a.probe_av_stream_timing = Mock(return_value={"video_duration":12, "video_end":12,
                                      "audio_stream_index":None})
        a.align_segment_audio_to_video = Mock()
        for audio in (None, 2):
            a.recording_failure_reason = None
            if audio:
                a.probe_av_stream_timing.side_effect = [
                    {"video_duration":12, "video_end":12, "audio_stream_index":1,
                     "audio_duration":2, "audio_end":2},
                    {"video_end":12, "audio_end":12}]
            a.validate_media_file = Mock()
            a.prepare_segments_with_aligned_audio(a.segments)
            self.assertTrue(a.recording_failure_reason, audio)

    def _prepare_resume(self):
        a = self.a
        a.process = None
        a.is_paused = True
        a.annotation_overlay = None
        a.set_pause_button = a.stop_button = a.set_rec_state = Mock()
        a.finish_pending_auto_stop = Mock(return_value=False)
        a.get_segment_extension = Mock(return_value="mp4")
        a.capture_method_var = Mock()
        a.recording_cursor_visible = a.recording_cursor_highlight = False
        a.recording_cursor_size_percent = a.recording_cursor_highlight_size = 100
        a.get_recording_cursor_render_mode = Mock(return_value="auto")
        a.collect_settings_snapshot = Mock(return_value={})
        a.choose_capture_backend = Mock(return_value="ddagrab")
        a.should_use_nvenc = a.should_capture_system_audio_with_python_loopback = Mock(return_value=False)
        a.mic_device_var = a.system_device_var = Mock()
        a.mic_device_var.get.return_value = NO_AUDIO
        a.current_python_loopback_path = None
        a.stop_instant_dxcam_buffer = Mock()
        def command(path, capture_backend):
            self.assertEqual(threading.get_ident(), a.gui_thread_ident)
            return ["synthetic", capture_backend]
        a.build_ffmpeg_command = command
        a.start_ffmpeg_stderr_reader = a.start_ffmpeg_progress_reader = Mock()
        a.start_recording_performance_sampler = Mock()
        a.root = tk.Tcl()
        self.addCleanup(lambda: a.log_handle and a.log_handle.close())
        return a

    def _pump_until(self, predicate):
        deadline = time.monotonic() + 5
        a = self.a
        while not predicate() and time.monotonic() < deadline:
            a.root.eval("update")
            time.sleep(.002)
        self.assertTrue(predicate())

    def test_resume_stop_while_launching_does_not_block_tcl(self):
        a = self._prepare_resume()
        pending = threading.Event()
        entered = threading.Event()
        proc = SimpleNamespace(pid=99, poll=lambda: None)
        def launch(*args, **kw):
            self.assertNotEqual(threading.get_ident(), a.gui_thread_ident)
            entered.set()
            self.assertTrue(pending.wait(3))
            return proc
        a.start_managed_process = Mock(side_effect=launch)
        t0 = time.perf_counter()
        timers = []
        a.root.after(10, lambda: timers.append(time.perf_counter()-t0))
        a.resume_recording()
        a.process_hotkey_actions()
        self.addCleanup(a._cancel_hotkey_poll)
        try:
            self._pump_until(lambda: bool(timers) and entered.is_set())
            self.assertLess(timers[0], .25)
            self.assertTrue(a.is_pause_transitioning)
            self.assertIsNone(a.process)
            a.resume_recording()
            App.stop_recording(a)
            a.stop_recording.assert_not_called()
        finally:
            pending.set()
        self._pump_until(lambda: not a.is_pause_transitioning)
        self.assertIs(a.process, proc)
        self.assertFalse(a.is_paused)
        self.assertEqual(len(a.segments), 2)
        a.stop_recording.assert_called_once()
        a.start_managed_process.assert_called_once()
        print("Tcl 10 ms timer while starting FFmpeg, actual ms", round(timers[0]*1000, 2))

    def test_fallback_is_async_and_exactly_once(self):
        self._check_fallback("Failed to create duplication", True)

    def test_release_frame_at_launch_uses_one_fallback(self):
        self._check_fallback("DDA ReleaseFrame failed!", False)

    def _check_fallback(self, message, initialize_failed):
        a = self._prepare_resume()
        a.get_current_recording_log_path = lambda: self.folder / "nonexistent" / "denied.log"
        def attempt(segment, backend, **kwargs):
            self.assertNotEqual(threading.get_ident(), a.gui_thread_ident)
            if backend == "ddagrab":
                a.current_ffmpeg_stderr_tail = message
                raise RuntimeError("controlled startup failure")
            a.segments.append(segment)
        a.launch_checked_ffmpeg_segment = Mock(side_effect=attempt)
        a.should_fallback_ddagrab_startup = Mock(return_value=initialize_failed)
        a.resume_recording()
        a.process_hotkey_actions()
        self.addCleanup(a._cancel_hotkey_poll)
        self._pump_until(lambda: not a.is_pause_transitioning)
        self.assertFalse(a.is_paused)
        self.assertEqual([x.args[1] for x in a.launch_checked_ffmpeg_segment.call_args_list],
                         ["ddagrab", "gdigrab"])
        self.assertEqual(len(a.segments), 2)

    def test_diagnostics_do_not_use_tk_and_cancel_prevents_launch(self):
        from unittest.mock import MagicMock
        a = MagicMock()
        a.root = tk.Tcl()
        self.a = a
        a.running, a._exiting = True, False
        a.is_recording = a.is_finalizing = a.is_paused = False
        a.is_starting = a.is_pause_transitioning = False
        a.gui_thread_ident = threading.get_ident()
        a._pending_region = None
        a._preflight_thread = None
        a.normalize_saved_audio_choice.return_value = NO_AUDIO
        a._deliver_segment_launch = App._deliver_segment_launch.__get__(a)
        a.output_folder.get.return_value = str(self.folder)
        a.stop_recording = App.stop_recording.__get__(a)
        entered, finish = threading.Event(), threading.Event()
        recorded = []
        def probe():
            recorded.append(threading.get_ident())
            entered.set()
            finish.wait(3)
        def plan():
            a._pending_environment_probe = probe
        a.create_recording_problem_log_folder.side_effect = plan
        try:
            with patch("screen_recorder.mixins.recording_session.LOGS_DIR", self.folder), \
                 patch("screen_recorder.mixins.recording_session.TEMP_RECORDINGS_DIR", self.folder):
                App.start_recording(a)
            self._pump_until(entered.is_set)
            self.assertTrue(a.is_starting)
            self.assertNotEqual(recorded[0], a.gui_thread_ident)
            a.stop_recording()
        finally:
            finish.set()
        def complete():
            a._deliver_segment_launch()
            return not a.is_starting
        self._pump_until(complete)
        self.assertFalse(a.is_recording)
        a.start_new_segment.assert_not_called()
        a.stop_button.configure.assert_called_with(state="disabled")

    def test_settings_one_query_latest_folder_only(self):
        a = self.a
        a.root = tk.Tcl()
        a.settings_summary_values = {"free": Mock()}
        a.file_free_space_label = Mock()
        a.video_bitrate_var = Mock()
        a.video_bitrate_var.get.return_value = "16"
        a.output_folder = Mock()
        first, second = self.folder / "first", self.folder / "second"
        a.output_folder.get.return_value = str(first)
        gate = threading.Event()
        def usage(folder):
            self.assertNotEqual(threading.get_ident(), a.gui_thread_ident)
            self.assertTrue(gate.wait(3))
            return SimpleNamespace(free=(1 if Path(folder)==first else 8) * 1024**3)
        with patch("screen_recorder.mixins.ui_settings.shutil.disk_usage", side_effect=usage) as disk:
            try:
                for _ in range(3):
                    a.refresh_settings_file_info()
                a.output_folder.get.return_value = str(second)
                a.refresh_settings_file_info()
            finally:
                gate.set()
            self._pump_until(lambda: not a._settings_space_busy)
            self.assertEqual(disk.call_count, 2)
        labels = [x.args[0] for x in a.settings_summary_values["free"].set.call_args_list]
        self.assertIn("8.0 ГБ", labels[-1])
        self.assertNotIn("1.0 ГБ", str(labels))
        self.assertIn("8.0 ГБ", a.file_free_space_label.configure.call_args.kwargs["text"])

    def test_temporary_lag_is_not_loss_or_reason_to_compete_for_gpu(self):
        a = self.a
        for elapsed, video, frame in ((0,0,1), (1,.2,7), (2,2,61)):
            a.recording_progress_samples.append(dict(ffmpeg_pid=1, segment_index=1,
                perf_counter=100+elapsed, frame=frame, out_time_seconds=video))
        a.recording_progress_samples.append(dict(ffmpeg_pid=1, segment_index=2,
            perf_counter=110, frame=1, out_time_seconds=0))
        summary = a.summarize_ffmpeg_progress()
        self.assertEqual(summary["process_count"], 2)
        self.assertEqual(summary["slower_but_advancing_intervals"], 1)
        self.assertEqual(summary["unchanged_frame_intervals"], 0)
        self.assertEqual(summary["per_process"][0]["max_progress_lag_seconds"], .8)
        self.assertEqual(summary["per_process"][0]["end_progress_lag_seconds"], 0)
        a._last_gpu_sample_perf = 0
        a.recording_ffmpeg_pid = 1
        a._nvidia_smi_snapshot = Mock()
        a.recording_output_folder_snapshot = str(self.folder)
        a.recording_progress_latest = dict(ffmpeg_pid=1, progress_lag_seconds=.8, perf_counter=time.perf_counter())
        with patch("screen_recorder.mixins.smoothness_diagnostics.PSUTIL_AVAILABLE", False):
            a.collect_recording_performance_sample()
            a._nvidia_smi_snapshot.assert_not_called()
            a.recording_progress_latest["progress_lag_seconds"] = 0
            a.collect_recording_performance_sample()
            a._nvidia_smi_snapshot.assert_called_once()
        a._ddagrab_warm_done = False
        a.run_managed_process = Mock()
        self.assertFalse(a.warm_ddagrab_capture())
        a.run_managed_process.assert_not_called()

    def test_cleanup_rejects_replaced_files_and_recording_warnings(self):
        a = self.a
        a.recording_session_id = "2026-12-22_01-02-03-123"
        a.temp_dir = self.folder / ".recording_temp" / a.recording_session_id
        a.temp_dir.mkdir(parents=True)
        a.recording_output_folder_snapshot = str(self.folder)
        output = self.folder / "published.mp4"
        output.write_bytes(b"finished")
        source = a.temp_dir / "segment_0001.mp4"
        source.write_bytes(b"original")
        a.segments = [source]
        a.begin_recording_artifacts()
        a.remember_recording_artifact(source)
        a._published_recording = (output, _recording_identity(output))
        a.is_recording = False
        a.process = None
        a.recording_failure_reason = "missing sound"
        a.cleanup_temp_dir()
        self.assertIsNone(vars(a).get("_temp_cleanup_thread"))
        a.recording_failure_reason = None
        source.write_bytes(b"different item")
        a.cleanup_temp_dir()
        a._temp_cleanup_thread.join(2)
        self.assertEqual(source.read_bytes(), b"different item")

    def _create_video(self, folder, audio, *, fragmented=False, fps=60):
        a = harness(folder, shutil.which("ffmpeg"))
        a.recording_requested_fps = a.recording_effective_fps = fps
        a.recording_settings_snapshot = {"mic_device": "test", "system_device": NO_AUDIO}
        a.segments = [folder / "segment_0001.mp4"]
        args = ["-f", "lavfi", "-i", f"testsrc2=s=160x96:r={fps}:d=4"]
        if audio:
            args += ["-f", "lavfi", "-i", f"sine=frequency=660:sample_rate=48000:duration={audio}"]
        args += ["-c:v", "libx264", "-preset", "ultrafast", "-bf", "0", "-g", str(fps),
                 "-c:a", "aac", "-ar", "48000", "-ac", "2"]
        if fragmented:
            a.append_segment_container_options(args, a.segments[0])
        checked(a, [*args, str(a.segments[0])])
        a.output_path = folder / "result.mp4"
        return a

    @staticmethod
    def _picture(a, path):
        return checked(a, ["-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
                           "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"])

    @staticmethod
    def _sound(a, path):
        return checked(a, ["-i", str(path), "-map", "0:a:0", "-ac", "1",
                           "-ar", "48000", "-f", "s16le", "-"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg integration")
    def test_copy_failure_cannot_publish_an_unchecked_candidate(self):
        a = self._create_video(self.folder, 4.15, fragmented=True)
        validate = a.validate_media_file
        def damaged(path, *args, **kwargs):
            result = validate(path, *args, **kwargs)
            if "_av_trimmed" in Path(path).stem:
                a._validated_video_packets[path] -= 1
            return result
        a.validate_media_file = damaged
        a.merge_segments()
        self.assertTrue(any(event == "segment_audio_copy_fallback" for event, _ in a.events))
        self.assertTrue(any(event == "segment_audio_aligned" for event, _ in a.events))
        self.assertTrue(self._picture(a, a.segments[0]) == self._picture(a, a.output_path))
        self.assertFalse(a.child_processes)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg integration")
    def test_short_tails_copy_exact_video_and_aac_without_encoding(self):
        for fragmented, duration, fps in ((False, 4.083, 60), (False, 4.15, 72), (True, 4.15, 60)):
            with self.subTest(fragmented=fragmented, fps=fps), tempfile.TemporaryDirectory() as temp:
                a = self._create_video(Path(temp), duration, fragmented=fragmented, fps=fps)
                source = a.segments[0]
                before = a.probe_av_stream_timing(source)
                a.merge_segments()
                a.validate_media_file(a.output_path)
                after = a.probe_av_stream_timing(a.output_path)
                self.assertTrue(any(event == "segment_audio_tail_copied" for event, _ in a.events),
                                (before, [(e, d) for e, d in a.events if "fallback" in e]))
                self.assertFalse(a.recording_failure_reason)
                self.assertLess(abs(after["audio_end"] - after["video_end"]), .05)
                frames = self._picture(a, source)
                self.assertEqual(len(frames), fps * 4 * (160*96*3//2))
                self.assertTrue(frames == self._picture(a, a.output_path), "decoded video changed")
                # AAC extradata/priming can be represented differently by a new container.
                # Compare the complete retained compressed packets, including the first one.
                def packets(path):
                    return checked(a, ["-i", str(path), "-map", "0:a:0", "-c", "copy", "-f", "adts", "-"])
                original, result = packets(source), packets(a.output_path)
                self.assertTrue(len(result) > len(original)*0.90 and original.startswith(result))
                audio = self._sound(a, a.output_path)
                self.assertGreater(len(audio), 3.97 * 48000*2)
                for region in (audio[6000:16000], audio[-17000:-7000]):
                    self.assertGreater(max(memoryview(region).cast("h")), 1000)
                self.assertFalse(a.child_processes)
                print("Verified exact decoded frames and retained AAC packets", fps*4, "fragmented", fragmented)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg integration")
    def test_short_or_absent_sound_warns_before_silence_and_preserves_sources(self):
        for audio in (None, 1, 4):
            with self.subTest(audio=audio), tempfile.TemporaryDirectory() as temp:
                a = self._create_video(Path(temp), audio)
                a.current_session_log_dir = None
                a._exiting = False
                a.running = a.is_recording = a.is_finalizing = True
                a.recorded_wall_seconds = a.recorded_seconds = 4
                a.recording_stop_requested_perf = a.recording_start_requested_perf + 4
                a.hotkey_action_queue = queue.Queue()
                a.incomplete_output_path = None
                a.session_timing_detail_path = Path(temp) / "timing.json"
                a._recording_stop_delivery = _RecordingStopDelivery(a.recording_session_id)
                for key in ("stop_recording_performance_sampler", "write_pending_post_diagnostics_report",
                            "write_ai_problem_summary", "embed_recording_log_in_diagnostics",
                            "copy_debug_log_to_output", "build_post_save_diagnostics_context"):
                    setattr(a, key, Mock(return_value=None))
                a._stop_recording_worker(True)
                ok, error, _ = a._recording_stop_delivery.pending["finished"]
                self.assertTrue(ok, error)
                self.assertTrue(a.output_path.is_file())
                self.assertTrue(a.segments[0].is_file())
                self.assertEqual(bool(a.recording_failure_reason), audio != 4)
                self.assertTrue(self._picture(a, a.segments[0]) == self._picture(a, a.output_path))
                if audio:
                    pcm = memoryview(self._sound(a, a.output_path)).cast("h")
                    self.assertGreater(max(pcm[8000:16000]), 1000)
                    self.assertEqual(max(pcm[140000:145000]) > 1000, audio == 4)
                else:
                    self.assertFalse(a.media_has_audio_stream(a.output_path))
                self.assertFalse(a.child_processes)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg integration")
    def test_repair_keeps_dxgi_pause_and_both_sound_sources(self):
        import verify_capture_recovery as recovery
        a = self.a
        validate = a.validate_media_file
        def fail_first(path, *args, **kwargs):
            a.validate_media_file = validate
            raise RuntimeError("controlled initial container failure")
        a.validate_media_file = fail_first
        a.get_current_recording_log_path = lambda: self.folder / "nonexistent" / "denied.log"
        with patch.object(recovery, "harness", return_value=a):
            recovery.media_check(self.folder, Path(a.ffmpeg_path), "libx264", ".mp4")
        self.assertTrue(any(e == "invalid_segment_repaired" for e, _ in a.events))
        self.assertEqual(a.capture_recovery_segments[str(a.segments[0])]["plan"]["padding_frames"], 42)
        self.assertEqual(len(self._picture(a, a.output_path)) // (160*96*3//2), 102)
        pcm = memoryview(self._sound(a, a.output_path)).cast("h")
        for t, hz in ((1.4, 220), (1.4, 440), (2.8, 880)):
            samples = pcm[int(t*48000):int(t*48000)+9600]
            self.assertEqual(len(samples), 9600)
            tone = abs(sum(x * cmath.exp(-2j*cmath.pi*hz*i/48000) for i,x in enumerate(samples))) / len(samples)
            self.assertGreater(tone, 100, (t, hz, tone))
        self.assertFalse(a.child_processes)

    def test_cleanup_of_published_session_keeps_foreign_files(self):
        a = self.a
        a.recording_session_id = "2026-12-22_01-02-03-123"
        parent = self.folder / ".recording_temp"
        d = a.temp_dir = parent / a.recording_session_id
        d.mkdir(parents=True)
        a.recording_output_folder_snapshot = str(self.folder)
        a.output_path = self.folder / "result.mp4"
        a.output_path.write_bytes(b"synthetic published")
        a.segments = [d / "segment_0001.mp4"]
        a.segments[0].write_bytes(b"generated")
        a.begin_recording_artifacts()
        a.remember_recording_artifact(a.segments[0])
        a._published_recording = (a.output_path, _recording_identity(a.output_path))
        other = d / "personal.txt"
        other.write_bytes(b"foreign")
        a.is_recording = False
        a.process = None
        a.cleanup_temp_dir()
        thread = getattr(a, "_temp_cleanup_thread", None)
        if thread:
            thread.join(2)
        self.assertTrue(other.is_file())
        self.assertEqual(other.read_bytes(), b"foreign")
        self.assertFalse(a.segments[0].exists())
        self.assertTrue(a.output_path.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
