"""Fault-injection for GUI finalization/exit handoff. No actual media or file deletion."""
import unittest
from unittest.mock import Mock
from pathlib import Path
from verify_gui_poll_v88 import Scheduler
from screen_recorder.mixins.recording_control import RecordingControlMixin

class Owner(RecordingControlMixin):pass

def owner(exit_requested=True):
    a=Owner()
    a.root=Scheduler()
    a.root.after_idle=lambda cb,*args:a.root.after(0,cb,*args)
    a.root.destroy=Mock()
    a.running=True;a._exiting=False
    a._exit_after_finalize=exit_requested
    a.is_recording=True;a.is_paused=False;a.is_finalizing=True;a.is_pause_transitioning=False
    a.recording_session_id='session-fixture'
    a.output_path='synthetic.mp4'
    a.recording_failure_reason=None
    a.current_session_log_dir=None
    a.current_log_path=None
    a.last_video_timing_summary={}
    a.recorded_seconds=5
    a.annotation_overlay=None
    a.draw_enabled_var=Mock(get=Mock(return_value=False))
    a.open_folder_after_stop_var=Mock(get=Mock(return_value=False))
    a.start_button=Mock();a.stop_button=Mock();a.timer_var=Mock();a.status_var=Mock()
    a.maybe_delete_successful_session_logs=Mock(return_value=False)
    for name in ('diagnostic_log','log_exception','stop_keys_overlay','stop_cursor_highlight_overlay',
                 'close_annotation_overlay','set_pause_button','set_settings_window_enabled','set_rec_state',
                 'update_after_recording_buttons','close_recording_problem_log_session','cleanup_temp_dir',
                 'start_post_save_diagnostics','show_recording_result','reveal_in_file_manager',
                 'exit_app','start_audio_meters'):
        setattr(a,name,Mock())
    return a

