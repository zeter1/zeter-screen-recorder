import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from verify_ui_edges_v75 import overlay
import screen_recorder.components.annotation_overlay as mod

class GeometryRepros(unittest.TestCase):
    def make_panel(self):
        a=overlay()
        a.app._exiting=False
        a.root.winfo_screenwidth.return_value=1920
        a.root.winfo_screenheight.return_value=1080
        a.app.get_virtual_screen_rect.return_value=(-1600,-300,3520,1380)
        a.make_window_not_recorded=Mock(return_value=True)
        a.install_escape_shortcut=Mock()
        return a

    def test_drawing_overlay_uses_virtual_desktop_extent(self):
        a=self.make_panel()
        win=Mock()
        with patch.object(mod.tk,"Toplevel",return_value=win), patch.object(mod.tk,"Canvas",return_value=Mock()):
            a.create_overlay()
        a.app.get_virtual_screen_rect.assert_called()
        self.assertTrue(any("3520x1380" in str(c) for c in win.geometry.call_args_list))

    def test_mouse_blocker_uses_same_virtual_desktop_extent(self):
        a=self.make_panel()
        win=Mock()
        with patch.object(mod.tk,"Toplevel",return_value=win):
            a.create_input_blocker()
        a.app.get_virtual_screen_rect.assert_called()
        self.assertTrue(any("3520x1380" in str(c) for c in win.geometry.call_args_list))

    def test_drawing_uses_canvas_local_coordinates_on_negative_origin(self):
        a=self.make_panel()
        a.pen_active=True
        a.pen_color="yellow"
        a.pen_width=5
        a.canvas=Mock()
        a.canvas.winfo_rootx.return_value=-1600
        a.canvas.winfo_rooty.return_value=-300
        a.last_x=-1500
        a.last_y=-250
        a.draw_global(-1450,-220)
        self.assertEqual(a.canvas.create_line.call_args.args,(100,50,150,80))

    def test_failed_transparency_and_destroy_keeps_window_owned(self):
        a=self.make_panel()
        win=Mock()
        win.wm_attributes.side_effect=mod.tk.TclError("mock transparency unsupported")
        win.destroy.side_effect=OSError("mock destroy failed")
        win.winfo_exists.return_value=True
        with patch.object(mod.tk,"Toplevel",return_value=win):
            with self.assertRaises(RuntimeError):
                a.create_overlay()
        self.assertIs(a.overlay,win)

    def test_failed_alpha_does_not_activate_opaque_blocker(self):
        a=self.make_panel()
        a.overlay=Mock()
        a.show_layer=Mock()
        a.schedule_toolbar_hide=Mock()
        win=Mock()
        def attr(key,value):
            if key=="-alpha": raise mod.tk.TclError("mock alpha unsupported")
        win.attributes.side_effect=attr
        with patch.object(mod.tk,"Toplevel",return_value=win):
            a.toggle_pencil()
        self.assertFalse(a.pen_active)
        a.show_layer.assert_not_called()

    def test_fast_stroke_jump_across_toolbar_does_not_bridge(self):
        a=self.make_panel()
        a.pen_active=True
        a.pen_color="yellow"
        a.pen_width=5
        a.canvas=Mock()
        a.toolbar_rect=(10,0,20,20)
        a.start_draw_event(SimpleNamespace(x=2,y=5,x_root=2,y_root=5))
        a.move_draw_event(SimpleNamespace(x=25,y=5,x_root=25,y_root=5))
        a.canvas.create_line.assert_not_called()

