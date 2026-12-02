"""Typed process registry operations, using the existing owner's lock and containers."""
from typing import Any, Protocol


class ManagedProcess(Protocol):
    pid: int
    def poll(self) -> int | None: ...


class Lock(Protocol):
    def __enter__(self) -> Any: ...
    def __exit__(self, *args: Any) -> Any: ...


class ProcessRegistry:
    def __init__(self, lock: Lock, children: set, metadata: dict):
        self.lock = lock
        self.children = children
        self.metadata = metadata

    def register(self, process: ManagedProcess) -> None:
        with self.lock:
            self.children.add(process)

    def unregister(self, process: ManagedProcess) -> dict | None:
        with self.lock:
            self.children.discard(process)
            return self.metadata.pop(id(process), None)

    def snapshot(self) -> list[ManagedProcess]:
        with self.lock:
            return list(self.children)
