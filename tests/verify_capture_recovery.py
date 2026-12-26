"""Regression checks; optional local FFmpeg integration, no screen/device capture.

python verify_capture_recovery.py
python verify_capture_recovery.py --ffmpeg C:/ffmpeg/bin/ffmpeg.exe [--nvenc]
"""
from __future__ import annotations

import argparse
import hashlib
import math
import queue
import shutil
import struct
import subprocess
import tempfile
import threading
import time
from pathlib import Path

from screen_recorder.app import ScreenRecorderProWin11


def harness(root, ffmpeg):
    app = object.__new__(ScreenRecorderProWin11)
    # lavfi has a single 160x96 canvas regardless of the host desktop.
    app.get_monitor_rects = lambda: [(0, 0, 160, 96)]
    app.get_virtual_screen_rect = lambda: (0, 0, 160, 96)
    app.ffmpeg_path = str(ffmpeg)
    app.get_ffprobe_path = lambda: str(Path(ffmpeg).with_name("ffprobe.exe" if Path(ffmpeg).suffix else "ffprobe"))
    app.events = []
    app.diagnostic_log = lambda event, data=None, **kw: app.events.append((event, data))
    app.problem_log_event = app.diagnostic_log
    app.append_ffmpeg_problem_log = lambda *args, **kwargs: None
    app.append_problem_error = lambda *args, **kwargs: None
    app.log_message = lambda *args, **kwargs: None
    app.log_exception = lambda where, exc: app.events.append((where, str(exc)))
    app._process_seq = 0
    app._process_meta = {}
    app.child_processes = set()
    app.child_processes_lock = threading.Lock()
    app.process_lock = threading.Lock()
    app.recording_progress_lock = threading.RLock()
    app.recording_progress_threads = []
    app.recording_progress_samples = []
    app.recording_progress_latest = {}
    app.session_ffmpeg_progress_path = None
    app._append_specialized_jsonl = lambda *args, **kwargs: None
    app.recording_stderr_threads = []
    app.recording_capture_signal_queue = queue.Queue(maxsize=32)
    app.python_loopback_audio_segments = {}
    app.python_loopback_sync_metadata = {}
    app.write_python_loopback_audio_sync_report = lambda: None
    app.recording_audio_bitrate = "192k"
    app.recording_failure_reason = None
    app.recording_session_id = "synthetic-recovery-test"
    app.segment_index = 1
    app.recording_process_generation = 1
    app.recording_effective_fps = 30
    app.recording_requested_fps = 30
    app.recording_refresh_hz = 60
    app.recording_capture_backend = "ddagrab"
    app.recording_start_requested_perf = time.perf_counter()
    app.recording_first_frame_perf = None
    app.recording_last_frame_perf = None
    app.segment_capture_started_perf = None
    app.segment_started_at = None
    app.current_segment_media_seconds = 0.0
    app.current_segment_last_video_frame_value = None
    app.current_segment_last_video_frame_advance_perf = None
    app.current_segment_last_video_frame_out_time_seconds = None
    app.current_segment_video_stall_detected = False
    app.current_segment_engine = "ffmpeg"
    app.recorded_seconds = 0.0
    app.recorded_wall_seconds = 0.0
    app.log_handle = None
    app.current_log_path = root / "recording.log"
    app.get_current_recording_log_path = lambda: app.current_log_path
    app.stop_python_loopback_for_current_segment = lambda: None
    app.should_use_hevc = lambda: False
    app.temp_dir = root
    return app


