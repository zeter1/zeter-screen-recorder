"""Synthetic regression checks for normal saving. Never captures screen/devices.
Run: python verify_save_safety.py --ffmpeg C:/ffmpeg/bin/ffmpeg.exe
"""
import argparse
import hashlib
import math
import shutil
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from verify_capture_recovery import harness, checked
from screen_recorder.app import ScreenRecorderProWin11

FFMPEG = Path(shutil.which("ffmpeg") or "C:/ffmpeg/bin/ffmpeg.exe")

class SaveSafety(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="recorder_save_safety_")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.session = self.root / "session"
        self.session.mkdir()
        self.app = harness(self.root, FFMPEG)
        self.app.output_folder = SimpleNamespace(get=lambda: str(self.root))

    def video(self, index=1, duration=1, color=None):
        path = self.session / f"segment_{index:04d}.mp4"
        src = f"color=c={color}:s=160x96:r=30:d={duration}" if color else f"testsrc2=s=160x96:r=30:d={duration}"
        checked(self.app, ["-f","lavfi","-i",src,"-c:v","libx264","-preset","ultrafast","-bf","0",str(path)])
        return path

    def test_normal_merge_rejects_audio_missing_from_first_segment(self):
        first = self.video(1, color="red")
        second = self.video(2, color="blue")
        self.wav(second)
        app = self.app
        app.python_loopback_audio_segments[str(second)] = second.with_suffix(".system_loopback.wav")
        app.python_loopback_sync_metadata[str(second)] = {"sync_plan": app.build_python_loopback_sync_plan(100, 100)}
        app.segments = [first, second]
        app.output_path = self.root / "recording.mp4"
        candidate = app.prepare_recording_output()
        originals = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in (first, second, second.with_suffix(".system_loopback.wav"))}
        with self.assertRaisesRegex(RuntimeError, "аудиодорож"):
            app.merge_segments()
        self.assertFalse(candidate.exists())
        self.assertFalse(app.output_path.exists())
        for path, digest in originals.items():
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)

    def wav(self, source, duration=1):
        path = source.with_suffix(".system_loopback.wav")
        # Match the app-owned standard 44-byte PCM WAV, not FFmpeg's metadata chunks.
        with wave.open(str(path), "wb") as f:
            f.setparams((2,2,48000,0,"NONE","not compressed"))
            samples = bytearray()
            for n in range(int(48000*duration)):
                x = int(5000*math.sin(2*math.pi*600*n/48000))
                samples += struct.pack("<hh",x,x)
            f.writeframes(samples)
        return path

    def raw(self, path, audio=False):
        args = ["-i",str(path)]
        args += (["-map","0:a:0","-ac","1","-ar","8000","-f","s16le","-"] if audio else
                 ["-map","0:v:0","-vf","format=rgb24","-fps_mode","passthrough","-f","rawvideo","-"])
        return checked(self.app,args)

    def inspect_output(self, path):
        return {"frames": len(self.raw(path)) // (160 * 96 * 3),
                "audio": self.app.media_has_audio_stream(path),
                "timing": self.app.probe_av_stream_timing(path)}

    def test_missing_required_wav_not_published(self):
        source = self.video()
        wav = self.wav(source)
        wav.unlink()
        self.app.segments = [source]
        self.app.python_loopback_audio_segments[str(source)] = wav
        self.app.output_path = self.root / "result.mp4"
        candidate = self.app.prepare_recording_output()
        with self.assertRaisesRegex(RuntimeError, "звук"):
            self.app.merge_segments()
        self.assertTrue(source.exists())
        self.assertFalse(candidate.exists())

    def test_segment_order_when_enabling_sound_after_pause(self):
        first, second = self.video(1, color="red"), self.video(2, color="blue")
        a = self.app
        a.segments = [first, second]
        a.output_path = self.root / "recording.mp4"
        wav = self.wav(second)
        a.python_loopback_audio_segments[str(second)] = wav
        a.python_loopback_sync_metadata[str(first)] = {"live_audio": True, "status": "silent"}
        a.python_loopback_sync_metadata[str(second)] = {
            "live_audio": True, "sync_plan": a.build_python_loopback_sync_plan(100, 100)}
        output = a.prepare_recording_output()
        a.merge_segments()
        self.assertEqual(self.raw(output), self.raw(first) + self.raw(second))
        samples = memoryview(self.raw(output, audio=True)).cast("h")
        self.assertLess(max(map(abs, samples[1000:6000])), 5)
        self.assertGreater(max(samples[10000:15000]), 1000)
        self.assertTrue(wav.is_file())

    def test_early_audio_is_trimmed_but_actual_truncation_rejected(self):
        source=self.video(duration=2); wav=self.wav(source,duration=13)
        self.app.python_loopback_sync_metadata[str(source)]={'sync_plan':self.app.build_python_loopback_sync_plan(100,111)}
        out=self.session/'mixed.mp4'
        self.app.mix_python_loopback_audio_into_segment(source,wav,out)
        self.assertEqual(self.inspect_output(out)['frames'],60)
        self.assertTrue(self.inspect_output(out)['audio'])
        self.app.python_loopback_sync_metadata[str(source)]={'sync_plan':self.app.build_python_loopback_sync_plan(100,100)}
        with self.assertRaises(RuntimeError): self.app.mix_python_loopback_audio_into_segment(source,wav,self.session/'bad.mp4')
        self.assertFalse((self.session/'bad.mp4').exists())

    def test_normal_save_candidate_and_collision_keep_scenes_and_audio(self):
        first = self.video(1, color='red')
        second = self.video(2, color='blue')
        self.wav(first)
        self.wav(second)
        app = self.app
        app.current_session_log_dir = None
        for sources in ([first], [first, second]):
            with self.subTest(segments=len(sources)):
                app.segments = sources
                app.output_path = self.root / f'normal_{len(sources)}.mp4'
                destination = app.output_path
                for source in sources:
                    app.python_loopback_audio_segments[str(source)] = source.with_suffix('.system_loopback.wav')
                    app.python_loopback_sync_metadata[str(source)] = {
                        'sync_plan': app.build_python_loopback_sync_plan(100, 100)}
                candidate = app.prepare_recording_output()
                app.merge_segments()
                self.assertFalse(destination.exists())
                info = self.inspect_output(candidate)
                merge_events = [data for event, data in app.events if event == 'merge_command_finish']
                self.assertEqual(merge_events[-1]['output_path'], candidate)
                self.assertTrue(merge_events[-1]['exists'])
                self.assertEqual(merge_events[-1]['size_bytes'], candidate.stat().st_size)
                self.assertEqual(info['frames'], 30 * len(sources))
                self.assertTrue(info['audio'])
                self.assertEqual(self.raw(candidate), b''.join(self.raw(source) for source in sources))
                timing = info['timing']
                self.assertLess(abs(timing['audio_start'] - timing['video_start']), 0.1)
                self.assertLess(abs(timing['audio_end'] - timing['video_end']), 0.15)
                pcm = self.raw(candidate, audio=True)
                values = struct.unpack(f'<{len(pcm)//2}h', pcm)
                self.assertGreater(math.sqrt(sum(x*x for x in values)/len(values)), 1000)
                destination.write_bytes(b'existing recording')
                saved = app.publish_recording_output()
                self.assertEqual(destination.read_bytes(), b'existing recording')
                self.assertEqual(self.inspect_output(saved)['frames'], 30 * len(sources))
                self.assertTrue(all(source.exists() for source in sources))

