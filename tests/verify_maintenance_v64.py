"""v64 focused regressions: failures, real Tk selector events and shutdown ownership."""
from pathlib import Path
import tempfile
import threading
import queue
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
import tkinter as tk

from screen_recorder.app import ScreenRecorderProWin11 as App
from screen_recorder.components.selector_state import new_selector_state
from screen_recorder.components import selector_events
from screen_recorder import shared as s


class HotkeyQueue(unittest.TestCase):
    def test_logging_failure_does_not_drop_action(self):
        app=object.__new__(App)
        app._exiting=False
        app.hotkey_action_queue=queue.Queue()
        app.diagnostic_log=Mock(side_effect=OSError("log disk locked"))
        app.log_exception=Mock()
        app.enqueue_hotkey_action("record")
        self.assertEqual(app.hotkey_action_queue.get_nowait(),"record")

    def test_closed_app_rejects_late_action(self):
        app=object.__new__(App)
        app._exiting=True
        app.hotkey_action_queue=queue.Queue()
        app.enqueue_hotkey_action("record")
        self.assertTrue(app.hotkey_action_queue.empty())


class ProcessCleanup(unittest.TestCase):
    def test_shutdown_continues_after_one_broken_cleanup(self):
        app=object.__new__(App)
        app.child_processes_lock=threading.Lock()
        first,second=Mock(),Mock()
        app.child_processes={first,second}
        app._process_meta={}
        app.log_exception=Mock()
        app.diagnostic_log=Mock()
        def terminate(process, **kwargs):
            if process is first:
                raise OSError("poll failed")
            app.child_processes.discard(process)
        app.terminate_process_tree=Mock(side_effect=terminate)
        app.force_shutdown_child_processes()
        self.assertEqual(app.child_processes,{first})
        self.assertTrue(app._process_shutdown_started)
        self.assertEqual(app.terminate_process_tree.call_count,2)
        app.log_exception.assert_called()

    def test_late_child_remains_owned_when_termination_fails(self):
        app=object.__new__(App)
        app.child_processes_lock=threading.Lock()
        app.child_processes=set(); app._process_meta={}
        app._process_shutdown_started=True
        child=Mock()
        app.terminate_process_tree=Mock()
        app.log_exception=Mock()
        app.register_child_process(child)
        self.assertIn(child,app.child_processes)
        app.terminate_process_tree.assert_called_once_with(child,name="late_registration")


class SelectorEvents(unittest.TestCase):
    def test_state_factory_has_no_shared_mutable_members(self):
        a=new_selector_state("#ffffff","#ff0000",5,4)
        b=new_selector_state("#ffffff","#ff0000",5,4)
        a["active_global_points"].append([1,2])
        a["tool_sizes"]["draw"]=8
        self.assertEqual(b["active_global_points"],[])
        self.assertEqual(b["tool_sizes"]["draw"],5)

    def test_real_selector_draw_arrow_undo_and_reverse_drag(self):
        # Use a synthetic frozen image, not a desktop screenshot.
        from PIL import Image
        root=tk.Tk(); root.withdraw()
        owner=object.__new__(App); owner.root=root
        owner.is_recording=False; owner.settings={"screenshot_toolbar_x":100,"screenshot_toolbar_y":100}
        owner.diagnostic_log=Mock(); owner.log_exception=Mock(); owner.schedule_save_settings=Mock()
        result=[]
        image=Image.new("RGB",(800,600),"#224466")
        try:
            owner.select_capture_region(purpose="screenshot",screen_rect=(0,0,800,600),
                background_image=image,enable_annotations=True,
                on_result=lambda region,details:result.append((region,details)))
            root.update()
            sel=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
            canvas=next(w for w in sel.winfo_children() if isinstance(w,tk.Canvas))
            def mouse(event,x,y):
                canvas.event_generate(event,x=x,y=y)
                root.update()
            def click(tag):
                box=canvas.bbox(tag)
                self.assertIsNotNone(box,tag)
                x=(box[0]+box[2])//2; y=(box[1]+box[3])//2
                mouse("<ButtonPress-1>",x,y); mouse("<ButtonRelease-1>",x,y)
            click("capture_tool_draw")
            mouse("<ButtonPress-1>",100,350); mouse("<B1-Motion>",150,375); mouse("<ButtonRelease-1>",150,375)
            click("capture_tool_arrow")
            mouse("<ButtonPress-1>",200,350); mouse("<B1-Motion>",275,400); mouse("<ButtonRelease-1>",275,400)
            self.assertEqual(len(canvas.find_withtag("capture_annotation")),2)
            click("capture_tool_undo")
            self.assertEqual(len(canvas.find_withtag("capture_annotation")),1)
            click("capture_tool_select")
            mouse("<ButtonPress-1>",500,550); mouse("<B1-Motion>",300,300); mouse("<ButtonRelease-1>",300,300)
            self.assertEqual(len(result),1)
            region,details=result[0]
            self.assertEqual(tuple(region),(300,300,200,250))
            self.assertEqual(details["annotation_count"],1)
            self.assertEqual(details["annotations"][0]["tool"],"draw")
            self.assertFalse(owner.log_exception.called)
        finally:
            image.close()
            root.destroy()
            import gc
            gc.collect()


if __name__=="__main__":
    unittest.main(verbosity=2)
