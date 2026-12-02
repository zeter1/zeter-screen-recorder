"""Worker-only file discovery. No Tk or app-owned mutable state."""
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from .history_repository import history_key
from .recording_files import is_reparse


@dataclass(frozen=True)
class HistoryScan:
    folder: Path
    entries: tuple[dict, ...]
    present: frozenset[str]
    changed: bool
    error: str = ""


def scan_history(folder: Path, entries: list[dict], hidden: set[str],
                 formats: set[str], limit: int) -> HistoryScan:
    rows = {history_key(row["path"]): dict(row) for row in entries
            if history_key(row["path"]) not in hidden}
    before = [dict(row) for row in rows.values()]
    error = ""
    present = set()
    try:
        for item in folder.iterdir():
            if item.suffix.lower().lstrip(".") not in formats:
                continue
            try:
                stat = item.lstat()
                if is_reparse(stat) or not item.is_file():
                    continue
                # Preserve the selected lexical path, not a symlink target.
                resolved = str(item.absolute())
                key = history_key(resolved)
                if key in hidden:
                    continue
                present.add(key)
                if key in rows:
                    rows[key]["size"] = int(stat.st_size)
                else:
                    rows[key] = {"path": resolved, "saved_at": datetime.fromtimestamp(stat.st_mtime).isoformat(timespec="seconds"),
                                 "seconds": 0, "size": int(stat.st_size)}
            except (OSError, ValueError, OverflowError) as exc:
                error = str(exc)
    except OSError as exc:
        error = str(exc)
    result = sorted(rows.values(), key=lambda row: str(row.get("saved_at") or ""), reverse=True)[:limit]
    for row in result:
        key = history_key(row["path"])
        if key not in present:
            try:
                if Path(row["path"]).is_file():
                    present.add(key)
            except (OSError, ValueError) as exc:
                error = str(exc)
    return HistoryScan(folder, tuple(result), frozenset(present), result != before, error)
