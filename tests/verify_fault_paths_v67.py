"""Fault injection for v67: no actual audio, screen or user history."""
import json
from pathlib import Path
import tempfile
import threading
import wave
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from screen_recorder.mixins import ui_recordings as h, file_tools as f
from screen_recorder.mixins.segment_audio import SegmentAudioMixin
from screen_recorder.components.audio_loopback import WasapiLoopbackWaveRecorder
from screen_recorder.history_repository import RecordingHistory, RecordingHistoryRepository

class HistoryOwner(h.RecordingsUiMixin):
    def log_exception(self,*args): pass

class Faults(unittest.TestCase):
    def test_audio_log_write_failure_does_not_drop_wav(self):
        class Owner(SegmentAudioMixin): pass
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); video=base/'segment.mp4'; wav=base/'segment.wav'
            video.write_bytes(b'video')
            with wave.open(str(wav),'wb') as stream:
                stream.setnchannels(2); stream.setsampwidth(2); stream.setframerate(48000); stream.writeframes(b'\x00'*400)
            x=Owner()
            recorder=Mock()
            recorder.finished=threading.Event(); recorder.finished.set()
            recorder.error=None; recorder.capture_start_perf=1.0; recorder.audio_client_started_perf=1.0
            recorder.endpoint_invalidations=recorder.reconnect_attempts=recorder.reconnect_successes=0
            recorder.inspect_wav_file.side_effect=WasapiLoopbackWaveRecorder.inspect_wav_file
            x.current_python_loopback_recorder=recorder
            x.current_python_loopback_path=wav
            x.current_python_loopback_segment=video
            x.segment_capture_started_perf=1.0
            x.python_loopback_sync_metadata={}
            x.python_loopback_audio_segments={str(video):wav}
            x.log_handle=Mock()
            x.log_handle.write.side_effect=OSError('disk full logging')
            x.log_exception=Mock(); x.problem_log_event=Mock(); x.write_python_loopback_audio_sync_report=Mock()
            x.persist_loopback_recovery_anchor=Mock()
            before=wav.read_bytes()
            self.assertEqual(x.stop_python_loopback_for_current_segment(),wav)
            self.assertEqual(wav.read_bytes(),before)
            self.assertEqual(x.python_loopback_audio_segments[str(video)],wav)
            x.persist_loopback_recovery_anchor.assert_called_once()

    def test_transient_history_read_failure_cannot_overwrite_valid_rows(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); p=base/'history.json'; clip=base/'clip.mp4'; clip.write_bytes(b'x')
            p.write_text(json.dumps([{'path':str(clip),'seconds':42,'size':1}]),encoding='utf-8')
            with patch.object(h,'RECENT_RECORDINGS_PATH',p):
                x=HistoryOwner()
                with patch.object(RecordingHistoryRepository,'load',side_effect=PermissionError('temporary')):
                    x.load_recent_history()
                # The disk is readable again; registration must load the old rows first.
                new=base/'new.mp4'; new.write_bytes(b'new')
                x.register_recent_recording(new,1)
                data=json.loads(p.read_text())
                self.assertEqual({row['seconds'] for row in data},{1,42})

    def test_malformed_exclusion_does_not_replace_good_backup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'history.json'; repo=RecordingHistoryRepository(p,h.atomic_write_text)
            good=json.dumps([{'path':'old.mp4','seconds':42,'size':1}])
            repo.backup_path.write_text(good,encoding='utf-8')
            malformed=json.dumps([{'history_version':2,'hidden':['valid.mp4',7]}])
            p.write_text(malformed,encoding='utf-8')
            repo.save(RecordingHistory([],{'valid.mp4'}),30)
            self.assertEqual(repo.backup_path.read_text(),good)
            self.assertEqual(len(list(Path(d).glob('history.json.corrupt-*'))),1)

    def test_trim_probe_failure_delivered_even_if_logger_fails(self):
        class Export(f.FileToolsMixin): pass
        x=Export(); x.root=Mock(); x.status_var=Mock()
        x._last_output_or_warn=lambda:Path('fixture.mp4')
        x.get_video_metadata=Mock(side_effect=OSError('probe failed'))
        x.log_exception=Mock(side_effect=OSError('log failed'))
        workers=[]; callbacks=[]
        x.root.after.side_effect=lambda ms,cb:callbacks.append(cb)
        with patch.object(f.threading,'Thread',side_effect=lambda target,**kw:SimpleNamespace(start=lambda:workers.append(target))), patch.object(f.messagebox,'showerror') as error:
            x.trim_last_output_dialog()
            workers[0]()
            callbacks[0]()
            self.assertFalse(x._trim_probe_in_progress)
            error.assert_called_once()

    def test_persistent_history_read_failure_is_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); p=base/'history.json'; clip=base/'clip.mp4'; clip.write_bytes(b'x')
            original=json.dumps([{'path':str(clip),'seconds':42,'size':1}])
            p.write_text(original,encoding='utf-8')
            with patch.object(h,'RECENT_RECORDINGS_PATH',p), patch.object(RecordingHistoryRepository,'load',side_effect=PermissionError('temporary')):
                x=HistoryOwner(); x.load_recent_history()
                self.assertFalse(x.register_recent_recording(clip,1))
                self.assertFalse(x.save_recent_history())
                self.assertEqual(p.read_text(encoding='utf-8'),original)

    def test_invalid_wav_removed_even_if_log_write_fails(self):
        class Owner(SegmentAudioMixin): pass
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); video=base/'segment.mp4'; wav=base/'segment.wav'; wav.write_bytes(b'invalid')
            x=Owner(); recorder=Mock(); recorder.finished=threading.Event(); recorder.finished.set()
            recorder.error=None; recorder.capture_start_perf=1.0; recorder.audio_client_started_perf=1.0
            recorder.endpoint_invalidations=recorder.reconnect_attempts=recorder.reconnect_successes=0
            recorder.inspect_wav_file.side_effect=WasapiLoopbackWaveRecorder.inspect_wav_file
            x.current_python_loopback_recorder=recorder; x.current_python_loopback_path=wav; x.current_python_loopback_segment=video
            x.segment_capture_started_perf=1.0; x.python_loopback_sync_metadata={}
            x.python_loopback_audio_segments={str(video):wav}
            x.log_handle=Mock(); x.log_handle.write.side_effect=OSError('disk full logging')
            x.log_exception=Mock(); x.problem_log_event=Mock(); x.write_python_loopback_audio_sync_report=Mock(); x.log_message=Mock()
            x.persist_loopback_recovery_anchor=Mock()
            self.assertIsNone(x.stop_python_loopback_for_current_segment())
            self.assertNotIn(str(video),x.python_loopback_audio_segments)
            self.assertTrue(x.recording_failure_reason)
            x.persist_loopback_recovery_anchor.assert_not_called()
            self.assertEqual(wav.read_bytes(),b'invalid')

if __name__=='__main__': unittest.main()
