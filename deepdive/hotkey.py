"""One shortcut that works in every app: it opens Deepdive's window, ready to type, and hides it again.

The system itself listens for it. So the app in front never gets the keys, and Windows lets the window come forward."""
import ctypes
import sys
import threading

MAC = sys.platform == "darwin"
KEYS = {"Ctrl+Alt+D": "d", "Ctrl+Alt+Space": "space", "Off": ""}  # as in Settings. Control+Option on a Mac


class Shortcut:
    def __init__(self, press, codes=None):
        """press() runs on a thread of its own. codes: {key: number} on this computer's keyboard."""
        self.press, self.codes = press, codes or {"d": 0x44, "space": 0x20}
        self.thread = self.held = self.handler = None

    def use(self, name):
        """Listen for this one from now on. False when another app has it already."""
        self.drop()
        key = KEYS.get(name, "")
        return not key or (self._mac if MAC else self._windows)(self.codes[key])

    def pressed(self):
        threading.Thread(target=self.press, daemon=True).start()

    # ----- Windows: the keys arrive as messages on the thread that asked for them

    def _windows(self, code):
        from ctypes import wintypes
        user, asked, got = ctypes.windll.user32, threading.Event(), []

        def listen():
            got.append(bool(user.RegisterHotKey(None, 1, 0x4003, code)))  # Alt, Ctrl, and once however long it is held
            self.thread = ctypes.windll.kernel32.GetCurrentThreadId() if got[0] else None
            asked.set()
            message = wintypes.MSG()
            while got[0] and user.GetMessageW(ctypes.byref(message), None, 0, 0) > 0:
                if message.message == 0x312:  # WM_HOTKEY
                    self.pressed()
            if got[0]:
                user.UnregisterHotKey(None, 1)
                gone.set()

        gone = self.gone = threading.Event()
        threading.Thread(target=listen, daemon=True).start()
        asked.wait(5)
        return got == [True]

    # ----- macOS: Carbon, which needs no permission for this. Only on the main thread

    def _mac(self, code):
        from PyObjCTools import AppHelper
        asked, got = threading.Event(), []

        def listen():
            try:
                got.append(self._mac_listen(code))
            except Exception as e:  # a macOS without it: everything else still works
                print(f"shortcut: {e!r}", file=sys.stderr)
            asked.set()

        listen() if threading.current_thread() is threading.main_thread() else AppHelper.callAfter(listen)
        asked.wait(5)
        return got == [True]

    def _mac_listen(self, code):
        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        ptr, u32 = ctypes.c_void_p, ctypes.c_uint32

        class Name(ctypes.Structure):
            _fields_ = [("owner", u32), ("number", u32)]

        kind = ctypes.CFUNCTYPE(ctypes.c_int32, ptr, ptr, ptr)
        carbon.GetEventDispatcherTarget.restype = ptr
        carbon.InstallEventHandler.argtypes = [ptr, kind, ctypes.c_ulong, ptr, ptr, ptr]
        carbon.RegisterEventHotKey.argtypes = [u32, u32, Name, ptr, u32, ptr]
        carbon.UnregisterEventHotKey.argtypes = [ptr]
        target = carbon.GetEventDispatcherTarget()
        if not self.handler:
            self.handler = kind(lambda *_: self.pressed() or 0)  # kept, or it is gone when the keys come
            wanted = (u32 * 2)(int.from_bytes(b"keyb", "big"), 5)  # a shortcut was pressed
            if carbon.InstallEventHandler(target, self.handler, 1, wanted, None, None):
                raise OSError("macOS did not take the handler")
        held = ptr()
        failed = carbon.RegisterEventHotKey(code, 0x1800, Name(0x44495645, 1), target, 0, ctypes.byref(held))  # Control, Option
        self.held = None if failed else (carbon, held)
        return not failed

    def drop(self):
        if self.thread:
            ctypes.windll.user32.PostThreadMessageW(self.thread, 0x12, 0, 0)  # WM_QUIT
            self.gone.wait(5)
            self.thread = None
        if self.held:
            from PyObjCTools import AppHelper
            carbon, held = self.held
            self.held = None
            AppHelper.callAfter(carbon.UnregisterEventHotKey, held)
