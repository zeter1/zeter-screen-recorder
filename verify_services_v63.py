"""v63 real process, asynchronous UI, media export and snapshot contracts."""
import argparse
import gc
import hashlib
import json
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from screen_recorder.app import ScreenRecorderProWin11 as App
from screen_recorder.mixins import ui_recordings as ui
from screen_recorder.history_scan import scan_history
from screen_recorder.history_repository import history_key
from screen_recorder.media_export import VideoMetadata, build_precise_trim_command
from screen_recorder.settings_model import freeze_recording_settings
from screen_recorder.region_geometry import hit_bounds, clamp_toolbar_position, annotation_details
from verify_capture_recovery import harness

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class AsyncHistory(unittest.TestCase):
    def test_slow_scan_does_not_block_and_stale_folder_is_not_applied(self):
        import tkinter as tk
        root = tk.Tk()
        root.withdraw()
        entered = threading.Event()
        release = threading.Event()
        owner_thread = threading.get_ident()
        calls = []
        app = object.__new__(App)
        app.root = root
        app.recent_recordings = Mock()
        app.recent_recordings.get_children.return_value = []
        app.recent_recordings.selection.return_value = ()
        app.recent_recordings.insert.return_value = "row"
        app.recent_hint = Mock()
        app.log_exception = Mock()
        app.diagnostic_log = Mock()
        app.result_available = True
        app._recent_scan_results = queue.Queue(maxsize=1)
        app._recent_scan_generation = 0
        app._recent_scan_busy = False
        app._recent_history_loaded = True
        app.recent_history = []
        app._recent_hidden_paths = set()
        app._exiting = False
        app.save_recent_history = Mock(return_value=True)
        app.update_recent_actions = Mock()
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            first, second = base/"first", base/"second"
            first.mkdir(); second.mkdir()
            (first/"old.mp4").write_bytes(b"old")
            (second/"new.mp4").write_bytes(b"new")
            app.output_folder = tk.StringVar(root, value=str(first))
            def slow(folder, *args):
                self.assertNotEqual(threading.get_ident(), owner_thread)
                calls.append(folder)
                if folder == first:
                    entered.set()
                    if not release.wait(5):
                        raise RuntimeError("Test worker deadline")
                return scan_history(folder, *args)
            try:
                with patch.object(ui, "scan_history", slow):
                    started = time.monotonic()
                    app.refresh_recent_recordings()
                    self.assertLess(time.monotonic()-started, 0.5)
                    self.assertTrue(entered.wait(2))
                    # Old scan remains blocked; UI tick must still run.
                    heartbeat = []
                    root.after(0, lambda: heartbeat.append(True))
                    root.update()
                    self.assertEqual(heartbeat, [True])
                    app.output_folder.set(str(second))
                    app.refresh_recent_recordings()
                    self.assertEqual(calls, [first])
                    release.set()
                    end = time.monotonic()+5
                    while app._recent_scan_busy and time.monotonic()<end:
                        root.update()
                        time.sleep(.01)
                    self.assertFalse(app._recent_scan_busy)
                    self.assertEqual(calls, [first, second])
                    self.assertEqual([Path(x["path"]).name for x in app.recent_history], ["new.mp4"])
                    self.assertEqual(app.recent_recordings.insert.call_count, 1)
                    self.assertEqual(app.save_recent_history.call_count, 1)
            finally:
                release.set()
                app._exiting=True
                app.output_folder=None
                app.root=None
                root.destroy()
                gc.collect()

    def test_scan_preserves_hidden_and_reports_inaccessible_folder(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            video=base/"hide.mp4"; video.write_bytes(b"x")
            state=scan_history(base, [], {history_key(video)}, {"mp4"}, 30)
            self.assertEqual(state.entries, ())
            state=scan_history(base/"missing", [], set(), {"mp4"}, 30)
            self.assertTrue(state.error)


class ProcessOwnership(unittest.TestCase):
    def owner(self):
        app=object.__new__(App)
        app.child_processes_lock=threading.Lock()
        app.child_processes=set(); app._process_meta={}; app._process_seq=0
        app.diagnostic_log=Mock(); app.log_exception=Mock()
        app.append_problem_error=Mock(); app.append_ffmpeg_problem_log=Mock()
        return app

    def test_real_processes_result_timeout_and_shutdown_race(self):
        app=self.owner()
        with tempfile.TemporaryDirectory() as d:
            app.subprocess_cwd=lambda: d
            cmd=[sys.executable, "-c", "print('ok')"]
            for _ in range(100):
                r=app.run_managed_process(cmd,capture_output=True,text=True,timeout=5)
                self.assertEqual(r.stdout.strip(),"ok")
                self.assertFalse(app.child_processes)
            sleep=[sys.executable,"-c","import time; time.sleep(20)"]
            with self.assertRaises(subprocess.TimeoutExpired):
                app.run_managed_process(sleep,capture_output=True,timeout=.1)
            self.assertFalse(app.child_processes)
            results=[]
            worker=threading.Thread(target=lambda:results.append(app.run_managed_process(sleep,capture_output=True,timeout=25)))
            worker.start()
            try:
                end=time.monotonic()+3
                while not app._process_registry().snapshot() and time.monotonic()<end:
                    time.sleep(.01)
                children=app._process_registry().snapshot()
                self.assertEqual(len(children),1)
                app.force_shutdown_child_processes()
                worker.join(5)
                self.assertFalse(worker.is_alive())
                self.assertIsNotNone(children[0].poll())
                self.assertFalse(app.child_processes)
                self.assertNotEqual(results[0].returncode,0)
                with self.assertRaises(RuntimeError):
                    app.start_managed_process(cmd)
                with self.assertRaises(RuntimeError):
                    app.run_managed_process(cmd)
            finally:
                app.force_shutdown_child_processes()
                worker.join(5)

    def test_owned_launch_serializes_against_shutdown(self):
        app=self.owner()
        with tempfile.TemporaryDirectory() as d:
            app.subprocess_cwd=lambda: d
            entered=threading.Event()
            release=threading.Event()
            launch=[]
            original=subprocess.Popen
            def delayed(*args, **kwargs):
                entered.set()
                if not release.wait(3):
                    raise RuntimeError("launch deadline")
                return original(*args, **kwargs)
            with patch("screen_recorder.mixins.processes.subprocess.Popen", side_effect=delayed):
                start=threading.Thread(target=lambda:launch.append(app.start_managed_process(
                    [sys.executable,"-c","import time;time.sleep(20)"])))
                start.start()
                shutdown=None
                try:
                    self.assertTrue(entered.wait(2))
                    shutdown=threading.Thread(target=app.force_shutdown_child_processes)
                    shutdown.start()
                    release.set()
                    start.join(5); shutdown.join(5)
                    self.assertFalse(start.is_alive())
                    self.assertFalse(shutdown.is_alive())
                    self.assertEqual(len(launch),1)
                    self.assertIsNotNone(launch[0].poll())
                    self.assertFalse(app.child_processes)
                finally:
                    release.set()
                    start.join(5)
                    if shutdown: shutdown.join(5)
                    app.force_shutdown_child_processes()


class PureContracts(unittest.TestCase):
    def test_immutable_snapshot_and_geometry(self):
        raw={"fps":"60","raw_settings_keys":["fps"],"bad":object()}
        snapshot=freeze_recording_settings(raw)
        raw["fps"]="30"; raw["raw_settings_keys"].append("new")
        self.assertEqual(snapshot["fps"],"60")
        self.assertEqual(snapshot["raw_settings_keys"],("fps",))
        self.assertIsNone(snapshot["bad"])
        with self.assertRaises(TypeError): snapshot["fps"]="15"
        button={"bounds":(0,0,10,10),"action":"select"}
        self.assertIs(hit_bounds([button],10,10),button)
        self.assertIsNone(hit_bounds([button],11,10))
        self.assertEqual(clamp_toolbar_position(-100,999,320,240,100,30,50),(8,146))
        self.assertEqual(annotation_details([{"command":{"tool":"draw","width":5}}])["annotation_sizes"],[5])


    def test_real_tk_palette_draw_arrow_and_select(self):
        import tkinter as tk
        from screen_recorder.components.capture_palette import render_tool_option_palettes
        from screen_recorder.shared import SCREENSHOT_ANNOTATION_COLORS, SCREENSHOT_DRAW_SIZES, SCREENSHOT_ARROW_SIZES
        root=tk.Tk(); root.withdraw()
        try:
            canvas=tk.Canvas(root,width=800,height=600)
            state={"mode":"draw"}
            tools=[{"action":"draw","bounds":(100,20,190,60)},{"action":"arrow","bounds":(194,20,280,60)}]
            colors=[]; sizes=[]
            raise_controls=Mock(); refresh_color=Mock(); refresh_size=Mock()
            def render():
                render_tool_option_palettes(canvas,state,tools,colors,sizes,SCREENSHOT_ANNOTATION_COLORS,
                    800,40,40,4,raise_controls,refresh_color,refresh_size)
            render()
            self.assertEqual(len(colors),len(SCREENSHOT_ANNOTATION_COLORS))
            self.assertEqual([x["size"] for x in sizes],list(SCREENSHOT_DRAW_SIZES))
            self.assertTrue(canvas.find_withtag("capture_color_palette"))
            state["mode"]="arrow"; render()
            self.assertEqual([x["size"] for x in sizes],list(SCREENSHOT_ARROW_SIZES))
            state["mode"]="select"; render()
            self.assertEqual(colors,[])
            self.assertEqual(sizes,[])
            self.assertEqual(canvas.find_withtag("capture_color_palette"),())
            self.assertEqual(canvas.find_withtag("capture_size_palette"),())
        finally:
            root.destroy()


    def test_silent_exception_inventory_has_negative_control(self):
        from scripts.audit_silent_exceptions import inventory
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); package=base/"screen_recorder"; package.mkdir()
            (package/"processes.py").write_text(
                "def f():\n    try:\n        launch()\n    except Exception:\n        pass\n"
                "def g():\n    try:\n        close()\n    except OSError:\n        pass\n"
                "def h():\n    try:\n        run()\n    except ValueError:\n        return None\n",
                encoding="utf-8")
            rows=inventory(base)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows[0]["category"],"critical_path_review")
            self.assertEqual(rows[1]["category"],"cleanup_review")

    def test_packaged_gui_mode_refuses_unmarked_directory(self):
        r=subprocess.run([sys.executable,str(Path(__file__).with_name("main.py")),
                          "--packaging-gui-smoke"],capture_output=True,timeout=10)
        self.assertEqual(r.returncode,34,r.stderr)  # missing marker: fail closed on FileNotFoundError


