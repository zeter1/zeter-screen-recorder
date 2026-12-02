"""Fault injection for asynchronous history/device refresh; no actual hardware."""
import queue
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from screen_recorder.mixins import ui_recordings as h, audio_devices as a
from screen_recorder.history_scan import HistoryScan

class History(h.RecordingsUiMixin): pass
class Devices(a.AudioDevicesMixin): pass

class HistoryRefresh(unittest.TestCase):
    def setUp(self):
        self.x=History();x=self.x
        x.recent_recordings=Mock();x.recent_hint=Mock();x.root=Mock()
        x.log_exception=Mock();x._apply_recent_scan=Mock()
        x._recent_scan_results=queue.Queue(maxsize=1);x._recent_scan_generation=0;x._recent_scan_busy=False
        x._recent_history_loaded=True;x.recent_history=[];x._recent_hidden_paths=set()
        x.output_folder=Mock();x.output_folder.get.return_value="fixture"
        self.callbacks=[];self.workers=[]
        x.root.after.side_effect=lambda ms,cb:self.callbacks.append(cb)
        self.thread=patch.object(h.threading,"Thread",side_effect=lambda target,**kw:SimpleNamespace(start=lambda:self.workers.append(target)))
        self.thread.start();self.addCleanup(self.thread.stop)
        self.scan=patch.object(h,"scan_history",return_value=HistoryScan(Path("fixture"),(),frozenset(),False))
        self.scanner=self.scan.start();self.addCleanup(self.scan.stop)
        self.resolve=patch.object(h,"resolve_recording_output_folder",side_effect=Path)
        self.resolve.start();self.addCleanup(self.resolve.stop)
    def test_initial_scheduler_failure_never_launches_scan(self):
        self.x.root.after.side_effect=OSError("scheduler")
        self.x.refresh_recent_recordings()
        self.assertEqual(self.workers,[])
        self.assertFalse(self.x._recent_scan_busy)
    def test_repoll_failure_blocks_duplicate_until_worker_done(self):
        self.x.refresh_recent_recordings()
        self.x.root.after.side_effect=OSError("scheduler")
        self.callbacks[0]()
        self.x.refresh_recent_recordings()
        self.assertEqual(len(self.workers),1)
        self.workers[0]()
        self.scanner.assert_not_called()
        self.x.root.after.side_effect=lambda ms,cb:self.callbacks.append(cb)
        self.x.refresh_recent_recordings()
        self.assertEqual(len(self.workers),2)
        self.workers[1]();self.callbacks[-1]()
        self.x._apply_recent_scan.assert_called_once()
    def test_hint_failure_does_not_strand_busy(self):
        self.x.recent_hint.configure.side_effect=RuntimeError("widget gone")
        self.x.refresh_recent_recordings()
        self.assertFalse(self.x._recent_scan_busy)
        self.assertEqual(self.workers,[])
    def test_shutdown_cancels_worker_and_discards_result(self):
        self.x.refresh_recent_recordings()
        self.x._exiting=True
        self.x.cancel_recent_scan()
        self.workers[0]();self.callbacks[0]()
        self.scanner.assert_not_called()
        self.x._apply_recent_scan.assert_not_called()
        self.assertFalse(self.x._recent_scan_busy)

    def test_coalesced_folder_change_applies_only_new_scan(self):
        x=self.x
        x.refresh_recent_recordings()
        x.output_folder.get.return_value="new"
        x.refresh_recent_recordings()
        self.assertEqual(len(self.workers),1)
        self.workers[0]();self.callbacks[0]()
        self.assertEqual(len(self.workers),2)
        x._apply_recent_scan.assert_not_called()
        self.workers[1]();self.callbacks[-1]()
        x._apply_recent_scan.assert_called_once()
        self.assertEqual([call.args[0] for call in self.scanner.call_args_list],[Path("fixture"),Path("new")])
        self.assertFalse(x._recent_scan_busy)

    def test_history_invalidation_during_scan_restarts(self):
        x=self.x
        x.refresh_recent_recordings()
        x._recent_hidden_paths.add("hidden.mp4")
        x._invalidate_recent_scan()
        self.workers[0]();self.callbacks[0]()
        self.assertEqual(len(self.workers),2)
        self.workers[1]();self.callbacks[-1]()
        self.assertEqual(self.scanner.call_args_list[0].args[2],set())
        self.assertEqual(self.scanner.call_args_list[1].args[2],{"hidden.mp4"})
        x._apply_recent_scan.assert_called_once()

