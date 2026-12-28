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


def no_dock_icon():
    """The helpers are part of Deepdive: one icon in the Dock is enough. Tk asks for its own when it starts, so this
    comes before Tk, and without making the application object, which must be Tk's."""
    if not MAC:
        return
    import objc
    from AppKit import NSApplication
    ask = NSApplication.instanceMethodForSelector_("setActivationPolicy:")

    def setActivationPolicy_(self, _):
        return ask(self, 1)  # a helper: windows, but no Dock icon

    objc.classAddMethods(NSApplication, [
        objc.selector(setActivationPolicy_, selector=b"setActivationPolicy:", signature=ask.signature)])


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

    def __init__(self, window, click_through=False, level=19):
        """level: how high it floats on a Mac. Apps are at 0, the Dock at 20 and the menu bar at 24."""
        self.window, self.size, self.shown = window, None, None
        window.geometry("1x1+0+0")
        window.overrideredirect(True)
        window.attributes("-topmost", True)
        if MAC:
            window.attributes("-transparent", True)
            window.configure(bg="systemTransparent")
            self.click_through, self.level, self.paper = click_through, level, None
            window.update_idletasks()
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
        r, g, b, a = image.split()
        r, g, b = (ImageChops.multiply(c, a) for c in (r, g, b))
        return Layer.pack(Image.merge("RGBA", (r, g, b, a) if MAC else (b, g, r, a)))

    @staticmethod
    def pack(flat):
        """The same for a picture that is that far already: colours multiplied by their alpha, blue first on Windows."""
        if MAC:
            import Quartz
            return flat.size, Quartz.CGImageCreate(
                *flat.size, 8, 32, flat.width * 4, Quartz.CGColorSpaceCreateDeviceRGB(),
                Quartz.kCGImageAlphaPremultipliedLast, Quartz.CGDataProviderCreateWithCFData(flat.tobytes()), None, False, 0)
        return flat.size, flat.tobytes()

    def hide(self):
        """See-through rather than closed: Windows drops the transparency of a window it re-opens."""
        if self.shown:
            self.show(*self.shown[:3], 0.0)
            self.shown = None

    def close(self):
        """For good. Whoever wants it again makes a new one."""
        if not MAC:
            if self.bitmap:
                self.gdi.DeleteObject(self.bitmap)
            self.gdi.DeleteDC(self.c.c_void_p(self.memory))
            self.user.ReleaseDC(None, self.c.c_void_p(self.screen))
        self.window.destroy()

    def _mac_paint(self, size, picture):
        """Straight onto the window: Tk's own pictures stay invisible on a see-through Mac window."""
        import Quartz
        from AppKit import NSApplication, NSColor
        if not self.paper:
            title = self.window.title()
            mine = [w for w in NSApplication.sharedApplication().windows() if w.title() == title]
            if not mine:
                return  # not on screen yet; the next picture will find it
            mine[0].setOpaque_(False)
            mine[0].setBackgroundColor_(NSColor.clearColor())
            mine[0].setHasShadow_(False)
            mine[0].setIgnoresMouseEvents_(self.click_through)  # said either way, clear spots take clicks too
            mine[0].setCollectionBehavior_(1 | 1 << 8)  # on every desktop, and beside full-screen apps
            self.sheet = mine[0]
            view = mine[0].contentView()
            view.setWantsLayer_(True)
            self.paper = Quartz.CALayer.layer()
            self.paper.setZPosition_(1)
            view.layer().addSublayer_(self.paper)
        if self.sheet.level() != self.level:  # Tk's -topmost only works for the first window: the others stayed behind apps
            self.sheet.setLevel_(self.level)
        Quartz.CATransaction.begin()
        Quartz.CATransaction.setDisableActions_(True)  # no fading from one picture to the next
        self.paper.setFrame_(Quartz.CGRectMake(0, 0, *size))
        self.paper.setContents_(picture)
        Quartz.CATransaction.commit()

    def show(self, prepared, x, y, alpha=1.0):
        """Returns False when exactly this is on the screen already."""
        if self.shown and self.shown[0] is prepared and self.shown[1:] == (x, y, alpha) and (not MAC or self.paper):
            return False
        size, data = prepared
        self.shown = prepared, x, y, alpha
        if MAC:
            self.window.attributes("-alpha", alpha)
            self.window.geometry(f"{size[0]}x{size[1]}+{x}+{y}")
            self._mac_paint(size, data)
            return True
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
        return True
