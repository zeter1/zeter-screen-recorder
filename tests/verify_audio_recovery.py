"""Deterministic endpoint fault tests: no physical devices are touched."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

from screen_recorder.components.audio_loopback import WasapiLoopbackWaveRecorder as Recorder, _CoreAudioHRESULTError


def write_part(path, count, value):
    with wave.open(str(path),"wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(bytes([value,0,value,0])*count)


class AudioRecovery(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.dest=Path(self.temp.name)/"audio.wav"

    def test_multiple_disconnects_preserve_frames_and_order(self):
        class R(Recorder):
            RECONNECT_INTERVAL_SECONDS=0.0
            def _run_capture_session(self, path, capture_start_perf, session_index=0):
                write_part(path,100,session_index+1)
                if session_index<2:
                    raise _CoreAudioHRESULTError("injected invalidation",self.AUDCLNT_E_DEVICE_INVALIDATED)
        r=R(self.dest)
        r._run()
        self.assertIsNone(r.error)
        self.assertEqual((r.endpoint_invalidations,r.reconnect_attempts),(2,2))
        with wave.open(str(self.dest),"rb") as w:
            self.assertEqual(w.getnframes(),300)
            self.assertEqual(w.readframes(300),b"".join(bytes([n,0,n,0])*100 for n in (1,2,3)))
        self.assertTrue(r.finished.is_set())

    def test_timeout_without_endpoint_is_explicit(self):
        class R(Recorder):
            RECONNECT_INTERVAL_SECONDS=0.0
            RECONNECT_TIMEOUT_SECONDS=0.0
            def _run_capture_session(self,path,capture_start_perf,session_index=0):
                raise _CoreAudioHRESULTError("no endpoint",self.AUDCLNT_E_DEVICE_INVALIDATED)
        r=R(self.dest)
        r._run()
        self.assertIsNotNone(r.error)
        self.assertEqual(r.endpoint_invalidations,1)
        self.assertFalse(self.dest.exists())
        self.assertTrue(r.finished.is_set())
        with self.assertRaises(RuntimeError):
            r.stop()

    def test_nonretryable_error_preserves_partial_audio(self):
        class R(Recorder):
            def _run_capture_session(self,path,capture_start_perf,session_index=0):
                write_part(path,100,7)
                raise _CoreAudioHRESULTError("injected fatal",0x80004005)
        r=R(self.dest)
        r._run()
        self.assertIsNotNone(r.error)
        self.assertEqual(r.reconnect_attempts,0)
        self.assertEqual(Recorder.inspect_wav_file(self.dest)["frame_count"],100)
        with self.assertRaises(RuntimeError):
            r.stop()

    def test_stop_during_reconnect_preserves_partial_audio(self):
        class R(Recorder):
            def _run_capture_session(self,path,capture_start_perf,session_index=0):
                write_part(path,100,9)
                raise _CoreAudioHRESULTError("disconnect",self.AUDCLNT_E_DEVICE_INVALIDATED)
        r=R(self.dest)
        with patch.object(r.stop_event,"wait",return_value=True):
            r._run()
        self.assertIsNotNone(r.error)
        self.assertEqual(r.reconnect_attempts,1)
        self.assertEqual(Recorder.inspect_wav_file(self.dest)["frame_count"],100)
        self.assertTrue(r.finished.is_set())


if __name__=="__main__":
    unittest.main(verbosity=2)
