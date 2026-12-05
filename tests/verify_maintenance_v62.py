"""v62 contract, navigation and bounded stress checks (no physical devices)."""
import ast
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import tempfile
import threading
import unittest

from screen_recorder.app import ScreenRecorderProWin11 as App
from screen_recorder.history_repository import RecordingHistoryRepository, RecordingHistory, history_key
from screen_recorder.process_contracts import ProcessRegistry
from screen_recorder.recording_state import RecordingState
from screen_recorder.settings_model import AppSettings, parse_setting_number
from screen_recorder.mixins.settings import build_default_settings
from screen_recorder.shared import atomic_write_text
from scripts.generate_code_map import analyze
from scripts.inspect_project import query, ROUTES

ROOT = Path(__file__).resolve().parent


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index = analyze(ROOT)

    def test_map_matches_actual_mro_and_has_no_collisions(self):
        actual = [c.__name__ for c in App.__mro__[1:] if c is not object]
        self.assertEqual(self.index["app_mixin_order"], actual)
        self.assertEqual(self.index["mro_collisions"], {})

    def test_bounded_symbol_callers_state_and_delegation(self):
        self.assertEqual(query(self.index, "symbol", "start_recording")["total"], 1)
        self.assertEqual(len(query(self.index, "callers", "stop_recording", 2)["results"]), 2)
        self.assertTrue(query(self.index, "state", "is_paused")["results"])
        self.assertTrue(query(self.index, "state", "is_starting")["literal_dynamic_references"])
        analysis = query(self.index, "symbol", "analyze_visual_frame_cadence")
        self.assertEqual(analysis["total"], 2)
        self.assertTrue(analysis["delegation_candidates"])
        self.assertEqual(query(self.index, "symbol", "not_a_real_method")["total"], 0)
        self.assertTrue(query(self.index, "impact", "ui_recordings.py")["routes"])

    def test_routes_have_real_code_and_test_files(self):
        names = {p.name for p in (ROOT/"screen_recorder").rglob("*.py")}
        for name in ROUTES:
            route = query(self.index, "subsystem", name)["results"]
            for module in route["modules"]:
                self.assertIn(module, names, name)
            for test in route["tests"]:
                self.assertTrue((ROOT/test).is_file(), (name,test))

    def test_pure_modules_do_not_import_tk_or_processes(self):
        for module in ("settings_model.py", "history_repository.py", "region_geometry.py",
                       "hotkey_rules.py", "diagnostic_views.py", "process_contracts.py"):
            tree = ast.parse((ROOT/"screen_recorder"/module).read_text(encoding="utf-8"))
            imports = [ast.unparse(n) for n in ast.walk(tree) if isinstance(n,(ast.Import,ast.ImportFrom))]
            for line in imports:
                self.assertNotIn("tkinter",line)
                self.assertNotIn("subprocess",line)
                self.assertNotIn(".shared",line)


class ContractStress(unittest.TestCase):
    def test_history_1000_rows_and_hidden_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"recent.json"
            rows = [{"path":f"video{i}.mp4","seconds":i,"size":i} for i in range(1000)]
            rows[500]["size"] = "broken"
            p.write_text(json.dumps(rows),encoding="utf-8")
            repo = RecordingHistoryRepository(p,atomic_write_text)
            errors = []
            state = repo.load(errors.append)
            self.assertEqual(len(state.entries),999)
            self.assertEqual(len(errors),1)
            state.hidden = {history_key("video10.mp4")}
            state.entries = [e for e in state.entries if history_key(e["path"]) not in state.hidden]
            repo.save(state,1000)
            loaded = repo.load(errors.append)
            self.assertEqual(len(loaded.entries),998)
            self.assertEqual(loaded.hidden,state.hidden)
            raw = json.loads(p.read_text(encoding="utf-8"))
            self.assertIsInstance(raw,list)
            self.assertNotIn("path",raw[-1])

    def test_failed_history_write_keeps_previous_file(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/"recent.json"
            original = b'[]'
            p.write_bytes(original)
            def fail(*args):
                raise OSError("controlled write failure")
            repo = RecordingHistoryRepository(p,fail)
            with self.assertRaises(OSError):
                repo.save(RecordingHistory(),30)
            self.assertEqual(p.read_bytes(),original)

    def test_1000_concurrent_registry_operations(self):
        children,metadata = set(),{}
        lock=threading.RLock()
        registry=ProcessRegistry(lock,children,metadata)
        class Dummy:
            pid=1
            def poll(self): return None
        def cycle(i):
            p=Dummy()
            with lock:
                metadata[id(p)]={"sequence":i}
            registry.register(p)
            self.assertIn(p,registry.snapshot())
            self.assertEqual(registry.unregister(p),{"sequence":i})
            self.assertIsNone(registry.unregister(p))
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(cycle,range(1000)))
        self.assertEqual(children,set())
        self.assertEqual(metadata,{})

    def test_start_guard_and_typed_settings(self):
        for _ in range(100):
            for flags in product((False,True),repeat=5):
                state=RecordingState(*flags)
                self.assertEqual(state.can_start,not (flags[0] or flags[2] or flags[3]))
        defaults=build_default_settings(resolve_folder=False)
        self.assertLessEqual(set(defaults),set(AppSettings.__annotations__))
        for key,value in defaults.items():
            self.assertIs(type(value),AppSettings.__annotations__[key],key)
        self.assertIsNone(parse_setting_number("auto_stop_minutes","nan"))
        self.assertIsNone(parse_setting_number("problem_logs_retention_days","-1"))
        self.assertEqual(parse_setting_number("auto_stop_minutes","1,5"),"1.5")


if __name__=="__main__":
    unittest.main(verbosity=2)
