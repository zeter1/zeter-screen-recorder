import io,json,subprocess,sys,tempfile,threading,time,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from screen_recorder import diagnostic_analysis as da
from screen_recorder.mixins.smoothness_diagnostics import SmoothnessDiagnosticsMixin as M
from screen_recorder.mixins.processes import ProcessMixin
class Owner(M,ProcessMixin): pass
class DiagnosticJobs(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name)
        self.video=self.root/"fixture.mp4"
        self.video.touch()
        self.context={"recording_session_id":"old","output_path":str(self.video),"frame_content_path":str(self.root/"frames.json"),"ai_report_path":str(self.root/"report.json"),"effective_fps":60}
        a=self.app=object.__new__(Owner)
        a.post_diagnostics_running=False
        a.post_diagnostics_thread=None
        a.post_diagnostics_cancel_event=threading.Event()
        a._append_post_context_event=Mock()
        a.close_recording_problem_log_session=Mock()
        a.log_exception=Mock()
        a.append_ffmpeg_problem_log=Mock()
        a.ffmpeg_path="synthetic"
        a.recording_effective_fps=60
        a.last_video_timing_summary={}
        a.session_frame_content_path=None
        a.session_auto_stutter_path=None
        a.child_processes=set()
        a.child_processes_lock=threading.RLock()
        a.unregister_child_process=Mock(side_effect=lambda p:a.child_processes.discard(p))
        a.creation_flags=lambda:0
        a.subprocess_cwd=lambda:str(self.root)
    def cancel_child(self, script, expect_wait=False):
        a=self.app
        wait_entered=threading.Event()
        def start(cmd,**kwargs):
            p=subprocess.Popen([sys.executable,"-u","-c",script],**kwargs)
            a.child_processes.add(p)
            self.child=p
            original_wait=p.wait
            def tracked_wait(*args, **kw):
                wait_entered.set()
                return original_wait(*args, **kw)
            p.wait=tracked_wait
            return p
        a.start_managed_process=start
        event=threading.Event()
        done=threading.Event()
        results=[]
        def run():
            try: results.append(da.analyze_visual_frame_cadence(a,self.video,cancel_event=event,max_frames=1 if expect_wait else 30000))
            finally: done.set()
        t=threading.Thread(target=run,daemon=True)
        t.start()
        try:
            deadline=time.monotonic()+3
            while not hasattr(self,"child") and time.monotonic()<deadline: time.sleep(.01)
            self.assertTrue(hasattr(self,"child"))
            if expect_wait:
                self.assertTrue(wait_entered.wait(3),"fixture never reached process.wait")
            else:
                time.sleep(.25)
                self.assertFalse(wait_entered.is_set(),"fixture unexpectedly reached process.wait")
            event.set()
            self.assertTrue(done.wait(2),"cancel did not unblock child")
            self.assertEqual(results[0]["status"],"cancelled")
            self.assertFalse(a.child_processes)
            self.assertIsNotNone(self.child.poll())
        finally:
            p=getattr(self,"child",None)
            if p is not None:
                if p.poll() is None: p.kill()
                p.wait(timeout=5)
            t.join(5)
            if p is not None and p.stdout: p.stdout.close()
    def test_cancel_blocked_pipe_real_child(self):
        self.cancel_child("import sys,time; sys.stdout.buffer.write(b'x'); sys.stdout.flush(); time.sleep(20)")
    def test_cancel_during_wait_after_frame_limit_real_child(self):
        self.cancel_child("import sys,time; sys.stdout.buffer.write(bytes(14400)); sys.stdout.flush(); time.sleep(20)",expect_wait=True)
    def status(self):
        return json.loads(Path(self.context["ai_report_path"]).read_text(encoding="utf-8"))["status"]
    def test_start_failure_releases_busy_and_records_terminal_status(self):
        with patch("screen_recorder.mixins.smoothness_diagnostics.threading.Thread.start",side_effect=RuntimeError("no threads")):
            try: self.app.start_post_save_diagnostics(self.context)
            except RuntimeError: pass
        self.assertFalse(self.app.post_diagnostics_running)
        self.assertIsNone(self.app.post_diagnostics_thread)
        self.assertEqual(self.status(),"post_visual_analysis_failed")
        self.app.close_recording_problem_log_session.assert_called_once()
    def test_cancel_persists_terminal_status(self):
        self.app.analyze_visual_frame_cadence=Mock(return_value={"status":"cancelled"})
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertFalse(self.app.post_diagnostics_running)
        self.assertEqual(self.status(),"post_visual_analysis_cancelled")
    def test_worker_exception_persists_terminal_status(self):
        self.app.analyze_visual_frame_cadence=Mock(side_effect=RuntimeError("decode broke"))
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertFalse(self.app.post_diagnostics_running)
        self.assertEqual(self.status(),"post_visual_analysis_failed")
    def test_close_session_failure_does_not_leave_busy(self):
        self.app.analyze_visual_frame_cadence=Mock(return_value={"status":"ok"})
        self.app._write_completed_post_diagnostics=Mock()
        self.app.close_recording_problem_log_session.side_effect=OSError("close failed")
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertFalse(self.app.post_diagnostics_running)
    def test_detached_decoder_does_not_log_into_current_session(self):
        p=Mock()
        p.stdout=io.BytesIO(bytes(14400)*2)
        p.poll.return_value=p.wait.return_value=0
        self.app.start_managed_process=Mock(return_value=p)
        result=da.analyze_visual_frame_cadence(self.app,self.video,effective_fps=60,update_shared_state=False)
        self.assertEqual(result["status"],"ok")
        self.app.append_ffmpeg_problem_log.assert_not_called()
        self.assertIn("ffmpeg_command",result)
    def test_normal_worker_success_closes_session(self):
        self.app.analyze_visual_frame_cadence=Mock(return_value={"status":"ok"})
        self.app._write_completed_post_diagnostics=Mock()
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertFalse(self.app.post_diagnostics_running)
        self.app._write_completed_post_diagnostics.assert_called_once()
        self.app.close_recording_problem_log_session.assert_called_once_with(recording_session_id="old",reason="post_save_diagnostics_completed")
    def start_fixture_child(self, script):
        a=self.app
        def start(cmd, **kwargs):
            p=subprocess.Popen([sys.executable,"-u","-c",script],**kwargs)
            a.child_processes.add(p)
            self.child=p
            return p
        a.start_managed_process=start
    def clean_fixture_child(self):
        p=getattr(self,"child",None)
        if p is not None:
            if p.poll() is None: p.kill()
            p.wait(timeout=5)
            if p.stdout: p.stdout.close()
    def test_idle_timeout_reaps_real_child(self):
        self.start_fixture_child("import time; time.sleep(20)")
        self.addCleanup(self.clean_fixture_child)
        with patch.object(da,"VISUAL_DECODE_IDLE_TIMEOUT_SECONDS",.25):
            before=time.monotonic()
            result=da.analyze_visual_frame_cadence(self.app,self.video)
            self.assertLess(time.monotonic()-before,3)
        self.assertEqual(result["status"],"ffmpeg_timeout",result)
        self.assertFalse(self.app.child_processes)
        self.assertIsNotNone(self.child.poll())
    def test_exit_timeout_after_frame_limit_is_not_success(self):
        self.start_fixture_child("import sys,time; sys.stdout.buffer.write(bytes(14400)); sys.stdout.flush(); time.sleep(20)")
        self.addCleanup(self.clean_fixture_child)
        with patch.object(da,"VISUAL_DECODE_EXIT_TIMEOUT_SECONDS",.25):
            result=da.analyze_visual_frame_cadence(self.app,self.video,max_frames=1)
        self.assertEqual(result["status"],"ffmpeg_timeout",result)
        self.assertFalse(self.app.child_processes)
    def test_failed_termination_keeps_ownership_and_bounded_return(self):
        self.start_fixture_child("import time; time.sleep(20)")
        self.addCleanup(self.clean_fixture_child)
        self.app.terminate_process_tree=Mock(side_effect=OSError("cannot terminate"))
        with patch.object(da,"VISUAL_DECODE_IDLE_TIMEOUT_SECONDS",.25):
            before=time.monotonic()
            result=da.analyze_visual_frame_cadence(self.app,self.video)
            self.assertLess(time.monotonic()-before,3)
        self.assertEqual(result["status"],"ffmpeg_timeout")
        self.assertTrue(result["cleanup_pending"])
        self.assertTrue(result["reader_cleanup_pending"])
        self.assertIn(self.child,self.app.child_processes)
        self.assertIsNone(self.child.poll())
    def test_reader_thread_start_failure_reaps_process(self):
        p=Mock()
        p.stdout=io.BytesIO(b"")
        p.poll.return_value=0
        self.app.child_processes.add(p)
        self.app.start_managed_process=Mock(return_value=p)
        with patch.object(da.threading.Thread,"start",side_effect=RuntimeError("no threads")):
            result=da.analyze_visual_frame_cadence(self.app,self.video)
        self.assertEqual(result["status"],"exception")
        self.assertTrue(p.stdout.closed)
        self.assertFalse(self.app.child_processes)
    def test_read_failure_survives_log_failure(self):
        p=Mock()
        p.stdout.read.side_effect=OSError("pipe failed")
        p.poll.return_value=0
        self.app.start_managed_process=Mock(return_value=p)
        self.app.log_exception.side_effect=OSError("logger failed")
        result=da.analyze_visual_frame_cadence(self.app,self.video)
        self.assertEqual(result["status"],"exception")
        self.assertIn("pipe failed",result["error"])
        self.assertIn("logger failed",result["diagnostic_log_error"])
        p.stdout.close.assert_called_once()
    def test_queue_is_bounded_even_if_consumer_stalls(self):
        r=da._RawFrameReader(io.BytesIO(bytes(14400)*200),14400)
        r.start()
        try:
            deadline=time.monotonic()+2
            while r.items.qsize()<4 and time.monotonic()<deadline: time.sleep(.01)
            self.assertEqual(r.items.qsize(),4)
            self.assertEqual(r.items.maxsize,4)
        finally:
            self.assertTrue(r.finish())
        self.assertTrue(r.stream.closed)
    def test_cancel_keeps_running_and_stale_worker_cannot_clear_new(self):
        entered=[threading.Event(),threading.Event()]
        released=[threading.Event(),threading.Event()]
        def analyze(path,**kwargs):
            i=int(Path(path).stem[-1])
            entered[i].set()
            released[i].wait(4)
            return {"status":"cancelled" if kwargs["cancel_event"].is_set() else "ok"}
        self.app.analyze_visual_frame_cadence=analyze
        self.app._write_completed_post_diagnostics=Mock()
        contexts=[dict(self.context,recording_session_id=str(i),output_path=str(self.root/f"file{i}"),ai_report_path=str(self.root/f"report{i}.json")) for i in range(2)]
        threads=[]
        try:
            self.app.start_post_save_diagnostics(contexts[0])
            threads.append(self.app.post_diagnostics_thread)
            self.assertTrue(entered[0].wait(2))
            self.app.cancel_post_save_diagnostics()
            self.assertTrue(self.app.post_diagnostics_running)
            self.app.start_post_save_diagnostics(contexts[1])
            threads.append(self.app.post_diagnostics_thread)
            self.assertTrue(entered[1].wait(2))
            released[0].set()
            threads[0].join(2)
            self.assertTrue(self.app.post_diagnostics_running)
            self.assertIs(self.app.post_diagnostics_thread,threads[1])
            self.assertEqual(json.loads((self.root/"report0.json").read_text(encoding="utf-8"))["status"],"post_visual_analysis_cancelled")
            released[1].set()
            threads[1].join(2)
            self.assertFalse(self.app.post_diagnostics_running)
        finally:
            for e in released: e.set()
            for t in threads: t.join(5)
    def test_failed_decode_persists_failed_report(self):
        self.app.analyze_visual_frame_cadence=Mock(return_value={"status":"ffmpeg_timeout","error":"decoder stuck","cleanup_pending":False})
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertEqual(self.status(),"post_visual_analysis_failed")
        report=json.loads(Path(self.context["ai_report_path"]).read_text(encoding="utf-8"))
        self.assertEqual(report["visual_frame_content"]["error"],"decoder stuck")
        self.app.close_recording_problem_log_session.assert_called_once_with(recording_session_id="old",reason="post_save_diagnostics_failed")
    def test_sidecar_write_failure_is_not_reported_as_success(self):
        self.context["auto_stutter_path"]=str(self.root/"missing-dir"/"auto.json")
        self.app.analyze_visual_frame_cadence=Mock(return_value={"status":"ok"})
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertEqual(self.status(),"post_visual_analysis_failed")
        report=json.loads(Path(self.context["ai_report_path"]).read_text(encoding="utf-8"))
        self.assertTrue(report["report_write_errors"])
        self.assertFalse((self.root/"missing-dir").exists())
        self.app.close_recording_problem_log_session.assert_called_once_with(recording_session_id="old",reason="post_save_diagnostics_failed")
    def test_main_report_write_failure_is_visible_to_worker(self):
        # Directory at target path: real Windows filesystem rejects replacement.
        path=Path(self.context["ai_report_path"])
        path.mkdir()
        self.app.analyze_visual_frame_cadence=Mock(return_value={"status":"ok"})
        self.app.start_post_save_diagnostics(self.context)
        self.app.post_diagnostics_thread.join(3)
        self.assertFalse(self.app.post_diagnostics_running)
        self.assertTrue(path.is_dir())
        self.app.close_recording_problem_log_session.assert_called_once_with(recording_session_id="old",reason="post_save_diagnostics_failed")
        events=[call.args[1] for call in self.app._append_post_context_event.call_args_list]
        self.assertIn("post_save_diagnostics_report_write_failed",events)

    def test_atomic_report_fsync_failure_preserves_previous_file(self):
        from screen_recorder import diagnostic_reports as reports
        path=self.root/"existing.json"
        path.write_text('{"status":"previous"}',encoding="utf-8")
        with patch.object(reports.os,"fsync",side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                reports.write_post_diagnostic_text(path,'{"status":"new"}')
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),{"status":"previous"})
        self.assertEqual(list(self.root.glob(".post-diagnostic-*.tmp")),[])
    def test_atomic_report_replace_failure_preserves_previous_file(self):
        from screen_recorder import diagnostic_reports as reports
        path=self.root/"existing.json"
        path.write_text('{"status":"previous"}',encoding="utf-8")
        with patch.object(reports.os,"replace",side_effect=PermissionError("locked")):
            with self.assertRaises(PermissionError):
                reports.write_post_diagnostic_text(path,'{"status":"new"}')
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")),{"status":"previous"})
        self.assertEqual(list(self.root.glob(".post-diagnostic-*.tmp")),[])
    def test_frame_sidecar_failure_does_not_skip_candidate_report(self):
        p=Mock()
        p.stdout=io.BytesIO(bytes(14400)*2)
        p.poll.return_value=p.wait.return_value=0
        self.app.start_managed_process=Mock(return_value=p)
        valid=self.root/"auto.json"
        bad=self.root/"removed"/"frames.json"
        result=da.analyze_visual_frame_cadence(self.app,self.video,effective_fps=60,update_shared_state=False,
            frame_content_path=bad,auto_stutter_path=valid)
        self.assertEqual(result["status"],"ok")
        self.assertEqual(result["report_write_errors"][0]["target"],"frame_content_path")
        self.assertEqual(json.loads(valid.read_text(encoding="utf-8"))["status"],"ok")
        self.assertFalse(bad.parent.exists())
    def test_repeated_idle_timeout_releases_owned_children_and_readers(self):
        before={t.ident for t in threading.enumerate() if t.name=="visual_rawvideo_reader"}
        self.addCleanup(self.clean_fixture_child)
        for i in range(12):
            with self.subTest(i=i):
                self.start_fixture_child("import time; time.sleep(20)")
                with patch.object(da,"VISUAL_DECODE_IDLE_TIMEOUT_SECONDS",.1):
                    result=da.analyze_visual_frame_cadence(self.app,self.video)
                self.assertEqual(result["status"],"ffmpeg_timeout",result)
                self.assertFalse(self.app.child_processes)
                self.assertFalse(result.get("reader_cleanup_pending"))
                self.assertIsNotNone(self.child.poll())
                self.clean_fixture_child()
        after={t.ident for t in threading.enumerate() if t.name=="visual_rawvideo_reader"}
        self.assertEqual(after,before)

if __name__=="__main__": unittest.main(verbosity=2)