class SafetyEdges(unittest.TestCase):
    make_panel = GeometryRepros.make_panel

    def test_partial_window_retry_never_creates_second_owner(self):
        a=self.make_panel()
        first, second=Mock(),Mock()
        first.wm_attributes.side_effect=mod.tk.TclError("transparent")
        first.destroy.side_effect=[OSError("busy"),OSError("busy"),None]
        first.winfo_exists.return_value=True
        with patch.object(mod.tk,"Toplevel",side_effect=[first,second]) as factory, patch.object(mod.tk,"Canvas",return_value=Mock()):
            with self.assertRaises(RuntimeError): a.create_overlay()
            self.assertIs(a.overlay,first)
            with self.assertRaises(RuntimeError): a.create_overlay()
            self.assertEqual(factory.call_count,1)
            a.create_overlay()
            self.assertIs(a.overlay,second)
            self.assertEqual(factory.call_count,2)
            self.assertFalse(a._incomplete_layers)

    def test_partial_bind_failure_releases_blocker(self):
        a=self.make_panel()
        win=Mock()
        win.bind.side_effect=mod.tk.TclError("bind")
        with patch.object(mod.tk,"Toplevel",return_value=win):
            with self.assertRaises(RuntimeError): a.create_input_blocker()
        self.assertIsNone(a.input_blocker)
        win.destroy.assert_called_once()
        win.deiconify.assert_not_called()

    def test_invalid_virtual_extent_is_rejected(self):
        a=self.make_panel()
        a.app.get_virtual_screen_rect.return_value=(-100,0,0,50)
        win=Mock()
        with patch.object(mod.tk,"Toplevel",return_value=win):
            with self.assertRaises(RuntimeError): a.create_overlay()
        self.assertIsNone(a.overlay)
        win.destroy.assert_called_once()

    def test_direct_restore_mismatch_disables_pen_before_blocker(self):
        a=self.make_panel()
        a.overlay,a.canvas,a.input_blocker=Mock(),Mock(),Mock()
        a.pen_active=True
        a.input_blocker.state.return_value="withdrawn"
        a.mouse_is_down=True
        a._pen_generation=17
        a._verify_layer_geometry=Mock(side_effect=RuntimeError("mismatch"))
        self.assertFalse(a.show_layer())
        self.assertFalse(a.pen_active)
        self.assertFalse(a.mouse_is_down)
        self.assertEqual(a._pen_generation,18)
        a.input_blocker.deiconify.assert_not_called()
        a.overlay.withdraw.assert_called_once()
        a.input_blocker.withdraw.assert_called_once()

    def test_stale_show_cancelled_during_idle(self):
        a=self.make_panel()
        a.overlay,a.canvas,a.input_blocker=Mock(),Mock(),Mock()
        a.pen_active=True
        a._pen_generation=3
        def verify(*args):
            a.put_down_pencil()
        a._verify_layer_geometry=verify
        self.assertFalse(a.show_layer())
        self.assertFalse(a.pen_active)
        self.assertEqual(a._pen_generation,4)
        a.input_blocker.deiconify.assert_not_called()

    def test_withdraw_destroy_failure_preserves_blocker_and_disables_pen(self):
        a=self.make_panel()
        a.pen_active=True
        win=a.input_blocker=Mock()
        win.withdraw.side_effect=OSError("withdraw")
        win.destroy.side_effect=OSError("destroy")
        win.winfo_exists.return_value=True
        a.app.log_exception.side_effect=OSError("logger")
        a.put_down_pencil()
        self.assertFalse(a.pen_active)
        self.assertIs(a.input_blocker,win)
        self.assertIn("input_blocker",a._incomplete_layers)
        a.toggle_pencil()
        self.assertFalse(a.pen_active)
        self.assertIs(a.input_blocker,win)

    def test_segment_intersection_diagonal_and_empty(self):
        a=self.make_panel()
        a.toolbar_rect=(-10,-10,10,10)
        a.bubble_rect=(0,0,0,0)
        self.assertTrue(a._stroke_crosses_controls(-20,-20,20,20))
        self.assertTrue(a._stroke_crosses_controls(20,0,-20,0))
        self.assertTrue(a._stroke_crosses_controls(0,-20,0,20))
        self.assertTrue(a._stroke_crosses_controls(-20,10,20,10))
        self.assertFalse(a._stroke_crosses_controls(-20,-20,20,-11))
        self.assertFalse(a._stroke_crosses_controls(-21,0,0,20))
        a.toolbar_rect=(0,0,0,0)
        self.assertFalse(a._stroke_crosses_controls(-20,-20,20,20))

    def test_crossing_stress_and_resume(self):
        a=self.make_panel()
        a.pen_active=True
        a.pen_color="yellow"
        a.pen_width=5
        a.canvas=Mock()
        a.canvas.winfo_rootx.return_value=-100
        a.canvas.winfo_rooty.return_value=-50
        a.toolbar_rect=(10,0,20,20)
        def e(x,y): return SimpleNamespace(x=x,y=y,x_root=x,y_root=y)
        for _ in range(500):
            a.start_draw_event(e(0,5))
            a.move_draw_event(e(25,5))
            a.move_draw_event(e(35,5))
            a.end_draw_event()
        self.assertEqual(a.canvas.create_line.call_count,500)
        self.assertTrue(all(c.args==(125,55,135,55) for c in a.canvas.create_line.call_args_list))
        self.assertFalse(a.mouse_is_down)

    def test_geometry_change_deactivates_and_hides(self):
        a=self.make_panel()
        a.pen_active=True
        a.overlay,a.input_blocker=Mock(),Mock()
        a._layer_rect=(0,0,100,100)
        a.keep_controls_on_top()
        self.assertFalse(a.pen_active)
        a.overlay.withdraw.assert_called_once()
        a.input_blocker.withdraw.assert_called_once()

    def test_geometry_query_failure_deactivates(self):
        a=self.make_panel()
        a.pen_active=True
        a.overlay,a.input_blocker=Mock(),Mock()
        a._layer_rect=(0,0,100,100)
        a.app.get_virtual_screen_rect.side_effect=OSError("metrics")
        a.keep_controls_on_top()
        self.assertFalse(a.pen_active)
        a.input_blocker.withdraw.assert_called_once()

