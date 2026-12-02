"""History persistence contract; no Tk, no media deletion, no global paths."""
from dataclasses import dataclass, field
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Callable


def history_key(path: str | Path) -> str:
    # Preserve Windows case-insensitive lookup and normalize separators.
    return os.path.normcase(os.path.normpath(str(path))).casefold()


@dataclass
class RecordingHistory:
    entries: list[dict] = field(default_factory=list)
    hidden: set[str] = field(default_factory=set)


class RecordingHistoryRepository:
    """Reads legacy lists; appends optional metadata row ignored by older readers."""
    def __init__(self, path: Path, writer: Callable[[Path, str], None]):
        self.path = Path(path)
        self.writer = writer

    @property
    def backup_path(self) -> Path:
        return self.path.with_name(self.path.name + ".bak")

    def _preserve_primary(self) -> None:
        # Keep the exact original bytes; never replace an existing evidence file.
        with tempfile.NamedTemporaryFile(prefix=self.path.name + ".corrupt-",
                                         dir=self.path.parent, delete=False) as archive:
            with self.path.open("rb") as source:
                shutil.copyfileobj(source, archive)
            archive.flush()
            os.fsync(archive.fileno())

    def load(self, on_error: Callable[[Exception], None]) -> RecordingHistory:
        try:
            return self._decode(self.path.read_text(encoding="utf-8"), on_error)
        except FileNotFoundError:
            if not self.backup_path.is_file():
                return RecordingHistory()
        except (ValueError, UnicodeError) as exc:
            on_error(exc)
            if not self.backup_path.is_file():
                raise
        # A valid backup is required before touching a corrupt primary.
        raw = self.backup_path.read_text(encoding="utf-8")
        def invalid_backup(exc):
            raise ValueError("Invalid history backup") from exc
        state = self._decode(raw, invalid_backup)
        try:
            if self.path.is_file():
                self._preserve_primary()
            self.writer(self.path, raw)
        except OSError as exc:
            on_error(exc)  # Backup remains readable; future saves fail closed.
        return state

    @staticmethod
    def _decode(text: str, on_error: Callable[[Exception], None]) -> RecordingHistory:
        state = RecordingHistory()
        raw = json.loads(text)
        if not isinstance(raw, list):
            raise ValueError("Invalid history format")
        rows = []
        for item in raw:
            if isinstance(item, dict) and item.get("history_version") == 2 and "path" not in item:
                hidden = item.get("hidden")
                if not isinstance(hidden, list):
                    on_error(ValueError("Invalid history exclusions"))
                    continue
                for value in hidden:
                    if not isinstance(value, str) or not value.strip() or "\x00" in value:
                        on_error(ValueError("Invalid history exclusion entry"))
                        continue
                    state.hidden.add(history_key(value.strip()))
            else:
                rows.append(item)
        for item in rows:
            try:
                if not isinstance(item, dict):
                    raise ValueError("Invalid history row")
                path = item.get("path")
                if not isinstance(path, str) or not path.strip() or "\x00" in path:
                    raise ValueError("Invalid history path")
                path = path.strip()
                if history_key(path) in state.hidden:
                    continue
                state.entries.append({
                    "path": path, "saved_at": str(item.get("saved_at") or ""),
                    "seconds": max(0, int(item.get("seconds") or 0)),
                    "size": max(0, int(item.get("size") or 0)),
                })
            except (TypeError, ValueError, OverflowError) as exc:
                on_error(exc)
        return state

    def save(self, state: RecordingHistory, limit: int) -> None:
        payload = list(state.entries[:limit])
        if state.hidden:
            payload.append({"history_version": 2, "hidden": sorted(state.hidden)})
        # Rotate only a valid previous snapshot. Corrupt primary without a
        # recoverable backup is deliberately read-only, not silently rebuilt.
        try:
            previous = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            previous = None
        if previous is not None:
            bad_rows = []
            self._decode(previous, bad_rows.append)
            if bad_rows:
                self._preserve_primary()
            else:
                self.writer(self.backup_path, previous)
        self.writer(self.path, json.dumps(payload, ensure_ascii=False, indent=2))
