"""Fault-injection regressions for v65 resource ownership and FFmpeg preflight."""
import queue
import subprocess
import threading
import unittest
from unittest.mock import Mock, patch
from screen_recorder.app import ScreenRecorderProWin11 as App
from screen_recorder.mixins import screenshots_hotkeys as hk
from screen_recorder.mixins import ffmpeg_support as ff
from screen_recorder.mixins import audio_devices as ad


class HotkeyCleanup(unittest.TestCase):
    def owner(self):
        app=object.__new__(App)
        app._exiting=False
        app.hotkey_handle=object()
        app.pause_hotkey_handle=object()
        app.screenshot_hotkey_handle=None
        app.screenshot_hotkey_backup_handle=None
        app.screenshot_hotkey_capture_hook=None
        app.screenshot_hotkey_capture_lock=threading.Lock()
        app.screenshot_hotkey_backend="keyboard"
        app._stop_native_screenshot_hotkey=Mock(return_value=True)
        app.log_exception=Mock()
        app.diagnostic_log=Mock()
        app.status_var=Mock()
        app.screenshot_status_var=Mock()
        app.initializing=False
        for key in ("hotkey_var","pause_hotkey_var","screenshot_hotkey_var"):
            setattr(app,key,Mock(get=Mock(return_value="f11")))
        return app

    def test_failed_release_retains_handle_and_blocks_new_registration(self):
        app=self.owner()
        original=app.hotkey_handle
        def remove(handle):
            if handle is original:
                raise RuntimeError("controlled release failure")
        keyboard=Mock()
        keyboard.remove_hotkey.side_effect=remove
        with patch.object(hk,"HOTKEY_AVAILABLE",True),patch.object(hk,"keyboard",keyboard):
            self.assertFalse(app.register_hotkey())
            self.assertIs(app.hotkey_handle,original)
            self.assertIsNone(app.pause_hotkey_handle)
            keyboard.add_hotkey.assert_not_called()
            keyboard.remove_hotkey.side_effect=None
            self.assertTrue(app._remove_registered_hotkeys())
            self.assertIsNone(app.hotkey_handle)

    def test_failed_temporary_unhook_is_retained_and_retried(self):
        app=self.owner()
        hook=object()
        app.screenshot_hotkey_capture_hook=hook
        app.register_hotkey=Mock()
        keyboard=Mock()
        keyboard.unhook.side_effect=RuntimeError("controlled unhook failure")
        with patch.object(hk,"HOTKEY_AVAILABLE",True),patch.object(hk,"keyboard",keyboard):
            self.assertFalse(app._close_screenshot_hotkey_capture())
            self.assertIs(app.screenshot_hotkey_capture_hook,hook)
            app.register_hotkey.assert_not_called()
            keyboard.unhook.side_effect=None
            self.assertTrue(app._close_screenshot_hotkey_capture())
            self.assertIsNone(app.screenshot_hotkey_capture_hook)
            app.register_hotkey.assert_called_once()


