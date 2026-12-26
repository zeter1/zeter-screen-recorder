"""Publish a validated recording without replacing an existing file."""
import os
from pathlib import Path
import time


def publish_unique(source, target):
    """Both paths are on one volume. Retry only Win32 sharing/lock violations."""
    source, target = Path(source), Path(target)
    candidate = target
    retries = iter((0.05, 0.1, 0.2, 0.4))
    counter = 2
    while True:
        try:
            if os.name == "nt":
                os.rename(source, candidate)
            else:
                os.link(source, candidate)
            return candidate
        except FileExistsError:
            candidate = target.with_name(f"{target.stem} ({counter}){target.suffix}")
            counter += 1
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (32, 33):
                raise
            delay = next(retries, None)
            if delay is None:
                raise
            time.sleep(delay)
