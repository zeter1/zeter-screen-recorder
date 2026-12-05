"""Synthetic pause-transition exit retry ownership. No physical input or media."""
import unittest
from unittest.mock import Mock
from verify_shutdown_cleanup_v89 import owner
from verify_gui_poll_v88 import Scheduler

class PauseExit(unittest.TestCase):
    def make(self):
        a=owner()
        a.root=Scheduler()
        a.root.destroy=Mock()
        a.is_recording=True
        a.is_pause_transitioning=True
        a._exit_retry_job=None
        return a

    def invoke(self,a):
        try:return a.exit_app()
        except (OSError,RuntimeError):return 'escaped exception'

    def only_job(self,a):
        self.assertEqual(len(a.root.jobs),1)
        return next(iter(a.root.jobs))

    def test_consumed_pause_retry_cannot_create_second_chain(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        old=a.root.fire(self.only_job(a))
        current=self.only_job(a)
        old()
        self.assertEqual(list(a.root.jobs),[current])
        self.assertEqual(a._exit_retry_job,current)
        a.stop_recording.assert_not_called()

    def test_consumed_callback_after_transition_cannot_repeat_stop(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        a.is_pause_transitioning=False
        old=a.root.fire(self.only_job(a))
        old()
        a.stop_recording.assert_called_once()
        self.assertEqual(a.root.jobs,{})
        a.root.destroy.assert_not_called()

    def test_manual_exit_after_transition_retires_old_timer(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        a.is_pause_transitioning=False
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._exit_retry_job)
        self.assertEqual(a.root.jobs,{})

    def test_cancel_failure_cannot_leave_live_retry(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        old=self.only_job(a)
        a.root.after_cancel=Mock(side_effect=RuntimeError('cancel'))
        a.is_pause_transitioning=False
        self.assertEqual(self.invoke(a),'break')
        self.assertIsNone(a._exit_retry_job)
        a.root.fire(old)
        a.stop_recording.assert_called_once()

    def test_transient_after_failure_does_not_escape(self):
        a=self.make();a.root.fail=1
        self.assertEqual(self.invoke(a),'break')
        self.assertEqual(a.root.calls,2)
        self.assertTrue(a._exit_after_finalize)
        a.stop_recording.assert_not_called()
        a.is_pause_transitioning=False
        a.root.fire(self.only_job(a))
        a.stop_recording.assert_called_once()

    def test_permanent_failure_bounded_and_manual_retryable(self):
        a=self.make();a.root.fail=99
        self.assertEqual(self.invoke(a),'break')
        self.assertLessEqual(a.root.calls,2)
        self.assertIsNone(a._exit_retry_job)
        a.log_exception.assert_called()
        a.stop_recording.assert_not_called()
        a.root.fail=0
        self.assertEqual(self.invoke(a),'break')
        a.is_pause_transitioning=False
        a.root.fire(self.only_job(a))
        a.stop_recording.assert_called_once()

    def test_after_registered_before_raise_cannot_own_retry(self):
        a=self.make();after=a.root.after
        def fail_once(*args):
            job=after(*args)
            if a.root.calls==1:raise RuntimeError('registered before failure')
            return job
        a.root.after=fail_once
        self.assertEqual(self.invoke(a),'break')
        self.assertEqual(len(a.root.jobs),2)
        a.is_pause_transitioning=False
        a.root.fire('1')
        a.stop_recording.assert_not_called()
        a.root.fire(self.only_job(a))
        a.stop_recording.assert_called_once()

    def test_transition_completes_in_status_feedback(self):
        a=self.make()
        a.status_var.set.side_effect=lambda *args:setattr(a,'is_pause_transitioning',False)
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_called_once()
        self.assertEqual(a.root.jobs,{})
        a.root.destroy.assert_not_called()

    def test_reentrant_status_cannot_duplicate_poll(self):
        a=self.make();nested=[]
        def status(*args):
            if not nested:
                nested.append(True)
                self.invoke(a)
        a.status_var.set.side_effect=status
        self.assertEqual(self.invoke(a),'break')
        a.status_var.set.assert_called_once()
        self.assertEqual(a.root.calls,1)
        self.only_job(a)

    def test_shutdown_cancel_failure_cannot_deliver_old_retry(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        old=self.only_job(a)
        a.root.after_cancel=Mock(side_effect=RuntimeError('cancel'))
        a.is_pause_transitioning=False
        a.is_recording=False
        self.assertEqual(self.invoke(a),'break')
        self.assertIsNone(a._exit_retry_job)
        a.root.fire(old)
        a.root.destroy.assert_called_once()
        a.force_shutdown_child_processes.assert_called_once()

    def test_control_normal_wait_then_stop(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_not_called()
        a.root.fire(self.only_job(a))
        a.stop_recording.assert_not_called()
        a.is_pause_transitioning=False
        a.root.fire(self.only_job(a))
        a.stop_recording.assert_called_once()
        self.assertTrue(a._exit_after_finalize)
        a.root.destroy.assert_not_called()

    def test_control_repeated_manual_exit_keeps_single_timer(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        current=self.only_job(a)
        self.assertEqual(self.invoke(a),'break')
        self.assertEqual(list(a.root.jobs),[current])
        a.stop_recording.assert_not_called()


class PauseExitEdges(unittest.TestCase):
    make=PauseExit.make
    invoke=PauseExit.invoke
    only_job=PauseExit.only_job

    def test_reentrant_cancel_diagnostic_does_not_repeat_stop(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        old=self.only_job(a)
        a.root.after_cancel=Mock(side_effect=RuntimeError('cancel'))
        a.log_exception.side_effect=lambda *args:self.invoke(a)
        a.is_pause_transitioning=False
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_called_once()
        a.root.fire(old)
        a.stop_recording.assert_called_once()

    def test_transition_ends_during_failed_schedule(self):
        a=self.make()
        def fail(*args):
            a.root.calls+=1
            a.is_pause_transitioning=False
            raise RuntimeError('after')
        a.root.after=fail
        self.assertEqual(self.invoke(a),'break')
        self.assertEqual(a.root.calls,1)
        a.stop_recording.assert_called_once()
        self.assertIsNone(a._exit_retry_job)

    def test_transition_ends_during_successful_schedule(self):
        a=self.make();after=a.root.after
        def finish(*args):
            job=after(*args)
            a.is_pause_transitioning=False
            return job
        a.root.after=finish
        self.assertEqual(self.invoke(a),'break')
        a.stop_recording.assert_called_once()
        self.assertEqual(a.root.jobs,{})
        self.assertIsNone(a._exit_retry_job)

    def test_reentrant_callback_during_after_is_retried_bounded(self):
        a=self.make();after=a.root.after
        def early(*args):
            job=after(*args)
            if a.root.calls==1:a.root.fire(job)
            return job
        a.root.after=early
        self.assertEqual(self.invoke(a),'break')
        self.assertEqual(a.root.calls,2)
        current=self.only_job(a)
        self.assertEqual(a._exit_retry_job,current)
        a.is_pause_transitioning=False
        a.root.fire(current)
        a.stop_recording.assert_called_once()

    def test_control_finalizing_does_not_force_stop(self):
        a=self.make();self.assertEqual(self.invoke(a),'break')
        a.is_pause_transitioning=False;a.is_finalizing=True
        a.root.fire(self.only_job(a))
        self.assertTrue(a._exit_after_finalize)
        a.stop_recording.assert_not_called()
        a.root.destroy.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
