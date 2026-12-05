"""v86 screenshot ownership/diagnostic RED. No physical capture or clipboard."""
import unittest
from unittest.mock import Mock,patch
from queue import Queue
from screen_recorder.app import ScreenRecorderProWin11
import screen_recorder.mixins.screenshots_hotkeys as shots

class ScreenshotRepros(unittest.TestCase):
    def owner(self):
        a=object.__new__(ScreenRecorderProWin11)
        a.running=True
        a._exiting=False
        a.capture_selection_active=False
        a._screenshot_in_progress=True
        a._screenshot_frozen_image=None
        a._screenshot_frozen_screen_rect=None
        a._screenshot_snapshot_captured_perf=None
        a.screenshot_prepare_thread=None
        a.screenshot_thread=None
        a.screenshot_status_var=Mock()
        a.screenshot_hotkey_var=Mock()
        a.screenshot_hotkey_var.get.return_value="print screen"
        a.status_var=Mock()
        a.root=Mock()
        a.diagnostic_log=Mock()
        a.log_exception=Mock()
        a.hotkey_action_queue=Queue()
        a.annotation_overlay=None
        a.tray_icon=None
        a._screenshot_restore_main_window=False
        a._screenshot_restore_settings_window=False
        a.show_result_after_screenshot=False
        a.get_virtual_screen_rect=Mock(return_value=(0,0,20,20))
        a._hide_ui_for_screenshot=Mock()
        a._restore_ui_after_screenshot=Mock()
        a._copy_image_to_windows_clipboard=Mock()
        return a

    def request(self,a):
        a._screenshot_in_progress=False
        with patch.object(shots,"PIL_AVAILABLE",True),patch.object(shots,"ImageGrab",Mock()),patch.object(shots,"Image",Mock()),patch.object(shots,"ImageTk",Mock()):
            a.take_screenshot()

    def test_request_log_failure_does_not_prevent_scheduling(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        try:self.request(a)
        except OSError:pass
        a._hide_ui_for_screenshot.assert_called_once()
        a.root.after.assert_called_once()

    def test_failed_scheduler_restores_ui_and_busy_flag(self):
        a=self.owner()
        a.root.after.side_effect=RuntimeError("after failed")
        try:self.request(a)
        except RuntimeError:pass
        self.assertFalse(a._screenshot_in_progress)
        a._restore_ui_after_screenshot.assert_called_once()

    def test_snapshot_rect_failure_finishes_request(self):
        a=self.owner()
        a.get_virtual_screen_rect.side_effect=RuntimeError("rect")
        try:a._start_screenshot_snapshot_worker()
        except RuntimeError:pass
        self.assertFalse(a._screenshot_in_progress)
        a._restore_ui_after_screenshot.assert_called_once()

    def test_snapshot_start_log_failure_does_not_prevent_worker(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        with patch.object(shots.threading,"Thread") as thread:
            try:a._start_screenshot_snapshot_worker()
            except OSError:pass
            thread.return_value.start.assert_called_once()

    def test_snapshot_thread_start_and_logger_failure_finishes_request(self):
        a=self.owner()
        a.log_exception.side_effect=OSError("logger")
        with patch.object(shots.threading,"Thread") as thread:
            thread.return_value.start.side_effect=RuntimeError("start")
            try:a._start_screenshot_snapshot_worker()
            except OSError:pass
        self.assertFalse(a._screenshot_in_progress)
        self.assertIsNone(a.screenshot_prepare_thread)
        a._restore_ui_after_screenshot.assert_called_once()

    def test_snapshot_success_logging_failure_does_not_replace_success(self):
        a=self.owner()
        image=Mock()
        image.size=(20,20)
        a.diagnostic_log.side_effect=OSError("logger")
        with patch.object(shots.ImageGrab,"grab",return_value=image):
            try:a._capture_screenshot_snapshot_worker((0,0,20,20))
            except OSError:pass
        self.assertEqual(a.hotkey_action_queue.qsize(),1)
        result=a.hotkey_action_queue.get_nowait()
        self.assertEqual(result[:2],("screenshot_snapshot_ready",True))
        self.assertIs(result[2],image)
        image.close.assert_not_called()

    def test_snapshot_error_logging_failure_still_delivers_primary_failure(self):
        a=self.owner()
        a.log_exception.side_effect=OSError("logger")
        a.diagnostic_log.side_effect=OSError("diagnostic")
        with patch.object(shots.ImageGrab,"grab",side_effect=RuntimeError("capture fixture failure")):
            try:a._capture_screenshot_snapshot_worker((0,0,20,20))
            except OSError:pass
        self.assertEqual(a.hotkey_action_queue.qsize(),1)
        result=a.hotkey_action_queue.get_nowait()
        self.assertEqual(result[:2],("screenshot_snapshot_ready",False))
        self.assertIn("capture fixture failure",result[-1])

    def test_clipboard_success_logging_failure_does_not_report_failure(self):
        a=self.owner()
        a.diagnostic_log.side_effect=OSError("logger")
        image=Mock();image.size=(10,10)
        snapshot=Mock();snapshot.size=(20,20);snapshot.crop.return_value=image
        a.apply_screenshot_annotations=Mock(return_value=0)
        a.get_screenshot_snapshot_crop_box=Mock(return_value=(0,0,10,10))
        a._take_screenshot_worker([0,0,10,10],snapshot,[0,0,20,20])
        a._copy_image_to_windows_clipboard.assert_called_once_with(image)
        self.assertEqual(a.hotkey_action_queue.get_nowait(),("screenshot_finished",True,[0,0,10,10],None))
        image.close.assert_called_once()
        snapshot.close.assert_called_once()

    def test_clipboard_error_logging_failure_still_delivers_primary_error(self):
        a=self.owner()
        a.log_exception.side_effect=OSError("logger")
        a._copy_image_to_windows_clipboard.side_effect=RuntimeError("clipboard fixture failure")
        image=Mock();image.size=(10,10)
        snapshot=Mock();snapshot.size=(20,20);snapshot.crop.return_value=image
        a.apply_screenshot_annotations=Mock(return_value=0)
        a.get_screenshot_snapshot_crop_box=Mock(return_value=(0,0,10,10))
        try:a._take_screenshot_worker([0,0,10,10],snapshot,[0,0,20,20])
        except OSError:pass
        self.assertEqual(a.hotkey_action_queue.qsize(),1)
        self.assertEqual(a.hotkey_action_queue.get_nowait(),("screenshot_finished",False,[0,0,10,10],"clipboard fixture failure"))
        image.close.assert_called_once()
        snapshot.close.assert_called_once()

    def test_finish_status_failure_does_not_skip_other_status_and_restore(self):
        a=self.owner()
        a.screenshot_status_var.set.side_effect=RuntimeError("status")
        try:a._finish_screenshot_capture(True,[0,0,10,10])
        except RuntimeError:pass
        self.assertFalse(a._screenshot_in_progress)
        a.status_var.set.assert_called_once()
        a._restore_ui_after_screenshot.assert_called_once_with(success=True)

    def test_restore_failure_main_does_not_skip_settings(self):
        a=self.owner()
        del a._restore_ui_after_screenshot
        a._screenshot_restore_main_window=True
        a._screenshot_restore_settings_window=True
        a.settings_window=Mock()
        a.settings_window.winfo_exists.return_value=True
        a.root.deiconify.side_effect=RuntimeError("root")
        try:a._restore_ui_after_screenshot()
        except RuntimeError:pass
        a.settings_window.deiconify.assert_called_once()
        self.assertFalse(a._screenshot_restore_settings_window)

    def test_shutdown_restore_does_not_reopen_overlay_or_settings(self):
        a=self.owner()
        del a._restore_ui_after_screenshot
        a._exiting=True
        a.running=False
        a._screenshot_restore_main_window=True
        a._screenshot_restore_settings_window=True
        a.annotation_overlay=Mock()
        a.annotation_overlay.pen_active=False
        a.settings_window=Mock()
        a.settings_window.winfo_exists.return_value=True
        a._restore_ui_after_screenshot()
        a.root.deiconify.assert_not_called()
        a.annotation_overlay.show_bubble_only.assert_not_called()
        a.settings_window.deiconify.assert_not_called()
        self.assertFalse(a._screenshot_restore_main_window)
        self.assertFalse(a._screenshot_restore_settings_window)

    def test_control_snapshot_transfers_owner_to_queue(self):
        a=self.owner()
        image=Mock();image.size=(20,20)
        with patch.object(shots.ImageGrab,"grab",return_value=image):
            a._capture_screenshot_snapshot_worker((0,0,20,20))
        result=a.hotkey_action_queue.get_nowait()
        self.assertEqual(result[:2],("screenshot_snapshot_ready",True))
        self.assertIs(result[2],image)
        image.close.assert_not_called()

class AdditionalScreenshotRepros(unittest.TestCase):
    owner = ScreenshotRepros.owner
    request = ScreenshotRepros.request

    def test_hide_exception_restores_and_releases(self):
        a = self.owner()
        a._hide_ui_for_screenshot.side_effect = RuntimeError("hide fixture")
        try: self.request(a)
        except RuntimeError: pass
        self.assertFalse(a._screenshot_in_progress)
        a._restore_ui_after_screenshot.assert_called_once_with(success=False)
        a.root.after.assert_not_called()

    def test_missing_rect_closes_detached_image(self):
        a = self.owner()
        image = Mock()
        a._screenshot_frozen_image = image
        a._start_screenshot_worker([0,0,10,10])
        image.close.assert_called_once()
        self.assertFalse(a._screenshot_in_progress)

    def test_failed_result_closes_unexpected_image(self):
        a = self.owner()
        image = Mock()
        a._handle_screenshot_snapshot_ready(False,image,[0,0,20,20],None,"fixture")
        image.close.assert_called_once()

    def test_selector_exception_releases_snapshot(self):
        a = self.owner()
        image = Mock()
        a.select_capture_region = Mock(side_effect=RuntimeError("selector fixture"))
        try: a._handle_screenshot_snapshot_ready(True,image,[0,0,20,20],1,None)
        except RuntimeError: pass
        image.close.assert_called_once()
        self.assertFalse(a._screenshot_in_progress)
        a._restore_ui_after_screenshot.assert_called_once_with(success=False)

    def test_cancel_diagnostic_failure_restores(self):
        a = self.owner()
        a.diagnostic_log.side_effect = OSError("logger")
        try: a._after_screenshot_region_selected(None,{"status":"cancelled"})
        except OSError: pass
        a._restore_ui_after_screenshot.assert_called_once()
        self.assertFalse(a._screenshot_in_progress)

    def test_clipboard_diagnostic_format_failure_preserves_success(self):
        a = self.owner()
        image = Mock(); image.size=(10,10)
        snapshot = Mock(); snapshot.size=(20,20); snapshot.crop.return_value=image
        a.apply_screenshot_annotations=Mock(return_value=1)
        a.get_screenshot_snapshot_crop_box=Mock(return_value=(0,0,10,10))
        a._take_screenshot_worker([0,0,10,10],snapshot,[0,0,20,20],annotations=[{"width":"bad"}])
        self.assertEqual(a.hotkey_action_queue.get_nowait(),("screenshot_finished",True,[0,0,10,10],None))
        image.close.assert_called_once()
        snapshot.close.assert_called_once()

    def test_copy_thread_start_failure_releases_on_logger_failure(self):
        a = self.owner()
        image=Mock()
        a._screenshot_frozen_image=image
        a._screenshot_frozen_screen_rect=[0,0,20,20]
        a.log_exception.side_effect=OSError("logger")
        with patch.object(shots.threading,"Thread") as thread:
            thread.return_value.start.side_effect=RuntimeError("start")
            try: a._start_screenshot_worker([0,0,10,10])
            except OSError: pass
        image.close.assert_called_once()
        self.assertIsNone(a.screenshot_thread)
        self.assertFalse(a._screenshot_in_progress)

    def test_overlay_show_failure_does_not_skip_feedback(self):
        a=self.owner()
        del a._restore_ui_after_screenshot
        a.annotation_overlay=Mock()
        a.annotation_overlay.pen_active=False
        a.annotation_overlay.toolbar_pinned=True
        a.annotation_overlay.show_bubble_only.side_effect=RuntimeError("overlay")
        a._restore_ui_after_screenshot(success=True)
        a.annotation_overlay.show_toolbar.assert_called_once()
        a.annotation_overlay.show_screenshot_feedback.assert_called_once_with(success=True)

    def test_duplicate_scheduled_callback_does_not_start_second_worker(self):
        a=self.owner()
        self.request(a)
        callback=a.root.after.call_args.args[1]
        with patch.object(shots.threading,"Thread") as thread:
            callback()
            callback()
            thread.return_value.start.assert_called_once()

    def test_stale_scheduled_callback_after_finish_cannot_start_worker(self):
        a=self.owner()
        self.request(a)
        callback=a.root.after.call_args.args[1]
        a._finish_screenshot_capture(False,None,"fixture")
        self.request(a)
        with patch.object(shots.threading,"Thread") as thread:
            callback()
            thread.assert_not_called()

    def test_reentrant_status_cannot_start_new_request_during_finish(self):
        a=self.owner()
        a.screenshot_status_var.set.side_effect=lambda *args: a.take_screenshot() if not a._screenshot_in_progress else None
        with patch.object(shots,"PIL_AVAILABLE",True),patch.object(shots,"ImageGrab",Mock()),patch.object(shots,"Image",Mock()),patch.object(shots,"ImageTk",Mock()):
            a._finish_screenshot_capture(True,[0,0,10,10])
        a.root.after.assert_not_called()
        self.assertFalse(a._screenshot_in_progress)


class DeliveryScreenshotRepros(unittest.TestCase):
    owner = ScreenshotRepros.owner
    request = ScreenshotRepros.request

    def snapshot_job(self, a):
        self.request(a)
        with patch.object(shots.threading,"Thread") as thread:
            a.root.after.call_args.args[1]()
            return thread.call_args.kwargs["target"], thread.call_args.kwargs["args"]

    def test_queue_put_failure_recovers_success_on_gui_poll(self):
        a=self.owner()
        a._open_screenshot_region_selector=Mock()
        target,args=self.snapshot_job(a)
        image=Mock(); image.size=(20,20)
        a.hotkey_action_queue.put=Mock(side_effect=OSError("queue put"))
        a.hotkey_action_queue.put_nowait=Mock(side_effect=OSError("queue put"))
        with patch.object(shots.ImageGrab,"grab",return_value=image):
            try: target(*args)
            except OSError: pass
        a.process_hotkey_actions()
        self.assertIs(a._screenshot_frozen_image,image)
        a._open_screenshot_region_selector.assert_called_once()
        image.close.assert_not_called()

    def test_queue_put_failure_preserves_clipboard_outcome(self):
        a=self.owner()
        a.select_capture_region=Mock()
        target,args=self.snapshot_job(a)
        snapshot=Mock(); snapshot.size=(20,20)
        image=Mock(); image.size=(10,10)
        snapshot.crop.return_value=image
        with patch.object(shots.ImageGrab,"grab",return_value=snapshot):
            target(*args)
        a.process_hotkey_actions()
        cb=a.select_capture_region.call_args.kwargs["on_result"]
        with patch.object(shots.threading,"Thread") as thread:
            cb([0,0,10,10],{})
            target,args=thread.call_args.kwargs["target"],thread.call_args.kwargs["args"]
        a.hotkey_action_queue.put=Mock(side_effect=OSError("queue put"))
        a.hotkey_action_queue.put_nowait=Mock(side_effect=OSError("queue put"))
        with patch.object(a,"apply_screenshot_annotations",return_value=0):
            try: target(*args)
            except OSError: pass
        a.process_hotkey_actions()
        self.assertFalse(a._screenshot_in_progress)
        a._restore_ui_after_screenshot.assert_called_once_with(success=True)
        a._copy_image_to_windows_clipboard.assert_called_once_with(image)
        image.close.assert_called_once()
        snapshot.close.assert_called_once()

    def test_duplicate_snapshot_result_does_not_close_current_image(self):
        a=self.owner()
        a._open_screenshot_region_selector=Mock()
        target,args=self.snapshot_job(a)
        image=Mock(); image.size=(20,20)
        with patch.object(shots.ImageGrab,"grab",return_value=image):
            target(*args)
        event=a.hotkey_action_queue.get_nowait()
        a.hotkey_action_queue.put(event)
        a.hotkey_action_queue.put(event)
        a.process_hotkey_actions()
        a._open_screenshot_region_selector.assert_called_once()
        image.close.assert_not_called()

    def test_shutdown_before_worker_entry_skips_capture(self):
        a=self.owner()
        target,args=self.snapshot_job(a)
        a.running=False; a._exiting=True
        image=Mock(); image.size=(20,20)
        with patch.object(shots.ImageGrab,"grab",return_value=image) as grab:
            target(*args)
            grab.assert_not_called()

    def test_shutdown_during_capture_closes_unpublished_image(self):
        a=self.owner()
        target,args=self.snapshot_job(a)
        image=Mock(); image.size=(20,20)
        def grab(*args,**kw):
            a._exiting=True; a.running=False
            return image
        with patch.object(shots.ImageGrab,"grab",side_effect=grab):
            target(*args)
        image.close.assert_called_once()
        self.assertTrue(a.hotkey_action_queue.empty())

    def test_selector_start_failure_reports_primary_error_even_with_logger_failure(self):
        import screen_recorder.mixins.capture_region_ui as selector
        a=self.owner()
        a.log_exception.side_effect=OSError("logger")
        a.diagnostic_log.side_effect=OSError("logger")
        result=Mock()
        with patch.object(selector.tk,"Toplevel",side_effect=RuntimeError("selector fixture")):
            try: a.select_capture_region(on_result=result,purpose="screenshot")
            except OSError: pass
        result.assert_called_once()
        self.assertEqual(result.call_args.args[1]["status"],"selector_error")
        self.assertIn("selector fixture",result.call_args.args[1]["error"])

    def test_shutdown_during_snapshot_diagnostic_does_not_start_worker(self):
        a=self.owner()
        self.request(a)
        def stop(*args,**kw):
            a.running=False; a._exiting=True
        a.diagnostic_log.side_effect=stop
        with patch.object(shots.threading,"Thread") as thread:
            a.root.after.call_args.args[1]()
            thread.assert_not_called()

    def test_bad_cancel_dimensions_do_not_strand_image(self):
        a=self.owner()
        image=Mock()
        a._screenshot_frozen_image=image
        try: a._after_screenshot_region_selected(None,{"status":"too_small","width":"bad"})
        except ValueError: pass
        self.assertFalse(a._screenshot_in_progress)
        image.close.assert_called_once()
        a._restore_ui_after_screenshot.assert_called_once()

    def test_real_pil_pixels_annotations_and_crop_with_mock_clipboard(self):
        from PIL import Image
        a=self.owner()
        a.select_capture_region=Mock()
        target,args=self.snapshot_job(a)
        snapshot=Image.new("RGB",(20,20),(255,255,255))
        with patch.object(shots.ImageGrab,"grab",return_value=snapshot):
            target(*args)
        a.process_hotkey_actions()
        cb=a.select_capture_region.call_args.kwargs["on_result"]
        observed=[]
        def copy(image):
            observed.append((image.size,image.getpixel((1,1))))
        a._copy_image_to_windows_clipboard.side_effect=copy
        with patch.object(shots.threading,"Thread") as thread:
            cb([0,0,10,10],{"annotations":[{"tool":"draw","points":[[1,1]],"color":"#ff0000","width":2}]})
            target,args=thread.call_args.kwargs["target"],thread.call_args.kwargs["args"]
        target(*args)
        a.process_hotkey_actions()
        self.assertEqual(observed,[((10,10),(255,0,0))])
        self.assertFalse(a._screenshot_in_progress)
        with self.assertRaises(ValueError): snapshot.getpixel((0,0))


if __name__=="__main__":
    unittest.main(verbosity=2)