class AutoStopSafety(unittest.TestCase):
    def app(self):
        app=object.__new__(ScreenRecorderProWin11)
        app.is_recording=True; app.is_paused=False; app.is_finalizing=False; app.is_pause_transitioning=True
        app.recording_session_id='one'; app._auto_stop_generation=3; app._auto_stop_after_id='timer'
        app._pending_auto_stop_generation=None
        app.status_var=SimpleNamespace(set=lambda value:None)
        app.diagnostic_log=lambda *a,**kw:None
        app.root=SimpleNamespace(after_cancel=lambda value:None)
        app.stop_count=0
        def stop():
            # Observe owning stop's admission condition, not merely a callback count.
            self.assertFalse(app.is_pause_transitioning)
            app.stop_count+=1; app.is_finalizing=True; app.cancel_auto_stop()
        app.stop_recording=stop
        app.schedule_recording_watchdog=lambda:None
        return app

    def test_pause_completion_consumes_timer_once(self):
        app=self.app(); app._auto_stop_trigger(3)
        self.assertEqual(app.stop_count,0)
        app._finish_pause_recording(True)
        self.assertTrue(app.is_paused); self.assertEqual(app.stop_count,1)
        app.finish_pending_auto_stop(); self.assertEqual(app.stop_count,1)

    def test_restart_completion_consumes_timer(self):
        app=self.app(); app.segments=[Path('segment_0001.mp4')]
        app.start_new_segment=lambda:app.segments.append(Path('segment_0002.mp4'))
        app._auto_stop_trigger(3)
        app._finish_automatic_segment_restart(True,'test',{})
        self.assertEqual(app.stop_count,1)

    def test_cancel_and_stale_timer_do_not_stop_new_recording(self):
        app=self.app(); app._auto_stop_trigger(3); app.cancel_auto_stop()
        app.is_pause_transitioning=False
        self.assertFalse(app.finish_pending_auto_stop())
        app._auto_stop_after_id='new-timer'; app._auto_stop_trigger(3)
        self.assertEqual(app._auto_stop_after_id,'new-timer'); self.assertEqual(app.stop_count,0)

if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--ffmpeg',type=Path,default=FFMPEG)
    args,remaining=parser.parse_known_args(); FFMPEG=args.ffmpeg
    unittest.main(argv=['verify_save_safety.py',*remaining])
