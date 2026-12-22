"""Synthetic Windows recovery and publication cases, no real devices or desktop."""
from pathlib import Path
from unittest.mock import patch, Mock
import os
import queue
import shutil
import subprocess
import time
import unittest

import verify_save_safety as safety
from screen_recorder.app import ScreenRecorderProWin11 as Recorder
from screen_recorder.components.live_audio import FFmpegAudioTrack


class Recovery(unittest.TestCase):
    setUp = safety.SaveSafety.setUp
    video = safety.SaveSafety.video
    raw = safety.SaveSafety.raw
    wav = safety.SaveSafety.wav

    def scan(self):
        self.app.hotkey_action_queue = queue.Queue()
        self.app.scan_orphan_segments_worker(None, [self.root], None, self.root)
        return self.app.hotkey_action_queue.get_nowait()[-1]

    def test_bad_tail_normal(self):
        first = self.video()
        self.wav(first)
        bad = self.session / "segment_0002.mp4"
        bad.touch()
        a = self.app
        a.temp_dir = self.session
        a.segments = [first, bad]
        a.output_path = self.root / "запись.mp4"
        a.python_loopback_audio_segments[str(first)] = first.with_suffix(".system_loopback.wav")
        a.python_loopback_sync_metadata[str(first)] = {"sync_plan": a.build_python_loopback_sync_plan(100, 100)}
        candidate = a.prepare_recording_output()
        a.merge_segments()
        self.assertIn(bad.name, a.recording_failure_reason)
        self.assertEqual(self.raw(first), self.raw(candidate))
        self.assertGreater(max(memoryview(self.raw(candidate, audio=True)).cast("h")), 500)
        self.assertTrue(bad.exists() and first.exists())
        self.assertIn("неполная", a.output_path.name.lower())

    def test_crash_and_duplicate(self):
        first = self.video()
        second = self.session / "segment_0002.mp4"
        second.touch()
        self.assertTrue(self.scan())
        file = self.app.assemble_recovered_session(self.session, [first, second])
        self.assertEqual(self.raw(first), self.raw(file))
        self.assertIn("частич", file.name.lower())
        self.assertFalse(self.scan())
        second.write_bytes(b"changed")
        self.assertTrue(self.scan())

    def test_saved_session_changed_or_missing_output(self):
        first = self.video()
        file = self.app.assemble_recovered_session(self.session, [first])
        self.assertFalse(self.scan())
        file.rename(self.root / "renamed.mkv")
        self.assertTrue(self.scan())

    def test_blocked_second_segment_remains_recoverable(self):
        first, second = self.video(), self.video(2, color="blue")
        check = self.app.inspect_recovery_video
        def block(path):
            if path == second:
                raise RuntimeError("unreadable")
            return check(path)
        with patch.object(self.app, "inspect_recovery_video", side_effect=block), \
                patch.object(self.app, "try_repair_invalid_segment", return_value=None):
            partial = self.app.assemble_recovered_session(self.session, [first, second])
        self.assertIn("Частично", partial.name)
        self.assertTrue(self.scan())
        complete = self.app.assemble_recovered_session(self.session, [first, second])
        self.assertEqual(self.raw(complete), self.raw(first) + self.raw(second))
        self.assertFalse(self.scan())

    def test_repair_without_ffprobe(self):
        first = self.video()
        self.app.get_ffprobe_path = lambda: None
        repaired = self.app.try_repair_invalid_segment(first, "test")
        self.assertIsNotNone(repaired)
        self.assertEqual(self.raw(first), self.raw(repaired))

    def test_truncated_video(self):
        for ext in (".mp4", ".mkv"):
            with self.subTest(ext=ext):
                folder = self.root / ("broken" + ext)
                folder.mkdir()
                path = folder / ("segment_0001" + ext)
                args = ["-f", "lavfi", "-i", "testsrc2=s=160x96:r=30:d=3", "-c:v",
                        "libx264", "-preset", "ultrafast", "-bf", "0", "-g", "15"]
                self.app.append_segment_container_options(args, path)
                safety.checked(self.app, [*args, str(path)])
                raw = self.raw(path)
                path.write_bytes(path.read_bytes()[:int(path.stat().st_size*.8)])
                damaged = path.read_bytes()
                result = self.app.assemble_recovered_session(folder, [path])
                decoded = self.raw(result)
                self.assertGreaterEqual(len(decoded), 45*160*96*3)
                self.assertEqual(decoded, raw[:len(decoded)])
                self.assertEqual(path.read_bytes(), damaged)
                self.assertIn("частич", result.name.lower())
                self.assertFalse(self.app.child_processes)

    def test_sharing_violation_only(self):
        a = self.app
        a.output_path = self.root / "result.mp4"
        candidate = a.prepare_recording_output()
        candidate.write_bytes(b"ready")
        locked = PermissionError("test lock")
        locked.winerror = 32
        rename = os.rename
        def transient(src, dst):
            if mocked.call_count == 1:
                raise locked
            return rename(src, dst)
        with patch("os.rename", side_effect=transient) as mocked:
            saved = a.publish_recording_output()
        self.assertEqual(Path(saved).read_bytes(), b"ready")
        self.assertEqual(mocked.call_count, 2)
        candidate = a.prepare_recording_output()
        candidate.write_bytes(b"other")
        with patch("os.rename", side_effect=PermissionError("denied")) as denied:
            with self.assertRaises(PermissionError):
                a.publish_recording_output()
        self.assertEqual(denied.call_count, 1)
        self.assertEqual(candidate.read_bytes(), b"other")

    def test_explicit_partial_recovery_keeps_unsynced_audio_separate(self):
        first = self.video()
        self.wav(first)
        second = self.video(2, color="blue")
        orphan = self.wav(second)
        orphan.with_suffix(".sync.json").unlink()
        results = queue.Queue()
        self.app.orphan_recovery_worker([(self.session, [first, second])], self.root, results)
        outputs, errors = results.get_nowait()
        self.assertEqual(errors, [])
        self.assertIn("Частично", outputs[0].name)
        self.assertEqual(self.raw(outputs[0]), self.raw(first) + self.raw(second))
        pcm = memoryview(self.raw(outputs[0], audio=True)).cast("h")
        self.assertGreater(max(pcm[1500:6000]), 500)
        self.assertLess(max(map(abs, pcm[11000:14000])), 5)
        self.assertTrue(orphan.exists())

    def test_probe_identity_ignores_access_only(self):
        path = self.video()
        a = self.app
        a._merge_timings = {}
        original = a._probe_stream_timing
        def read(p):
            result = original(p)
            st = p.stat()
            os.utime(p, ns=(st.st_atime_ns - 3000000000, st.st_mtime_ns))
            return result
        with patch.object(a, "_probe_stream_timing", side_effect=read) as probe:
            before = a.probe_av_stream_timing(path)
            self.assertEqual(a.probe_av_stream_timing(path), before)
            self.assertEqual(probe.call_count, 1)
            st = path.stat()
            os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 3000000000))
            a.probe_av_stream_timing(path)
            self.assertEqual(probe.call_count, 2)

    def test_short_wav_warns_and_preserves_signal(self):
        first = self.video()
        wav = self.wav(first, duration=0.3)
        original = wav.read_bytes()
        result = self.app.assemble_recovered_session(self.session, [first])
        self.assertIn("Частично", result.name)
        self.assertEqual(self.raw(result), self.raw(first))
        pcm = memoryview(self.raw(result, audio=True)).cast("h")
        self.assertGreater(max(pcm[500:1500]), 500)
        self.assertLess(max(map(abs, pcm[5000:6000])), 5)
        self.assertEqual(original, wav.read_bytes())
        self.assertFalse(self.scan())

    def test_malformed_sync_preserves_video(self):
        first = self.video()
        wav = self.wav(first)
        marker = wav.with_suffix(".sync.json")
        original = marker.read_bytes()
        marker.write_bytes(b"[]")
        result = self.app.assemble_recovered_session(self.session, [first], allow_partial_audio=True)
        self.assertIn("Частично", result.name)
        self.assertEqual(self.raw(first), self.raw(result))
        self.assertFalse(self.app.inspect_recovery_video(result)["audio"])
        self.assertTrue(wav.exists())
        self.assertFalse(self.scan())
        marker.write_bytes(original)
        self.assertTrue(self.scan())

    def test_motion_windows(self):
        from screen_recorder.diagnostic_analysis import _low_cadence_window
        from screen_recorder.frame_analysis import summarize_cadence_windows
        for fps, repeats, expected in ((60, 3, True), (90, 24, True), (60, 0, False),
                                       (60, 1, False), (60, 58, False)):
            diffs = [0 if (k * repeats) % fps < repeats else 8 for k in range(fps)]
            windows, *_ = summarize_cadence_windows(
                diffs, fps, .02, .75, Recorder.classify_visual_motion_window)
            self.assertEqual(any(_low_cadence_window(w, fps) for w in windows), expected)

    def test_mp4_flush_and_control_interval(self):
        a = self.app
        a.get_video_settings_for_ffmpeg = lambda: (60, "16M", "32M")
        a.get_monitor_rects = lambda: [(0, 0, 160, 96)]
        a.recording_settings_snapshot = {}
        a.should_use_nvenc = lambda: False
        a.should_draw_native_recording_cursor = lambda: False
        a.collect_audio_sources = lambda: []
        a.capture_region = None
        command = a.build_ffmpeg_command(self.session/"test.mp4", "ddagrab")
        for flag, value in (("-frag_duration", "1000000"), ("-flush_packets", "1"),
                            ("-stats_period", "0.1"), ("-progress", "pipe:1")):
            self.assertEqual(command[command.index(flag)+1], value)
        self.assertIn("-nostats", command)

    def test_release_frame(self):
        message = "[ddagrab] DDA ReleaseFrame failed!"
        self.assertEqual(Recorder.classify_ffmpeg_capture_stderr(message, "ddagrab"), "dxgi_access_lost")
        self.assertIsNone(Recorder.classify_ffmpeg_capture_stderr(message, "gdigrab"))
        self.assertFalse(Recorder.should_fallback_ddagrab_startup("NVENC failed"))

    def test_stop_clock(self):
        a = self.app
        events = []
        p = a.process = Mock(pid=321)
        p.poll.return_value = 0
        p.stdin.write.side_effect = lambda _: events.append("video")
        def wait(timeout):
            events.append("wait")
            if timeout < 1:
                raise subprocess.TimeoutExpired("video", timeout)
            return 0
        p.wait.side_effect = wait
        a.live_audio_tracks = {"mic": Mock(), "system": Mock()}
        for key, track in a.live_audio_tracks.items():
            track.request_stop.side_effect = lambda k=key: events.append(k)
        a.segments = []
        a.stop_current_segment()
        self.assertEqual(events, ["video", "wait", "mic", "system", "wait"])

    def test_late_toggle(self):
        for late in (True, False):
            track = FFmpegAudioTrack(self.session / "none.wav", "mic", self.app, lambda: [])
            track.opened_during_recording = late
            track._open_perf = time.perf_counter()
            track.request_stop()
            track._run()
            if late:
                self.assertIsNone(track.error)
                self.assertTrue(track.stopped_before_first_sample)
            else:
                self.assertIsNotNone(track.error)


if __name__ == "__main__":
    unittest.main(verbosity=2)