class DeferredGeometry(unittest.TestCase):
    make_panel = GeometryRepros.make_panel

    def pending(self):
        a=self.make_panel()
        a.overlay,a.canvas,a.input_blocker=Mock(),Mock(),Mock()
        a.overlay.state.return_value="normal"
        a.input_blocker.state.return_value="withdrawn"
        a.canvas.winfo_ismapped.return_value=False
        a._verify_layer_geometry=Mock()
        a.pen_active=True
        a._pen_generation=4
        self.assertTrue(a.show_layer())
        self.assertTrue(a._layer_show_pending)
        a.input_blocker.deiconify.assert_not_called()
        return a

    def test_timeout_keeps_blocker_hidden(self):
        a=self.pending()
        for _ in range(20):
            a.root.after.call_args.args[1]()
        self.assertFalse(a.pen_active)
        self.assertFalse(a._layer_show_pending)
        a.input_blocker.deiconify.assert_not_called()

    def test_stale_callback_cannot_map_new_activation(self):
        a=self.pending()
        stale=a.root.after.call_args.args[1]
        a.put_down_pencil()
        a.pen_active=True
        a._pen_generation+=1
        self.assertTrue(a.show_layer())
        token=a._layer_show_token
        a.root.after.reset_mock()
        stale()
        self.assertTrue(a._layer_show_pending)
        self.assertEqual(a._layer_show_token,token)
        a.root.after.assert_not_called()
        a.input_blocker.deiconify.assert_not_called()

    def test_external_withdraw_suspends_pending_blocker(self):
        a=self.pending()
        a.overlay.state.return_value="withdrawn"
        a.root.after.call_args.args[1]()
        self.assertFalse(a._layer_show_pending)
        a.input_blocker.deiconify.assert_not_called()

    def test_failed_scheduler_disables_pen(self):
        a=self.pending()
        a.root.after.side_effect=RuntimeError("after failed")
        a.root.after.call_args.args[1]()
        self.assertFalse(a.pen_active)
        a.input_blocker.deiconify.assert_not_called()

    def test_moved_canvas_does_not_draw_and_disables_pen(self):
        a=self.make_panel()
        a.pen_active=True
        a.canvas=Mock()
        a.canvas.winfo_rootx.return_value=5
        a.canvas.winfo_rooty.return_value=0
        a._layer_rect=(0,0,100,100)
        a.last_x,a.last_y=0,0
        a.draw_global(20,20)
        a.canvas.create_line.assert_not_called()
        self.assertFalse(a.pen_active)

    def test_alpha_readback_failure_disables_and_hides(self):
        a=self.pending()
        a.canvas.winfo_ismapped.return_value=True
        x,y,w,h=a.app.get_virtual_screen_rect.return_value
        a.canvas.winfo_rootx.return_value=x
        a.canvas.winfo_rooty.return_value=y
        a.canvas.winfo_width.return_value=w
        a.canvas.winfo_height.return_value=h
        a.input_blocker.attributes.return_value=1.0
        a.root.after.call_args.args[1]()
        self.assertFalse(a.pen_active)
        a.input_blocker.withdraw.assert_called_once()

class RealTkGeometry(unittest.TestCase):
    def test_small_negative_origin_and_synthetic_stroke_relocation(self):
        root=mod.tk.Tk()
        root.withdraw()
        a=None
        try:
            app=Mock()
            app.root=root
            app._exiting=False
            app.running=True
            app.gui_thread_ident=mod.threading.get_ident()
            app.get_virtual_screen_rect.return_value=(-35,-25,120,80)
            a=mod.AnnotationOverlay(app,initialize=False)
            app.annotation_overlay=a
            a.install_escape_shortcut=Mock()
            a.make_window_not_recorded=Mock(return_value=True)
            a.schedule_toolbar_hide=Mock()
            a.toggle_pencil()
            # Run the real Tk event loop in the isolated test only.
            root.after(100,root.quit)
            root.mainloop()
            self.assertTrue(a.pen_active,app.log_exception.call_args_list)
            self.assertFalse(a._layer_show_pending)
            self.assertAlmostEqual(float(a.input_blocker.attributes("-alpha")),0.01,places=2)
            self.assertEqual((a.canvas.winfo_rootx(),a.canvas.winfo_rooty(),a.canvas.winfo_width(),a.canvas.winfo_height()),(-35,-25,120,80))
            # Direct synthetic event generation: no cursor movement or global hooks.
            a.canvas.event_generate("<ButtonPress-1>",x=45,y=35,rootx=10,rooty=10)
            a.canvas.event_generate("<B1-Motion>",x=65,y=45,rootx=30,rooty=20)
            a.canvas.event_generate("<ButtonRelease-1>",x=65,y=45,rootx=30,rooty=20)
            items=a.canvas.find_all()
            self.assertEqual(len(items),1)
            self.assertEqual(a.canvas.coords(items[0]),[45,35,65,45])
            a.put_down_pencil()
            app.get_virtual_screen_rect.return_value=(-15,-5,120,80)
            a.toggle_pencil()
            # Run the real Tk event loop in the isolated test only.
            root.after(100,root.quit)
            root.mainloop()
            self.assertTrue(a.pen_active,app.log_exception.call_args_list)
            self.assertFalse(a._layer_show_pending)
            self.assertEqual(a.canvas.coords(items[0]),[25,15,45,25])
            a.put_down_pencil()
            self.assertEqual(a.input_blocker.state(),"withdrawn")
            self.assertEqual(a.overlay.state(),"withdrawn")
        finally:
            if a is not None: a.destroy()
            root.destroy()

if __name__=="__main__":
    unittest.main(verbosity=2)
