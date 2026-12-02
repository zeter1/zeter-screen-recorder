"""Safe recording path and Windows recycle adapter; no Tk or app state."""
from pathlib import Path
import ctypes
import os
import stat

def is_reparse(st):
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)

def recording_identity(path, formats):
    """Reject relative, unsupported, nonregular and reparse-point paths."""
    target = Path(path)
    if not target.is_absolute() or ".." in target.parts:
        raise ValueError("Recording must have an absolute, normalized path")
    if target.suffix.lower().lstrip(".") not in formats:
        raise ValueError("Unsupported recording extension")
    for parent in reversed(target.parents):
        if is_reparse(parent.lstat()):
            raise ValueError("Reparse-point parent is not allowed")
    info = target.lstat()
    if is_reparse(info) or not stat.S_ISREG(info.st_mode):
        raise ValueError("Not a regular recording file")
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)

def recycle_recording(path, identity, formats):
    """Use IFileOperation recycle semantics, never fall back to unlink."""
    target = Path(path)
    if recording_identity(target, formats) != identity:
        raise RuntimeError("Recording changed after confirmation")
    if os.name != "nt":
        raise RuntimeError("Windows Recycle Bin unavailable")
    if ctypes.windll.kernel32.GetDriveTypeW(str(target.anchor)) != 3:
        raise RuntimeError("Recycle only supported for fixed local volumes")
    from win32com.shell import shell, shellcon
    import pythoncom
    pythoncom.CoInitialize()
    try:
        # FOFX_RECYCLEONDELETE explicitly requests recycling, not permanent deletion.
        # FOFX_EARLYFAILURE stops on error; no silent permanent fallback.
        flags = shellcon.FOF_ALLOWUNDO | 0x00080000 | shellcon.FOFX_EARLYFAILURE
        op = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None,
                pythoncom.CLSCTX_INPROC_SERVER, shell.IID_IFileOperation)
        op.SetOperationFlags(flags)
        item = shell.SHCreateItemFromParsingName(str(target), None, shell.IID_IShellItem)
        if recording_identity(target, formats) != identity:
            raise RuntimeError("Recording changed before recycling")
        op.DeleteItem(item, None)
        op.PerformOperations()
        if op.GetAnyOperationsAborted() or target.exists():
            raise RuntimeError("Recycle operation cancelled or incomplete")
    finally:
        pythoncom.CoUninitialize()
