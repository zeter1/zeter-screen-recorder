"""Runtime source inventory. Never traverse the project work/ or release directories."""
from pathlib import Path


def iter_runtime_sources(root: Path) -> list[tuple[Path, Path]]:
    """Return (absolute path, relative path) for launchers and package sources."""
    root = Path(root).resolve()
    candidates = [root / "main.py", root / "ZeTer Screen Recorder.py"]
    package = root / "screen_recorder"
    if package.is_dir() and package.resolve() == package:
        candidates.extend(package.rglob("*.py"))
    result = []
    for path in candidates:
        relative = path.relative_to(root)
        if any(part.startswith((".", "_original")) or part == "__pycache__"
               for part in relative.parts):
            continue
        if path.is_file() and not path.is_symlink() and path.resolve() == path:
            result.append((path, relative))
    return sorted(result, key=lambda pair: pair[1].as_posix().casefold())
