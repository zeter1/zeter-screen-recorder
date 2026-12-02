"""Shutdown completion scheduling RED, all cleanup and Tk effects synthetic."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from verify_shutdown_cleanup_v89 import owner
from verify_gui_poll_v88 import Scheduler
from screen_recorder.mixins import lifecycle as life

class ShutdownPoll(unittest.TestCase):
    def make(self):
        a=owner(gui=True)
        a.root=Scheduler()
        a.root.destroy=Mock()
        return a

    def begin(self,a):
        workers=[]
        with patch.object(life.threading,'Thread',side_effect=lambda *args,target,**kw:SimpleNamespace(start=lambda:workers.append(target))):
            result=self.invoke(a)
        self.assertEqual(len(workers),1)
        return result,workers[0]

    def invoke(self,a):
        try:return a.exit_app()
        except (OSError,RuntimeError):return 'escaped exception'

    def only_job(self,a):
        self.assertEqual(len(a.root.jobs),1)
        return next(iter(a.root.jobs))

    def test_consumed_callback_does_not_duplicate_completion_timer(self):
        a=self.make();result,worker=self.begin(a)
        self.assertEqual(result,'break')
        old=a.root.fire(self.only_job(a))
        current=self.only_job(a)
        old()
        self.assertEqual(list(a.root.jobs),[current])
        a.root.destroy.assert_not_called()
        worker()
        a.root.fire(current)
        a.root.destroy.assert_called_once()

    def test_duplicate_completion_callback_cannot_destroy_twice(self):
        a=self.make();result,worker=self.begin(a)
        self.assertEqual(result,'break')
        worker()
        old=a.root.fire(self.only_job(a))
        old()
        a.root.destroy.assert_called_once()
        a.force_shutdown_child_processes.assert_called_once()

    def test_transient_initial_after_failure_retries_without_sync_cleanup(self):
        a=self.make();a.root.fail=1
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        self.assertLessEqual(a.root.calls,2)
        current=self.only_job(a)
        a.force_shutdown_child_processes.assert_not_called()
        a.root.destroy.assert_not_called()
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

    def test_transient_reschedule_failure_retries(self):
        a=self.make();result,worker=self.begin(a)
        a.root.fail=1
        escaped=False
        try:a.root.fire(self.only_job(a))
        except RuntimeError:escaped=True
        self.assertFalse(escaped)
        current=self.only_job(a)
        a.root.destroy.assert_not_called()
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

    def test_permanent_scheduler_failure_bounded_manual_finish_after_worker(self):
        a=self.make();a.root.fail=99
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        self.assertLessEqual(a.root.calls,2)
        self.assertEqual(a.root.jobs,{})
        a.log_exception.assert_called()
        a.root.destroy.assert_not_called()
        worker()
        self.assertEqual(self.invoke(a),'break')
        a.root.destroy.assert_called_once()
        a.force_shutdown_child_processes.assert_called_once()

    def test_manual_exit_recovers_poll_while_worker_pending(self):
        a=self.make();a.root.fail=99
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        a.root.fail=0
        with patch.object(life.threading,'Thread') as thread:
            self.assertEqual(self.invoke(a),'break')
            thread.assert_not_called()
        current=self.only_job(a)
        a.root.destroy.assert_not_called()
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

    def test_after_registered_before_raise_cannot_own_retry(self):
        a=self.make()
        after=a.root.after
        def fail_once(*args):
            job=after(*args)
            if a.root.calls==1:raise RuntimeError('registered before failure')
            return job
        a.root.after=fail_once
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        self.assertEqual(len(a.root.jobs),2)
        worker()
        a.root.fire('1')
        a.root.destroy.assert_not_called()
        a.root.fire(self.only_job(a))
        a.root.destroy.assert_called_once()

    def test_logger_failure_cannot_prevent_scheduler_retry(self):
        a=self.make();a.root.fail=1
        a.log_exception.side_effect=OSError('logger')
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        current=self.only_job(a)
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

    def test_control_normal_completion_after_worker(self):
        a=self.make();result,worker=self.begin(a)
        self.assertEqual(result,'break')
        a.root.fire(self.only_job(a))
        a.root.destroy.assert_not_called()
        worker();a.root.fire(self.only_job(a))
        a.root.destroy.assert_called_once()
        self.assertEqual(a.root.jobs,{})

    def test_control_repeat_exit_does_not_start_second_worker(self):
        a=self.make();result,worker=self.begin(a)
        self.assertEqual(result,'break')
        current=self.only_job(a)
        with patch.object(life.threading,'Thread') as thread:
            self.assertEqual(self.invoke(a),'break')
            thread.assert_not_called()
        self.assertEqual(list(a.root.jobs),[current])
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

class ShutdownPollEdges(unittest.TestCase):
    make=ShutdownPoll.make
    begin=ShutdownPoll.begin
    invoke=ShutdownPoll.invoke
    only_job=ShutdownPoll.only_job

    def test_worker_completes_during_failed_after(self):
        a=self.make();workers=[]
        def fail(*args):
            a.root.calls+=1
            workers[0]()
            raise RuntimeError('after')
        a.root.after=fail
        with patch.object(life.threading,'Thread',side_effect=lambda *args,target,**kw:SimpleNamespace(start=lambda:workers.append(target))):
            self.assertEqual(self.invoke(a),'break')
        self.assertEqual(a.root.calls,1)
        a.root.destroy.assert_called_once()
        a.force_shutdown_child_processes.assert_called_once()

    def test_diagnostic_reentry_cannot_add_poll_chain(self):
        a=self.make();a.root.fail=1
        a.log_exception.side_effect=lambda *args:self.invoke(a)
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        self.assertEqual(a.root.calls,2)
        worker();a.root.fire(self.only_job(a))
        a.root.destroy.assert_called_once()

    def test_callback_consumed_during_registration_retries_once(self):
        a=self.make()
        after=a.root.after
        def early(*args):
            job=after(*args)
            if a.root.calls==1:a.root.fire(job)
            return job
        a.root.after=early
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        self.assertEqual(a.root.calls,2)
        current=self.only_job(a)
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

    def test_control_reentry_during_destroy_is_inert(self):
        a=self.make()
        a.root.destroy.side_effect=lambda:self.invoke(a)
        result,worker=self.begin(a)
        self.assertEqual(result,'break')
        worker();a.root.fire(self.only_job(a))
        a.root.destroy.assert_called_once()
        a.force_shutdown_child_processes.assert_called_once()

    def test_control_non_gui_reentry_does_not_touch_tk(self):
        import threading
        a=self.make();result,worker=self.begin(a)
        self.assertEqual(result,'break')
        current=self.only_job(a)
        actual_ident=threading.get_ident()
        with patch.object(life.threading,'get_ident',return_value=actual_ident+1):
            self.assertEqual(self.invoke(a),'break')
        self.assertEqual(a.root.calls,1)
        self.assertEqual(list(a.root.jobs),[current])
        worker();a.root.fire(current)
        a.root.destroy.assert_called_once()

if __name__=='__main__':unittest.main(verbosity=2)
