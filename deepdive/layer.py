"""Smooth-edged pictures floating over the desktop, and the small helper processes that draw them."""
import os
import subprocess
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

MAC = sys.platform == "darwin"
INK, SIGNAL, PALE, WHITE = "#131819", "#00a6b8", "#6fdde8", "#ffffff"


def child(name, **pipes):
    """Start deepdive.<name> as its own process, also from the installed app."""
    command = ([sys.executable, "--child", name] if getattr(sys, "frozen", False)
               else [sys.executable, "-m", f"deepdive.{name}"])
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        return subprocess.Popen(command, text=True, creationflags=flags, **pipes)
    except OSError:
        return None


def streams():
    """An installed windowed app has no sys.stdin or sys.stdout, even when they are pipes."""
    if sys.platform != "win32" or (sys.stdin and sys.stdout):
        return
    import ctypes
    import msvcrt
    get = ctypes.windll.kernel32.GetStdHandle
    get.restype = ctypes.c_void_p
    for number, name, flags, mode in ((-10, "stdin", os.O_RDONLY, "r"), (-11, "stdout", os.O_WRONLY, "w")):
        handle = get(number)
        if getattr(sys, name) is None and handle:
            try:
                setattr(sys, name, os.fdopen(msvcrt.open_osfhandle(handle, flags), mode))
            except OSError:
                pass


def real_pixels():
    if sys.platform == "win32":
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass


def font(size, bold=True):
    for name in (("seguisb.ttf", "segoeui.ttf") if bold else ("segoeui.ttf",)) + (
            "/System/Library/Fonts/SFNSRounded.ttf", "/System/Library/Fonts/Helvetica.ttc"):
        try:
            return ImageFont.truetype(name, round(size))
        except OSError:
            continue
    return ImageFont.load_default(round(size))


def wrap(text, face, width, limit):
    """Break text into at most `limit` lines that fit. Returns (lines, whether some was left out)."""
    lines = []
    for paragraph in text.splitlines() or [""]:
        line = ""
        for word in paragraph.split():
            while face.getlength(word) > width:  # a web address, say
                cut = next(i for i in range(len(word), 0, -1) if i == 1 or face.getlength(word[:i]) <= width)
                if line:
                    lines.append(line)
                    line = ""
                lines.append(word[:cut])
                word = word[cut:]
            trial = f"{line} {word}".strip()
            if face.getlength(trial) <= width:
                line = trial
            else:
                lines.append(line)
                line = word
        if line:
            lines.append(line)
    return lines[:limit], len(lines) > limit


def chip(text, scale):
    """A small label with round ends."""
    face = font(15 * scale)
    width = round(face.getlength(text) + 26 * scale)
    height = round(32 * scale)
    big = Image.new("RGBA", (width * 3, height * 3), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, width * 3 - 1, height * 3 - 1), 9 * scale * 3, fill=INK)
    small = big.resize((width, height), Image.LANCZOS)
    ImageDraw.Draw(small).text((width / 2, height / 2), text, fill=WHITE, font=face, anchor="mm")
    return small


class Layer:
    """Shows RGBA images in a Tk window with per-pixel transparency."""

    def __init__(self, window, click_through=False):
        self.window, self.size, self.shown = window, None, None
        window.geometry("1x1+0+0")
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if MAC:
            import tkinter as tk
            window.attributes("-transparent", True)
            window.configure(bg="systemTransparent")
            self.label = tk.Label(window, bg="systemTransparent", bd=0)
            self.label.pack()
            return
        import ctypes
        from ctypes import wintypes as w
        self.c, self.w = ctypes, w
        user, gdi, handle = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.c_void_p
        self.user, self.gdi = user, gdi
        user.GetAncestor.restype = user.GetDC.restype = gdi.CreateCompatibleDC.restype = handle
        gdi.CreateDIBSection.restype = gdi.SelectObject.restype = handle
        user.GetAncestor.argtypes = [handle, w.UINT]
        user.GetDC.argtypes = gdi.CreateCompatibleDC.argtypes = gdi.DeleteObject.argtypes = [handle]
        gdi.CreateDIBSection.argtypes = [handle, handle, w.UINT, handle, handle, w.DWORD]
        gdi.SelectObject.argtypes = [handle, handle]
        user.UpdateLayeredWindow.argtypes = [handle] * 6 + [w.DWORD, handle, w.DWORD]
        window.update_idletasks()
        self.hwnd = user.GetAncestor(window.winfo_id(), 2)
        # layered | not in the taskbar | never takes focus | (clicks pass through)
        style = 0x80000 | 0x80 | 0x08000000 | (0x20 if click_through else 0)
        user.SetWindowLongW(w.HWND(self.hwnd), -20, user.GetWindowLongW(w.HWND(self.hwnd), -20) | style)
        self.screen = user.GetDC(None)
        self.memory = gdi.CreateCompatibleDC(self.screen)
        self.bitmap = None

    @staticmethod
    def prepare(image):
        """Turn an image into what show() takes. Worth caching for animations."""
        if MAC:
            from PIL import ImageTk
            return image.size, ImageTk.PhotoImage(image)
        r, g, b, a = image.split()
        r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b))
        return image.size, Image.merge("RGBA", (b, g, r, a)).tobytes()

    def hide(self):
        """See-through rather than closed: Windows drops the transparency of a window it re-opens."""
        if self.shown:
            self.show(*self.shown, 0.0)
            self.shown = None

    def show(self, prepared, x, y, alpha=1.0):
        size, data = prepared
        self.shown = prepared, x, y
        if MAC:
            self.label.configure(image=data)
            self.label.image = data
            self.window.attributes("-alpha", alpha)
            self.window.geometry(f"{size[0]}x{size[1]}+{x}+{y}")
            return
        c, w = self.c, self.w
        if size != self.size:
            header = (c.c_uint32 * 10)(40, size[0], -size[1] & 0xFFFFFFFF, 1 | 32 << 16)
            self.bits = c.c_void_p()
            bitmap = self.gdi.CreateDIBSection(self.memory, header, 0, c.byref(self.bits), None, 0)
            self.gdi.SelectObject(self.memory, bitmap)
            if self.bitmap:
                self.gdi.DeleteObject(self.bitmap)
            self.bitmap, self.size = bitmap, size
            self.window.geometry(f"{size[0]}x{size[1]}+{x}+{y}")
        c.memmove(self.bits, data, len(data))
        blend = (c.c_ubyte * 4)(0, 0, max(0, min(255, round(alpha * 255))), 1)
        self.user.UpdateLayeredWindow(self.hwnd, None, c.byref(w.POINT(x, y)), c.byref(w.SIZE(*size)),
                                      self.memory, c.byref(w.POINT(0, 0)), 0, blend, 2)
