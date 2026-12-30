"""A keyboard shortcut that works while other apps are focused (Windows only)."""

import logging
import sys
import threading

log = logging.getLogger(__name__)

LABEL = "Ctrl+Alt+G"

_MOD_ALT, _MOD_CONTROL, _MOD_NOREPEAT = 0x0001, 0x0002, 0x4000
_WM_QUIT, _WM_HOTKEY = 0x0012, 0x0312


class Hotkey:
    """Calls `callback` on a background thread each time the shortcut is pressed.

    `available` is False if the platform isn't supported or another app already
    owns the shortcut.
    """

    def __init__(self, callback):
        self.available = False
        self._callback = callback
        self._thread = None
        self._thread_id = None
        if sys.platform != "win32":
            return
        ready = threading.Event()
        self._thread = threading.Thread(
            target=self._listen, args=(ready,), name="hotkey", daemon=True
        )
        self._thread.start()
        ready.wait()

    def _listen(self, ready):
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")
        message = wintypes.MSG()
        try:
            # Windows only creates the queue that close() posts to on first use.
            user32.PeekMessageW(ctypes.byref(message), None, 0, 0, 0)
            self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            modifiers = _MOD_CONTROL | _MOD_ALT | _MOD_NOREPEAT
            self.available = bool(user32.RegisterHotKey(None, 1, modifiers, ord("G")))
        finally:
            ready.set()
        if not self.available:
            log.warning("%s is already used by another app", LABEL)
            return
        while user32.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
            if message.message == _WM_HOTKEY:
                self._callback()
        user32.UnregisterHotKey(None, 1)

    def close(self):
        if self.available:
            import ctypes

            ctypes.windll.user32.PostThreadMessageW(self._thread_id, _WM_QUIT, 0, 0)
            self._thread.join(timeout=1)
            self.available = False
