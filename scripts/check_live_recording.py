"""Opt-in controlled Windows live QA: opaque synthetic scene; no audio or global hooks."""
from pathlib import Path
import argparse
import tempfile
import atexit
import ctypes
from ctypes import wintypes
import hashlib
import json
import shutil
import subprocess
import sys
import time
import tkinter as tk
from tkinter import messagebox

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("--confirm-synthetic-screen",action="store_true",required=True,
                    help="allow a temporary fullscreen test window; do not use desktop during the test")
parser.add_argument("--duration-seconds",type=int,default=60)
parser.add_argument("--continuous",action="store_true",help="record one uninterrupted segment, no pause/resume")
args=parser.parse_args()
if not 20 <= args.duration_seconds <= 3600:
    parser.error("duration must be 20..3600 seconds")
candidate=Path(__file__).resolve().parents[1]
work=candidate/"work"
work.mkdir(exist_ok=True)
assert work.resolve()==work
isolated=Path(tempfile.mkdtemp(prefix="live-synthetic-",dir=work)).resolve()
segment_seconds=args.duration_seconds if args.continuous else args.duration_seconds/2
for src in [candidate / "main.py", candidate / "ZeTer Screen Recorder.py", *sorted((candidate / "screen_recorder").rglob("*.py"))]:
    if "__pycache__" in src.parts:
        continue
    dest = isolated / src.relative_to(candidate)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    assert hashlib.sha256(dest.read_bytes()).digest() == hashlib.sha256(src.read_bytes()).digest()
sys.path.insert(0, str(isolated))
import os
os.chdir(isolated)
from screen_recorder import shared as s
from screen_recorder.app import ScreenRecorderProWin11 as App
assert all(Path(getattr(s,k)).resolve().is_relative_to(isolated) for k in ("APP_DIR","DATA_DIR","SETTINGS_PATH","LOGS_DIR","TEMP_RECORDINGS_DIR"))
assert object.__new__(App).get_monitor_rects() == [(0,0,1920,1080)], "Desktop geometry changed; abort"
guard=s.SingleInstanceGuard()
if not guard.acquire() or not guard.mutex_handle:
    raise SystemExit("NOT_VERIFIED: another instance or mutex unavailable")
atexit.register(guard.release)
print("LIVE_BUILD", s.APP_BUILD, "REPORT_DIR",isolated,flush=True)
from screen_recorder.mixins.settings import build_default_settings
def qa_settings(self):
    data=build_default_settings(resolve_folder=False)
    data.update(output_folder=str(isolated/"test_output"),mic_device=s.NO_AUDIO,system_device=s.NO_AUDIO,
                startup_tray=False,problem_logs_enabled=True,problem_logs_cleanup_on_start=False,
                hotkey="",pause_hotkey="",screenshot_hotkey="")
    return data
App.load_settings=qa_settings

# Prevent writes to real autorun, capture of real audio, global hooks and cleanup of other instances.
for name in ("sync_startup_tray_setting", "cleanup_stale_ffmpeg_processes_from_previous_runs",
             "register_hotkey", "schedule_startup_hotkey_recovery", "_remove_registered_hotkeys",
             "schedule_audio_device_refresh", "request_device_refresh", "start_audio_meters",
             "warm_ddagrab_capture", "ensure_tray_icon"):
    setattr(App, name, lambda *a, **k: False)
messages = []
for name in ("showerror","showwarning","showinfo"):
    def notify(title, message, *a, **k):
        messages.append((title,str(message)))
        print("DIALOG", title, str(message)[:500], flush=True)
    setattr(messagebox,name,notify)
root = tk.Tk()
root.withdraw()
app = App(root)
app.reveal_in_file_manager = lambda path: print("EXPORT_PUBLISHED", path, flush=True)
app.mic_device_var.set(s.NO_AUDIO)
app.system_device_var.set(s.NO_AUDIO)
app.capture_method_var.set(s.DEFAULT_CAPTURE_METHOD)
app.encoder_var.set(s.ENCODER_METHODS[1])
app.format_var.set("mp4")
fps=72 if s.detect_primary_refresh_hz()>=144 else 60
app.fps_var.set(str(fps))
app.auto_adjust_fps_var.set(False)
app.countdown_enabled_var.set(False)
app.cursor_visible_var.set(False)
app.cursor_highlight_var.set(False)
app.show_keys_overlay_var.set(False)
app.open_folder_after_stop_var.set(False)
app.auto_stop_minutes_var.set("0")
app.output_folder.set(str(isolated / "test_output"))
(isolated/"test_output").mkdir(exist_ok=True)
app.problem_logs_enabled_var.set(True)
app.problem_logs_cleanup_on_start_var.set(False)

