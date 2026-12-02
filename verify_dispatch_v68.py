"""Hotkey dispatch regression tests; no physical keys or capture."""
import queue
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from screen_recorder.mixins import screenshots_hotkeys as hk
from screen_recorder.mixins import file_tools as ft

class Owner(hk.ScreenshotsHotkeysMixin):
    pass

def owner():
    a=Owner()
    a._exiting=False; a.running=True
    a.hotkey_action_queue=queue.Queue()
    a.root=Mock(); a.log_exception=Mock(); a.diagnostic_log=Mock()
    a.handle_record_hotkey=Mock(); a.handle_pause_hotkey=Mock(); a.handle_screenshot_hotkey=Mock()
    a.hotkey_registration_generation=3
    return a

class Dispatch(unittest.TestCase):
    def test_pending_refresh_failure_does_not_stop_poller(self):
        a=owner(); a.device_probe_pending=True; a.start_pending_device_refresh=Mock(side_effect=OSError('injected refresh'))
        a.hotkey_action_queue.put('pause')
        a.process_hotkey_actions()
        a.handle_pause_hotkey.assert_called_once()
        a.root.after.assert_called_once()

    def test_no_delivery_after_shutdown(self):
        a=owner(); a._exiting=True; a.hotkey_action_queue.put('record')
        a.process_hotkey_actions()
        a.handle_record_hotkey.assert_not_called()
        a.root.after.assert_not_called()

    def test_logger_failure_does_not_strand_queued_action(self):
        a=owner(); a.handle_record_hotkey.side_effect=RuntimeError('action')
        a.log_exception.side_effect=OSError('logger')
        a.hotkey_action_queue.put('record'); a.hotkey_action_queue.put('pause')
        a.process_hotkey_actions()
        a.handle_pause_hotkey.assert_called_once()
        a.root.after.assert_called_once()

    def test_logger_failure_does_not_drop_keyboard_callback(self):
        a=owner(); a.diagnostic_log.side_effect=OSError('log'); a.log_exception.side_effect=OSError('log')
        a.enqueue_hotkey_action('record')
        self.assertEqual(a.hotkey_action_queue.get_nowait(),'record')

    def test_stale_registration_callback_ignored(self):
        a=owner(); a.enqueue_hotkey_action('record', generation=3)
        a.hotkey_registration_generation=4
        a.process_hotkey_actions()
        a.handle_record_hotkey.assert_not_called()

    def test_stale_backend_does_not_consume_dedupe_window(self):
        a=owner()
        self.assertFalse(a._enqueue_screenshot_hotkey_from_backend('old',generation=2))
        self.assertTrue(a._enqueue_screenshot_hotkey_from_backend('new',generation=3))
        a.process_hotkey_actions()
        a.handle_screenshot_hotkey.assert_called_once()

    def test_fifo_worker_results_and_bounded_pump(self):
        a=owner(); received=[]
        a.finish_device_refresh=lambda *args:received.append(args)
        a.handle_pause_hotkey.side_effect=lambda:received.append("pause")
        for i in range(99):
            a.hotkey_action_queue.put(("device_probe_finished",i,{"value":i}))
            a.hotkey_action_queue.put("pause")
        a.process_hotkey_actions()
        self.assertEqual(len(received),20)
        self.assertEqual(a.hotkey_action_queue.qsize(),178)
        for _ in range(9): a.process_hotkey_actions()
        self.assertTrue(a.hotkey_action_queue.empty())
        self.assertEqual(received,[x for i in range(99) for x in ((i,{"value":i}),"pause")])

    def test_concurrent_backends_dedupe_once(self):
        a=owner(); a.screenshot_hotkey_callback_lock=threading.Lock()
        barrier=threading.Barrier(12); results=[]; lock=threading.Lock()
        def callback():
            barrier.wait(timeout=3)
            result=a._enqueue_screenshot_hotkey_from_backend("synthetic",generation=3)
            with lock: results.append(result)
        threads=[threading.Thread(target=callback) for _ in range(12)]
        with patch.object(hk.time,"perf_counter",return_value=100.0):
            for thread in threads: thread.start()
            for thread in threads: thread.join(4)
        self.assertTrue(all(not t.is_alive() for t in threads))
        self.assertEqual(results.count(True),1)
        self.assertEqual(len(results),12)
        a.process_hotkey_actions()
        a.handle_screenshot_hotkey.assert_called_once()

    def test_generation_changes_between_enqueue_and_dispatch(self):
        a=owner()
        for generation in range(1,101):
            a.hotkey_registration_generation=generation
            a.enqueue_hotkey_action("record",generation=generation)
        for _ in range(5): a.process_hotkey_actions()
        a.handle_record_hotkey.assert_called_once()
        self.assertTrue(a.hotkey_action_queue.empty())

    def test_real_hotkey_handlers_repeat_transitions(self):
        a=owner(); del a.handle_record_hotkey; del a.handle_pause_hotkey
        a.is_recording=False; a.is_starting=False; a.is_finalizing=False
        a.last_record_toggle_hotkey_time=0; a.last_pause_hotkey_time=0; a.status_var=Mock()
        counts={"start":0,"stop":0,"pause":0}
        def start(): a.is_recording=True; counts["start"]+=1
        def stop(): a.is_recording=False; counts["stop"]+=1
        def pause(): counts["pause"]+=1
        a.start_recording=start; a.stop_recording=stop; a.toggle_pause=pause
        for i in range(100):
            for offset,action in enumerate(("record","pause","pause","record")):
                with patch.object(hk.time,"monotonic",return_value=10+i*8+offset*2):
                    a.enqueue_hotkey_action(action,generation=3)
                    a.process_hotkey_actions()
        self.assertEqual(counts,{"start":100,"stop":100,"pause":200})
        self.assertFalse(a.is_recording)
        self.assertTrue(a.hotkey_action_queue.empty())

    def test_exit_does_not_dispatch_queued_followup(self):
        a=owner(); a.exit_app=lambda:setattr(a,"_exiting",True)
        a.hotkey_action_queue.put("exit_app"); a.hotkey_action_queue.put("record")
        a.process_hotkey_actions()
        a.handle_record_hotkey.assert_not_called()
        a.root.after.assert_not_called()

if __name__=='__main__': unittest.main()
