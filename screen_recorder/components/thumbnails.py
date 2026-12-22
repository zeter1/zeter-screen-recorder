"""Small, memory-only posters. One interruptible local decode, and only on a visible History tab."""
import ctypes
import os
import subprocess
import time

from .. import background_jobs
from ..history_repository import history_key
from ..recording_files import recording_identity
from ..shared import Image, ImageTk, VIDEO_FORMATS

WIDTH, HEIGHT = 72, 40
SLOT, BUSY = "_poster_job", "_poster_busy"


def capturing(app):
    return app.is_starting or app.is_recording or app.is_finalizing or app._exiting


def read_poster(app, job, path):
    """Fixed local regular files only. Force a video demuxer, never a playlist or network input."""
    if job.cancelled.is_set() or capturing(app) or not path.is_absolute():
        return b""
    if os.name == "nt" and (path.drive.startswith("\\\\") or
                            ctypes.windll.kernel32.GetDriveTypeW(str(path.anchor)) != 3):
        return b""
    demuxer = {".mp4": "mov", ".mov": "mov", ".avi": "avi", ".mkv": "matroska"}.get(path.suffix.lower())
    if not demuxer:
        return b""
    try:
        identity = recording_identity(path, VIDEO_FORMATS)
    except (OSError, ValueError):
        return b""
    if identity[2] < 32 or capturing(app) or job.cancelled.is_set():
        return b""
    size = f"{WIDTH}:{HEIGHT}"
    command = [app.ffmpeg_path, "-nostdin", "-v", "error", "-filter_threads", "1",
               "-threads", "1", "-protocol_whitelist", "file,pipe", "-f", demuxer,
               "-i", str(path), "-map", "0:v:0", "-an", "-sn", "-dn", "-frames:v", "1",
               "-vf", f"scale={size}:force_original_aspect_ratio=decrease,pad={size}:(ow-iw)/2:(oh-ih)/2",
               "-threads", "1", "-pix_fmt", "rgb24", "-f", "rawvideo", "pipe:1"]
    child = app.start_managed_process(
        command, preview_cancel=job.cancelled, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=app.creation_flags() | getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0))
    if child is None:
        return b""
    try:
        deadline = time.monotonic() + 3
        while not job.cancelled.is_set() and not capturing(app) and time.monotonic() < deadline:
            try:
                raw, _ = child.communicate(timeout=0.075)
            except subprocess.TimeoutExpired:
                continue
            if (child.returncode == 0 and len(raw) == WIDTH * HEIGHT * 3 and
                    not job.cancelled.is_set() and not capturing(app)):
                try:
                    if identity == recording_identity(path, VIDEO_FORMATS):
                        return raw
                except (OSError, ValueError):
                    return b""
            break
        return b""
    finally:
        if child.poll() is None:
            app.terminate_process_tree(child, timeout=0.5, name="history_poster")
        if child.poll() is not None:
            app.unregister_child_process(child)
            if child.stdout is not None:
                child.stdout.close()


class VisiblePosters:
    def __init__(self, app):
        self.app = app
        self.tree = app.recent_recordings
        self.after_id = None
        self.images = {}
        self.generation = 0
        self.tree.bind("<Map>", self.request, add="+")
        self.tree.bind("<Unmap>", self.cancel, add="+")
        self.tree.bind("<Destroy>", self.cancel, add="+")

    def cancel(self, _event=None):
        self.generation += 1
        if self.after_id is not None:
            self.app.root.after_cancel(self.after_id)
            self.after_id = None
        background_jobs.cancel(self.app, SLOT, BUSY)

    def scrolled(self, first, last):
        self.app.recent_scroll.set(first, last)
        self.request()

    def visible(self):
        return (ImageTk is not None and not capturing(self.app)
                and self.app.current_tab == "recordings" and self.tree.winfo_viewable())

    def request(self, _event=None):
        if self.after_id is None and self.visible():
            self.after_id = self.app.root.after(85, self.next_visible)

    def next_visible(self):
        self.after_id = None
        app = self.app
        if not self.visible() or app._recent_scan_busy:
            return
        if background_jobs.busy(app, SLOT, BUSY):
            if getattr(app, SLOT).cancelled.is_set():
                self.request()
            return
        for row, path in app._recent_recording_paths.items():
            if row not in self.images and self.tree.bbox(row) and history_key(path) in app._recent_present_keys:
                break
        else:
            return
        token = self.generation

        def deliver(raw, error):
            if token != self.generation or not self.visible() or app._recent_recording_paths.get(row) != path:
                return
            self.images[row] = None  # Broken media is not retried on each scroll.
            if raw and not error:
                photo = ImageTk.PhotoImage(Image.frombytes("RGB", (WIDTH, HEIGHT), raw), master=app.root)
                self.tree.item(row, image=photo)
                self.images[row] = photo
            self.request()

        background_jobs.start(app, SLOT, BUSY, name="history_poster", poll_ms=45,
                              release_before_delivery=True, prepare=lambda: None,
                              worker=lambda job: read_poster(app, job, path),
                              deliver=deliver, failed=lambda error: None)