class FinalizeExit(unittest.TestCase):
    def invoke(self,a,success=True):
        try:a._finish_stop_recording(success,None,None)
        except (OSError,RuntimeError):return 'escaped exception'
        return 'returned'

    def only_job(self,a):
        self.assertEqual(len(a.root.jobs),1)
        return next(iter(a.root.jobs))

    def assert_idle(self,a):
        self.assertFalse(a.is_recording)
        self.assertFalse(a.is_finalizing)
        self.assertFalse(a.is_pause_transitioning)

    def test_initial_diagnostic_failure_cannot_strand_finalizing(self):
        a=owner();a.diagnostic_log.side_effect=OSError('diagnostic')
        self.assertEqual(self.invoke(a),'returned')
        self.assert_idle(a)
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_failed_session_log_cannot_block_exit_handoff(self):
        a=owner()
        a.close_recording_problem_log_session.side_effect=OSError('log close')
        self.assertEqual(self.invoke(a,False),'returned')
        self.assert_idle(a)
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()
        a.start_audio_meters.assert_not_called()

    def test_transient_idle_schedule_failure_is_retried(self):
        a=owner();a.root.fail=1
        self.assertEqual(self.invoke(a),'returned')
        self.assertLessEqual(a.root.calls,2)
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()
        a.start_audio_meters.assert_not_called()

    def test_permanent_idle_failure_preserves_exit_intent(self):
        a=owner();a.root.fail=99
        self.assertEqual(self.invoke(a),'returned')
        self.assertLessEqual(a.root.calls,2)
        self.assertTrue(a._exit_after_finalize)
        self.assertEqual(a.root.jobs,{})
        a.log_exception.assert_called()
        a.exit_app.assert_not_called()
        a.start_audio_meters.assert_not_called()

    def test_logger_failure_does_not_prevent_schedule_retry(self):
        a=owner();a.root.fail=1;a.log_exception.side_effect=OSError('logger')
        self.assertEqual(self.invoke(a),'returned')
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_after_registered_before_raise_cannot_own_retry(self):
        a=owner();after=a.root.after
        def fail_once(*args):
            job=after(*args)
            if a.root.calls==1:raise RuntimeError('registered before failure')
            return job
        a.root.after=fail_once
        self.assertEqual(self.invoke(a),'returned')
        self.assertEqual(len(a.root.jobs),2)
        a.root.fire('1')
        a.exit_app.assert_not_called()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_consumed_callback_cannot_deliver_second_exit(self):
        a=owner();self.assertEqual(self.invoke(a),'returned')
        old=a.root.fire(self.only_job(a))
        old()
        a.exit_app.assert_called_once()

    def test_stale_callback_does_not_exit_different_recording(self):
        a=owner();self.assertEqual(self.invoke(a),'returned')
        a.recording_session_id='other-session';a.is_recording=True
        a.root.fire(self.only_job(a))
        a.exit_app.assert_not_called()

    def test_late_exit_request_during_finalization_feedback_is_not_lost(self):
        a=owner(False)
        a.status_var.set.side_effect=lambda *args:setattr(a,'_exit_after_finalize',True)
        self.assertEqual(self.invoke(a),'returned')
        a.start_audio_meters.assert_not_called()
        a.show_recording_result.assert_not_called()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_control_success_no_exit_retains_result_and_meter(self):
        a=owner(False)
        self.assertEqual(self.invoke(a),'returned')
        self.assert_idle(a)
        self.assertTrue(a.result_has_video)
        a.show_recording_result.assert_called_once()
        a.start_audio_meters.assert_called_once()
        a.exit_app.assert_not_called()
        self.assertEqual(a.root.jobs,{})

    def test_control_failed_save_exit_defers_to_gui(self):
        a=owner()
        self.assertEqual(self.invoke(a,False),'returned')
        self.assert_idle(a)
        a.close_recording_problem_log_session.assert_called_once()
        a.show_recording_result.assert_not_called()
        a.start_audio_meters.assert_not_called()
        a.exit_app.assert_not_called()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()


    def test_diagnostic_reentry_cannot_complete_twice(self):
        a=owner()
        entered=[]
        def log(*args,**kwargs):
            if not entered:
                entered.append(True)
                self.invoke(a)
        a.diagnostic_log.side_effect=log
        self.assertEqual(self.invoke(a),'returned')
        a.cleanup_temp_dir.assert_called_once()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_duplicate_finish_cannot_repeat_cleanup(self):
        a=owner()
        self.assertEqual(self.invoke(a),'returned')
        self.assertEqual(self.invoke(a),'returned')
        a.cleanup_temp_dir.assert_called_once()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_success_log_and_logger_failure_cannot_skip_cleanup(self):
        a=owner()
        a.close_recording_problem_log_session.side_effect=OSError('close')
        a.log_exception.side_effect=OSError('logger')
        self.assertEqual(self.invoke(a),'returned')
        a.cleanup_temp_dir.assert_called_once()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_status_failure_cannot_lose_exit(self):
        a=owner()
        a.status_var.set.side_effect=OSError('status')
        self.assertEqual(self.invoke(a),'returned')
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_synchronous_fire_then_failure_is_not_delivery(self):
        a=owner()
        calls=[]
        def after(cb):
            calls.append(cb)
            if len(calls)==1:
                cb()
                raise RuntimeError('fire before failed registration')
            return a.root.after(0,cb)
        a.root.after_idle=after
        self.assertEqual(self.invoke(a),'returned')
        a.exit_app.assert_not_called()
        a.root.fire(self.only_job(a))
        calls[0]()
        a.exit_app.assert_called_once()

    def test_control_synchronous_success_is_once(self):
        a=owner()
        def after(cb):
            cb()
            cb()
            return 'synthetic'
        a.root.after_idle=after
        self.assertEqual(self.invoke(a),'returned')
        a.exit_app.assert_called_once()

    def test_real_exit_during_feedback_defers_until_ui_complete(self):
        from verify_shutdown_cleanup_v89 import owner as shutdown_owner
        from screen_recorder.mixins.lifecycle import LifecycleMixin
        a=owner(False)
        a.__dict__={**shutdown_owner().__dict__,**a.__dict__}
        a._finish_exit_ui=Mock()
        observed=[]
        def status(*args):
            if not observed:
                observed.append(True)
                LifecycleMixin.exit_app(a)
                self.assertFalse(a._exiting)
                self.assertTrue(a._exit_after_finalize)
        a.status_var.set.side_effect=status
        self.assertEqual(self.invoke(a),'returned')
        a.force_shutdown_child_processes.assert_not_called()
        a.root.fire(self.only_job(a))
        a.exit_app.assert_called_once()

    def test_control_shutdown_during_feedback_does_not_schedule(self):
        a=owner()
        def status(*args):
            a.running=False
            a._exiting=True
        a.status_var.set.side_effect=status
        self.assertEqual(self.invoke(a),'returned')
        self.assertEqual(a.root.jobs,{})
        a.start_audio_meters.assert_not_called()

    def test_new_session_during_result_does_not_restart_meters(self):
        a=owner(False)
        def result(*args):
            a.recording_session_id='new'
            a.is_recording=True
        a.show_recording_result.side_effect=result
        self.assertEqual(self.invoke(a),'returned')
        a.start_audio_meters.assert_not_called()

if __name__=='__main__':unittest.main(verbosity=2)