def checked(app, args, **kwargs):
    result = app.run_managed_process(
        [app.ffmpeg_path, "-nostdin", "-hide_banner", "-loglevel", "error", *args],
        capture_output=True, timeout=45, creationflags=app.creation_flags(), **kwargs,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def static_checks():
    app = harness(Path(tempfile.gettempdir()), "ffmpeg")
    stable = app.build_smooth_video_filter(72, True, capture_backend="ddagrab")
    assert "tpad=" not in stable and "realtime=" not in stable
    assert stable.count("fps=72:round=near") == 1 and "hwdownload" not in stable
    assert not hasattr(app, "build_capture_recovery_command")
    print("PASS static: one CFR filter, no stop-frame reconstruction")


def stop_check(root, ffmpeg, with_audio):
    app = harness(root, ffmpeg)
    output = root / f"stop_{with_audio}.mp4"
    video_source = "testsrc2=s=160x96:r=30" + (":d=0.8" if with_audio else "")
    command = [str(ffmpeg), "-hide_banner", "-loglevel", "warning", "-stats_period", "0.1",
               "-progress", "pipe:1", "-re", "-f", "lavfi", "-i", video_source]
    if with_audio:
        command += ["-re", "-f", "lavfi", "-i", "sine=frequency=600:sample_rate=48000"]
    command += ["-vf", app.build_smooth_video_filter(30, True, capture_backend="ddagrab"),
                "-c:v", "libx264", "-preset", "ultrafast", "-bf", "0", "-g", "120",
                "-fps_mode", "passthrough", "-c:a", "aac"]
    app.append_segment_container_options(command, output)
    command.append(str(output))
    app.recording_ffmpeg_args = command
    app.segments = [output]
    launched = time.perf_counter()
    process = app.start_managed_process(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE, creationflags=app.recording_creation_flags())
    app.process = process
    app.segment_started_at = launched
    app.start_ffmpeg_progress_reader(process, output, "ddagrab", launched)
    app.start_ffmpeg_stderr_reader(process, root / f"stderr_{with_audio}.log", output, "ddagrab", 1)
    try:
        deadline = time.perf_counter() + 6
        # Observe startup, then verify the decoded output, independent of how
        # often this FFmpeg version flushes its progress pipe for finite input.
        while (app.current_segment_last_video_frame_value or 0) < 1:
            assert process.poll() is None and time.perf_counter() < deadline, "first-frame timeout"
            time.sleep(0.03)
        if with_audio:
            # Allow finite video input to end; microphone-like input remains live.
            time.sleep(0.9)
        stopped = time.perf_counter()
        app.stop_current_segment()
        elapsed = time.perf_counter() - stopped
        assert process.returncode == 0 and elapsed < 4.0, (process.returncode, elapsed)
        app.validate_media_file(output)
        decoded = checked(app, ["-i", str(output), "-map", "0:v:0", "-pix_fmt", "yuv420p",
                                "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
        assert len(decoded) >= (5 if with_audio else 1) * 160 * 96 * 3 // 2, "short stopped video"
        assert not app.child_processes
        for thread in app.recording_progress_threads:
            thread.join(timeout=1)
            assert not thread.is_alive()
        print(f"PASS stop: audio={with_audio}, seconds={elapsed:.3f}, decoded MP4, no owned child")
    finally:
        if process.poll() is None:
            app.terminate_process_tree(process, timeout=2, name="synthetic_test")


def media_check(root, ffmpeg, encoder, suffix, with_audio=True):
    app = harness(root, ffmpeg)
    hevc = encoder in {"hevc_nvenc", "libx265"}
    app.should_use_hevc = lambda: hevc
    variant = encoder if with_audio else encoder + "_silent"
    source, second = root / f"source_{variant}{suffix}", root / f"second_{variant}{suffix}"
    wav = root / f"loopback_{encoder}{suffix}.wav"
    encoding = []
    app.append_encoder_options(encoding, 30, "4M", "8M", "nvenc" in encoder, capture_backend="gdigrab")
    assert encoding[encoding.index("-c:v") + 1] == encoder
    common = [*encoding, "-c:a", "aac", "-ar", "48000", "-ac", "2"] if with_audio else [*encoding, "-an"]
    app.append_segment_container_options(common, source)
    source_audio = ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1"] if with_audio else []
    second_audio = ["-f", "lavfi", "-i", "sine=frequency=880:sample_rate=48000:duration=1"] if with_audio else []
    checked(app, ["-f", "lavfi", "-i", "testsrc2=s=160x96:r=30:d=1",
                  *source_audio,
                  *common, str(source)])
    checked(app, ["-f", "lavfi", "-i", "color=c=blue:s=160x96:r=30:d=1",
                  *second_audio,
                  *common, str(second)])
    if with_audio:
        checked(app, ["-f", "lavfi", "-i", "sine=frequency=220:sample_rate=48000:duration=1",
                      "-c:a", "pcm_s16le", "-ac", "2", str(wav)])
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    if with_audio:
        app.python_loopback_audio_segments = {str(source): wav}
        app.python_loopback_sync_metadata = {str(source): {"sync_plan": app.build_python_loopback_sync_plan(100, 100)}}
    app.recorded_seconds = 2.0
    app.recorded_wall_seconds = 3.2
    app.segments = [source]
    app.note_capture_gap()
    app.segments.append(second)
    app.output_path = root / f"joined_{variant}{suffix}"
    app.merge_segments()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == original_hash
    assert app.recorded_seconds == 2.0 and app.recording_failure_reason
    timing = app.probe_av_stream_timing(app.output_path)
    assert abs(timing["video_duration"] - 2.0) < 0.12, timing
    if with_audio:
        assert abs(timing["video_end"] - timing["audio_end"]) < 0.12, timing
    else:
        assert timing["audio_stream_index"] is None
    raw = checked(app, ["-i", str(app.output_path), "-map", "0:v:0", "-vf", "scale=64:36,format=gray",
                       "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
    frames = [raw[i:i + 2304] for i in range(0, len(raw), 2304)]
    assert len(frames) == 60, len(frames)
    def decode(path):
        return checked(app, ["-i", str(path), "-map", "0:v:0", "-fps_mode", "passthrough",
                             "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"])
    assert decode(app.output_path) == decode(source) + decode(second), "decoded sequence changed"
    assert len({hashlib.sha256(f).digest() for f in frames[:25]}) > 15, "source movement lost"
    for at in ((0.4, 1.4) if with_audio else ()):
        pcm = checked(app, ["-ss", str(at), "-i", str(app.output_path), "-t", "0.25",
                           "-map", "0:a:0", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"])
        samples = struct.unpack(f"<{len(pcm) // 2}h", pcm)
        rms = math.sqrt(sum(x * x for x in samples) / max(1, len(samples)))
        assert rms > 300, (at, rms)
    print(f"PASS media: {encoder}/{suffix}, audio={with_audio}, exact source frames -> new scene; originals unchanged")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", type=Path)
    parser.add_argument("--nvenc", action="store_true")
    args = parser.parse_args()
    static_checks()
    if args.ffmpeg:
        root = Path(tempfile.mkdtemp(prefix="codex_recovery_тест "))
        print(f"TEST_ARTIFACTS: {root}")
        try:
            stop_check(root, args.ffmpeg, False)
            stop_check(root, args.ffmpeg, True)
            media_check(root, args.ffmpeg, "libx264", ".mp4")
            media_check(root, args.ffmpeg, "libx264", ".mkv")
            media_check(root, args.ffmpeg, "libx264", ".mp4", with_audio=False)
            if args.nvenc:
                media_check(root, args.ffmpeg, "h264_nvenc", ".mp4")
                media_check(root, args.ffmpeg, "hevc_nvenc", ".mp4")
        except Exception:
            print(f"FAILED_TEST_ARTIFACTS_PRESERVED: {root}")
            raise
        else:
            assert root.resolve().parent == Path(tempfile.gettempdir()).resolve()
            assert root.name.startswith("codex_recovery_")
            shutil.rmtree(root)
    else:
        print("NOT_VERIFIED: FFmpeg integration (pass --ffmpeg to run)")


if __name__ == "__main__":
    main()
