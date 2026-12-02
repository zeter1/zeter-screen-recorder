import threading
import subprocess
import sys
import time
import io
import queue
import unittest
from unittest.mock import Mock, patch
from types import SimpleNamespace
from screen_recorder.components.webcam_preview import WebcamPreviewWindow as W
from screen_recorder.mixins.overlay_controls import OverlayControlsMixin as O
from screen_recorder.mixins.settings import SettingsMixin as S

def preview():
    w = object.__new__(W)
    w.app = Mock()
    w.root = Mock()
    w.window = Mock()
    w.canvas = None
    w.fullscreen = False
    w._closing = False
    w.stop_event = threading.Event()
    w.frame_queue = queue.Queue(maxsize=1)
    w.status_queue = queue.Queue(maxsize=1)
    w._delivery_lock = threading.Lock()
    w.frame_job = None
    w.latest_frame = w.latest_photo = None
    w.capture = w.ffmpeg_process = w.capture_thread = w.ffmpeg_reader = None
    w.camera_index = 4
    w.device_name = "fake"
    w.device_names = ("fake",)
    w.ffmpeg_path = "fake-ffmpeg"
    w.ffmpeg_frame_width = w.ffmpeg_frame_height = 2
    w.save_geometry = Mock()
    w.render_status_message = Mock()
    w.render_latest_frame = Mock()
    w.cv2 = Mock()
    w.cv2.VideoCapture.return_value = cap = Mock()
    cap.isOpened.return_value = True
    w.app.get_selected_webcam_index.return_value = 9
    return w, cap

