"""v87 candidate RED. Synthetic keyboard, scheduler and hotkey actions only."""
import queue
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from screen_recorder.mixins import screenshots_hotkeys as hk
from screen_recorder import gui_dispatch

class Owner(hk.ScreenshotsHotkeysMixin): pass

class HotkeyDeliveryRepros(unittest.TestCase):
    def setUp(self):
        a=self.a=Owner()
        a.running=True; a._exiting=False; a.initializing=False
        a.is_recording=False; a.is_starting=False; a.is_finalizing=False
        a.last_record_toggle_hotkey_time=0; a.last_pause_hotkey_time=0
        a.hotkey_registration_generation=3; a._hotkey_registrations_enabled=True
        a.hotkey_handle=None; a.pause_hotkey_handle=None
        a.screenshot_hotkey_handle=None; a.screenshot_hotkey_backup_handle=None
        a.screenshot_hotkey_backend=None; a.native_screenshot_hotkey_thread=None
        a.screenshot_hotkey_capture_lock=threading.Lock()
        a.screenshot_hotkey_callback_lock=threading.Lock()
        a.screenshot_hotkey_capture_hook=None; a.screenshot_hotkey_capture_active=False
        a.screenshot_hotkey_capture_pressed=[]; a.screenshot_hotkey_capture_result_sent=False
        a.hotkey_action_queue=queue.Queue(); a.hotkey_job=None
        a.status_var=Mock(); a.screenshot_status_var=Mock(); a.screenshot_hotkey_display_var=Mock()
        a.hotkey_var=Mock(get=Mock(return_value='f9'))
        a.pause_hotkey_var=Mock(get=Mock(return_value='f10'))
        a.screenshot_hotkey_var=Mock(get=Mock(return_value='f11'))
        a.root=Mock(); a.log_exception=Mock(); a.diagnostic_log=Mock()
        a.start_recording=Mock(); a.stop_recording=Mock(); a.toggle_pause=Mock()
        a.schedule_save_settings=Mock()
        a.started_from_windows_startup=True; a.hotkey_recovery_jobs=[]
        self.k=Mock()
        self.k.normalize_name.side_effect=lambda n:n
        self.k.add_hotkey.side_effect=lambda *a,**kw:object()
        self.k.get_hotkey_name.side_effect=lambda names:'+'.join(names)
        for key,value in [('HOTKEY_AVAILABLE',True),('keyboard',self.k)]:
            p=patch.object(hk,key,value);p.start();self.addCleanup(p.stop)

    def test_record_start_survives_status_failure(self):
        a=self.a; a.status_var.set.side_effect=OSError('status')
        with patch.object(hk.time,'monotonic',return_value=10):
            try:a.handle_record_hotkey()
            except OSError:pass
        a.start_recording.assert_called_once()

    def test_record_stop_survives_status_failure(self):
        a=self.a; a.is_recording=True; a.status_var.set.side_effect=OSError('status')
        with patch.object(hk.time,'monotonic',return_value=10):
            try:a.handle_record_hotkey()
            except OSError:pass
        a.stop_recording.assert_called_once()

    def test_pause_survives_status_failure(self):
        a=self.a; a.is_recording=True; a.status_var.set.side_effect=OSError('status')
        with patch.object(hk.time,'monotonic',return_value=10):
            try:a.handle_pause_hotkey()
            except OSError:pass
        a.toggle_pause.assert_called_once()

    def test_record_start_not_after_reentrant_shutdown(self):
        a=self.a
        a.status_var.set.side_effect=lambda *args:setattr(a,'_exiting',True)
        with patch.object(hk.time,'monotonic',return_value=10):a.handle_record_hotkey()
        a.start_recording.assert_not_called()

    def test_pause_not_after_reentrant_shutdown(self):
        a=self.a;a.is_recording=True
        a.status_var.set.side_effect=lambda *args:setattr(a,'_exiting',True)
        with patch.object(hk.time,'monotonic',return_value=10):a.handle_pause_hotkey()
        a.toggle_pause.assert_not_called()

    def test_failed_enqueue_does_not_consume_backend_dedupe(self):
        a=self.a; original=a.hotkey_action_queue.put_nowait
        a.hotkey_action_queue.put_nowait=Mock(side_effect=OSError('queue'))
        with patch.object(hk.time,'perf_counter',return_value=10):
            self.assertFalse(a._enqueue_screenshot_hotkey_from_backend('native',generation=3))
            a.hotkey_action_queue.put_nowait=original
            self.assertTrue(a._enqueue_screenshot_hotkey_from_backend('backup',generation=3))
        self.assertEqual(a.hotkey_action_queue.qsize(),1)

    def test_duplicate_diagnostic_failure_returns_false(self):
        a=self.a
        with patch.object(hk.time,'perf_counter',return_value=10):
            self.assertTrue(a._enqueue_screenshot_hotkey_from_backend('native',generation=3))
            a.diagnostic_log.side_effect=OSError('log')
            result='exception'
            try:result=a._enqueue_screenshot_hotkey_from_backend('backup',generation=3)
            except OSError:pass
            self.assertIs(result,False)
        self.assertEqual(a.hotkey_action_queue.qsize(),1)

    def test_capture_display_failure_does_not_strand_active(self):
        a=self.a;a.screenshot_hotkey_display_var.set.side_effect=OSError('display')
        try:a.begin_screenshot_hotkey_capture()
        except OSError:pass
        self.k.hook.assert_called_once()
        self.assertIsNotNone(a.screenshot_hotkey_capture_hook)
        self.assertTrue(a.screenshot_hotkey_capture_active)

    def test_capture_wait_status_failure_keeps_successful_hook(self):
        a=self.a;a.screenshot_status_var.set.side_effect=OSError('status')
        try:a.begin_screenshot_hotkey_capture()
        except OSError:pass
        self.assertTrue(a.screenshot_hotkey_capture_active)
        self.assertIsNotNone(a.screenshot_hotkey_capture_hook)
        self.k.unhook.assert_not_called()

    def test_capture_failed_result_enqueue_allows_retry(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        cb=self.k.hook.call_args.args[0]
        put=a.hotkey_action_queue.put_nowait
        a.hotkey_action_queue.put_nowait=Mock(side_effect=OSError('queue'))
        cb(SimpleNamespace(name='f8',event_type='down'))
        self.assertFalse(a.screenshot_hotkey_capture_result_sent)
        a.hotkey_action_queue.put_nowait=put
        cb(SimpleNamespace(name='f7',event_type='down'))
        self.assertEqual(a.hotkey_action_queue.get_nowait()[1],'f7')

    def test_successful_registration_independent_of_status_failure(self):
        a=self.a;a.screenshot_status_var.set.side_effect=OSError('status')
        result='exception'
        try:result=a.register_hotkey()
        except OSError:pass
        self.assertIs(result,True)
        self.assertEqual(self.k.add_hotkey.call_count,3)
        self.assertIsNotNone(a.screenshot_hotkey_handle)

    def test_conflict_status_failure_does_not_skip_other_registration(self):
        a=self.a;a.pause_hotkey_var.get.return_value='f9'
        a.status_var.set.side_effect=OSError('status')
        try:a.register_hotkey()
        except OSError:pass
        self.assertIsNotNone(a.hotkey_handle)
        self.assertIsNotNone(a.screenshot_hotkey_handle)
        self.assertEqual(self.k.add_hotkey.call_count,2)

    def test_startup_cancelled_callback_is_stale(self):
        a=self.a;a.register_hotkey=Mock()
        a.schedule_startup_hotkey_recovery()
        callbacks=[c.args[1] for c in a.root.after.call_args_list]
        a._cancel_hotkey_recovery_jobs()
        callbacks[0]()
        a.register_hotkey.assert_not_called()

    def test_startup_callback_consumed_once(self):
        a=self.a;a.register_hotkey=Mock()
        a.schedule_startup_hotkey_recovery()
        callback=a.root.after.call_args_list[0].args[1]
        callback();callback()
        a.register_hotkey.assert_called_once()

    def test_startup_failed_first_schedule_does_not_skip_later(self):
        a=self.a;a.root.after.side_effect=[OSError('after'),'job2','job3','health']
        try:a.schedule_startup_hotkey_recovery()
        except OSError:pass
        self.assertEqual(a.root.after.call_count,4)
        self.assertEqual(a.hotkey_recovery_jobs,['job2','job3','health'])

    def test_control_successful_backend_dedupe(self):
        a=self.a
        with patch.object(hk.time,'perf_counter',return_value=10):
            self.assertTrue(a._enqueue_screenshot_hotkey_from_backend('native',generation=3))
            self.assertFalse(a._enqueue_screenshot_hotkey_from_backend('backup',generation=3))
        self.assertEqual(a.hotkey_action_queue.qsize(),1)


class AdditionalHotkeyRepros(unittest.TestCase):
    setUp=HotkeyDeliveryRepros.setUp

    def test_native_thread_constructor_failure_is_retryable(self):
        a=self.a
        a._stop_native_screenshot_hotkey=Mock(return_value=True)
        result=None
        with patch.object(hk.threading,'Thread',side_effect=OSError('constructor')):
            try:result=a._start_native_screenshot_hotkey('print screen','test',3)
            except OSError:pass
        self.assertIsNotNone(result)
        self.assertFalse(result[0])
        self.assertIsNone(a.native_screenshot_hotkey_thread)

    def test_capture_finish_display_failure_does_not_skip_registration_save(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        a.screenshot_hotkey_display_var.set.side_effect=OSError('display')
        a.register_hotkey=Mock(return_value=True)
        try:a._finish_screenshot_hotkey_capture('f8',generation=a._hotkey_capture_generation)
        except OSError:pass
        self.k.unhook.assert_called_once()
        a.register_hotkey.assert_called_once()
        a.schedule_save_settings.assert_called_once()
        a.screenshot_hotkey_var.set.assert_called_once_with('f8')

    def test_unhook_error_preserves_handle_when_status_fails(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        handle=a.screenshot_hotkey_capture_hook
        self.k.unhook.side_effect=OSError('unhook')
        a.screenshot_status_var.set.side_effect=OSError('status')
        result=None
        try:result=a._close_screenshot_hotkey_capture()
        except OSError:pass
        self.assertIs(result,False)
        self.assertIs(a.screenshot_hotkey_capture_hook,handle)
        self.assertFalse(a.screenshot_hotkey_capture_active)

    def test_capture_cancel_feedback_read_failure_does_not_skip_release(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        a.screenshot_hotkey_var.get.side_effect=OSError('var')
        a.register_hotkey=Mock(return_value=True)
        try:a.cancel_screenshot_hotkey_capture()
        except OSError:pass
        self.k.unhook.assert_called_once()
        self.assertFalse(a.screenshot_hotkey_capture_active)
        a.register_hotkey.assert_called_once()

    def test_hotkey_registration_input_failure_preserves_existing_registration(self):
        a=self.a;handle=object();a.hotkey_handle=handle
        a.hotkey_var.get.side_effect=OSError('var')
        result=None
        try:result=a.register_hotkey()
        except OSError:pass
        self.assertIs(result,False)
        self.assertEqual(a.hotkey_registration_generation,3)
        self.assertIs(a.hotkey_handle,handle)
        self.k.remove_hotkey.assert_not_called()
        self.assertTrue(a._hotkey_registrations_enabled)

    def test_capture_validation_failure_restores_hotkeys(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        a.hotkey_validation_error=Mock(side_effect=OSError('validation'))
        a.register_hotkey=Mock(return_value=True)
        try:a._finish_screenshot_hotkey_capture('f8',generation=a._hotkey_capture_generation)
        except OSError:pass
        self.k.unhook.assert_called_once()
        a.register_hotkey.assert_called_once()
        a.schedule_save_settings.assert_not_called()

    def test_capture_queued_completion_after_exit_cannot_change_setting(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        a._exiting=True;a.running=False
        a._finish_screenshot_hotkey_capture('f8',generation=a._hotkey_capture_generation)
        a.screenshot_hotkey_var.set.assert_not_called()
        a.schedule_save_settings.assert_not_called()

    def test_capture_old_generation_failure_cannot_reset_new_capture(self):
        a=self.a;a.begin_screenshot_hotkey_capture()
        cb=self.k.hook.call_args.args[0]
        def fail(*args,**kwargs):
            a._close_screenshot_hotkey_capture(restore_hotkeys=False)
            a.begin_screenshot_hotkey_capture()
            a.screenshot_hotkey_capture_result_sent=True
            return False
        a.enqueue_hotkey_action=Mock(side_effect=fail)
        cb(SimpleNamespace(name='f8',event_type='down'))
        self.assertTrue(a.screenshot_hotkey_capture_result_sent)

    def test_control_startup_four_independent_jobs(self):
        a=self.a
        a.root.after.side_effect=['a','b','c','d']
        a.schedule_startup_hotkey_recovery()
        self.assertEqual(a.hotkey_recovery_jobs,['a','b','c','d'])
        self.assertEqual([x.args[0] for x in a.root.after.call_args_list],[3000,10000,30000,32000])

    def test_control_hotkey_conflict_keeps_nonconflicting_registration(self):
        a=self.a;a.pause_hotkey_var.get.return_value='f9'
        self.assertFalse(a.register_hotkey())
        self.assertIsNotNone(a.hotkey_handle)
        self.assertIsNotNone(a.screenshot_hotkey_handle)
        self.assertIsNone(a.pause_hotkey_handle)

if __name__=='__main__':unittest.main(verbosity=2)
