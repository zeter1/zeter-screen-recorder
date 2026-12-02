"""Fault tests for media jobs; isolated fixtures, no physical capture."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from screen_recorder.mixins import file_tools as f
from screen_recorder.media_export import VideoMetadata

class Owner(f.FileToolsMixin): pass

class Jobs(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.dst=Path(self.temp.name)/"result.mp4"
        self.a=Owner();self.a.root=Mock();self.a.status_var=Mock()
        self.a.log_exception=Mock();self.a._last_output_or_warn=lambda:Path("source.mp4")
        self.a.get_video_metadata=Mock(return_value=VideoMetadata(10,"h264"))
        self.a._show_trim_dialog=Mock();self.a.reveal_in_file_manager=Mock()
        self.a.start_managed_process=Mock();self.a.creation_flags=lambda:0
        self.workers=[];self.callbacks=[]
        self.a.root.after.side_effect=lambda ms,cb:self.callbacks.append(cb)
        self.thread_patch=patch.object(f.threading,"Thread",side_effect=lambda target,**kw:SimpleNamespace(start=lambda:self.workers.append(target)))
        self.thread_patch.start();self.addCleanup(self.thread_patch.stop)
        self.error_patch=patch.object(f.messagebox,"showerror")
        self.error=self.error_patch.start();self.addCleanup(self.error_patch.stop)
    def export(self,command=None):
        self.a._run_export_in_thread(command or ["ffmpeg",str(self.dst)],self.dst,"busy","done")
    def test_initial_export_schedule_failure_prevents_worker(self):
        self.a.root.after.side_effect=RuntimeError("scheduler unavailable")
        self.export()
        self.assertEqual(self.workers,[])
        self.assertFalse(self.a._export_in_progress)
        self.error.assert_called_once()
    def test_initial_probe_schedule_failure_prevents_worker(self):
        self.a.root.after.side_effect=RuntimeError("scheduler unavailable")
        self.a.trim_last_output_dialog()
        self.assertEqual(self.workers,[])
        self.assertFalse(self.a._trim_probe_in_progress)
        self.error.assert_called_once()
    def test_export_repoll_failure_cancels_without_early_retry(self):
        self.export()
        self.a.root.after.side_effect=RuntimeError("scheduler gone")
        self.callbacks[0]()
        self.export()
        self.assertEqual(len(self.workers),1)
        self.workers[0]()
        self.a.start_managed_process.assert_not_called()
        self.assertFalse(self.dst.exists())
        self.a.root.after.side_effect=lambda ms,cb:self.callbacks.append(cb)
        self.export()
        self.assertEqual(len(self.workers),2)
    def test_probe_repoll_failure_prevents_stale_dialog(self):
        self.a.trim_last_output_dialog()
        self.a.root.after.side_effect=RuntimeError("scheduler gone")
        self.callbacks[0]()
        self.a.trim_last_output_dialog()
        self.assertEqual(len(self.workers),1)
        self.workers[0]()
        self.callbacks[0]()
        self.a.get_video_metadata.assert_not_called()
        self.a._show_trim_dialog.assert_not_called()
        self.assertFalse(self.a._trim_probe_in_progress)
    def test_status_failure_does_not_leave_busy(self):
        self.a.status_var.set.side_effect=RuntimeError("widget gone")
        self.export()
        self.assertFalse(getattr(self.a,"_export_in_progress",False))
        self.assertEqual(self.workers,[])
    def test_export_command_is_snapshot(self):
        command=["ffmpeg","-v","error",str(self.dst)]
        self.export(command)
        command[2]="MUTATED"
        self.a.start_managed_process.side_effect=RuntimeError("test stop")
        self.workers[0]()
        self.assertEqual(self.a.start_managed_process.call_args.args[0][2],"error")
    def test_cancelled_export_poller_does_not_deliver(self):
        self.export()
        self.a._exiting=True
        self.workers[0]()
        self.callbacks[0]()
        self.assertFalse(self.a._export_in_progress)
        self.a.reveal_in_file_manager.assert_not_called()

    def test_cancel_during_validation_does_not_publish(self):
        original=b"existing"
        self.dst.write_bytes(original)
        self.export()
        def start(command,**kwargs):
            Path(command[-1]).write_bytes(b"candidate")
            return SimpleNamespace(communicate=lambda **kw:("", ""),returncode=0)
        self.a.start_managed_process.side_effect=start
        self.a.unregister_child_process=Mock()
        self.a.validate_media_file=lambda *a,**kw:self.a.cancel_media_jobs()
        self.workers[0]()
        self.callbacks[0]()
        self.assertEqual(self.dst.read_bytes(),original)
        self.assertEqual(list(self.dst.parent.iterdir()),[self.dst])
        self.a.reveal_in_file_manager.assert_not_called()

    def test_cancel_after_collision_stops_publication_retry(self):
        self.dst.write_bytes(b"existing")
        self.export()
        def start(command,**kwargs):
            Path(command[-1]).write_bytes(b"candidate")
            return SimpleNamespace(communicate=lambda **kw:("", ""),returncode=0)
        self.a.start_managed_process.side_effect=start
        self.a.unregister_child_process=Mock()
        self.a.validate_media_file=Mock()
        def collision(*args):
            self.a.cancel_media_jobs()
            raise FileExistsError("injected collision")
        op="rename" if f.os.name=="nt" else "link"
        with patch.object(f.os,op,side_effect=collision) as publish:
            self.workers[0]()
            publish.assert_called_once()
        self.assertEqual(list(self.dst.parent.iterdir()),[self.dst])
        self.assertEqual(self.dst.read_bytes(),b"existing")

    def test_stale_callback_cannot_unlock_new_job(self):
        self.export()
        self.a.cancel_media_jobs()
        self.workers[0]()
        self.export()
        self.assertTrue(self.a._export_in_progress)
        self.callbacks[0]()
        self.assertTrue(self.a._export_in_progress)
        self.assertEqual(len(self.workers),2)
        self.a.cancel_media_jobs()
        self.workers[1]()

    def test_thread_start_failure_does_not_deliver_stale_callback(self):
        with patch.object(f.threading,"Thread",return_value=SimpleNamespace(start=Mock(side_effect=RuntimeError("thread unavailable")))):
            self.export()
        self.assertFalse(self.a._export_in_progress)
        self.error.assert_called_once()
        self.export()
        self.callbacks[0]()
        self.assertTrue(self.a._export_in_progress)
        self.a.cancel_media_jobs()
        self.workers[0]()

if __name__=="__main__":unittest.main(verbosity=2)