class WebcamLifecycle(unittest.TestCase):
    def test_worker_status_never_calls_tk(self):
        w, _ = preview()
        t = threading.Thread(target=w.set_status_threadsafe, args=("ready",))
        t.start(); t.join(1)
        self.assertFalse(t.is_alive())
        w.root.after.assert_not_called()
        w.schedule_frame_update()
        self.assertEqual(w.status_message, "ready")

    def test_close_does_not_release_or_join_on_gui(self):
        w, cap = preview()
        w.capture = cap
        w.capture_thread = Mock()
        w.capture_thread.is_alive.return_value = True
        w.ffmpeg_process = Mock()
        w.close()
        cap.release.assert_not_called()
        w.capture_thread.join.assert_not_called()
        w.app.terminate_process_tree.assert_not_called()
        self.assertTrue(w.stop_event.is_set())
        self.assertIsNone(w.window)

    def test_cancelled_frame_not_queued(self):
        w, _ = preview()
        w.stop_event.set()
        w.queue_frame(object())
        self.assertTrue(w.frame_queue.empty())

    def test_camera_index_snapshot_and_no_bad_color_frame(self):
        w, cap = preview()
        def read():
            w.stop_event.set()
            return True, object()
        cap.read.side_effect = read
        w.cv2.cvtColor.side_effect = ValueError("conversion")
        w.capture_loop_opencv()
        w.app.get_selected_webcam_index.assert_not_called()
        self.assertEqual(w.cv2.VideoCapture.call_args.args[0], 4)
        self.assertTrue(w.frame_queue.empty())
        cap.release.assert_called_once()

    def test_failed_release_prevents_fallback(self):
        w, cap = preview()
        cap.read.side_effect = RuntimeError("read")
        cap.release.side_effect = RuntimeError("release")
        w.capture_loop_ffmpeg = Mock()
        w.capture_loop()
        w.capture_loop_ffmpeg.assert_not_called()
        self.assertIs(w.capture, cap)

    def test_reopen_blocked_while_old_worker_alive(self):
        w, _ = preview()
        w.window = None
        w.capture_thread = Mock()
        w.capture_thread.is_alive.return_value = True
        a = object.__new__(O)
        a.webcam_preview = w
        a.annotation_overlay = None
        a.status_var = Mock()
        with patch("screen_recorder.mixins.overlay_controls.WebcamPreviewWindow") as new:
            a.toggle_webcam_preview()
        new.assert_not_called()
        self.assertIs(a.webcam_preview, w)

    def test_old_close_does_not_clear_busy_owner(self):
        w, _ = preview()
        w.capture_thread = Mock()
        w.capture_thread.is_alive.return_value = True
        a = object.__new__(O)
        a.webcam_preview = w
        a.annotation_overlay = None
        a.status_var = Mock()
        a.on_webcam_preview_closed(w)
        self.assertIs(a.webcam_preview, w)

    def test_truncated_ffmpeg_frame_is_failure(self):
        w, _ = preview()
        w.app.get_selected_webcam_device_name.return_value = "fake"
        p = w.app.start_managed_process.return_value
        p.stdout.read.return_value = b"x"
        p.poll.return_value = 1
        self.assertFalse(w.capture_loop_ffmpeg())
        self.assertTrue(w.frame_queue.empty())

    def test_no_capture_started_after_cancel(self):
        w, _ = preview()
        w.stop_event.set()
        w.capture_loop()
        w.cv2.VideoCapture.assert_not_called()
        w.app.start_managed_process.assert_not_called()

    def test_no_endless_read_failures(self):
        w, cap = preview()
        count = 0
        def read():
            nonlocal count
            count += 1
            if count > 110:
                w.stop_event.set()
            return False, None
        cap.read.side_effect = read
        with patch("screen_recorder.components.webcam_preview.time.sleep"):
            w.capture_loop_opencv()
        self.assertLessEqual(count, 100)
        cap.release.assert_called_once()

    def test_bad_conversion_without_cancel_does_not_publish(self):
        w, cap = preview()
        calls = 0
        def read():
            nonlocal calls
            calls += 1
            if calls == 2:
                w.stop_event.set()
            return True, object()
        cap.read.side_effect = read
        w.cv2.cvtColor.side_effect = ValueError("conversion")
        w.capture_loop_opencv()
        self.assertEqual(w.cv2.cvtColor.call_count, 1)
        self.assertTrue(w.frame_queue.empty())

    def test_blocked_native_read_released_only_by_worker(self):
        w, cap = preview()
        entered = threading.Event()
        unblock = threading.Event()
        owners = []
        def read():
            entered.set()
            unblock.wait(3)
            return True, object()
        cap.read.side_effect = read
        cap.release.side_effect = lambda: owners.append(threading.get_ident())
        w.capture_thread = t = threading.Thread(target=w.capture_loop)
        t.start()
        try:
            self.assertTrue(entered.wait(1))
            w.close()
            self.assertTrue(w.has_pending_resources())
            self.assertTrue(t.is_alive())
            cap.release.assert_not_called()
        finally:
            unblock.set()
            t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(owners, [t.ident])
        self.assertFalse(w.has_pending_resources())
        self.assertTrue(w.frame_queue.empty())

    def test_blocked_native_constructor_not_reopened(self):
        w, cap = preview()
        entered = threading.Event()
        unblock = threading.Event()
        def constructor(*args):
            entered.set()
            unblock.wait(3)
            return cap
        w.cv2.VideoCapture.side_effect = constructor
        w.capture_thread = t = threading.Thread(target=w.capture_loop)
        t.start()
        try:
            self.assertTrue(entered.wait(1))
            w.close()
            self.assertTrue(w.has_pending_resources())
            self.assertIsNone(w.capture)
        finally:
            unblock.set()
            t.join(3)
        self.assertFalse(t.is_alive())
        cap.read.assert_not_called()
        cap.release.assert_called_once()

    def test_ffmpeg_blocked_pipe_cancel_real_synthetic_child(self):
        w, _ = preview()
        started = threading.Event()
        children = []
        def start(cmd, **kw):
            p = subprocess.Popen([sys.executable, "-u", "-c",
                "import sys,time;sys.stdout.buffer.write(b'x');sys.stdout.flush();time.sleep(20)"], **kw)
            children.append(p)
            started.set()
            return p
        w.app.start_managed_process.side_effect = start
        w.app.creation_flags.return_value = 0
        def terminate(p, **kw):
            p.terminate()
            p.wait(timeout=3)
        w.app.terminate_process_tree.side_effect = terminate
        w.capture_thread = t = threading.Thread(target=w.capture_loop_ffmpeg)
        t.start()
        try:
            self.assertTrue(started.wait(2))
            time.sleep(.15)
            w.close()
            t.join(3)
            self.assertFalse(t.is_alive())
            self.assertIsNotNone(children[0].poll())
            self.assertTrue(children[0].stdout.closed)
            self.assertFalse(w.has_pending_resources())
            self.assertTrue(w.frame_queue.empty())
        finally:
            for p in children:
                if p.poll() is None:
                    p.kill()
                p.wait(timeout=3)
            t.join(3)
            for p in children:
                p.stdout.close()

    def test_failed_terminate_keeps_process_owner(self):
        w, _ = preview()
        p = w.app.start_managed_process.return_value
        p.stdout = io.BytesIO(b"x")
        p.poll.return_value = None
        w.app.terminate_process_tree.side_effect = RuntimeError("OS failure")
        self.assertFalse(w.capture_loop_ffmpeg())
        self.assertIs(w.ffmpeg_process, p)
        self.assertTrue(w.has_pending_resources())
        self.assertTrue(p.stdout.closed)
        w.app.unregister_child_process.assert_not_called()

    def test_ffmpeg_reader_start_failure_closes_pipe(self):
        w, _ = preview()
        p = w.app.start_managed_process.return_value
        p.stdout = io.BytesIO()
        p.poll.return_value = 1
        with patch("screen_recorder.components.webcam_preview.threading.Thread.start", side_effect=RuntimeError("start")):
            self.assertFalse(w.capture_loop_ffmpeg())
        self.assertTrue(p.stdout.closed)
        self.assertFalse(w.has_pending_resources())

    def test_gui_scheduler_failure_never_starts_camera(self):
        w, _ = preview()
        w.root.after.side_effect = RuntimeError("after")
        with patch("screen_recorder.components.webcam_preview.threading.Thread") as thread:
            w.start_capture_worker()
        thread.assert_not_called()
        self.assertTrue(w.stop_event.is_set())

    def test_capture_thread_start_failure_no_owner(self):
        w, _ = preview()
        with patch("screen_recorder.components.webcam_preview.threading.Thread.start", side_effect=RuntimeError("start")):
            w.start_capture_worker()
        self.assertIsNone(w.capture_thread)
        self.assertFalse(w.has_pending_resources())
        w.cv2.VideoCapture.assert_not_called()

    def test_stale_settings_callback_cannot_toggle_new_window(self):
        w, _ = preview()
        a = object.__new__(S)
        a.initializing = False
        a.webcam_preview = w
        a.root = Mock()
        a.status_var = Mock()
        a.schedule_save_settings = Mock()
        a.toggle_webcam_preview = Mock()
        a.on_webcam_device_changed()
        cb = a.root.after.call_args.args[1]
        a.webcam_preview = object()
        cb()
        a.toggle_webcam_preview.assert_not_called()

    def test_settings_callback_retries_only_original_owner(self):
        w, _ = preview()
        w.capture_thread = Mock()
        w.capture_thread.is_alive.return_value = True
        a = object.__new__(S)
        a.initializing = False
        a.webcam_preview = w
        a.root = Mock()
        a.status_var = Mock()
        a.schedule_save_settings = Mock()
        a.toggle_webcam_preview = Mock()
        a.on_webcam_device_changed()
        a.root.after.call_args.args[1]()
        a.toggle_webcam_preview.assert_not_called()
        w.capture_thread.is_alive.return_value = False
        a.root.after.call_args.args[1]()
        a.toggle_webcam_preview.assert_called_once()

    def test_stale_frame_callback_after_close(self):
        w, _ = preview()
        w.close()
        w.root.reset_mock()
        w.render_latest_frame.reset_mock()
        w.schedule_frame_update()
        w.root.after.assert_not_called()
        w.render_latest_frame.assert_not_called()

    def test_frame_queue_bounded_under_load(self):
        w, _ = preview()
        for n in range(1000):
            w.queue_frame(n)
        self.assertEqual(w.frame_queue.qsize(), 1)
        self.assertEqual(w.frame_queue.get_nowait(), 999)

    def test_ffmpeg_full_frame_then_eof_is_not_success(self):
        w, _ = preview()
        p = w.app.start_managed_process.return_value
        p.stdout = io.BytesIO(bytes(12))
        p.poll.return_value = 2
        self.assertFalse(w.capture_loop_ffmpeg())
        self.assertTrue(p.stdout.closed)
        self.assertEqual(w.frame_queue.qsize(), 1)
        self.assertIn("2", w.status_queue.get_nowait())
        self.assertFalse(w.has_pending_resources())

    def test_snapshot_is_independent_of_gui_cache_mutation(self):
        a = Mock()
        a.get_selected_webcam_device_name.return_value = "camera b"
        a.webcam_devices = ["camera a", "camera b"]
        with patch.object(W, "open"):
            w = W(a)
        a.webcam_devices.reverse()
        a.get_selected_webcam_device_name.return_value = "other"
        self.assertEqual(w.camera_index, 1)
        self.assertEqual(w.device_name, "camera b")
        self.assertEqual(w.device_names, ("camera a", "camera b"))
        a.get_selected_webcam_device_name.assert_called_once()

    def test_closed_owner_cannot_deliver_under_concurrent_producer(self):
        w, _ = preview()
        started = threading.Event()
        end = threading.Event()
        def produce():
            started.set()
            for i in range(5000):
                w.queue_frame(i)
                w.set_status_threadsafe(str(i))
            end.set()
        t = threading.Thread(target=produce)
        t.start()
        self.assertTrue(started.wait(1))
        w.close()
        self.assertTrue(end.wait(2))
        t.join(2)
        self.assertTrue(w.frame_queue.empty())
        self.assertTrue(w.status_queue.empty())

    def test_exit_prevents_new_preview(self):
        a = object.__new__(O)
        a._exiting = True
        with patch("screen_recorder.mixins.overlay_controls.WebcamPreviewWindow") as new:
            a.toggle_webcam_preview()
        new.assert_not_called()

    def test_successful_opencv_releases_before_fallback(self):
        w, first = preview()
        first.isOpened.return_value = False
        second = Mock()
        second.isOpened.return_value = False
        def second_open(*args):
            first.release.assert_called_once()
            return second
        w.cv2.VideoCapture.side_effect = [first, second]
        w.capture_loop_ffmpeg = Mock(side_effect=lambda: second.release.assert_called_once())
        w.capture_loop()
        first.release.assert_called_once()
        second.release.assert_called_once()
        w.capture_loop_ffmpeg.assert_called_once()
        self.assertIsNone(w.capture)

if __name__ == "__main__":
    unittest.main(verbosity=2)
