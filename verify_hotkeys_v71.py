"""Hotkey ownership and WinAPI fault injection. Never install real hooks."""
import queue
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from screen_recorder.mixins import screenshots_hotkeys as hk
from screen_recorder import gui_dispatch

class Owner(hk.ScreenshotsHotkeysMixin): pass

class Hotkeys(unittest.TestCase):
    def setUp(self):
        self.x=Owner();x=self.x
        x.initializing=False;x.running=True;x._exiting=False
        x.hotkey_registration_generation=4
        x.hotkey_handle=None;x.pause_hotkey_handle=None
        x.screenshot_hotkey_handle=None;x.screenshot_hotkey_backup_handle=None
        x.screenshot_hotkey_backend=None
        x.screenshot_hotkey_capture_lock=threading.Lock()
        x.screenshot_hotkey_capture_hook=None
        x.screenshot_hotkey_capture_active=False
        x.screenshot_hotkey_capture_pressed=[]
        x.screenshot_hotkey_capture_result_sent=False
        x.native_screenshot_hotkey_thread=None
        x.hotkey_var=Mock(get=Mock(return_value="f9"))
        x.pause_hotkey_var=Mock(get=Mock(return_value="f10"))
        x.screenshot_hotkey_var=Mock(get=Mock(return_value="print screen"))
        x.status_var=Mock();x.screenshot_status_var=Mock();x.screenshot_hotkey_display_var=Mock()
        x.log_exception=Mock();x.diagnostic_log=Mock();x.root=Mock()
        x.hotkey_action_queue=queue.Queue();x.handle_record_hotkey=Mock()
        self.k=Mock();self.k.normalize_name.side_effect=lambda n:n
        self.k.add_hotkey.side_effect=lambda *a,**kw:object()
        self.k.get_hotkey_name.side_effect=lambda names:"+".join(names)
        for key,value in [("HOTKEY_AVAILABLE",True),("keyboard",self.k)]:
            p=patch.object(hk,key,value);p.start();self.addCleanup(p.stop)

    def test_release_logger_failure_does_not_skip_other_handles(self):
        x=self.x;x.hotkey_handle=object();x.pause_hotkey_handle=object()
        old=x.hotkey_handle
        def remove(handle):
            if handle is old:raise OSError("release")
        self.k.remove_hotkey.side_effect=remove;x.log_exception.side_effect=OSError("log")
        x._stop_native_screenshot_hotkey=Mock(return_value=True)
        self.assertFalse(x._remove_registered_hotkeys())
        self.assertIs(x.hotkey_handle,old)
        self.assertIsNone(x.pause_hotkey_handle)
        x._stop_native_screenshot_hotkey.assert_called_once()

    def test_successful_backup_retained_if_diagnostics_fail(self):
        x=self.x;x._start_native_screenshot_hotkey=Mock(return_value=(True,{}))
        x._is_native_screenshot_hotkey_healthy=Mock(return_value=True)
        def diagnostic(event,*a,**kw):
            if event=="screenshot_hotkey_backup_ready":raise OSError("log")
        x.diagnostic_log.side_effect=diagnostic
        self.assertTrue(x.register_hotkey())
        self.assertIsNotNone(x.screenshot_hotkey_backup_handle)
        backup=x.screenshot_hotkey_backup_handle
        self.assertTrue(x._remove_registered_hotkeys())
        self.k.remove_hotkey.assert_any_call(backup)

    def test_registration_log_failure_does_not_prevent_registration(self):
        x=self.x;x.screenshot_hotkey_var.get.return_value="f11"
        x.diagnostic_log.side_effect=OSError("log");x.log_exception.side_effect=OSError("log")
        self.assertTrue(x.register_hotkey())
        self.assertEqual(self.k.add_hotkey.call_count,3)

    def test_native_stop_clears_dead_thread_even_if_log_fails(self):
        x=self.x;thread=Mock();thread.is_alive.return_value=False
        x.native_screenshot_hotkey_thread=thread
        x.diagnostic_log.side_effect=OSError("log")
        self.assertTrue(x._stop_native_screenshot_hotkey())
        self.assertIsNone(x.native_screenshot_hotkey_thread)

    def test_native_lingering_thread_prevents_fallback(self):
        x=self.x
        def start(*args):
            x.native_screenshot_hotkey_thread=Mock(is_alive=Mock(return_value=True))
            return False,{"reason":"registration_timeout"}
        x._start_native_screenshot_hotkey=start
        self.assertFalse(x.register_hotkey())
        self.assertEqual(self.k.add_hotkey.call_count,2)
        self.assertIsNone(x.screenshot_hotkey_handle)

    def test_removed_registration_cannot_deliver_queued_callback(self):
        x=self.x
        x.enqueue_hotkey_action("record",generation=4)
        self.assertTrue(x._remove_registered_hotkeys())
        self.assertFalse(x.enqueue_hotkey_action("record",generation=4))
        gui_dispatch.drain(x)
        x.handle_record_hotkey.assert_not_called()

    def test_shutdown_disallows_new_registration(self):
        x=self.x;x._exiting=True
        self.assertFalse(x.register_hotkey())
        self.k.add_hotkey.assert_not_called()

    def test_stale_capture_callback_cannot_complete_new_capture(self):
        x=self.x
        x.begin_screenshot_hotkey_capture()
        old=self.k.hook.call_args.args[0]
        self.assertTrue(x._close_screenshot_hotkey_capture(restore_hotkeys=False))
        x.begin_screenshot_hotkey_capture()
        new=self.k.hook.call_args.args[0]
        old(SimpleNamespace(name="f8",event_type="down"))
        self.assertTrue(x.hotkey_action_queue.empty())
        new(SimpleNamespace(name="f7",event_type="down"))
        self.assertEqual(x.hotkey_action_queue.get_nowait()[1],"f7")

    def test_stale_capture_result_cannot_complete_new_capture(self):
        x=self.x
        x.begin_screenshot_hotkey_capture()
        self.k.hook.call_args.args[0](SimpleNamespace(name="f8",event_type="down"))
        self.assertTrue(x._close_screenshot_hotkey_capture(restore_hotkeys=False))
        x.begin_screenshot_hotkey_capture()
        gui_dispatch.drain(x)
        self.assertTrue(x.screenshot_hotkey_capture_active)
        x.screenshot_hotkey_var.set.assert_not_called()

    def test_capture_shutdown_disallows_hook(self):
        self.x._exiting=True
        self.x.begin_screenshot_hotkey_capture()
        self.k.hook.assert_not_called()

    def test_native_worker_logging_failure_does_not_stop_message_loop(self):
        x=self.x;ready=threading.Event();stop=threading.Event();result={}
        user=Mock();kernel=Mock();kernel.GetCurrentThreadId.return_value=1234
        user.RegisterHotKey.return_value=1;user.UnregisterHotKey.return_value=1
        def get_message(ptr,*args):
            ptr._obj.message=0x0312;ptr._obj.wParam=0x5343
            return 1
        user.GetMessageW.side_effect=[None,0]
        user.GetMessageW.side_effect=lambda *a: (get_message(*a) if user.GetMessageW.call_count==1 else 0)
        x.diagnostic_log.side_effect=OSError("log")
        x.log_exception.side_effect=OSError("log")
        x._enqueue_screenshot_hotkey_from_backend=Mock()
        with patch.object(hk.ctypes,"WinDLL",side_effect=lambda name,**kw:user if name=="user32" else kernel):
            x._native_screenshot_hotkey_worker({"modifiers":0,"virtual_key":44,"normalized_hotkey":"print screen"},ready,stop,result,"test",4)
        self.assertTrue(ready.is_set())
        self.assertTrue(result["registered"])
        user.RegisterHotKey.assert_called_once()
        user.UnregisterHotKey.assert_called_once()
        x._enqueue_screenshot_hotkey_from_backend.assert_called_once_with("windows_register_hotkey",generation=4)
        self.assertFalse(x.native_screenshot_hotkey_registered)

    def test_native_worker_cancelled_before_register(self):
        x=self.x;ready=threading.Event();stop=threading.Event();stop.set();result={}
        user=Mock();kernel=Mock();kernel.GetCurrentThreadId.return_value=1234
        with patch.object(hk.ctypes,"WinDLL",side_effect=lambda name,**kw:user if name=="user32" else kernel):
            x._native_screenshot_hotkey_worker({"modifiers":0,"virtual_key":44,"normalized_hotkey":"print screen"},ready,stop,result,"test",4)
        self.assertTrue(ready.is_set());self.assertFalse(result["registered"])
        user.RegisterHotKey.assert_not_called();user.GetMessageW.assert_not_called()
        user.UnregisterHotKey.assert_not_called()

    def test_native_thread_start_failure_keeps_state_retryable(self):
        x=self.x;thread=Mock();thread.start.side_effect=RuntimeError("thread unavailable")
        x.log_exception.side_effect=OSError("log")
        with patch.object(hk.threading,"Thread",return_value=thread):
            success,result=x._start_native_screenshot_hotkey("print screen","test",4)
        self.assertFalse(success);self.assertEqual(result["reason"],"thread_start_failed")
        self.assertIsNone(x.native_screenshot_hotkey_thread)
        self.assertIsNone(x.native_screenshot_hotkey_stop_event)

    def test_native_timeout_never_reports_late_registration_success(self):
        x=self.x;ready=Mock();ready.wait.return_value=False
        stop=Mock();thread=Mock();thread.is_alive.return_value=True
        saved={}
        def make_thread(**kwargs):
            saved["result"]=kwargs["args"][3]
            return thread
        def stop_native(reason):
            if reason=="registration_timeout":
                saved["result"]["registered"]=True
            return reason=="before_register"
        x._stop_native_screenshot_hotkey=Mock(side_effect=stop_native)
        with patch.object(hk.threading,"Event",side_effect=[ready,stop]),patch.object(hk.threading,"Thread",side_effect=make_thread):
            success,result=x._start_native_screenshot_hotkey("print screen","test",4)
        self.assertFalse(success);self.assertFalse(result["registered"])
        self.assertEqual(result["reason"],"registration_timeout")
        self.assertIs(x.native_screenshot_hotkey_thread,thread)

    def test_native_failed_quit_retains_live_thread(self):
        x=self.x;thread=Mock();thread.is_alive.return_value=True
        stop=threading.Event();x.native_screenshot_hotkey_thread=thread
        x.native_screenshot_hotkey_thread_id=1234;x.native_screenshot_hotkey_stop_event=stop
        user=Mock();user.PostThreadMessageW.return_value=0
        with patch.object(hk.ctypes,"WinDLL",return_value=user):
            self.assertFalse(x._stop_native_screenshot_hotkey(join_timeout=0))
        self.assertTrue(stop.is_set())
        self.assertIs(x.native_screenshot_hotkey_thread,thread)
        thread.join.assert_called_once_with(timeout=0)
        thread.is_alive.return_value=False
        with patch.object(hk.ctypes,"WinDLL") as dll:
            self.assertTrue(x._stop_native_screenshot_hotkey(join_timeout=0))
            dll.assert_not_called()
        self.assertIsNone(x.native_screenshot_hotkey_thread)

    def test_retry_registration_releases_owned_handle_and_ignores_old_callback(self):
        x=self.x;x.screenshot_hotkey_var.get.return_value="f11"
        self.assertTrue(x.register_hotkey())
        old_callback=self.k.add_hotkey.call_args_list[0].args[1]
        old_handle=x.hotkey_handle
        self.k.remove_hotkey.side_effect=lambda handle: (_ for _ in ()).throw(OSError("release")) if handle is old_handle else None
        self.assertFalse(x.register_hotkey());self.assertIs(x.hotkey_handle,old_handle)
        old_callback();self.assertTrue(x.hotkey_action_queue.empty())
        self.k.remove_hotkey.side_effect=None
        self.assertTrue(x.register_hotkey())
        new_callback=self.k.add_hotkey.call_args_list[-3].args[1]
        old_callback();new_callback();gui_dispatch.drain(x)
        x.handle_record_hotkey.assert_called_once()

if __name__=="__main__":unittest.main(verbosity=2)
