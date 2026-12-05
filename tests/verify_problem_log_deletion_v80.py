"""Next stage RED only. All real file fixtures are private temporary directories."""
import json
import os
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import verify_problem_logs_v79 as lifecycle
import screen_recorder.mixins.problem_logs as mod

class ProblemLogDeletionRepros(unittest.TestCase):
    def make_app(self):
        a=lifecycle.ProblemLogLifecycleRepros.make_app(self)
        a.current_session_log_dir=None
        a.diagnostic_log_paths=[]
        a.diagnostic_log=Mock()
        a.keep_successful_problem_logs=Mock(return_value=False)
        a.update_problem_logs_status_text=Mock()
        return a

    def test_auto_retention_preserves_active_diagnostic(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            active=root/"diagnostic_2000-01-01_00-00-00-000_pid123.txt"
            inactive=root/"diagnostic_2000-01-02_00-00-00-000_pid456.txt"
            active.write_text("active",encoding="utf-8")
            inactive.write_text("inactive",encoding="utf-8")
            a.diagnostic_log_paths=[active]
            with patch.object(mod,"LOGS_DIR",root):
                stats=a.cleanup_problem_logs(retention_days=(1,1))
            self.assertTrue(active.exists(),"active diagnostic file must survive retention")
            self.assertFalse(inactive.exists())
            self.assertEqual(stats["deleted"],1)

    def test_delete_all_preserves_active_diagnostic(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            active=root/"diagnostic_2000-01-01_00-00-00-000_pid123.txt"
            latest=root/"diagnostic_latest.txt"
            active.write_text("active",encoding="utf-8")
            latest.write_text("current_log="+active.name,encoding="utf-8")
            a.diagnostic_log_paths=[active]
            with patch.object(mod,"LOGS_DIR",root):
                a.cleanup_problem_logs(delete_all=True,retention_days=(0,0))
            self.assertTrue(active.exists(),"explicit delete-all cannot destroy current diagnostic stream")

    def test_late_error_event_controls_retention(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            folder=root/"2000-01-01_00-00-00"
            folder.mkdir()
            events=folder/"01_события_записи.jsonl"
            lines=[json.dumps({"level":"INFO","event":"test","data":"x"*100},separators=(",",":"))]*150
            lines.append(json.dumps({"level":"ERROR","event":"write_error"},separators=(",",":")))
            events.write_text("\n".join(lines)+"\n",encoding="utf-8")
            self.assertGreater(events.stat().st_size,12000)
            with patch.object(mod,"LOGS_DIR",root):
                a.cleanup_problem_logs(retention_days=(1,0))
            self.assertTrue(folder.exists(),"unlimited error retention must include errors after prefix")

    def test_legacy_empty_error_text_does_not_override_event(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            (folder/"00_прочитать_нейросети_сначала.txt").write_text("error_text: \n",encoding="utf-8")
            (folder/"01_события_записи.jsonl").write_text('{"level":"ERROR","event":"test"}\n',encoding="utf-8")
            self.assertTrue(a._problem_log_folder_has_errors(folder))

    def test_current_summary_nonempty_error_text_is_detected(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            folder=Path(td)
            summary={"session":{"outcome":"pending","error_text":"E42"},"health":{"error_or_warning_sections_in_04":0}}
            # Current report generator writes human-readable header, JSON, then instructions.
            (folder/"00_прочитать_нейросети_сначала.txt").write_text("AI-ДИАГНОСТИКА\n\n"+json.dumps(summary,ensure_ascii=False,indent=2)+"\n\nПРАВИЛА ДЛЯ CHATGPT:\n",encoding="utf-8")
            self.assertTrue(a._problem_log_folder_has_errors(folder))

    def test_successful_session_delete_failure_preserves_ownership(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            folder=root/"2000-01-01_00-00-00"
            folder.mkdir()
            summary=folder/"summary.txt"
            summary.write_text("synthetic",encoding="utf-8")
            a.current_session_log_dir=folder
            a.session_summary_path=summary
            a._session_log_owner_id=123
            # Simulate rmtree silently failing without touching a file.
            with patch.object(mod,"LOGS_DIR",root),patch.object(mod.shutil,"rmtree",return_value=None):
                outcome=a.maybe_delete_successful_session_logs()
            self.assertFalse(outcome,"deletion is not successful while folder still exists")
            self.assertTrue(summary.exists())
            self.assertEqual(a.current_session_log_dir,folder)
            self.assertEqual(a.session_summary_path,summary)
            self.assertEqual(a._session_log_owner_id,123)

    @unittest.skipUnless(os.name=="nt","Windows junction fixture")
    def test_redirected_log_root_never_attempts_deletion(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            outside=base/"outside"
            outside.mkdir()
            sentinel=outside/"sentinel.txt"
            sentinel.write_text("synthetic outside root",encoding="utf-8")
            root=base/"redirected_logs"
            result=subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(root),str(outside)],capture_output=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            try:
                self.assertTrue(root.is_junction())
                with patch.object(mod,"LOGS_DIR",root),patch.object(Path,"unlink") as unlink,patch.object(mod.shutil,"rmtree") as rmtree:
                    a.cleanup_problem_logs(delete_all=True,retention_days=(0,0))
                unlink.assert_not_called()
                rmtree.assert_not_called()
                self.assertTrue(sentinel.exists())
            finally:
                # Remove only the synthetic junction itself, never its target.
                os.rmdir(root)

    def test_retention_positive_control_old_normal_removed_recent_kept(self):
        a=self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            old=root/"2000-01-01_00-00-00"
            old.mkdir()
            recent=root/"2999-01-01_00-00-00"
            recent.mkdir()
            with patch.object(mod,"LOGS_DIR",root):
                stats=a.cleanup_problem_logs(retention_days=(1,0))
            self.assertFalse(old.exists())
            self.assertTrue(recent.exists())
            self.assertEqual(stats["deleted"],1)
            self.assertEqual(stats["errors"],0)

class ProblemLogDeletionControls(unittest.TestCase):
    def make_app(self):
        return ProblemLogDeletionRepros.make_app(self)

    def session(self, root, name="2000-01-01_00-00-00"):
        folder = root / name
        folder.mkdir()
        return folder

    def cleanup(self, app, root, **kwargs):
        with patch.object(mod, "LOGS_DIR", root):
            return app.cleanup_problem_logs(**kwargs)

    def test_manual_keeps_current_diagnostic_pointer_and_session(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            session = self.session(root)
            a.current_session_log_dir = session
            active = root / "diagnostic_2000-01-01_00-00-00-000_pid123.txt"
            pointer = root / "diagnostic_latest.txt"
            foreign = root / "foreign.txt"
            for p in (active, pointer, foreign):
                p.write_text("fixture", encoding="utf-8")
            a.diagnostic_log_paths = [active]
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
            self.assertTrue(all(p.exists() for p in (session, active, pointer)))
            self.assertFalse(foreign.exists())
            self.assertEqual(stats["deleted"], 1)
            self.assertEqual(stats["kept"], 3)
            self.assertEqual(stats["errors"], 0)

    def test_active_diagnostic_inside_candidate_directory(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            active = folder / "diagnostic.txt"
            active.write_text("fixture", encoding="utf-8")
            a.diagnostic_log_paths = [active]
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
            self.assertTrue(active.exists())
            self.assertEqual(stats["deleted"], 0)

    def test_ownership_changes_during_size_scan(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            path = root / "diagnostic_2000-01-01_00-00-00-000_pid123.txt"
            path.write_text("fixture", encoding="utf-8")
            def size(_):
                a.diagnostic_log_paths = [path]
                return 7
            a._path_size_bytes = Mock(side_effect=size)
            stats = self.cleanup(a, root, retention_days=(1, 1))
            self.assertTrue(path.exists())
            self.assertEqual(stats["deleted"], 0)
            self.assertEqual(stats["kept"], 1)

    def test_replaced_file_during_size_scan_is_preserved(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "logs"
            root.mkdir()
            path = root / "recording_log.txt"
            original = base / "moved.txt"
            path.write_text("old", encoding="utf-8")
            def size(_):
                path.rename(original)
                path.write_text("replacement", encoding="utf-8")
                return 3
            a._path_size_bytes = Mock(side_effect=size)
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
            self.assertEqual(path.read_text(encoding="utf-8"), "replacement")
            self.assertEqual(original.read_text(encoding="utf-8"), "old")
            self.assertEqual(stats["deleted"], 0)
            self.assertGreater(stats["errors"], 0)

    def test_replaced_root_during_size_scan_is_preserved(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "logs"
            root.mkdir()
            path = root / "recording_log.txt"
            path.write_text("old", encoding="utf-8")
            moved = base / "old_logs"
            def size(_):
                root.rename(moved)
                root.mkdir()
                path.write_text("replacement", encoding="utf-8")
                return 3
            a._path_size_bytes = Mock(side_effect=size)
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
            self.assertEqual(path.read_text(encoding="utf-8"), "replacement")
            self.assertTrue((moved / path.name).exists())
            self.assertEqual(stats["deleted"], 0)
            self.assertGreater(stats["errors"], 0)

    def test_changed_nested_file_during_size_scan_is_preserved(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            path = folder / "events.txt"
            path.write_text("old", encoding="utf-8")
            def size(_):
                path.write_text("new data", encoding="utf-8")
                return 3
            a._path_size_bytes = Mock(side_effect=size)
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
            self.assertEqual(path.read_text(encoding="utf-8"), "new data")
            self.assertEqual(stats["deleted"], 0)
            self.assertGreater(stats["errors"], 0)

    @unittest.skipUnless(os.name=="nt","Windows junction fixture")
    def test_nested_junction_blocks_directory_removal(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "logs"
            root.mkdir()
            folder = self.session(root)
            outside = base / "outside"
            outside.mkdir()
            sentinel = outside / "sentinel.txt"
            sentinel.write_text("keep", encoding="utf-8")
            link = folder / "redirect"
            result = subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(link),str(outside)],capture_output=True,timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            try:
                self.assertTrue(link.is_junction())
                with patch.object(mod.shutil,"rmtree") as remove:
                    stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
                    remove.assert_not_called()
                self.assertTrue(sentinel.exists())
                self.assertGreater(stats["errors"], 0)
            finally:
                os.rmdir(link)

    @unittest.skipUnless(os.name=="nt","Windows junction fixture")
    def test_dangling_junction_never_unlinked(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "logs"
            root.mkdir()
            outside = base / "outside"
            outside.mkdir()
            link = root / "redirect"
            result = subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(link),str(outside)],capture_output=True,timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            os.rmdir(outside)
            try:
                with patch.object(Path,"unlink") as unlink, patch.object(mod.shutil,"rmtree") as remove:
                    stats = self.cleanup(a, root, delete_all=True, retention_days=(0, 0))
                    unlink.assert_not_called()
                    remove.assert_not_called()
                self.assertGreater(stats["errors"], 0)
            finally:
                os.rmdir(link)

    @unittest.skipUnless(os.name=="nt","Windows junction fixture")
    def test_redirected_root_ancestor_rejected(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            outside = base / "outside"
            outside.mkdir()
            (outside / "logs").mkdir()
            sentinel = outside / "logs" / "recording_log.txt"
            sentinel.write_text("keep", encoding="utf-8")
            link = base / "redirect"
            result = subprocess.run(["cmd.exe","/d","/c","mklink","/J",str(link),str(outside)],capture_output=True,timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            try:
                with patch.object(Path,"unlink") as unlink:
                    stats = self.cleanup(a, link / "logs", delete_all=True, retention_days=(0, 0))
                    unlink.assert_not_called()
                self.assertTrue(sentinel.exists())
                self.assertGreater(stats["errors"], 0)
            finally:
                os.rmdir(link)

    def test_corrupt_jsonl_is_retained_with_either_retention_order(self):
        for retention in ((1, 0), (0, 1)):
            with self.subTest(retention=retention), tempfile.TemporaryDirectory() as td:
                a = self.make_app()
                root = Path(td)
                folder = self.session(root)
                (folder / "01_события_записи.jsonl").write_text('{"level":',encoding="utf-8")
                stats = self.cleanup(a, root, retention_days=retention)
                self.assertTrue(folder.exists())
                self.assertEqual(stats["deleted"], 0)
                self.assertGreater(stats["errors"], 0)

    def test_unreadable_error_evidence_is_retained(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            evidence = folder / "04_ошибки_и_трейсы.txt"
            evidence.write_text("fixture", encoding="utf-8")
            original_open = Path.open
            def checked_open(path, *args, **kwargs):
                if path == evidence:
                    raise PermissionError("fixture")
                return original_open(path, *args, **kwargs)
            with patch.object(Path,"open",checked_open):
                stats = self.cleanup(a, root, retention_days=(1,0))
            self.assertTrue(folder.exists())
            self.assertGreater(stats["errors"],0)

    def test_invalid_summary_is_retained(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            (folder / "00_прочитать_нейросети_сначала.txt").write_text('{"session":',encoding="utf-8")
            stats = self.cleanup(a, root, retention_days=(1,0))
            self.assertTrue(folder.exists())
            self.assertGreater(stats["errors"],0)

    def test_invalid_utf8_is_retained(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            (folder / "01_события_записи.jsonl").write_bytes(b'\xff')
            stats = self.cleanup(a, root, retention_days=(1,0))
            self.assertTrue(folder.exists())
            self.assertGreater(stats["errors"],0)

    def test_clean_current_summary_and_error_header_allow_expiry(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            (folder / "04_ошибки_и_трейсы.txt").write_text(
                "Ошибки, исключения и предупреждения, которые важны для исправления программы.\n\n",encoding="utf-8")
            data = {"session":{"outcome":"Файл успешно сохранён.","error_text":""},
                    "health":{"error_or_warning_sections_in_04":0}}
            (folder / "00_прочитать_нейросети_сначала.txt").write_text(
                "AI-ДИАГНОСТИКА\n\n"+json.dumps(data,ensure_ascii=False)+"\n\nПРАВИЛА ДЛЯ CHATGPT:\n",encoding="utf-8")
            (folder / "01_события_записи.jsonl").write_text('{"level": "INFO", "event": "finished"}\n',encoding="utf-8")
            stats = self.cleanup(a, root, retention_days=(1,0))
            self.assertFalse(folder.exists())
            self.assertEqual(stats["deleted"],1)
            self.assertEqual(stats["errors"],0)

    def test_warning_and_critical_levels_respect_error_retention(self):
        for level in ("WARN","WARNING","ERROR","CRITICAL","FATAL"):
            for days, keep in (((1,0),True),((0,1),False)):
                with self.subTest(level=level,days=days), tempfile.TemporaryDirectory() as td:
                    a = self.make_app()
                    root = Path(td)
                    folder = self.session(root)
                    (folder / "01_события_записи.jsonl").write_text(json.dumps({"level":level.lower()})+"\n",encoding="utf-8")
                    stats = self.cleanup(a, root, retention_days=days)
                    self.assertEqual(folder.exists(), keep)
                    self.assertEqual(stats["errors"],0)

    def test_retention_exact_boundary_and_zero(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            a._problem_log_item_age_days = Mock(return_value=120)
            stats = self.cleanup(a, root, retention_days=(120,1))
            self.assertTrue(folder.exists())
            a._problem_log_item_age_days.return_value=9999
            stats = self.cleanup(a, root, retention_days=(0,0))
            self.assertTrue(folder.exists())
            self.assertEqual(stats["deleted"],0)

    def test_summary_recent_event_is_error_evidence(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            folder = Path(td)
            data = {"session":{"error_text":"","outcome":"saved"},"health":{"error_or_warning_sections_in_04":0},
                    "important_recent_events":[{"level":"CRITICAL"}]}
            (folder / "00_прочитать_нейросети_сначала.txt").write_text(json.dumps(data),encoding="utf-8")
            self.assertTrue(a._problem_log_folder_has_errors(folder))

    def test_failed_delete_does_not_count_success_and_continues(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            bad = self.session(root)
            good = self.session(root,"2000-01-02_00-00-00")
            actual = mod.shutil.rmtree
            def delete(path,*args,**kwargs):
                if path == bad:
                    raise PermissionError("fixture")
                return actual(path,*args,**kwargs)
            with patch.object(mod.shutil,"rmtree",side_effect=delete):
                stats = self.cleanup(a, root, retention_days=(1,1))
            self.assertTrue(bad.exists())
            self.assertFalse(good.exists())
            self.assertEqual(stats["deleted"],1)
            self.assertEqual(stats["errors"],1)

    def test_successful_session_partial_delete_retry_and_refresh_failure(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            kept = folder / "kept.txt"
            removed = folder / "removed.txt"
            kept.write_text("keep",encoding="utf-8")
            removed.write_text("remove",encoding="utf-8")
            a.current_session_log_dir = folder
            a.session_summary_path = kept
            a._session_log_owner_id = "old"
            def partial(path):
                removed.unlink()
                raise PermissionError("partial")
            with patch.object(mod,"LOGS_DIR",root):
                with patch.object(mod.shutil,"rmtree",side_effect=partial):
                    self.assertFalse(a.maybe_delete_successful_session_logs())
                self.assertEqual(a.current_session_log_dir,folder)
                self.assertEqual(a.session_summary_path,kept)
                self.assertEqual(a._session_log_owner_id,"old")
                self.assertTrue(kept.exists())
                a.update_problem_logs_status_text.side_effect=RuntimeError("refresh")
                self.assertTrue(a.maybe_delete_successful_session_logs())
                self.assertFalse(folder.exists())
                self.assertIsNone(a.current_session_log_dir)
                self.assertIsNone(a.session_summary_path)
                self.assertIsNone(a._session_log_owner_id)
                self.assertFalse(a.maybe_delete_successful_session_logs())

    def test_successful_session_outside_root_is_not_removed(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            root = base / "logs"
            root.mkdir()
            folder = self.session(base)
            a.current_session_log_dir = folder
            with patch.object(mod,"LOGS_DIR",root),patch.object(mod.shutil,"rmtree") as remove:
                self.assertFalse(a.maybe_delete_successful_session_logs())
                remove.assert_not_called()
            self.assertTrue(folder.exists())
            self.assertEqual(a.current_session_log_dir,folder)

    def test_diagnostic_failure_does_not_change_successful_deletion(self):
        a = self.make_app()
        a.diagnostic_log.side_effect = OSError("logger")
        a.log_exception.side_effect = OSError("secondary logger")
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            stats = self.cleanup(a, root, retention_days=(1,1))
            self.assertFalse(folder.exists())
            self.assertEqual(stats["deleted"],1)
            self.assertEqual(stats["errors"],0)


    def test_post_save_diagnostics_stops_cleanup(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            a.post_diagnostics_running = True
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0,0))
            self.assertTrue(stats["cancelled"])
            self.assertTrue(folder.exists())
            self.assertEqual(stats["deleted"],0)

    def test_post_save_diagnostics_starts_during_size_scan(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            def size(_):
                a.post_diagnostics_running = True
                return 0
            a._path_size_bytes = Mock(side_effect=size)
            stats = self.cleanup(a, root, delete_all=True, retention_days=(0,0))
            self.assertTrue(stats["cancelled"])
            self.assertTrue(folder.exists())

    def test_successful_session_live_route_blocks_deletion(self):
        a = self.make_app()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            folder = self.session(root)
            a.current_session_log_dir = folder
            a._session_log_accepts_live_events = True
            with patch.object(mod,"LOGS_DIR",root),patch.object(mod.shutil,"rmtree") as remove:
                self.assertFalse(a.maybe_delete_successful_session_logs())
                remove.assert_not_called()
            self.assertTrue(folder.exists())
            self.assertIs(a.current_session_log_dir,folder)


if __name__=="__main__":
    unittest.main(verbosity=2)
