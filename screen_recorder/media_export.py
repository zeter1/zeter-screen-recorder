"""Pure contracts for video export; no Tkinter or subprocess dependencies."""
from dataclasses import dataclass
from pathlib import Path
import math


@dataclass(frozen=True)
class VideoMetadata:
    duration: float
    codec: str

    @classmethod
    def from_probe(cls, payload: dict) -> "VideoMetadata":
        duration = float(payload["format"]["duration"])
        streams = payload.get("streams", [])
        codec_value = streams[0].get("codec_name") if streams else None
        codec = codec_value.strip().lower() if isinstance(codec_value, str) else ""
        if not math.isfinite(duration) or duration <= 0 or not codec or codec == "unknown":
            raise ValueError("Invalid video metadata")
        return cls(duration, codec)


def build_trim_command(ffmpeg: str, src: Path, dest: Path, metadata: VideoMetadata,
                       head: float, tail: float, timescale: int) -> list[str]:
    """Fast stream-copy trim; keyframe accuracy is not guaranteed."""
    if not all(math.isfinite(v) and v >= 0 for v in (head, tail)):
        raise ValueError("Invalid trim boundaries")
    length = metadata.duration - head - tail
    if not math.isfinite(length) or length <= 0:
        raise ValueError("Trim would remove the entire video")
    command = [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "warning",
               "-ss", str(head), "-i", str(src), "-t", str(length), "-c", "copy"]
    if src.suffix.lower() in (".mp4", ".mov"):
        command += ["-movflags", "+faststart", "-video_track_timescale", str(timescale)]
        if metadata.codec == "hevc":
            command += ["-tag:v", "hvc1"]
    return command + [str(dest)]


def build_precise_trim_command(ffmpeg: str, src: Path, dest: Path, metadata: VideoMetadata,
                               head: float, tail: float) -> list[str]:
    """Decode accurate seek and encode H.264/AAC MP4 without touching the source."""
    if not all(math.isfinite(v) and v >= 0 for v in (head, tail)):
        raise ValueError("Invalid trim boundaries")
    length = metadata.duration - head - tail
    if not math.isfinite(length) or length <= 0 or dest.suffix.lower() != ".mp4":
        raise ValueError("Invalid precise trim output")
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "warning",
            "-ss", str(head), "-i", str(src), "-t", str(length),
            "-map", "0:v:0", "-map", "0:a?", "-c:v", "libx264",
            "-preset", "fast", "-crf", "18", "-pix_fmt", "yuv420p",
            "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", "-c:a", "aac",
            "-b:a", "192k", "-movflags", "+faststart", str(dest)]
