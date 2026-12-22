"""Live toggles, bounded meter updates, clocked PCM and actual AAC. No device input."""
import cmath
import io
import queue
import shutil
import tempfile
import threading
import time
import tkinter as tk
import unittest
import wave
from pathlib import Path
from unittest.mock import Mock, patch

from screen_recorder.components.annotation_overlay import AnnotationOverlay
from screen_recorder.components.live_audio import LiveAudioTrack
from screen_recorder.shared import NO_AUDIO, MIC_AUDIO_DEFAULT, SYSTEM_AUDIO_DEFAULT
from verify_capture_recovery import harness, checked


class LiveAudio(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Звук 106 ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        a = self.app = harness(self.folder, shutil.which("ffmpeg") or "ffmpeg")
        del a.stop_python_loopback_for_current_segment
        a.root = tk.Tcl()
        a.gui_thread_ident = threading.get_ident()
        a.running = False
        a.is_recording = True
        a.is_paused = a.is_finalizing = a.is_starting = a.is_pause_transitioning = False
        a._exiting = False
        a.status_var = tk.StringVar(a.root)
        a.audio_meter_generation = 3
        a.meter_queue = queue.Queue()
        a.current_python_loopback_recorder = a.current_python_loopback_path = None
        a.current_python_loopback_segment = None
        a.last_enabled_audio_choice = {"mic": "Test mic", "system": "Stereo Mix"}
        a.main_audio_combos = {}
        a.main_audio_switches = {}
        a.main_audio_toggles = {}
        a.should_capture_system_audio_with_python_loopback = lambda name: False
        a.recording_settings_snapshot = {"mic_device": NO_AUDIO, "system_device": NO_AUDIO}
        a.build_audio_input_args = self.input_args
        a.segments = [self.folder / "segment_0001.mp4"]
        a.output_path = self.folder / "result.mp4"
        a._recording_artifacts = {}
        panel = self.panel = object.__new__(AnnotationOverlay)
        panel.app = a
        panel.update_bubble_indicator = panel.update_tool_controls = Mock()
        panel.toolbar_record_button = panel.toolbar_pause_button = None
        panel.panel_audio_switches = {}
        panel.panel_audio_toggles = {}
        panel.panel_audio_combos = {}
        for key in ("mic", "system"):
            device = tk.StringVar(a.root, value=NO_AUDIO)
            setattr(a, key + "_device_var", device)
            setattr(a, key + "_level_var", tk.IntVar(a.root))
            setattr(a, key + "_level_text", tk.StringVar(a.root))
            setattr(a, key + "_volume_var", tk.IntVar(a.root, value=100))
            device.trace_add("write", lambda *_args, k=key, v=device: a.refresh_main_audio(k, v))
            a.main_audio_combos[key] = {"values": [NO_AUDIO, a.last_enabled_audio_choice[key]]}
            a.main_audio_switches[key] = Mock()
            a.main_audio_toggles[key] = tk.BooleanVar(a.root)
            panel.panel_audio_switches[key] = Mock()
            panel.panel_audio_toggles[key] = tk.BooleanVar(a.root)
            panel.panel_audio_combos[key] = Mock()
        self.addCleanup(self.finish)

    def finish(self):
        a = self.app
        if getattr(a, "live_audio_tracks", None) is not None:
            a.stop_python_loopback_for_current_segment()
        self.assertFalse(a.child_processes)

    def input_args(self, kind, device, for_meter):
        self.assertNotEqual(threading.get_ident(), self.app.gui_thread_ident)
        self.assertIn(device, ("Test mic", "Stereo Mix"))
        hz = 440 if kind == "mic" else 1200
        return ["-re", "-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=48000:duration=20"]

    def toggle(self, source, value, *, main=False):
        a = self.app
        var = getattr(a, source + "_device_var")
        default = MIC_AUDIO_DEFAULT if source == "mic" else SYSTEM_AUDIO_DEFAULT
        button = (a.main_audio_toggles if main else self.panel.panel_audio_toggles)[source]
        button.set(value)
        cmd = a.toggle_main_audio if main else self.panel.toggle_panel_audio
        cmd(source, var, default, button)
        self.assertEqual(value, var.get() != NO_AUDIO, a.status_var.get())
        self.assertEqual(value, a.main_audio_toggles[source].get())

    def test_switches_only_and_no_new_device_on_pause(self):
        a, panel = self.app, self.panel
        panel.update_record_controls()
        panel.panel_audio_switches["system"].configure.assert_called_with(state="normal")
        panel.panel_audio_combos["mic"].configure.assert_called_with(state="disabled")
        a.is_paused = True
        self.toggle("mic", True)
        self.assertEqual(a.mic_device_var.get(), "Test mic")
        a.update_audio_levels_from_queue()
        self.assertEqual(a.mic_level_text.get(), "0%")
        self.assertFalse(a.child_processes)
        for state in ("is_starting", "is_pause_transitioning", "is_finalizing"):
            setattr(a, state, True)
            panel.update_record_controls()
            panel.panel_audio_switches["mic"].configure.assert_called_with(state="disabled")
            btn = panel.panel_audio_toggles["mic"]
            btn.set(False)
            panel.toggle_panel_audio("mic", a.mic_device_var, MIC_AUDIO_DEFAULT, btn)
            self.assertTrue(btn.get())
            setattr(a, state, False)

    def test_coreaudio_peak_and_buffered_mute_boundary(self):
        a = self.app
        a.system_device_var.set("Stereo Mix")
        track = LiveAudioTrack(self.folder / "fake.wav", "system")
        a.live_audio_tracks = {"system": track}
        track.capture_start_perf = 10.079
        track._part_start = 10.0
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav, patch("screen_recorder.components.live_audio.time") as clock:
            wav.setparams((2, 2, 48000, 0, "NONE", ""))
            clock.perf_counter.return_value = 10
            self.toggle("system", False)
            clock.perf_counter.return_value = 10.060
            self.toggle("system", True, main=True)
            clock.perf_counter.return_value = 10.10
            data = b"\x00\x80\x00\x40" * 4800
            track._write_wav_pcm_with_limit(wav, data[:4096])
            self.assertEqual(track.level(), 0)
            track._write_wav_pcm_with_limit(wav, data[4096:])
            a.meter_queue.put((3, "system", 2))
            a.update_audio_levels_from_queue()
            self.assertEqual(a.system_level_var.get(), 100)
            self.assertEqual(a.system_level_text.get(), "100%")
            clock.perf_counter.return_value = 10.45
            self.assertEqual(track.level(), 0)
            self.toggle("system", False)
            track._write_wav_pcm_with_limit(wav, data)
        a.live_audio_tracks = None
        with wave.open(io.BytesIO(buffer.getvalue())) as wav:
            samples = wav.readframes(9600)
        self.assertFalse(any(samples[:2880 * 4]))
        self.assertEqual(samples[2881 * 4:4800 * 4], data[2881 * 4:])
        self.assertFalse(any(samples[4800 * 4:]))

    def test_missing_anchor_must_not_move_late_voice_to_start(self):
        a = self.app
        path = a.segments[0]
        a.media_has_audio_stream = Mock(return_value=False)
        a.python_loopback_sync_metadata[str(path)] = {
            "live_audio": True, "sync_plan": a.build_python_loopback_sync_plan(107, None)}
        with self.assertRaisesRegex(RuntimeError, "привязки"):
            a.mix_python_loopback_audio_into_segment(path, path.with_suffix(".wav"), a.output_path)
        self.assertFalse(a.output_path.exists())

    def test_incomplete_second_track_retains_warning(self):
        a = self.app
        a.start_segment_audio(a.segments[0])
        for key in ("mic", "system"):
            t = LiveAudioTrack(self.folder / f"{key}.wav", key)
            a.live_audio_tracks[key] = t
            t.capture_start_perf = a.segment_capture_started_perf = 100
            t.finished.set()
            if key == "mic":
                with wave.open(str(t.output_path), "wb") as wav:
                    wav.setparams((2, 2, 48000, 0, "NONE", ""))
                    wav.writeframes(bytes(48000 * 4))
                a.current_python_loopback_recorder = t
            else:
                t.error = OSError("test device failed")
        result = a.stop_python_loopback_for_current_segment()
        self.assertEqual(result, self.folder / "mic.wav")
        self.assertIn("test device failed", a.recording_failure_reason)
        self.assertEqual(a.python_loopback_sync_metadata[str(a.segments[0])]["status"], "incomplete")

    def picture(self, path):
        return checked(self.app, ["-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
                                  "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"])

    def sound(self, path):
        return memoryview(checked(self.app, ["-i", str(path), "-map", "0:a:0", "-ac", "1",
                                            "-ar", "8000", "-f", "s16le", "-"])).cast("h")

    def assert_tones(self, pcm, center, mic, system):
        pos = round(center * 8000)
        window = pcm[pos - 600:pos + 600]
        self.assertEqual(len(window), 1200)
        for hz, active in ((440, mic), (1200, system)):
            power = abs(sum(x * cmath.exp(-2j * cmath.pi * hz * i / 8000)
                            for i, x in enumerate(window))) / len(window)
            self.assertTrue(power > 350 if active else power < 30, (center, hz, power, active))

    def video(self, path, seconds):
        checked(self.app, ["-f", "lavfi", "-i", f"testsrc2=s=160x96:r=30:d={seconds:.6f}",
                           "-c:v", "libx264", "-bf", "0", "-g", "30", "-preset", "ultrafast", str(path)])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg integration")
    def test_real_workers_switch_audio_and_mux_without_losing_frames(self):
        a = self.app
        first = a.segments[0]
        self.video(first, 1)
        a.start_segment_audio(first)
        self.assertEqual(a.live_audio_tracks, {})
        self.assertFalse(a.child_processes)
        a.stop_python_loopback_for_current_segment()
        a.is_paused = True
        self.toggle("mic", True)
        a.is_paused = False
        second = self.folder / "segment_0002.mp4"
        a.segments.append(second)
        a.start_segment_audio(second)
        self.assertFalse(a.collect_audio_sources())  # no second reader in video FFmpeg
        mic = a.live_audio_tracks["mic"]
        self.assertTrue(mic.started.wait(5), mic.error)
        a.segment_capture_started_perf = start = time.perf_counter()
        windows = []
        def hold(mic_on, system_on):
            then = time.perf_counter()
            # Real-time test signal. Each window is well away from codec boundaries.
            while time.perf_counter() - then < 0.65:
                a.update_audio_levels_from_queue()
                time.sleep(0.025)
            for key, active in (("mic", mic_on), ("system", system_on)):
                self.assertEqual(getattr(a, key + "_level_var").get() > 0, active, key)
            windows.append((time.perf_counter() - start - 0.23, mic_on, system_on))

        hold(True, False)
        self.toggle("mic", False)
        mute_start = time.perf_counter() - mic.capture_start_perf
        time.sleep(0.1)
        mute_end = time.perf_counter() - mic.capture_start_perf
        self.toggle("mic", True)
        self.toggle("system", True)
        system = a.live_audio_tracks["system"]
        self.assertTrue(system.started.wait(5), system.error)
        hold(True, True)
        self.toggle("mic", False, main=True)
        self.assertEqual(a.mic_level_var.get(), 0)
        hold(False, True)
        self.toggle("system", False)
        hold(False, False)
        self.toggle("mic", True)
        self.assertIs(mic, a.live_audio_tracks["mic"])
        hold(True, False)
        self.toggle("system", True, main=True)
        self.assertIs(system, a.live_audio_tracks["system"])
        hold(True, True)
        duration = time.perf_counter() - start
        for track in a.live_audio_tracks.values():
            track.request_stop()
        self.video(second, duration)
        a.stop_python_loopback_for_current_segment()
        self.assertFalse(a.recording_failure_reason)
        self.assertFalse(a.child_processes)
        with wave.open(str(mic.output_path), "rb") as wav:
            first_muted = int(mute_start * 48000) + 1
            wav.setpos(first_muted)
            silence = wav.readframes(int(mute_end * 48000) - first_muted)
            self.assertGreaterEqual(len(silence), 4 * 4700)
            self.assertFalse(any(silence), "Buffered tone reached the muted interval")
        a.merge_segments()
        self.assertFalse(a.recording_failure_reason)
        expected = self.picture(first) + self.picture(second)
        self.assertEqual(self.picture(a.output_path), expected)
        pcm = self.sound(a.output_path)
        self.assert_tones(pcm, .45, False, False)
        for center, mic_on, system_on in windows:
            self.assert_tones(pcm, 1 + center, mic_on, system_on)
        restored = a.assemble_recovered_session(self.folder, [], self.folder)
        self.assertEqual(self.picture(restored), expected)
        pcm = self.sound(restored)
        self.assert_tones(pcm, .45, False, False)
        for center, mic_on, system_on in windows:
            self.assert_tones(pcm, 1 + center, mic_on, system_on)
        print("Verified frames", len(expected) // (160 * 96 * 3 // 2),
              "tone windows", len(windows) + 1, "per saved/recovered output", flush=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
