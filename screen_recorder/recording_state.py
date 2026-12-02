"""Read-only GUI-thread recording state. Existing flags remain the source of truth."""
from dataclasses import dataclass
from enum import Enum
from typing import Protocol


class RecordingPhase(str, Enum):
    IDLE = "idle"
    STARTING = "starting"
    RECORDING = "recording"
    PAUSED = "paused"
    TRANSITION = "transition"
    FINALIZING = "finalizing"


class RecordingFlags(Protocol):
    is_recording: bool
    is_paused: bool
    is_starting: bool
    is_finalizing: bool
    is_pause_transitioning: bool


@dataclass(frozen=True)
class RecordingState:
    recording: bool
    paused: bool
    starting: bool
    finalizing: bool
    transitioning: bool

    @classmethod
    def from_flags(cls, owner: RecordingFlags) -> "RecordingState":
        """Call on the GUI thread; never read Tk variables or retain owner."""
        return cls(bool(owner.is_recording), bool(getattr(owner, "is_paused", False)),
                   bool(getattr(owner, "is_starting", False)), bool(owner.is_finalizing),
                   bool(getattr(owner, "is_pause_transitioning", False)))

    @property
    def phase(self) -> RecordingPhase:
        if self.finalizing:
            return RecordingPhase.FINALIZING
        if self.starting:
            return RecordingPhase.STARTING
        if self.transitioning:
            return RecordingPhase.TRANSITION
        if not self.recording:
            return RecordingPhase.IDLE
        return RecordingPhase.PAUSED if self.paused else RecordingPhase.RECORDING

    @property
    def can_start(self) -> bool:
        return not (self.recording or self.finalizing or self.starting)

    @property
    def can_toggle_pause(self) -> bool:
        return self.recording and not (self.finalizing or self.starting or self.transitioning)

    @property
    def can_pause(self) -> bool:
        return self.can_toggle_pause and not self.paused

    @property
    def can_resume(self) -> bool:
        return self.can_toggle_pause and self.paused
