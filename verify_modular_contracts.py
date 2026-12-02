"""Verify compatible API, state guards and split module routing."""
import itertools
import unittest
from dataclasses import FrozenInstanceError
from types import SimpleNamespace
from unittest.mock import Mock

from screen_recorder.app import ScreenRecorderProWin11 as App
from screen_recorder.recording_state import RecordingPhase, RecordingState
from screen_recorder.mixins.ui import UiMixin
from screen_recorder.mixins.instant_buffer import InstantBufferMixin


class ModularContracts(unittest.TestCase):
    def test_all_flag_combinations_preserve_pause_guards(self):
        for recording, paused, starting, finalizing, transitioning in itertools.product((False,True),repeat=5):
            with self.subTest(flags=(recording,paused,starting,finalizing,transitioning)):
                app=SimpleNamespace(is_recording=recording,is_paused=paused,is_starting=starting,
                    is_finalizing=finalizing,is_pause_transitioning=transitioning,
                    pause_recording=Mock(),resume_recording=Mock())
                state=RecordingState.from_flags(app)
                allowed=recording and not (starting or finalizing or transitioning)
                self.assertEqual(state.can_toggle_pause,allowed)
                self.assertEqual(state.can_pause,allowed and not paused)
                self.assertEqual(state.can_resume,allowed and paused)
                App.toggle_pause(app)
                self.assertEqual(app.pause_recording.call_count,int(allowed and not paused))
                self.assertEqual(app.resume_recording.call_count,int(allowed and paused))
                if not state.can_pause:
                    App.pause_recording(app)
                if not state.can_resume:
                    App.resume_recording(app)

    def test_snapshot_is_immutable_and_has_no_owner_reference(self):
        app=SimpleNamespace(is_recording=True,is_paused=False,is_starting=True,
                            is_finalizing=False,is_pause_transitioning=False)
        state=RecordingState.from_flags(app)
        self.assertEqual(state.phase,RecordingPhase.STARTING)
        app.is_starting=False
        self.assertEqual(state.phase,RecordingPhase.STARTING)
        self.assertEqual(RecordingState.from_flags(app).phase,RecordingPhase.RECORDING)
        with self.assertRaises(FrozenInstanceError):
            state.recording=False

    def test_compatibility_and_module_routing(self):
        for name,owner,module in (
            ("load_recent_history",UiMixin,"ui_recordings"),
            ("ensure_settings_page_built",UiMixin,"ui_settings"),
            ("select_capture_region",InstantBufferMixin,"capture_region_ui"),
            ("start_cursor_highlight_overlay",InstantBufferMixin,"capture_overlays"),
            ("wait_for_preflight_caches",InstantBufferMixin,"instant_buffer")):
            method=getattr(App,name)
            self.assertIs(method,getattr(owner,name))
            self.assertEqual(method.__module__.rsplit(".",1)[-1],module)


if __name__=="__main__":
    unittest.main(verbosity=2)
