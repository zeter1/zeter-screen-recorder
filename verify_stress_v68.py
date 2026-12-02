"""Stress isolated transaction/FFmpeg paths; no screen, physical audio or global hooks."""
import argparse
import errno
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
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from screen_recorder import shared as s
from screen_recorder.history_repository import RecordingHistory, RecordingHistoryRepository
from screen_recorder.mixins import file_tools
from verify_capture_recovery import harness, checked
from screen_recorder.media_export import VideoMetadata, build_precise_trim_command

FFMPEG=shutil.which("ffmpeg")

class Stress(unittest.TestCase):
    def test_atomic_write_disk_full_and_crash(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); p=base/"history.json"; original=b'[{"path":"old.mp4","seconds":42}]'
            p.write_bytes(original)
            with patch.object(s.os,"fsync",side_effect=OSError(errno.ENOSPC,"injected disk full")):
                with self.assertRaises(OSError): s.atomic_write_text(p,"[]")
            self.assertEqual(p.read_bytes(),original)
            self.assertEqual(list(base.glob(".*.tmp")),[])
            code="from screen_recorder import shared as s; import os,sys; s.os.replace=lambda *args:os._exit(73); s.atomic_write_text(sys.argv[1],'[]')"
            child=subprocess.run([sys.executable,"-c",code,str(p)],cwd=Path.cwd(),timeout=15)
            self.assertEqual(child.returncode,73)
            self.assertEqual(p.read_bytes(),original)
            self.assertEqual(len(list(base.glob(".*.tmp"))),1)
            repo=RecordingHistoryRepository(p,s.atomic_write_text)
            self.assertEqual(repo.load(lambda e: self.fail(str(e))).entries[0]["seconds"],42)
            repo.save(RecordingHistory([{"path":"new.mp4","seconds":1}]),30)
            self.assertEqual(json.loads(repo.backup_path.read_text())[0]["seconds"],42)
            self.assertEqual(json.loads(p.read_text())[0]["seconds"],1)

    def test_managed_process_burst_and_timeouts(self):
        with tempfile.TemporaryDirectory() as d:
            app=harness(Path(d),FFMPEG or "ffmpeg")
            app.subprocess_cwd=lambda:d
            failures=[]; lock=threading.Lock()
            def worker(index):
                try:
                    for n in range(8):
                        r=app.run_managed_process([sys.executable,"-c",f"print({index*8+n})"],capture_output=True,text=True,timeout=10)
                        self.assertEqual(int(r.stdout.strip()),index*8+n)
                    with self.assertRaises(subprocess.TimeoutExpired):
                        app.run_managed_process([sys.executable,"-c","import time;time.sleep(10)"],capture_output=True,timeout=.15)
                except BaseException as e:
                    with lock: failures.append(repr(e))
            threads=[threading.Thread(target=worker,args=(i,)) for i in range(4)]
            try:
                for t in threads:t.start()
                for t in threads:t.join(20)
                self.assertFalse(any(t.is_alive() for t in threads))
                self.assertEqual(failures,[])
                self.assertEqual(app._process_registry().snapshot(),[])
            finally:
                app.force_shutdown_child_processes()
                for t in threads:t.join(3)

    def test_three_real_exports_and_collision_preserve_original(self):
        self.assertTrue(FFMPEG,"FFmpeg required")
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); app=harness(base,FFMPEG); app.subprocess_cwd=lambda:d
            src=base/"source.mp4"; dst=base/"result.mp4"
            checked(app,["-f","lavfi","-i","testsrc2=s=160x96:r=10:d=2","-c:v","libx264","-threads","2",str(src)])
            original=hashlib.sha256(src.read_bytes()).digest()
            dst.write_bytes(b"existing file")
            scheduled=queue.Queue(); published=[]; errors=[]
            app.root=SimpleNamespace(after=lambda ms,cb:scheduled.put(cb))
            app.status_var=Mock(); app.reveal_in_file_manager=published.append
            app._exiting=False
            with patch.object(file_tools.messagebox,"showerror",side_effect=lambda *a:errors.append(a)):
                for i in range(3):
                    cmd=build_precise_trim_command(str(FFMPEG),src,dst,VideoMetadata(2,"h264"),0.2,0.2)
                    app._run_export_in_thread(cmd,dst,"busy",str(dst))
                    deadline=time.monotonic()+15
                    while app._export_in_progress and time.monotonic()<deadline:
                        try: scheduled.get(timeout=.05)()
                        except queue.Empty: pass
                    self.assertFalse(app._export_in_progress)
                    self.assertEqual(len(published),i+1)
                    self.assertEqual(errors,[])
                    self.assertFalse(app.child_processes)
            self.assertEqual(len(set(published)),3)
            self.assertEqual(dst.read_bytes(),b"existing file")
            self.assertEqual(hashlib.sha256(src.read_bytes()).digest(),original)
            for path in published:
                self.assertTrue(path.is_file())
                checked(app,["-xerror","-i",str(path),"-f","null","-"])

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--ffmpeg",default=FFMPEG)
    args,remaining=parser.parse_known_args()
    FFMPEG=args.ffmpeg
    unittest.main(argv=[__file__,*remaining],verbosity=2)
