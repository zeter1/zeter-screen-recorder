"""Regression tests for history persistence and actual media integrity."""
import argparse
import json
import sys
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from screen_recorder.mixins import ui_recordings as history
from screen_recorder.mixins.recording_control import RecordingControlMixin


class HistoryOwner(history.RecordingsUiMixin):
    def log_exception(self, *args):
        pass


class Tree:
    def get_children(self): return []
    def delete(self, *args): pass
    def insert(self, *args, **kwargs): return "item"


class HistoryTests(unittest.TestCase):
    def test_bad_row_does_not_hide_following_rows(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "history.json"
            p.write_text(json.dumps([{"path":"first.mp4","seconds":1},
                {"path":"bad.mp4","seconds":"oops"},{"path":"last.mp4","seconds":2}]), encoding="utf-8")
            with patch.object(history, "RECENT_RECORDINGS_PATH", p):
                self.assertEqual([x["path"] for x in HistoryOwner().load_recent_history()],
                                 ["first.mp4", "last.mp4"])

    def test_forget_persists_without_deleting_media(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "history.json"
            media = Path(d) / "video.mp4"
            media.write_bytes(b"fixture")
            p.write_text(json.dumps([{"path":str(media),"seconds":1,"size":7}]), encoding="utf-8")
            with patch.object(history, "RECENT_RECORDINGS_PATH", p), patch.object(
                    history, "resolve_recording_output_folder", lambda value: Path(d)):
                def owner():
                    x = HistoryOwner()
                    x.recent_recordings = Tree()
                    x.output_folder = SimpleNamespace(get=lambda: d)
                    x.recent_hint = SimpleNamespace(configure=lambda **kw: None)
                    x.result_available = True
                    x.update_recent_actions = lambda: None
                    x.selected_recent_recording = lambda: media
                    return x
                x = owner()
                x.forget_selected_recent_recording()
                self.assertEqual(x.recent_history, [])
                y = owner()
                y.refresh_recent_recordings()
                self.assertEqual(y.recent_history, [])
                self.assertEqual(media.read_bytes(), b"fixture")
                y.register_recent_recording(media, 2)
                y.refresh_recent_recordings()
                self.assertEqual(len(y.recent_history), 1)


class MediaOwner(RecordingControlMixin):
    ffmpeg_path = shutil.which("ffmpeg")
    def get_ffprobe_path(self):
        if self.ffmpeg_path:
            path = Path(self.ffmpeg_path).with_name("ffprobe.exe" if sys.platform == "win32" else "ffprobe")
            if path.is_file():
                return str(path)
        return shutil.which("ffprobe")
    def run_managed_process(self, cmd, **kwargs): return subprocess.run(cmd, **kwargs)
    def creation_flags(self): return 0
    def diagnostic_log(self, *args, **kwargs): pass


class MediaTests(unittest.TestCase):
    def test_truncated_mkv_not_accepted(self):
        if not MediaOwner.ffmpeg_path or not MediaOwner().get_ffprobe_path():
            self.fail("FFmpeg/FFprobe required for media integrity test")
        with tempfile.TemporaryDirectory() as d:
            clean = Path(d) / "clean.mkv"
            broken = Path(d) / "broken.mkv"
            subprocess.run([MediaOwner.ffmpeg_path, "-v", "error", "-y", "-f", "lavfi",
                "-i", "testsrc2=size=320x240:rate=30", "-t", "5", "-c:v", "libx264",
                "-g", "30", str(clean)], check=True, timeout=30)
            data = clean.read_bytes()
            broken.write_bytes(data[:len(data)//3])
            self.assertTrue(MediaOwner().validate_media_file(clean))
            with self.assertRaises(RuntimeError):
                MediaOwner().validate_media_file(broken)
            # Same real-media control and truncated input with no FFprobe.
            owner = MediaOwner()
            owner.get_ffprobe_path = lambda: None
            self.assertTrue(owner.validate_media_file(clean))
            with self.assertRaises(RuntimeError):
                owner.validate_media_file(broken)
            self.assertEqual(clean.read_bytes(), data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--ffmpeg")
    options, remaining = parser.parse_known_args()
    if options.ffmpeg:
        MediaOwner.ffmpeg_path = options.ffmpeg
    unittest.main(argv=[sys.argv[0], *remaining])
