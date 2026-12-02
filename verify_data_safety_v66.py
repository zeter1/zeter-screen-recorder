"""History and export failure regression tests; never use real recordings."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from screen_recorder.mixins import ui_recordings as h, file_tools as f
from screen_recorder.history_repository import RecordingHistoryRepository, RecordingHistory
from screen_recorder.recording_files import recording_identity, recycle_recording
import subprocess

class Owner(h.RecordingsUiMixin):
    def log_exception(self,*args): pass
    def diagnostic_log(self,*args,**kwargs): pass

def owner(folder):
    x=Owner()
    x.root=Mock()
    x.recent_recordings=Mock()
    x.recent_recordings.get_children.return_value=[]
    x.output_folder=SimpleNamespace(get=lambda:str(folder))
    x.recent_hint=Mock()
    x.result_available=True
    x.update_recent_actions=Mock()
    return x

class DataSafety(unittest.TestCase):
    def test_corrupt_primary_preserved(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); p=base/'history.json'
            broken=b'{"broken":'; p.write_bytes(broken)
            (base/'clip.mp4').write_bytes(b'fixture')
            with patch.object(h,'RECENT_RECORDINGS_PATH',p), patch.object(h,'resolve_recording_output_folder',lambda _:base):
                x=owner(base); x.refresh_recent_recordings()
                self.assertEqual(p.read_bytes(),broken)
                self.assertEqual(len(x._recent_recording_paths),1)

    def test_failed_registration_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); p=base/'history.json'; clip=base/'clip.mp4'; clip.write_bytes(b'x')
            p.write_text(json.dumps([{'path':str(clip),'seconds':42,'size':1}]),encoding='utf-8')
            with patch.object(h,'RECENT_RECORDINGS_PATH',p):
                x=owner(base); x.load_recent_history()
                with patch.object(h,'atomic_write_text',side_effect=OSError('disk full')):
                    x.register_recent_recording(clip,2)
                self.assertEqual(x.recent_history[0]['seconds'],42)
                self.assertEqual(json.loads(p.read_text())[0]['seconds'],42)

    def test_export_start_failure_releases_busy(self):
        class Export(f.FileToolsMixin): pass
        x=Export(); x.root=Mock(); x.status_var=Mock(); x.log_exception=Mock()
        with patch.object(f.threading.Thread,'start',side_effect=RuntimeError('start')), patch.object(f.messagebox,'showerror'):
            x._run_export_in_thread(['ffmpeg','out.gif'],'out.gif','busy','done')
        self.assertFalse(x._export_in_progress)

    def test_backup_recovery_preserves_original(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'history.json'; repo=RecordingHistoryRepository(p,h.atomic_write_text)
            row={'path':'clip.mp4','seconds':42,'size':1,'saved_at':''}
            repo.save(RecordingHistory([row],{'hidden.mp4'}),30)
            repo.save(RecordingHistory([dict(row,seconds=43)],set()),30)
            broken=b'bad json'; p.write_bytes(broken)
            state=repo.load(lambda exc:None)
            self.assertEqual(state.entries[0]['seconds'],42)
            self.assertEqual(state.hidden,{'hidden.mp4'})
            self.assertEqual(json.loads(p.read_text())[0]['seconds'],42)
            archives=list(Path(d).glob('history.json.corrupt-*'))
            self.assertEqual(len(archives),1)
            self.assertEqual(archives[0].read_bytes(),broken)

    def test_path_guard_refuses_changed_file(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'clip.mp4'; p.write_bytes(b'x')
            identity=recording_identity(p,{'mp4'})
            p.write_bytes(b'changed')
            with self.assertRaises(RuntimeError): recycle_recording(p,identity,{'mp4'})
            self.assertEqual(p.read_bytes(),b'changed')
            with self.assertRaises(ValueError): recording_identity(Path('relative.mp4'),{'mp4'})
            with self.assertRaises(ValueError): recording_identity(p,{'mkv'})

    def test_recycle_failure_preserves_history_and_file(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); p=base/'history.json'; clip=base/'clip.mp4'; clip.write_bytes(b'x')
            with patch.object(h,'RECENT_RECORDINGS_PATH',p):
                x=owner(base); x.selected_recent_recording=lambda:clip; x.register_recent_recording(clip,5)
                original=p.read_bytes()
                with patch.object(h.messagebox,'askyesno',return_value=True), patch.object(h.messagebox,'showerror'), patch.object(h,'recycle_recording',side_effect=OSError('unavailable')):
                    x.delete_selected_recent_recording()
                self.assertEqual(p.read_bytes(),original)
                self.assertTrue(clip.exists())

    def test_failed_probe_termination_retains_ownership(self):
        class Export(f.FileToolsMixin): pass
        x=Export(); x.get_ffprobe_path=lambda:'ffprobe'; x.creation_flags=lambda:0
        process=Mock(); process.returncode=None; process.communicate.side_effect=subprocess.TimeoutExpired('ffprobe',10)
        x.start_managed_process=Mock(return_value=process); x.terminate_process_tree=Mock(); x.unregister_child_process=Mock(); x.log_exception=Mock()
        with self.assertRaises(subprocess.TimeoutExpired): x.get_video_metadata(Path('fixture.mp4'))
        x.terminate_process_tree.assert_called_once()
        x.unregister_child_process.assert_not_called()
        process.stdout.close.assert_not_called()

    def test_failed_export_termination_retains_ownership(self):
        class Export(f.FileToolsMixin): pass
        x=Export(); x.root=Mock(); x.status_var=Mock(); x.creation_flags=lambda:0; x.log_exception=Mock()
        process=Mock(); process.returncode=None; process.communicate.side_effect=subprocess.TimeoutExpired('ffmpeg',1800)
        x.start_managed_process=Mock(return_value=process); x.terminate_process_tree=Mock(); x.unregister_child_process=Mock()
        with tempfile.TemporaryDirectory() as d:
            with patch.object(f.threading,"Thread",side_effect=lambda target,**kw:SimpleNamespace(start=target)):
                x._run_export_in_thread(['ffmpeg','out.gif'],Path(d)/'out.gif','busy','done')
        x.terminate_process_tree.assert_called_once()
        x.unregister_child_process.assert_not_called()
        process.stderr.close.assert_not_called()

if __name__=='__main__': unittest.main()
