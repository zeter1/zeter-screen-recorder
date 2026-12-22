"""Non-overwriting publication and local receipts for retained recording sessions."""
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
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


def _identity(path):
    stat = path.stat(follow_symlinks=False)
    if getattr(stat, "st_file_attributes", 0) & 1024 or path.is_symlink() or not path.is_file():
        raise ValueError("Ожидался обычный файл записи.")
    return [path.name, stat.st_size, stat.st_mtime_ns, stat.st_ino]


def source_stamp(folder):
    """Only original video, associated WAVs and anchors. Never read media content here."""
    folder = Path(folder)
    if folder.is_symlink() or getattr(folder.lstat(), "st_file_attributes", 0) & 1024:
        raise ValueError("Папка сеанса является ссылкой.")
    sources = sorted(_identity(p) for p in folder.iterdir()
                     if re.fullmatch(r"segment_\d+\.(mp4|mkv|nut|(?:system_loopback|microphone)\.(?:wav|sync\.json))",
                                     p.name, re.I))
    return hashlib.sha256(json.dumps(sources).encode()).hexdigest()


def write_receipt(folder, output, stamp):
    """Write only after publication. A receipt can suppress a prompt, never authorize deletion."""
    folder, output = Path(folder), Path(output)
    if source_stamp(folder) != stamp:
        raise ValueError("Состав записи изменился в ходе сохранения.")
    data = json.dumps([1, stamp, _identity(output)], ensure_ascii=True)
    with tempfile.NamedTemporaryFile("w", dir=folder, delete=False, encoding="ascii") as temp:
        temp.write(data)
        temp.flush()
        os.fsync(temp.fileno())
    try:
        os.replace(temp.name, folder / ".saved-v108.json")
    finally:
        Path(temp.name).unlink(missing_ok=True)


def already_published(folder, output_dir):
    if output_dir is None:
        return False
    marker = Path(folder) / ".saved-v108.json"
    try:
        if _identity(marker)[1] > 4096:
            return False
        version, stamp, info = json.loads(marker.read_text(encoding="ascii"))
        if version != 1 or not isinstance(info, list) or len(info) != 4:
            return False
        name = info[0]
        if (not isinstance(name, str) or not name or Path(name).name != name or ":" in name
                or name in (".", "..") or Path(name).suffix.lower() not in (".mkv", ".mp4", ".mov", ".avi")):
            return False
        return (source_stamp(folder) == stamp and _identity(Path(output_dir) / name) == info
                and info[1] > 0)
    except (OSError, ValueError, TypeError, RecursionError):
        return False

