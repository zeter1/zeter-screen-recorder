"""Owned hotkey release and best-effort diagnostics; injected backend only."""
from .gui_dispatch import report_error


def diagnostic(owner, event, details, **kwargs):
    try:
        owner.diagnostic_log(event, details, **kwargs)
    except Exception as exc:
        report_error(owner, event, exc)


def release_keyboard_handles(owner, attrs, remove):
    """Continue releasing independent handles, keeping any failed handle."""
    success = True
    for attr in attrs:
        handle = getattr(owner, attr, None)
        if handle is None:
            continue
        try:
            if remove is None:
                raise RuntimeError("keyboard backend unavailable")
            remove(handle)
        except Exception as exc:
            success = False
            report_error(owner, "remove_registered_hotkeys." + attr, exc)
        else:
            setattr(owner, attr, None)
    return success