class Media(unittest.TestCase):
    def test_non_keyframe_exact_trim_with_audio_and_frame_analysis(self):
        self.assertTrue(FFMPEG and FFPROBE)
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d); src=folder/"source.mp4"; dst=folder/"precise.mp4"
            def run(args):
                r=subprocess.run(args,capture_output=True,timeout=30)
                self.assertEqual(r.returncode,0,r.stderr[-3000:])
                return r.stdout
            run([FFMPEG,"-v","error","-f","lavfi","-i","testsrc2=s=160x96:r=10:d=6",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=48000:duration=6",
                "-c:v","libx264","-g","60","-sc_threshold","0","-c:a","aac","-shortest",str(src)])
            original=hashlib.sha256(src.read_bytes()).digest()
            run(build_precise_trim_command(FFMPEG,src,dst,VideoMetadata(6.0,"h264"),1.3,2.2))
            probe=json.loads(run([FFPROBE,"-v","error","-show_entries",
                 "format=duration:stream=codec_type,codec_name","-of","json",str(dst)]))
            self.assertAlmostEqual(float(probe["format"]["duration"]),2.5,delta=.12)
            self.assertEqual({s["codec_name"] for s in probe["streams"]},{"h264","aac"})
            def frame(path, sec):
                return run([FFMPEG,"-v","error","-ss",str(sec),"-i",str(path),"-map","0:v:0","-frames:v","1","-pix_fmt","gray","-f","rawvideo","-"])
            actual=frame(dst,0); expected=frame(src,1.3); wrong=frame(src,0)
            self.assertEqual(len(actual),len(expected))
            distance=lambda a,b:sum(abs(x-y) for x,y in zip(a,b))/len(a)
            self.assertLess(distance(actual,expected),distance(actual,wrong)*.25)
            self.assertEqual(hashlib.sha256(src.read_bytes()).digest(),original)
            app=harness(folder,FFMPEG)
            app.session_frame_content_path=None; app.session_auto_stutter_path=None
            result=app.analyze_visual_frame_cadence(dst,effective_fps=10,update_shared_state=False)
            self.assertEqual(result["status"],"ok",result)
            self.assertEqual(result["analyzed_frame_count"],25)
            self.assertIn("motion_window_frames",result["automatic_motion_qualified_analysis"])
            self.assertFalse(app.child_processes)
            cancel=threading.Event()
            cancel.set()
            result=app.analyze_visual_frame_cadence(dst,effective_fps=10,cancel_event=cancel,update_shared_state=False)
            self.assertEqual(result["status"],"cancelled",result)
            self.assertFalse(app.child_processes)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--ffmpeg",default=FFMPEG)
    args,remaining=parser.parse_known_args()
    FFMPEG=args.ffmpeg
    if FFMPEG:
        sibling=Path(FFMPEG).with_name("ffprobe.exe" if sys.platform=="win32" else "ffprobe")
        if sibling.is_file(): FFPROBE=str(sibling)
    unittest.main(argv=[__file__,*remaining],verbosity=2)