class Preflight(unittest.TestCase):
    def owner(self):
        app=object.__new__(App)
        app._ffmpeg_ok_cache=None
        app._preflight_thread=None
        app.ffmpeg_path="ffmpeg"
        app.running=True
        app.is_gui_thread=Mock(return_value=False)
        app.creation_flags=Mock(return_value=0)
        app.run_managed_process=Mock(return_value=subprocess.CompletedProcess(["ffmpeg"],1,"","failed"))
        app.diagnostic_log=Mock()
        app.log_exception=Mock()
        app.ffmpeg_supports_encoder=Mock(return_value=False)
        app.ffmpeg_supports_filter=Mock(return_value=False)
        app.ffmpeg_supports_input_format=Mock(return_value=False)
        app._encoder_support_cache={}
        app._encoder_option_support_cache={}
        app._filter_support_cache={}
        app._input_format_support_cache={}
        return app

    def test_nonzero_version_is_not_success(self):
        app=self.owner()
        with patch.object(ff.messagebox,"showerror"):
            self.assertFalse(app.check_ffmpeg())
        self.assertIs(app._ffmpeg_ok_cache,False)

    def test_failed_preflight_does_not_probe_capabilities(self):
        app=self.owner()
        app.preflight_worker()
        self.assertIs(app._ffmpeg_ok_cache,False)
        app.ffmpeg_supports_encoder.assert_not_called()

    def test_failed_thread_start_is_observable_and_retryable(self):
        app=self.owner()
        app.is_gui_thread.return_value=True
        app._encoder_support_cache={}
        del app.ffmpeg_supports_encoder
        worker=Mock()
        worker.start.side_effect=RuntimeError("thread unavailable")
        with patch.object(ff.threading,"Thread",return_value=worker):
            self.assertFalse(app.ffmpeg_supports_encoder("h264_nvenc"))
            self.assertIsNone(app._preflight_thread)
            app.log_exception.assert_called()
            worker.start.side_effect=None
            app.ffmpeg_supports_encoder("h264_nvenc")
            self.assertIs(app._preflight_thread,worker)


class MeterCleanup(unittest.TestCase):
    def test_failed_cleanup_worker_keeps_process_for_retry(self):
        app=object.__new__(App)
        app.audio_meters_running=True
        app.audio_meter_generation=1
        app.meter_restart_job=None
        process=Mock()
        process.poll.return_value=None
        app.audio_meter_lock=threading.RLock()
        app.audio_meter_processes={"mic":process}
        app.audio_meter_threads={}
        app.meter_queue=queue.Queue()
        app.is_gui_thread=Mock(return_value=True)
        app.terminate_process_tree=Mock()
        app.log_exception=Mock()
        app.root=Mock()
        app.running=True
        worker=Mock()
        worker.start.side_effect=RuntimeError("thread limit")
        with patch.object(ad.threading,"Thread",return_value=worker):
            app.stop_audio_meters()
        app.terminate_process_tree.assert_not_called()
        self.assertIn(process,app._pending_meter_cleanup)
        app.log_exception.assert_called()
        app.is_gui_thread.return_value=False
        app.stop_audio_meters()
        app.terminate_process_tree.assert_called_once_with(process,timeout=0.8,name="audio_meter_ffmpeg")


    def test_old_generation_cannot_replace_new_meter_process(self):
        app=object.__new__(App)
        app.audio_meter_lock=threading.RLock()
        app.audio_meters_running=True
        app.audio_meter_generation=3
        app.running=True
        old,new=Mock(),Mock()
        app.audio_meter_processes={"mic":new}
        self.assertFalse(app._register_meter_process("mic",old,2))
        self.assertIs(app.audio_meter_processes["mic"],new)
        self.assertTrue(app._register_meter_process("system",old,3))
        self.assertIs(app.audio_meter_processes["system"],old)

    def test_failed_meter_start_does_not_prevent_other_source(self):
        app=object.__new__(App)
        app.audio_meter_lock=threading.RLock()
        app.audio_meter_generation=1
        app.audio_meter_processes={}
        app.audio_meter_threads={}
        app.meter_queue=queue.Queue()
        app.running=True
        app.is_recording=app.is_finalizing=False
        app.audio_meters_visible=Mock(return_value=True)
        app.stop_audio_meters=Mock()
        app.mic_device_var=Mock(get=Mock(return_value="test mic"))
        app.system_device_var=Mock(get=Mock(return_value="test output"))
        app.log_exception=Mock()
        failed,good=Mock(),Mock()
        failed.start.side_effect=RuntimeError("thread unavailable")
        with patch.object(ad.threading,"Thread",side_effect=[failed,good]):
            app.start_audio_meters()
        self.assertNotIn("mic",app.audio_meter_threads)
        self.assertIs(app.audio_meter_threads["system"],good)
        self.assertIn((2,"mic",None),list(app.meter_queue.queue))
        app.log_exception.assert_called()


if __name__=="__main__":
    unittest.main(verbosity=2)
