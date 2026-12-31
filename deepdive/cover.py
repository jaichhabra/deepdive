"""The window until its page is there.

The page is drawn by a browser that the system starts for us (WebView2 on Windows, WebKit on a Mac). That takes a second
or two, and on a cold or busy computer much longer, with nothing in the window meanwhile. So Dip stands there at once,
drawn by the window itself.
"""
import ctypes
import io
import shutil
import sys
import threading
import time

SKY = {False: "#E3F2F7", True: "#0B1A22"}  # --sky in ui/app.css, by day and by night
SOFT = {False: "#4F6973", True: "#9DB8C1"}  # and --soft
MIDDLE, SIDE = 128, 128 / 0.72  # Dip stands where the page has its own, and is as large. 0.72: the rest is its shadow
SAYS = ((2.5, "Starting…"), (15, "Still starting. This can take a minute\nafter your computer was off or asleep."))
BROKEN = "The part of Windows that draws this window\n(Edge WebView2) didn't start.\n\nQuit from the icon and open Deepdive again.\nIf that doesn't help, restart your computer."


def night():
    """Whether apps are dark on this computer."""
    try:
        if sys.platform == "win32":
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
                return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        from Foundation import NSUserDefaults
        return NSUserDefaults.standardUserDefaults().stringForKey_("AppleInterfaceStyle") == "Dark"
    except Exception:  # never chosen, or an older system
        return False


