"""Synthetic GUI-poll ownership RED. No physical input or capture."""
import unittest
from unittest.mock import Mock
from verify_dispatch_v68 import owner

class Scheduler:
    def __init__(self):
        self.jobs={}
        self.serial=0
        self.fail=0
        self.calls=0
    def after(self,delay,callback,*args):
        self.calls+=1
        if self.fail:
            self.fail-=1
            raise RuntimeError("injected transient after failure")
        self.serial+=1
        token=str(self.serial)
        self.jobs[token]=lambda: callback(*args)
        return token
    def after_cancel(self,token):
        self.jobs.pop(token,None)
    def fire(self,token):
        cb=self.jobs.pop(token)
        cb()
        return cb

class GuiPoll(unittest.TestCase):
    def make(self):
        a=owner()
        a.root=Scheduler()
        a.hotkey_poll_job=None
        return a
    def test_consumed_callback_cannot_schedule_second_poller(self):
        a=self.make()
        a.process_hotkey_actions()
        old=a.root.fire(a.hotkey_poll_job)
        current=a.hotkey_poll_job
        old()
        self.assertEqual(list(a.root.jobs),[current])
    def test_manual_pump_does_not_leave_old_owned_timer(self):
        a=self.make()
        a.process_hotkey_actions()
        a.process_hotkey_actions()
        self.assertEqual(list(a.root.jobs),[a.hotkey_poll_job])
    def test_reentrant_pump_cannot_deliver_inside_active_handler(self):
        a=self.make()
        calls=[]
        def record():
            calls.append('record-enter')
            a.process_hotkey_actions()
            calls.append('record-exit')
        a.handle_record_hotkey.side_effect=record
        a.handle_pause_hotkey.side_effect=lambda:calls.append('pause')
        a.hotkey_action_queue.put('record')
        a.hotkey_action_queue.put('pause')
        a.process_hotkey_actions()
        self.assertEqual(calls,['record-enter','record-exit','pause'])
        self.assertEqual(list(a.root.jobs),[a.hotkey_poll_job])
    def test_transient_schedule_failure_preserves_poller(self):
        a=self.make()
        a.root.fail=1
        escaped=False
        try:
            a.process_hotkey_actions()
        except RuntimeError:
            escaped=True
        self.assertFalse(escaped,'scheduler failure escaped the GUI poll')
        self.assertEqual(list(a.root.jobs),[a.hotkey_poll_job])
        self.assertLessEqual(a.root.calls,2)
    def test_permanent_schedule_failure_is_bounded_and_reported(self):
        a=self.make()
        a.root.fail=99
        escaped=False
        try:
            a.process_hotkey_actions()
        except RuntimeError:
            escaped=True
        self.assertFalse(escaped)
        self.assertLessEqual(a.root.calls,2)
        self.assertIsNone(a.hotkey_poll_job)
        a.log_exception.assert_called()
    def test_normal_callback_delivery_control(self):
        a=self.make()
        a.process_hotkey_actions()
        a.hotkey_action_queue.put('record')
        a.root.fire(a.hotkey_poll_job)
        a.handle_record_hotkey.assert_called_once()
        self.assertEqual(list(a.root.jobs),[a.hotkey_poll_job])
    def test_shutdown_callback_control(self):
        a=self.make()
        a.process_hotkey_actions()
        a.hotkey_action_queue.put('record')
        a.running=False
        a._exiting=True
        a.root.fire(a.hotkey_poll_job)
        a.handle_record_hotkey.assert_not_called()
        self.assertEqual(a.root.jobs,{})