scene = tk.Toplevel(root)
scene.title("Screen Recorder Pro controlled test pattern")
scene.geometry("1920x1080+0+0")
scene.overrideredirect(True)
scene.attributes("-topmost", True)
canvas = tk.Canvas(scene, highlightthickness=0, bg="#174b92")
canvas.pack(fill="both", expand=True)
canvas.create_text(960,100,text="SCREEN RECORDER PRO - FULLSCREEN QA (ESC to cancel)", fill="white",font=("Arial",24))
blocks=[canvas.create_rectangle(20,220+i*70,150,270+i*70,fill=("yellow" if i%2 else "white"),outline="") for i in range(10)]
stamp=canvas.create_text(960,990,text="0",fill="white",font=("Arial",26))
start = time.monotonic()
scene.update_idletasks()
scene.lift()
u=ctypes.windll.user32
u.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
u.GetAncestor.restype=wintypes.HWND
u.WindowFromPoint.argtypes=[wintypes.POINT]
u.WindowFromPoint.restype=wintypes.HWND
hwnd=u.GetAncestor(scene.winfo_id(),2)
rect=wintypes.RECT()
assert u.GetWindowRect(hwnd,ctypes.byref(rect))
assert (rect.left,rect.top,rect.right,rect.bottom)==(0,0,1920,1080)
def visible():
    for px in (2,480,960,1440,1917):
        for py in (2,270,540,810,1077):
            if u.GetAncestor(u.WindowFromPoint(wintypes.POINT(px,py)),2)!=hwnd:
                return False
    return True
def animate():
    if not app.running:
        return
    t=time.monotonic()-start
    for i, block in enumerate(blocks):
        x=20+(int(t*(180+i*18)+i*101)%1740)
        canvas.coords(block,x,220+i*70,x+130,270+i*70)
    canvas.itemconfigure(stamp,text=f"{t:.3f} sec | target {fps} FPS")
    root.after(12,animate)
original_hide=app.hide_recorder_for_capture
def hide():
    original_hide()
    scene.deiconify()
    scene.lift()
    scene.update_idletasks()
    if not visible():
        raise RuntimeError("Synthetic window not on top, refuse capture")
app.hide_recorder_for_capture=hide

# Fail closed on any capture command that is not the selected cropped ddagrab region.
owned=[]
original_popen=app.start_managed_process
def checked_start(command,*a,**k):
    parts=[str(x) for x in command]
    sources=[x for x in parts if x.startswith("ddagrab=")]
    if sources:
        assert len(sources)==1
        expr=sources[0]
        assert "video_size=" not in expr and "offset_" not in expr,expr
        assert "h264_nvenc" in parts and "hwdownload" not in " ".join(parts)
        assert not any(x in parts for x in ("dshow","wasapi","gdigrab"))
        assert visible(), "Test scene lost visibility before capture"
        print("LIVE_CAPTURE_COMMAND_OK",expr,flush=True)
    elif "gdigrab" in parts or "dshow" in parts or "wasapi" in parts:
        raise RuntimeError("Refuse unintended capture device/backend")
    p=original_popen(command,*a,**k)
    owned.append(p)
    return p
app.start_managed_process=checked_start

phase="ready"
phase_start=time.monotonic()
deadline=time.monotonic()+args.duration_seconds+120
failure=[]
observed={}
def setphase(value):
    global phase,phase_start
    phase=value
    phase_start=time.monotonic()
    print("LIVE_PHASE",phase,app.timer_var.get(),flush=True)
def fail(reason):
    if not failure:
        failure.append(str(reason))
        print("LIVE_FAIL",reason,flush=True)
    if app.is_recording or app.is_starting:
        app.stop_recording()
    if not app.is_recording and not app.is_starting and not app.is_finalizing:
        app.exit_app()
def callback_error(typ,exc,tb):
    fail(repr(exc))
