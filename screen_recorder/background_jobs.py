"""GUI-owned bounded job lifecycle. Workers never call the GUI scheduler."""
from queue import Queue, Empty
import threading

from .gui_dispatch import report_error


class Job:
    def __init__(self):
        self.cancelled = threading.Event()
        self.done = threading.Event()
        self.results = Queue(maxsize=1)
        self.after_id = None

    def check_active(self, owner):
        if self.cancelled.is_set() or getattr(owner, "_exiting", False):
            raise RuntimeError("Operation cancelled")


def busy(owner, slot, flag):
    job = getattr(owner, slot, None)
    if job is not None:
        if job.cancelled.is_set():
            if not job.done.is_set():
                return True
            setattr(owner, slot, None)
            setattr(owner, flag, False)
            return False
        return True
    return bool(getattr(owner, flag, False))


def cancel(owner, slot, flag):
    """GUI only. Retain active cancelled worker ownership until it finishes."""
    job = getattr(owner, slot, None)
    if job is not None:
        job.cancelled.set()
        if job.after_id is not None:
            try:
                owner.root.after_cancel(job.after_id)
            except Exception as exc:
                report_error(owner, "job_cancel_scheduler", exc)
            job.after_id = None
    setattr(owner, flag, False)


def start(owner, slot, flag, *, name, prepare, worker, deliver, failed,
          poll_ms=100, release_before_delivery=False):
    """Register GUI polling before launching a worker; no concurrent retry on cancel."""
    if getattr(owner, "_exiting", False) or busy(owner, slot, flag):
        return False
    job = Job()
    setattr(owner, slot, job)
    setattr(owner, flag, True)

    def notify_failure(exc):
        report_error(owner, name + "_scheduler", exc)
        if not getattr(owner, "_exiting", False):
            try:
                failed(exc)
            except Exception as error:
                report_error(owner, name + "_failure_ui", error)

    def work():
        value = None
        error = None
        try:
            job.check_active(owner)
            value = worker(job)
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            # Complete delivery independently of diagnostic storage.
            job.results.put((None, error))
            job.done.set()
            report_error(owner, name, exc)
        else:
            job.results.put((value, None))
            job.done.set()
        finally:
            # Even a BaseException must not strand the GUI poller.
            if not job.done.is_set():
                job.results.put((None, "Worker aborted"))
                job.done.set()

    def poll():
        job.after_id = None
        if getattr(owner, slot, None) is not job:
            return
        if job.cancelled.is_set() or getattr(owner, "_exiting", False):
            cancel(owner, slot, flag)
            return
        try:
            value, error = job.results.get_nowait()
        except Empty:
            try:
                job.after_id = owner.root.after(poll_ms, poll)
            except Exception as exc:
                cancel(owner, slot, flag)
                notify_failure(exc)
            return
        # Coalescing consumers may start their replacement scan immediately.
        # Modal media delivery retains its busy state until the dialog returns.
        if release_before_delivery:
            setattr(owner, slot, None)
            setattr(owner, flag, False)
        # The worker has no more functional effects once its result is queued.
        try:
            if value is None and error is None:
                error = "Worker ended without a result"
            deliver(value, error)
        except Exception as exc:
            report_error(owner, name + "_delivery", exc)
            notify_failure(exc)
        finally:
            if getattr(owner, slot, None) is job:
                setattr(owner, slot, None)
                setattr(owner, flag, False)

    try:
        prepare()
        job.after_id = owner.root.after(poll_ms, poll)
        threading.Thread(target=work, name=name, daemon=True).start()
    except Exception as exc:
        # Thread.start failure or initial scheduling failure: no worker started.
        job.done.set()
        cancel(owner, slot, flag)
        notify_failure(exc)
        return False
    return True
