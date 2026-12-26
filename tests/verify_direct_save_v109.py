"""Synthetic current-session save and history checks. No capture, devices or real state."""
import cmath
import queue
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import verify_save_safety as safety
from screen_recorder.app import ScreenRecorderProWin11 as Recorder
from screen_recorder.mixins import ui_recordings as ui
from screen_recorder.mixins.recording_control import _RecordingStopDelivery
from screen_recorder.history_repository import history_key


class DirectSave(unittest.TestCase):
    setUp = safety.SaveSafety.setUp
    video = safety.SaveSafety.video
    raw = safety.SaveSafety.raw
    wav = safety.SaveSafety.wav

    def stop(self):
        a = self.app
        a._exiting = False
        a.running = a.is_finalizing = a.is_recording = True
        a.recording_stop_requested_perf = a.recording_start_requested_perf + 1
        a.recorded_wall_seconds = a.recorded_seconds = 1
        a.current_session_log_dir = a.incomplete_output_path = None
        a.hotkey_action_queue = queue.Queue()
        a._recording_stop_delivery = _RecordingStopDelivery(a.recording_session_id)
        for key in ("stop_recording_performance_sampler", "write_pending_post_diagnostics_report",
                    "write_ai_problem_summary", "embed_recording_log_in_diagnostics",
                    "copy_debug_log_to_output", "build_post_save_diagnostics_context"):
            setattr(a, key, Mock(return_value=None))
        a._stop_recording_worker(True)
        self.assertFalse(a.child_processes)
        return a._recording_stop_delivery.pending["finished"][:2]

    def test_removed_video_reconstruction(self):
        for name in ("recover_orphan_segments", "assemble_recovered_session", "scan_orphan_segments_worker",
                     "try_repair_invalid_segment", "prepare_segments_with_capture_recovery",
                     "persist_loopback_recovery_anchor"):
            self.assertFalse(hasattr(Recorder, name), name)
        from screen_recorder import gui_dispatch
        self.assertNotIn("orphan_scan_finished", gui_dispatch.RESULT_METHODS)

    def test_two_wavs_without_probe(self):
        a = self.app
        first = self.video()
        a.segments = [first]
        a.output_path = self.root / "Два источника.mp4"
        tracks = []
        for source, hz in (("mic", 440), ("system", 1200)):
            wav = first.with_suffix("." + source + ".wav")
            safety.checked(a, ["-f", "lavfi", "-i", f"sine=frequency={hz}:sample_rate=48000:duration=1",
                               "-c:a", "pcm_s16le", "-ac", "2", str(wav)])
            tracks.append({"source": source, "wav_path": str(wav),
                           "sync_plan": a.build_python_loopback_sync_plan(100, 100)})
        a.python_loopback_audio_segments[str(first)] = Path(tracks[0]["wav_path"])
        a.python_loopback_sync_metadata[str(first)] = dict(tracks[0], live_audio=True, second_track=tracks[1])
        a.get_ffprobe_path = lambda: None
        ok, error = self.stop()
        self.assertTrue(ok, error)
        self.assertEqual(self.raw(first), self.raw(a.output_path))
        pcm = memoryview(self.raw(a.output_path, audio=True)).cast("h")
        for pos in (500, 3600, 6700):
            samples = pcm[pos:pos+800]
            self.assertEqual(len(samples), 800)
            for hz in (440, 1200):
                power = abs(sum(x * cmath.exp(-2j*cmath.pi*hz*i/8000) for i,x in enumerate(samples))) / 800
                self.assertGreater(power, 350, (hz, pos))
        self.assertFalse(list(self.session.glob("*_with_system_audio*")))

    def test_live_mix_all_copy_formats(self):
        a = self.app
        for index, suffix in enumerate((".mp4", ".mov", ".mkv"), 1):
            with self.subTest(suffix=suffix):
                src = self.session / (f"segment_{index:04d}" + (".mkv" if suffix == ".mkv" else ".mp4"))
                args = ["-f", "lavfi", "-i", "testsrc2=s=160x96:r=30:d=1",
                        "-c:v", "libx264", "-bf", "0", "-preset", "ultrafast"]
                a.append_segment_container_options(args, src)
                safety.checked(a, [*args, str(src)])
                wav = self.wav(src)
                a.segments = [src]
                a.output_path = self.root / ("Готовая запись" + suffix)
                a.python_loopback_audio_segments = {str(src): wav}
                a.python_loopback_sync_metadata = {str(src): {
                    "live_audio": True, "sync_plan": a.build_python_loopback_sync_plan(100, 100)}}
                with patch.object(a, "run_merge_command", side_effect=AssertionError("second pass")):
                    ok, error = self.stop()
                self.assertTrue(ok, error)
                self.assertFalse(a.recording_failure_reason)
                self.assertEqual(self.raw(src), self.raw(a.output_path))
                pcm = memoryview(self.raw(a.output_path, audio=True)).cast("h")
                for start in (500, 3600, 6700):
                    self.assertGreater(max(pcm[start:start + 800]), 1000)
                self.assertTrue(src.exists() and wav.exists())
                self.assertFalse(list(self.root.glob(".recording_save_*")))

    def test_long_confirmed_desktop_gap_keeps_video_and_original_wavs(self):
        a = self.app
        first = self.video()
        a.segments = [first]
        a.output_path = self.root / "Защищённый экран.mp4"
        wav = self.wav(first, duration=12)
        second = first.with_suffix(".microphone.wav")
        second.write_bytes(wav.read_bytes())
        original = wav.read_bytes()
        plan = a.build_python_loopback_sync_plan(100, 100)
        a.python_loopback_audio_segments[str(first)] = wav
        a.python_loopback_sync_metadata[str(first)] = {
            "live_audio": True, "sync_plan": plan,
            "second_track": {"source": "mic", "wav_path": str(second), "sync_plan": plan}}
        a.note_capture_gap()
        ok, error = self.stop()
        self.assertTrue(ok, error)
        self.assertTrue(a.recording_failure_reason)
        self.assertEqual(self.raw(first), self.raw(a.output_path))
        self.assertGreater(max(memoryview(self.raw(a.output_path, audio=True)).cast("h")), 1000)
        self.assertEqual(wav.read_bytes(), original)
        self.assertEqual(second.read_bytes(), original)

    def test_nonzero_capture_exit_keeps_warning(self):
        a = self.app
        a.process = Mock(pid=321)
        a.process.wait.return_value = a.process.poll.return_value = 1
        a.segments = [self.session / "segment_0001.mp4"]
        a.stop_current_segment()
        self.assertIn("кодом 1", a.recording_failure_reason)

    def test_short_but_playable_output_not_published(self):
        a = self.app
        source = self.video()
        a.segments = [source]
        a.output_path = self.root / "Запись.mp4"
        a.output_path.write_bytes(b"previous")
        before = source.read_bytes()
        def shorten(command):
            safety.checked(a, ["-i", str(source), "-frames:v", "29", "-c", "copy", str(a.pending_output_path)])
        a.run_merge_command = shorten
        ok, error = self.stop()
        self.assertFalse(ok)
        self.assertIn("29", error)
        self.assertIn("30", error)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(a.output_path.read_bytes(), b"previous")
        self.assertTrue(a.incomplete_output_path.is_file())
        self.assertEqual(len(self.raw(a.incomplete_output_path)), 29 * 160 * 96 * 3)

    def test_no_probe_different_track_layout_rejected(self):
        a = self.app
        first, second = self.video(), self.video(2, color="blue")
        wav = self.wav(second)
        a.segments = [first, second]
        a.output_path = self.root / "result.mp4"
        a.python_loopback_audio_segments[str(second)] = wav
        a.python_loopback_sync_metadata[str(second)] = {"sync_plan": a.build_python_loopback_sync_plan(100, 100)}
        a.get_ffprobe_path = lambda: None
        candidate = a.prepare_recording_output()
        with self.assertRaisesRegex(RuntimeError, "аудиодорож"):
            a.merge_segments()
        self.assertFalse(candidate.exists())
        self.assertTrue(all(p.exists() for p in (first, second, wav)))


