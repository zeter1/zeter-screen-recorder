from contextlib import contextmanager, ExitStack
import ctypes
from ctypes import wintypes
import uuid


@contextmanager
def default_render_peak_reader(communications=False):
    """Expose the current Windows playback endpoint's live peak level."""
    ole32 = ctypes.OleDLL("ole32")
    with ExitStack() as cleanup:
        try:
            ole32.CoInitializeEx(None, 0)
        except OSError as exc:
            if (exc.winerror & 0xFFFFFFFF) != 0x80010106:  # Existing COM apartment.
                raise
        else:
            cleanup.callback(ole32.CoUninitialize)
        ptr = ctypes.c_void_p
        output_ptr = ctypes.POINTER(ptr)

        def guid(value):
            return (ctypes.c_ubyte * 16).from_buffer_copy(uuid.UUID(value).bytes_le)

        def method(interface, slot, result, *args):
            vtable = ctypes.cast(interface, ctypes.POINTER(ctypes.POINTER(ptr))).contents
            return ctypes.WINFUNCTYPE(result, ptr, *args)(vtable[slot])

        def own(interface):
            if not interface.value:
                raise RuntimeError("CoreAudio did not return an interface")
            cleanup.callback(method(interface, 2, wintypes.ULONG), interface)

        def checked(status):
            if status < 0:
                raise OSError(f"CoreAudio HRESULT 0x{status & 0xFFFFFFFF:08X}")

        enumerator, endpoint, meter = ptr(), ptr(), ptr()
        clsid = guid("BCDE0395-E52F-467C-8E3D-C4579291692E")
        enum_iid = guid("A95664D2-9614-4F35-A746-DE8DB63617E6")
        meter_iid = guid("C02216F6-8C67-4B5B-9D00-D008E73E0064")
        ole32.CoCreateInstance(ctypes.byref(clsid), None, 1, ctypes.byref(enum_iid), ctypes.byref(enumerator))
        own(enumerator)

        get_default = method(enumerator, 4, ctypes.c_long, ctypes.c_int, ctypes.c_int, output_ptr)
        checked(get_default(enumerator, 0, 2 if communications else 0, ctypes.byref(endpoint)))
        own(endpoint)

        activate = method(endpoint, 3, ctypes.c_long, ptr, wintypes.DWORD, ptr, output_ptr)
        checked(activate(endpoint, ctypes.byref(meter_iid), 23, None, ctypes.byref(meter)))
        own(meter)

        peak = ctypes.c_float()
        get_peak = method(meter, 3, ctypes.c_long, ctypes.POINTER(ctypes.c_float))

        def read():
            checked(get_peak(meter, ctypes.byref(peak)))
            return peak.value

        yield read