def kept(home):
    """The folder where the window's browser keeps the drawing it has prepared, so the next start is quicker. A start
    that never reached the page may have left it damaged: then it begins anew. None, for a folder of its own this once, if
    it can't be used now."""
    folder, unsure = home / "window", home / "window" / "starting"
    try:  # a browser running in it holds this file, and it can't be removed. After a power cut it just lies there
        (folder / "EBWebView" / "lockfile").unlink(missing_ok=True)
        if unsure.exists():
            old = home / f"window-{time.time_ns()}"
            folder.rename(old)
            shutil.rmtree(old, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
        unsure.touch()
        return folder
    except OSError:
        return None


def picture(side):
    from deepdive import tile
    png = io.BytesIO()
    tile.render(width=side).save(png, "PNG")
    return png.getvalue()


class Cover:
    """On Windows."""

    def __init__(self, window, folder=None):
        self.window, self.folder = window, folder
        self.panel = self.words = None
        self.hidden = self.failed = False
        self.times = [("", time.monotonic())]
        window.events.before_show += self.put
        window.events.loaded += self.loaded

    def put(self):
        """On the window's own thread, just before it is shown for the first time."""
        self.panel = self.build(self.window.native)
        threading.Thread(target=self.talk, daemon=True).start()

    def build(self, form):
        import System.Windows.Forms as Forms
        from System.Drawing import Bitmap, Color, ColorTranslator, ContentAlignment, Font
        from System.IO import MemoryStream
        self.hwnd, scale = form.Handle.ToInt64(), form.DeviceDpi / 96
        panel = Forms.Panel()
        panel.BackColor = form.BackColor
        panel.Bounds = form.ClientRectangle
        panel.Anchor = (Forms.AnchorStyles.Top | Forms.AnchorStyles.Bottom | Forms.AnchorStyles.Left
                        | Forms.AnchorStyles.Right)
        side = round(SIDE * scale)
        dip = Forms.PictureBox()
        dip.Image = Bitmap(MemoryStream(picture(side)))
        dip.SetBounds((panel.Width - side) // 2, round(MIDDLE * scale) - side // 2, side, side)
        self.words = words = Forms.Label()
        words.Font = Font("Segoe UI", 10.5)
        words.ForeColor = ColorTranslator.FromHtml(SOFT[night()])
        words.BackColor = Color.Transparent
        words.TextAlign = ContentAlignment.TopCenter
        words.SetBounds(0, round(236 * scale), panel.Width, round(160 * scale))
        panel.Controls.Add(dip)
        panel.Controls.Add(words)
        form.Controls.Add(panel)
        panel.BringToFront()
        if hasattr(form, "webview") and hasattr(form.webview, "CoreWebView2InitializationCompleted"):
            form.webview.CoreWebView2InitializationCompleted += self.browser
        return panel

    def on_its_thread(self, act):
        from System import Action
        self.window.native.BeginInvoke(Action(act))

    def write(self, text):
        self.words.Text = text

    def remove(self, panel):
        self.window.native.Controls.Remove(panel)
        panel.Dispose()

    def on_screen(self):
        return ctypes.windll.user32.IsWindowVisible(ctypes.c_void_p(self.hwnd))

    def browser(self, sender, args):
        self.times.append(("browser", time.monotonic()))
        if args.IsSuccess:
            # its folder is kept now, so it mustn't remember what is typed into the window
            sender.CoreWebView2.Settings.IsGeneralAutofillEnabled = False
        else:  # the window library has logged why. The next start takes a new folder
            self.failed = True
            self.write(BROKEN)

    def talk(self):
        for after, text in SAYS:
            time.sleep(max(0, self.times[0][1] + after - time.monotonic()))
            if not self.panel or self.failed:
                return
            self.on_its_thread(lambda text=text: self.failed or self.write(text))

    def loaded(self):
        """The page is there but may not be on the screen yet; it says so itself with seen(). If it doesn't, it gets a
        few seconds in which the window can be seen."""
        self.times.append(("page", time.monotonic()))
        if self.folder:
            (self.folder / "starting").unlink(missing_ok=True)
        threading.Thread(target=self.lift_anyway, daemon=True).start()

    def lift_anyway(self, left=4.0):
        self.hidden = not self.on_screen()  # started with the computer
        while self.panel and left > 0:
            time.sleep(0.2)
            if self.on_screen():
                left -= 0.2
        self.seen()

    def seen(self):
        panel, self.panel = self.panel, None
        if not panel:
            return
        self.times.append(("picture", time.monotonic()))
        if not self.hidden and self.times[-1][1] - self.times[0][1] > 10:  # for the log: which part kept somebody waiting
            print("window: slow start, " + ", ".join(
                f"{what} {at - before:.1f} s" for (_, before), (what, at) in zip(self.times, self.times[1:])), file=sys.stderr)
        self.on_its_thread(lambda: self.remove(panel))


class MacCover(Cover):
    def build(self, window):
        from AppKit import (NSColor, NSFont, NSImage, NSImageView, NSMakeRect, NSTextAlignmentCenter, NSTextField, NSView,
                            NSViewHeightSizable, NSViewWidthSizable, NSWindowAbove)
        from Foundation import NSData

        def colour(text):
            return NSColor.colorWithSRGBRed_green_blue_alpha_(*(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5)), 1)
        frame = window.contentView().superview()  # the page itself takes the place of the content once it is there
        size = frame.bounds().size
        panel = NSView.alloc().initWithFrame_(frame.bounds())
        panel.setAutoresizingMask_(NSViewWidthSizable | NSViewHeightSizable)
        panel.setWantsLayer_(True)
        panel.layer().setBackgroundColor_(colour(SKY[night()]).CGColor())
        png = picture(round(SIDE * window.backingScaleFactor()))
        image = NSImage.alloc().initWithData_(NSData.dataWithBytes_length_(png, len(png)))
        image.setSize_((SIDE, SIDE))
        dip = NSImageView.imageViewWithImage_(image)  # heights count from below
        dip.setFrame_(NSMakeRect((size.width - SIDE) / 2, size.height - MIDDLE - SIDE / 2, SIDE, SIDE))
        self.words = words = NSTextField.wrappingLabelWithString_("")
        words.setFont_(NSFont.systemFontOfSize_(13))
        words.setTextColor_(colour(SOFT[night()]))
        words.setAlignment_(NSTextAlignmentCenter)
        words.setSelectable_(False)
        words.setFrame_(NSMakeRect(20, size.height - 236 - 160, size.width - 40, 160))
        panel.addSubview_(dip)
        panel.addSubview_(words)
        frame.addSubview_positioned_relativeTo_(panel, NSWindowAbove, None)
        return panel

    def on_its_thread(self, act):
        from PyObjCTools import AppHelper
        AppHelper.callAfter(act)

    def write(self, text):
        self.words.setStringValue_(text)

    def remove(self, panel):
        panel.removeFromSuperview()

    def on_screen(self):
        return self.window.native.isVisible()