class ClearHistory(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Записи 109 ")
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.path = self.folder / "history.json"
        setting = patch.object(ui, "RECENT_RECORDINGS_PATH", self.path)
        setting.start()
        self.addCleanup(setting.stop)
        self.files = {self.folder / f"{n}.mp4": str(n).encode() for n in range(35)}
        for path, data in self.files.items():
            path.write_bytes(data)
        self.app = self.owner()
        self.app.register_recent_recording(self.folder / "missing.mkv", 3)
        self.app.refresh_recent_recordings()

    def owner(self):
        a = object.__new__(Recorder)
        a.root = Mock()
        a.output_folder = Mock()
        a.output_folder.get.return_value = str(self.folder)
        a.recent_hint = Mock()
        a.recent_recordings = Mock()
        a.recent_recordings.get_children.return_value = []
        a.recent_recordings.selection.return_value = ()
        a.recent_recordings.insert.side_effect = (str(i) for i in range(250))
        a.clear_history_button = Mock()
        a.log_exception = Mock()
        return a

    def test_all_files_stay_hidden_on_restart_and_new_visible(self):
        a = self.app
        self.assertEqual(len(a.recent_history), 30)
        a._last_result_card = ("old",)
        with patch.object(ui.messagebox, "askyesno", return_value=True):
            a.clear_recent_history()
        self.assertEqual(a.recent_history, [])
        self.assertFalse(a._recent_recording_paths)
        self.assertIsNone(a._last_result_card)
        fresh = self.owner()
        fresh.refresh_recent_recordings()
        self.assertFalse(fresh.recent_history)
        self.assertTrue(set(map(history_key, self.files)) <= fresh._recent_hidden_paths)
        self.assertEqual({p: p.read_bytes() for p in self.files}, self.files)
        new = self.folder / "new.mp4"
        new.write_bytes(b"next")
        fresh.refresh_recent_recordings()
        self.assertEqual([x["path"] for x in fresh.recent_history], [str(new)])
        self.assertTrue(fresh.register_recent_recording(next(iter(self.files)), 1))
        self.assertEqual(len(fresh.recent_history), 2)

    def test_tk_button_with_real_scan_and_stale_dialog(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors = []
        root.report_callback_exception = lambda *exc: errors.append(exc)
        ui.configure_recorder_styles(root)
        a = object.__new__(Recorder)
        a.root = root
        a.is_starting = a.is_recording = a.is_finalizing = a._exiting = False
        a.current_tab = "recordings"
        a.output_folder = tk.StringVar(root, str(self.folder))
        a.log_exception = Mock()
        a.create_recordings_tab(root)
        a.recordings_tab.pack(fill="both", expand=True)
        a.refresh_recent_recordings()
        button = a.clear_history_button
        self.assertEqual(button.cget("text"), "Очистить все записи")
        def wait_scan():
            until = time.monotonic() + 5.0
            while a._recent_scan_busy and time.monotonic() < until:
                root.update()
            root.update()
            self.assertFalse(a._recent_scan_busy)
            self.assertFalse(errors)
        self.assertTrue(button.instate(["disabled"]))
        wait_scan()
        self.assertTrue(button.instate(["!disabled"]))
        before = self.path.read_bytes()
        def refresh_during_confirm(*args, **kwargs):
            a.refresh_recent_recordings()
            return True
        with patch.object(ui.messagebox, "askyesno", side_effect=refresh_during_confirm):
            button.invoke()
        wait_scan()
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(len(a.recent_recordings.get_children()), 30)
        with patch.object(ui.messagebox, "askyesno", return_value=True):
            button.invoke()
        root.update()
        self.assertFalse(errors)
        self.assertFalse(a.recent_recordings.get_children())
        self.assertTrue(button.instate(["disabled"]))
        self.assertTrue(a.open_video_button.instate(["disabled"]))
        self.assertTrue(a.history_more.instate(["disabled"]))
        self.assertEqual(a.result_summary.get(), "Записей пока нет")
        a.refresh_recent_recordings()
        wait_scan()
        self.assertFalse(a.recent_recordings.get_children())
        self.assertEqual({p: p.read_bytes() for p in self.files}, self.files)

    def test_cancel_or_write_failure_keeps_history(self):
        a = self.app
        original = self.path.read_bytes()
        rows = list(a.recent_history)
        for accept in (False, True):
            with patch.object(ui.messagebox, "askyesno", return_value=accept), \
                    patch.object(ui.messagebox, "showerror") as error, \
                    patch.object(ui, "atomic_write_text", side_effect=PermissionError("locked")):
                a.clear_recent_history()
                self.assertEqual(error.call_count, int(accept))
                self.assertEqual(a.recent_history, rows)
                self.assertFalse(a._recent_hidden_paths)
                self.assertEqual(self.path.read_bytes(), original)


if __name__ == "__main__":
    unittest.main(verbosity=2)
