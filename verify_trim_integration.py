"""Real FFmpeg stream-copy export on synthetic media, never captures devices."""
from pathlib import Path
import argparse
import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest

from screen_recorder.media_export import VideoMetadata, build_trim_command

FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class TrimIntegration(unittest.TestCase):
    def checked(self, args):
        result = subprocess.run(args, capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr[-3000:])
        return result.stdout

    def probe(self, path):
        return json.loads(self.checked([FFPROBE, "-v", "error", "-select_streams", "v:0",
                         "-show_entries", "format=duration:stream=codec_name,codec_tag_string",
                         "-of", "json", str(path)]))

    def test_h264_and_hevc_trim(self):
        if not FFMPEG or not FFPROBE:
            self.skipTest("FFmpeg/FFprobe not available")
        with tempfile.TemporaryDirectory(prefix="recorder_trim_integration_") as name:
            folder = Path(name)
            for encoder, codec, tag in (("libx264","h264","avc1"), ("libx265","hevc","hvc1")):
                with self.subTest(codec=codec):
                    src, dst = folder / (encoder+".mp4"), folder / (encoder+"_trim.mp4")
                    cmd = [FFMPEG,"-hide_banner","-loglevel","error","-f","lavfi","-i",
                           "testsrc2=s=160x96:r=10:d=6","-c:v",encoder,"-g","10","-bf","0",
                           "-threads","2","-pix_fmt","yuv420p"]
                    cmd += ["-x265-params","pools=1:frame-threads=1:scenecut=0"] if codec=="hevc" else ["-sc_threshold","0"]
                    self.checked(cmd+[str(src)])
                    before = hashlib.sha256(src.read_bytes()).digest()
                    original = VideoMetadata.from_probe(self.probe(src))
                    self.assertEqual(original.codec,codec)
                    self.checked(build_trim_command(FFMPEG,src,dst,original,1.0,2.0,39600))
                    output = self.probe(dst)
                    meta = VideoMetadata.from_probe(output)
                    self.assertEqual(meta.codec,codec)
                    self.assertAlmostEqual(meta.duration,3.0,delta=0.2)
                    self.assertEqual(output["streams"][0]["codec_tag_string"],tag)
                    self.assertEqual(hashlib.sha256(src.read_bytes()).digest(),before)


if __name__ == "__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--ffmpeg",default=FFMPEG)
    args,remaining=parser.parse_known_args()
    FFMPEG=args.ffmpeg
    if FFMPEG:
        sibling=Path(FFMPEG).with_name("ffprobe.exe" if Path(FFMPEG).suffix.lower()==".exe" else "ffprobe")
        if sibling.is_file():
            FFPROBE=str(sibling)
    unittest.main(argv=[__file__,*remaining],verbosity=2)
