"""Machine-readable architecture gate and negative mutations; no app imports."""
from pathlib import Path
import sys
import unittest
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"scripts"))
from check_architecture import check

class Architecture(unittest.TestCase):
    def test_baseline(self):
        self.assertEqual(check(ROOT),[])
    def test_negative_capture_change(self):
        n="screen_recorder/mixins/capture_commands.py"
        s=(ROOT/n).read_text(encoding="utf-8-sig").replace("setpts=RTCTIME-RTCSTART","setpts=N")
        self.assertTrue(any("Protected AST changed" in e for e in check(ROOT,{n:s})))
    def test_negative_capture_stderr_change(self):
        n="screen_recorder/mixins/recording_session.py"
        s=(ROOT/n).read_text(encoding="utf-8-sig").replace("stderr=subprocess.PIPE", "stderr=None")
        self.assertTrue(any("Protected AST changed" in e for e in check(ROOT,{n:s})))
    def test_negative_segment_audio_launch(self):
        n="screen_recorder/mixins/recording_session.py"
        s=(ROOT/n).read_text(encoding="utf-8-sig").replace("self.start_segment_audio(segment_path)", "pass")
        self.assertTrue(any("Protected AST changed" in e for e in check(ROOT,{n:s})))
    def test_negative_dxcam_switch(self):
        n="screen_recorder/shared.py"
        s=(ROOT/n).read_text(encoding="utf-8-sig").replace("DXCAM_CAPTURE_ENABLED = False","DXCAM_CAPTURE_ENABLED = True")
        self.assertTrue(any("Required literal changed" in e for e in check(ROOT,{n:s})))
    def test_negative_pure_import(self):
        n="screen_recorder/gui_dispatch.py"
        s=(ROOT/n).read_text(encoding="utf-8-sig")+"\nimport tkinter\n"
        self.assertTrue(any("Forbidden service import" in e for e in check(ROOT,{n:s})))
    def test_negative_dispatch_target(self):
        n="screen_recorder/gui_dispatch.py"
        s=(ROOT/n).read_text(encoding="utf-8-sig").replace('"handle_pause_hotkey"','"does_not_exist"')
        self.assertTrue(any("Invalid dispatch table" in e for e in check(ROOT,{n:s})))

if __name__=="__main__":unittest.main(verbosity=2)