root.report_callback_exception=callback_error
def tick():
    if not app.running:
        return
    try:
        if time.monotonic()>deadline:
            fail("overall timeout")
            if app.running:
                root.after(250,tick)
            return
        if failure:
            fail(failure[0])
            if app.running:
                root.after(250,tick)
            return
        if phase in ("starting","recording1","pausing","paused","resuming","recording2") and not visible():
            fail("Synthetic test window no longer visible")
            root.after(100,tick)
            return
        if phase=="ready" and time.monotonic()-phase_start>1.5:
            assert app.start_button.winfo_exists()
            assert app.capture_method_var.get()==s.DEFAULT_CAPTURE_METHOD
            assert app.mic_device_var.get()==s.NO_AUDIO and app.system_device_var.get()==s.NO_AUDIO
            app.draw_enabled_var.set(False)
            app.close_annotation_overlay()
            scene.lift(); scene.update_idletasks()
            assert visible(),"scene not visible"
            app.capture_source="monitor"; app._pending_region=None
            app.refresh_recording_source()
            setphase("starting")
            app.start_button.invoke()
        elif phase=="starting":
            if app.is_recording and not app.is_starting:
                assert app.recording_capture_backend=="ddagrab"
                setphase("recording1")
            elif not app.is_starting and not app.is_recording and time.monotonic()-phase_start>2:
                fail("start did not reach recording")
        elif phase=="recording1" and float(app.current_segment_media_seconds or 0)>=segment_seconds:
            if args.continuous:
                observed["timer_before_stop"]=app.timer_var.get()
                app.stop_button.invoke(); setphase("saving")
            else:
                observed["timer_before_pause"]=app.timer_var.get()
                app.pause_button.invoke(); setphase("pausing")
        elif phase=="pausing" and app.is_paused and not app.is_pause_transitioning:
            observed["pause_timer"]=app.timer_var.get()
            setphase("paused")
        elif phase=="paused" and time.monotonic()-phase_start>=1.0:
            app.pause_button.invoke(); setphase("resuming")
        elif phase=="resuming" and app.is_recording and not app.is_paused and not app.is_pause_transitioning:
            setphase("recording2")
        elif phase=="recording2" and float(app.current_segment_media_seconds or 0)>=segment_seconds:
            app.stop_button.invoke(); setphase("saving")
        elif phase=="saving" and not app.is_recording and not app.is_finalizing:
            output=Path(app.last_output_path) if app.last_output_path else None
            assert output and output.is_file(),app.status_var.get()
            assert output.resolve().is_relative_to(isolated)
            observed["recorded_file"]=str(output)
            observed["recorded_seconds"]=app.recorded_seconds
            observed["status"]=app.status_var.get()
            assert not app.recording_failure_reason,app.recording_failure_reason
            assert app.timer_var.get()=="00:00:00",app.timer_var.get()
            observed["idle_timer_after_save"]=app.timer_var.get()
            setphase("diagnostics")
        elif phase=="diagnostics" and (not getattr(app,"post_diagnostics_running",False) or time.monotonic()-phase_start>30):
            observed["diagnostics_completed"]=not getattr(app,"post_diagnostics_running",False)
            setphase("closing")
            app.exit_app()
            return
    except Exception as exc:
        fail(repr(exc))
    if app.running:
        root.after(100,tick)
scene.bind("<Escape>",lambda event:fail("User cancelled test"))
scene.protocol("WM_DELETE_WINDOW",lambda:fail("User cancelled test"))
scene.focus_force()
root.after(50,animate)
root.after(100,tick)
root.mainloop()

# Only inspect file metadata and distinct frame hashes from the synthetic region.
for process in owned:
    if process.poll() is None:
        app.terminate_process_tree(process,name="live_test_own_process")
        failure.append("Owned child remained after UI exit")
def run(command):
    p=subprocess.run(command,capture_output=True,text=True,encoding="utf-8",errors="replace",timeout=max(60,args.duration_seconds*2))
    assert p.returncode==0,p.stderr[-1000:]
    return p.stdout
def probe(path):
    return json.loads(run([shutil.which("ffprobe"),"-v","error","-show_entries",
                           "format=duration:stream=codec_name,codec_type,width,height,avg_frame_rate",
                           "-of","json",str(path)]))
if not failure:
    try:
        a=probe(observed["recorded_file"])
        observed["video"]=a
        assert len(a["streams"])==1
        v=a["streams"][0]
        assert v["codec_name"]=="h264" and v["width"]==1920 and v["height"]==1080
        assert v["avg_frame_rate"]==f"{fps}/1",v
        duration=float(a["format"]["duration"])
        assert args.duration_seconds-2 <= duration <= args.duration_seconds+8,(duration,observed)
        hashes=run([shutil.which("ffmpeg"),"-v","error","-i",observed["recorded_file"],"-an","-vf","scale=160:90","-f","framemd5","-"])
        distinct=len({line.split(",")[-1].strip() for line in hashes.splitlines() if line and not line.startswith("#")})
        observed["distinct_frame_hashes"]=distinct
        assert distinct>=10,distinct
        manifests=list(s.LOGS_DIR.rglob("11_версия_исходников.json"))
        assert manifests
        manifest=json.loads(manifests[0].read_text(encoding="utf-8"))
        observed["manifest_files"]=manifest["file_count"]
        assert manifest["app_build"]==s.APP_BUILD and all(not row["path"].startswith("work/") for row in manifest["files"])
    except Exception as exc:
        failure.append(repr(exc))
report={"build":s.APP_BUILD,"mode":"continuous" if args.continuous else "pause_resume","requested_seconds":args.duration_seconds,"failure":failure,"observed":observed,"dialogs":messages,"owned_children_remaining":sum(p.poll() is None for p in owned)}
(isolated/"live_report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
print("LIVE_REPORT",json.dumps(report,ensure_ascii=False),flush=True)
sys.exit(1 if failure else 0)