class DeviceRefresh(unittest.TestCase):
    def setUp(self):
        self.x=Devices();x=self.x
        x.running=True;x._exiting=x.is_starting=x.is_recording=x.is_finalizing=False
        x.device_probe_active=();x.device_probe_pending=set();x.device_probe_notice=set()
        x.device_probe_generation=0;x.hotkey_action_queue=queue.Queue()
        x.log_exception=Mock();x.status_var=Mock();x.audio_meters_visible=Mock(return_value=False)
        x.apply_audio_device_results=Mock();x.apply_webcam_device_results=Mock()
        x.get_dshow_device_listing=Mock(return_value='"Mic" (audio)\n"Cam" (video)')
        x.parse_dshow_video_devices=Mock(return_value=["Cam"])
        x.get_wasapi_audio_devices=Mock(return_value=([],[]))
    def test_thread_start_failure_preserves_pending_and_backs_off(self):
        x=self.x
        with patch.object(a.threading,"Thread",return_value=SimpleNamespace(start=Mock(side_effect=RuntimeError("no thread")))) as thread,patch.object(a.time,"monotonic",return_value=10.0):
            x.request_device_refresh("audio",silent=False)
            x.start_pending_device_refresh()
            self.assertEqual(thread.call_count,1)
        self.assertEqual(x.device_probe_active,())
        self.assertEqual(x.device_probe_pending,{"audio"})
        self.assertEqual(x.device_probe_notice,{"audio"})
        with patch.object(a.threading,"Thread") as thread,patch.object(a.time,"monotonic",return_value=12.0):
            x.start_pending_device_refresh()
            thread.return_value.start.assert_called_once()
        self.assertEqual(x.device_probe_active,("audio",))
    def test_worker_failure_even_if_logger_fails_delivers_completion(self):
        x=self.x;x.device_probe_active=("audio",)
        x.get_dshow_device_listing.side_effect=OSError("driver")
        x.log_exception.side_effect=OSError("log")
        x.device_refresh_worker(0,("audio",))
        event,*args=x.hotkey_action_queue.get_nowait()
        self.assertEqual(event,"device_probe_finished")
        x.finish_device_refresh(*args)
        self.assertEqual(x.device_probe_active,())
        x.apply_audio_device_results.assert_not_called()
    def test_webcam_parser_failure_does_not_discard_audio(self):
        x=self.x;x.device_probe_active=("audio","webcam")
        x.parse_dshow_video_devices.side_effect=ValueError("bad webcam listing")
        x.device_refresh_worker(0,x.device_probe_active)
        _,*args=x.hotkey_action_queue.get_nowait()
        x.finish_device_refresh(*args)
        x.apply_audio_device_results.assert_called_once_with(("Mic",),(),(),silent=True)
        x.apply_webcam_device_results.assert_not_called()
    def test_ui_apply_failure_does_not_discard_other_result(self):
        x=self.x;x.device_probe_active=("audio","webcam")
        x.apply_audio_device_results.side_effect=RuntimeError("widget")
        x.log_exception.side_effect=OSError("log")
        x.finish_device_refresh(0,{"audio":(("Mic",),(),()),"webcam":(("Cam",),)})
        x.apply_webcam_device_results.assert_called_once_with(("Cam",),silent=True)
        self.assertEqual(x.device_probe_active,())

    def test_recording_defers_results_and_preserves_manual_notice(self):
        x=self.x;x.device_probe_active=("audio",);x.device_probe_notice.add("audio")
        x.is_recording=True
        x.finish_device_refresh(0,{"audio":(("Mic",),(),())})
        self.assertEqual(x.device_probe_pending,{"audio"})
        self.assertEqual(x.device_probe_notice,{"audio"})
        x.apply_audio_device_results.assert_not_called()
        with patch.object(a.threading,"Thread") as thread:
            x.start_pending_device_refresh()
            thread.assert_not_called()
            x.is_recording=False
            x.start_pending_device_refresh()
            thread.return_value.start.assert_called_once()
        self.assertEqual(x.device_probe_generation,1)

    def test_stale_and_duplicate_completion_are_ignored(self):
        x=self.x;x.device_probe_active=("audio",);x.device_probe_generation=2
        result={"audio":(("Mic",),(),())}
        x.finish_device_refresh(1,result)
        self.assertEqual(x.device_probe_active,("audio",))
        x.finish_device_refresh(2,result)
        x.finish_device_refresh(2,result)
        x.apply_audio_device_results.assert_called_once()
        self.assertEqual(x.device_probe_active,())

    def test_shutdown_skips_wasapi_and_completion(self):
        x=self.x;x.device_probe_active=("audio","webcam")
        def listing():
            x._exiting=True
            return '"Mic" (audio)'
        x.get_dshow_device_listing.side_effect=listing
        x.device_refresh_worker(0,x.device_probe_active)
        x.get_wasapi_audio_devices.assert_not_called()
        self.assertTrue(x.hotkey_action_queue.empty())

if __name__=="__main__":unittest.main(verbosity=2)
