import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from verify_ui_edges_v75 import overlay
from screen_recorder.mixins.overlay_controls import OverlayControlsMixin as O
from screen_recorder.gui_dispatch import dispatch_one
import screen_recorder.components.annotation_overlay as mod

class EscapeAndOwnerRepros(unittest.TestCase):
    def test_failed_unhook_must_retain_handle(self):
        a=overlay()
        a.app._exiting=False
        a._esc_hotkey_handle="owned-escape"
        backend=Mock()
        backend.remove_hotkey.side_effect=OSError("mock unhook failed")
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            a.destroy()
        backend.remove_hotkey.assert_called_once_with("owned-escape")
        self.assertEqual(a._esc_hotkey_handle,"owned-escape")

    def test_facade_must_retain_owner_on_failed_unhook(self):
        a=overlay()
        a.app._exiting=False
        a._esc_hotkey_handle="owned-escape"
        app=object.__new__(O)
        app.annotation_overlay=a
        a.app=app
        app.log_exception=Mock()
        backend=Mock()
        backend.remove_hotkey.side_effect=OSError("mock unhook failed")
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            app.close_annotation_overlay()
        backend.remove_hotkey.assert_called_once_with("owned-escape")
        self.assertIs(app.annotation_overlay,a)

    def test_queued_escape_from_old_owner_cannot_cancel_new_pen(self):
        a=overlay()
        a.app._exiting=False
        app=a.app
        app._exiting=False
        a.pen_active=True
        backend=Mock()
        backend.add_hotkey.return_value="owned-escape"
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            a.install_escape_shortcut()
            callback=backend.add_hotkey.call_args.args[1]
            callback()
            queued=app.enqueue_hotkey_action.call_args.args[0]
            a.destroy()
        new=Mock()
        new.pen_active=True
        app.annotation_overlay=new
        dispatch_one(app,queued)
        new.put_down_pencil.assert_not_called()

    def test_destroyed_owner_must_not_enqueue_escape(self):
        a=overlay()
        a.app._exiting=False
        a.pen_active=True
        backend=Mock()
        backend.add_hotkey.return_value="owned-escape"
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            a.install_escape_shortcut()
            callback=backend.add_hotkey.call_args.args[1]
            a.destroy()
            callback()
        a.app.enqueue_hotkey_action.assert_not_called()

    def test_failed_window_destroy_must_retain_window(self):
        a=overlay()
        a.app._exiting=False
        win=Mock()
        win.destroy.side_effect=RuntimeError("mock destroy failed")
        a.input_blocker=win
        a.destroy()
        win.destroy.assert_called_once()
        self.assertIs(a.input_blocker,win)

    def test_failed_show_must_cleanup_owner(self):
        app=object.__new__(O)
        owner=Mock()
        owner.show_bubble_only.side_effect=RuntimeError("mock show failed")
        app.annotation_overlay=owner
        app.status_var=Mock()
        app.log_exception=Mock()
        self.assertFalse(app.show_annotation_overlay())
        owner.destroy.assert_called_once()

    def test_escape_from_previous_activation_ignored(self):
        a=overlay()
        a.app._exiting=False
        a.pen_active=True
        a.hide_layer=Mock()
        a.show_bubble_only=Mock()
        a.schedule_toolbar_hide=Mock()
        a.show_layer=Mock()
        a.create_overlay=Mock()
        a.create_input_blocker=Mock()
        backend=Mock()
        backend.add_hotkey.return_value="owned-escape"
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            a.install_escape_shortcut()
            callback=backend.add_hotkey.call_args.args[1]
            callback()
            queued=a.app.enqueue_hotkey_action.call_args.args[0]
            a.put_down_pencil()
            a.toggle_pencil()
            self.assertTrue(a.pen_active)
            dispatch_one(a.app,queued)
            self.assertTrue(a.pen_active)
            callback()
            dispatch_one(a.app,a.app.enqueue_hotkey_action.call_args.args[0])
            self.assertFalse(a.pen_active)
            backend.add_hotkey.assert_called_once()

    def test_retry_failed_cleanup_before_new_owner(self):
        a=overlay()
        a.app._exiting=False
        app=object.__new__(O)
        app.annotation_overlay=a
        app.status_var=Mock()
        app.log_exception=Mock()
        a.app=app
        a._esc_hotkey_handle="owned-escape"
        backend=Mock()
        backend.remove_hotkey.side_effect=[OSError("busy"),OSError("busy"),None]
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True), patch("screen_recorder.mixins.overlay_controls.AnnotationOverlay") as create:
            app.close_annotation_overlay()
            self.assertFalse(app.show_annotation_overlay())
            create.assert_not_called()
            self.assertIs(app.annotation_overlay,a)
            self.assertTrue(app.show_annotation_overlay())
            create.assert_called_once()
            self.assertIs(app.annotation_overlay,create.return_value)

    def test_constructor_partial_failure_keeps_owner(self):
        app=object.__new__(O)
        app.root=Mock()
        app.annotation_overlay=None
        app.status_var=Mock()
        app.log_exception=Mock()
        win=Mock()
        win.destroy.side_effect=OSError("busy")
        def broken_create(panel):
            panel.bubble=win
            raise RuntimeError("partial startup")
        with patch.object(mod.AnnotationOverlay,"create_bubble",broken_create):
            self.assertFalse(app.show_annotation_overlay())
        self.assertIsNotNone(app.annotation_overlay)
        self.assertIs(app.annotation_overlay.bubble,win)
        win.destroy.assert_called_once()

    def test_failed_destroy_still_hides_blocker_and_attempts_other_windows(self):
        a=overlay()
        a.app._exiting=False
        blocker=Mock()
        blocker.destroy.side_effect=OSError("busy")
        a.input_blocker=blocker
        a.overlay=layer=Mock()
        a.app.log_exception.side_effect=OSError("log")
        a.destroy()
        blocker.withdraw.assert_called_once()
        layer.destroy.assert_called_once()
        self.assertIsNone(a.overlay)
        self.assertIs(a.input_blocker,blocker)

    def test_inactive_escape_does_not_enqueue(self):
        a=overlay()
        a.app._exiting=False
        backend=Mock()
        backend.add_hotkey.return_value="owned-escape"
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            a.install_escape_shortcut()
            backend.add_hotkey.call_args.args[1]()
        a.app.enqueue_hotkey_action.assert_not_called()

    def test_shutdown_prevents_new_owner(self):
        app=object.__new__(O)
        app.annotation_overlay=None
        app._exiting=True
        app.status_var=Mock()
        app.log_exception=Mock()
        with patch("screen_recorder.mixins.overlay_controls.AnnotationOverlay") as create:
            self.assertFalse(app.show_annotation_overlay())
            create.assert_not_called()

    def test_current_escape_delivered_once(self):
        a=overlay()
        a.app._exiting=False
        a.pen_active=True
        a.put_down_pencil=Mock()
        backend=Mock()
        backend.add_hotkey.return_value="owned-escape"
        with patch.object(mod,"HOTKEY_AVAILABLE",True), patch.object(mod,"keyboard",backend,create=True):
            a.install_escape_shortcut()
            backend.add_hotkey.call_args.args[1]()
        dispatch_one(a.app,a.app.enqueue_hotkey_action.call_args.args[0])
        a.put_down_pencil.assert_called_once()

