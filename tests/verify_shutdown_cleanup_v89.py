"""Fault-injection for exit orchestration; no real App, native hooks, devices or processes."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from screen_recorder.mixins import lifecycle as life

class Owner(life.LifecycleMixin): pass

def owner(gui=False):
    a=Owner()
    a._exiting=False;a.running=True
    a.is_recording=a.is_finalizing=a.is_starting=a.is_paused=a.is_pause_transitioning=False
    a.recording_session_id='fixture';a.output_path='synthetic';a.segments=[]
    a.child_processes=[];a.process=None;a.process_lock=threading.Lock()
    a._exit_retry_job=None;a._exit_after_finalize=False
    a.gui_thread_ident=threading.get_ident() if gui else None
    a.root=Mock();a.status_var=Mock();a.tray_icon=Mock()
    a.finalize_thread=None;a.post_diagnostics_thread=None
    a.screenshot_prepare_thread=None;a.screenshot_thread=None
    a.diagnostic_log=Mock();a.log_exception=Mock()
    for name in ('_cancel_hotkey_poll','_cancel_screenshot_delivery','cancel_media_jobs',
                 'cancel_recent_scan','cancel_recording_watchdog','cancel_post_save_diagnostics',
                 'cancel_audio_device_refresh','_cancel_hotkey_recovery_jobs','_close_screenshot_hotkey_capture',
                 'save_settings','close_annotation_overlay','close_webcam_preview','stop_audio_meters',
                 'stop_instant_dxcam_buffer','_remove_registered_hotkeys','stop_current_segment',
                 '_clear_screenshot_frozen_image','force_shutdown_child_processes',
                 'cleanup_stale_ffmpeg_processes_from_previous_runs','stop_recording'):
        setattr(a,name,Mock())
    return a

class ShutdownCleanup(unittest.TestCase):
    def invoke(self,a):
        try:return a.exit_app()
        except (OSError,RuntimeError):return 'escaped exception'
    def complete(self,a):
        self.assertTrue(a._exiting)
        self.assertFalse(a.running)
        a.force_shutdown_child_processes.assert_called_once()
        a.root.destroy.assert_called_once()
    def test_idle_start_log_failure_cannot_prevent_exit(self):
        a=owner()
        a.diagnostic_log.side_effect=OSError('diagnostic')
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_recording_defer_log_failure_cannot_prevent_stop(self):
        a=owner();a.is_recording=True
        a.diagnostic_log.side_effect=OSError('diagnostic')
        self.assertEqual(self.invoke(a),'break')
        self.assertTrue(a._exit_after_finalize)
        a.stop_recording.assert_called_once()
        a.force_shutdown_child_processes.assert_not_called()
        a.root.destroy.assert_not_called()
    def test_finalizing_defer_log_failure_keeps_exit_request(self):
        a=owner();a.is_finalizing=True
        a.diagnostic_log.side_effect=OSError('diagnostic')
        self.assertEqual(self.invoke(a),'break')
        self.assertTrue(a._exit_after_finalize)
        self.assertFalse(a._exiting)
        a.root.destroy.assert_not_called()
    def test_reentrant_start_diagnostic_cannot_duplicate_cleanup(self):
        a=owner()
        nested=[]
        def log(event,*args,**kwargs):
            if event=='exit_app_start' and not nested:
                nested.append(True)
                a.exit_app()
        a.diagnostic_log.side_effect=log
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_watchdog_failure_does_not_skip_shutdown(self):
        a=owner()
        a.cancel_recording_watchdog.side_effect=OSError('watchdog')
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def check_cleanup_and_logger_failure(self,name):
        a=owner()
        getattr(a,name).side_effect=OSError('cleanup '+name)
        a.log_exception.side_effect=OSError('logger')
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_failed_unhook_and_logger_cannot_skip_cleanup(self):
        self.check_cleanup_and_logger_failure('_close_screenshot_hotkey_capture')
    def test_failed_webcam_and_logger_cannot_skip_cleanup(self):
        self.check_cleanup_and_logger_failure('close_webcam_preview')
    def test_failed_meters_and_logger_cannot_skip_cleanup(self):
        self.check_cleanup_and_logger_failure('stop_audio_meters')
    def test_failed_buffer_and_logger_cannot_skip_cleanup(self):
        self.check_cleanup_and_logger_failure('stop_instant_dxcam_buffer')
    def test_failed_hotkeys_and_logger_cannot_skip_cleanup(self):
        self.check_cleanup_and_logger_failure('_remove_registered_hotkeys')
    def test_failed_segment_stop_and_logger_cannot_skip_owned_children(self):
        a=owner();a.process=object()
        a.stop_current_segment.side_effect=OSError('stop')
        a.log_exception.side_effect=OSError('logger')
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
        a.stop_current_segment.assert_called_once()
    def test_snapshot_join_failure_does_not_skip_other_thread_or_image(self):
        a=owner()
        a.screenshot_prepare_thread=Mock(is_alive=Mock(return_value=True),join=Mock(side_effect=OSError('join')))
        a.screenshot_thread=Mock(is_alive=Mock(return_value=True))
        self.assertEqual(self.invoke(a),'break')
        a.screenshot_thread.join.assert_called_once_with(timeout=2.0)
        a._clear_screenshot_frozen_image.assert_called_once()
        self.complete(a)
    def test_snapshot_join_and_logger_failure_cannot_skip_child_cleanup(self):
        a=owner()
        a.screenshot_prepare_thread=Mock(is_alive=Mock(return_value=True),join=Mock(side_effect=OSError('join')))
        a.log_exception.side_effect=OSError('logger')
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_child_cleanup_failure_and_logger_failure_do_not_strand_ui(self):
        a=owner()
        a.force_shutdown_child_processes.side_effect=OSError('child cleanup')
        a.log_exception.side_effect=OSError('logger')
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_status_failure_does_not_make_background_cleanup_synchronous(self):
        a=owner(gui=True);a.status_var.set.side_effect=OSError('status')
        workers=[];callbacks=[]
        a.root.after.side_effect=lambda delay,cb:callbacks.append(cb)
        with patch.object(life.threading,'Thread',side_effect=lambda *args,target,**kw:SimpleNamespace(start=lambda:workers.append(target))):
            self.assertEqual(self.invoke(a),'break')
        self.assertEqual(len(workers),1)
        a.force_shutdown_child_processes.assert_not_called()
        a.root.destroy.assert_not_called()
        workers[0]()
        callbacks.pop(0)()
        self.complete(a)
    def test_thread_start_and_logger_failure_keeps_sync_fallback(self):
        a=owner(gui=True);a.log_exception.side_effect=OSError('logger')
        thread=Mock();thread.start.side_effect=OSError('start')
        with patch.object(life.threading,'Thread',return_value=thread):
            self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_finish_log_failure_cannot_change_completed_exit(self):
        a=owner()
        def log(event,*args,**kwargs):
            if event=='exit_app_finish':raise OSError('finish log')
        a.diagnostic_log.side_effect=log
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_control_normal_idle_shutdown(self):
        a=owner()
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
        a.cleanup_stale_ffmpeg_processes_from_previous_runs.assert_called_once()
        self.assertEqual(self.invoke(a),'break')
        self.complete(a)
    def test_control_recording_deferred_until_save(self):
        a=owner();a.is_recording=True
        self.assertEqual(self.invoke(a),'break')
        self.assertTrue(a._exit_after_finalize)
        a.stop_recording.assert_called_once()
        a.root.destroy.assert_not_called()
    def test_control_gui_cleanup_precedes_ui_destroy(self):
        a=owner(gui=True);workers=[];callbacks=[]
        a.root.after.side_effect=lambda delay,cb:callbacks.append(cb)
        with patch.object(life.threading,'Thread',side_effect=lambda *args,target,**kw:SimpleNamespace(start=lambda:workers.append(target))):
            self.assertEqual(self.invoke(a),'break')
        self.assertEqual(len(workers),1)
        a.force_shutdown_child_processes.assert_not_called()
        a.root.destroy.assert_not_called()
        callbacks.pop(0)()
        a.root.destroy.assert_not_called()
        workers[0]()
        callbacks.pop(0)()
        self.complete(a)


class DeferredRecording(unittest.TestCase):
    invoke=ShutdownCleanup.invoke
    def test_reentrant_recording_diagnostic_does_not_duplicate_stop(self):
        a=owner();a.is_recording=True
        nested=[]
        def log(event,*args,**kwargs):
            if event=='exit_deferred_until_recording_saved' and not nested:
                nested.append(True)
                a.exit_app()
        a.diagnostic_log.side_effect=log
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_called_once()
        a.root.destroy.assert_not_called()

    def test_reentrant_recording_status_does_not_duplicate_stop(self):
        a=owner();a.is_recording=True
        nested=[]
        def status(*args):
            if not nested:
                nested.append(True)
                a.exit_app()
        a.status_var.set.side_effect=status
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_called_once()
        a.root.destroy.assert_not_called()

    def test_finalizing_during_recording_feedback_cannot_repeat_stop(self):
        a=owner();a.is_recording=True
        def status(*args):
            a.is_finalizing=True
        a.status_var.set.side_effect=status
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_not_called()
        self.assertTrue(a._exit_after_finalize)
        a.root.destroy.assert_not_called()

    def test_control_failed_recording_stop_is_retryable_without_forced_exit(self):
        a=owner();a.is_recording=True
        a.stop_recording.side_effect=OSError('stop')
        self.assertEqual(self.invoke(a),'escaped exception')
        self.assertTrue(a._exit_after_finalize)
        a.force_shutdown_child_processes.assert_not_called()
        a.root.destroy.assert_not_called()
        a.stop_recording.side_effect=None
        self.assertEqual(self.invoke(a),'break')
        self.assertEqual(a.stop_recording.call_count,2)
        a.root.destroy.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