class AdditionalPoll(unittest.TestCase):
    make=GuiPoll.make
    def test_failed_cancel_leaves_stale_callback_inert(self):
        a=self.make()
        a.process_hotkey_actions()
        old=a.hotkey_poll_job
        a.root.after_cancel=Mock(side_effect=RuntimeError("cancel"))
        a.process_hotkey_actions()
        current=a.hotkey_poll_job
        a.hotkey_action_queue.put('record')
        a.root.fire(old)
        a.handle_record_hotkey.assert_not_called()
        self.assertEqual(list(a.root.jobs),[current])
        self.assertEqual(a.hotkey_poll_job,current)
        a.root.fire(current)
        a.handle_record_hotkey.assert_called_once()

    def test_schedule_raises_after_registering_callback(self):
        a=self.make()
        after=a.root.after
        def fail_once(delay,callback,*args):
            handle=after(delay,callback,*args)
            if a.root.calls==1:
                raise RuntimeError("registered before error")
            return handle
        a.root.after=fail_once
        try:a.process_hotkey_actions()
        except RuntimeError:pass
        self.assertIsNotNone(a.hotkey_poll_job)
        current=a.hotkey_poll_job
        a.hotkey_action_queue.put('record')
        a.root.fire('1')
        a.handle_record_hotkey.assert_not_called()
        self.assertEqual(a.hotkey_poll_job,current)
        a.root.fire(current)
        a.handle_record_hotkey.assert_called_once()

    def test_manual_pump_cancel_reentry_does_not_dispatch_nested(self):
        a=self.make()
        a.process_hotkey_actions()
        old=a.hotkey_poll_job
        calls=[]
        cancel=a.root.after_cancel
        def cancel_with_callback(handle):
            calls.append('cancel-enter')
            a.root.jobs[handle]()
            calls.append('cancel-exit')
            cancel(handle)
        a.root.after_cancel=cancel_with_callback
        a.handle_record_hotkey.side_effect=lambda:calls.append('record')
        a.hotkey_action_queue.put('record')
        a.process_hotkey_actions()
        self.assertEqual(calls,['cancel-enter','cancel-exit','record'])
        self.assertNotIn(old,a.root.jobs)
        self.assertEqual(list(a.root.jobs),[a.hotkey_poll_job])

    def test_shutdown_inside_after_cancels_returned_handle(self):
        a=self.make()
        after=a.root.after
        def after_and_exit(*args):
            handle=after(*args)
            a.running=False
            a._exiting=True
            return handle
        a.root.after=after_and_exit
        a.process_hotkey_actions()
        self.assertIsNone(a.hotkey_poll_job)
        self.assertEqual(a.root.jobs,{})

    def test_exit_during_fallback_skips_pending_refresh(self):
        a=self.make()
        a.device_probe_pending=True
        a.start_pending_device_refresh=Mock()
        def stop():
            a.running=False
            a._exiting=True
        a._deliver_screenshot_fallback=stop
        a.process_hotkey_actions()
        a.start_pending_device_refresh.assert_not_called()
        self.assertEqual(a.root.jobs,{})

    def test_retry_stops_if_diagnostic_triggers_shutdown(self):
        a=self.make()
        a.root.fail=1
        def stop(*args):
            a.running=False
            a._exiting=True
        a.log_exception.side_effect=stop
        try:a.process_hotkey_actions()
        except RuntimeError:pass
        a.log_exception.assert_called_once()
        self.assertEqual(a.root.calls,1)
        self.assertEqual(a.root.jobs,{})

    def test_manual_recovery_after_permanent_failure_and_logger_failure(self):
        a=self.make()
        a.root.fail=99
        a.log_exception.side_effect=OSError("logger")
        escaped=False
        try:a.process_hotkey_actions()
        except RuntimeError:escaped=True
        self.assertFalse(escaped)
        self.assertIsNone(a.hotkey_poll_job)
        self.assertLessEqual(a.root.calls,2)
        a.root.fail=0
        a.hotkey_action_queue.put('pause')
        a.process_hotkey_actions()
        a.handle_pause_hotkey.assert_called_once()
        self.assertEqual(list(a.root.jobs),[a.hotkey_poll_job])

    def test_control_queue_error_does_not_prevent_reschedule(self):
        a=self.make()
        original=a.hotkey_action_queue.get_nowait
        a.hotkey_action_queue.get_nowait=Mock(side_effect=OSError("queue"))
        a.process_hotkey_actions()
        a.log_exception.assert_called_once()
        a.hotkey_action_queue.get_nowait=original
        a.hotkey_action_queue.put('record')
        a.root.fire(a.hotkey_poll_job)
        a.handle_record_hotkey.assert_called_once()

if __name__=='__main__':
    unittest.main(verbosity=2)