class TkOwnership(unittest.TestCase):
    def setUp(self):
        import verify_toolbar_tools as toolbar_fixture
        self.fixture=toolbar_fixture.ToolbarTools()
        self.fixture.setUp()
        self.addCleanup(self.fixture.tearDown)
        self.panel=self.fixture.panel
        self.app=self.fixture.app

    def test_destroy_removes_real_tk_status_trace(self):
        self.assertEqual(len(self.app.rec_indicator_var.trace_info()),1)
        self.panel.destroy()
        self.assertEqual(self.app.rec_indicator_var.trace_info(),[])
        self.app.rec_indicator_var.set("Новый статус")
        self.fixture.root.update()
        self.assertEqual(self.fixture.errors,[])

    def test_trace_remove_failure_retained_and_retryable(self):
        variable=self.app.rec_indicator_var
        self.assertEqual(len(variable.trace_info()),1)
        with patch.object(variable,"trace_remove",side_effect=RuntimeError("busy trace")):
            self.panel.destroy()
        self.assertEqual(len(variable.trace_info()),1)
        self.panel.destroy()
        self.assertEqual(variable.trace_info(),[])

    def test_destroy_releases_only_own_audio_combo_refs(self):
        self.assertIs(self.app.extra_audio_combos["mic"],self.panel.panel_audio_combos["mic"])
        replacement=object()
        self.app.extra_audio_combos["system"]=replacement
        self.panel.destroy()
        self.assertNotIn("mic",self.app.extra_audio_combos)
        self.assertIs(self.app.extra_audio_combos["system"],replacement)

if __name__=="__main__":
    unittest.main(verbosity=2)
