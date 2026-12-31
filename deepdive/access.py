"""Buttons and fields by their real names, from the system's accessibility service.

Both classes offer: elements(window), texts(window), press(el), fill(el, text), scroll(window, notches),
name_at(x, y) and current(el). Password fields are never listed.
"""
import ctypes
import functools
import threading
import time
from dataclasses import dataclass, field

from .core import TROUBLE, Missed

try:
    from _ctypes import COMError  # how Windows' accessibility service says no. It is no OSError.
except ImportError:  # a Mac
    COMError = OSError

LIMIT = 120


def or_missed(step):
    """An app that says no, or whose window has changed meanwhile, is a miss: another way is tried. These errors used to
    end the request and show the person nothing but a number."""
    @functools.wraps(step)
    def tried(self, what, *more):
        try:
            return step(self, what, *more)
        except (OSError, COMError):
            raise Missed(f"{what if isinstance(what, Element) else 'This app'} didn't answer.") from None
    return tried


@dataclass
class Element:
    role: str
    name: str
    rect: tuple  # screen coordinates
    window: object
    has_text: bool = False
    ref: object = field(default=None, repr=False)
    at: tuple = (0, 0)  # centre, in screenshot pixels

    @property
    def centre(self):
        l, t, r, b = self.rect
        return (l + r) // 2, (t + b) // 2

    def __str__(self):
        return f'{self.role} "{self.name}"' if self.name else self.role


def clean(text, limit=60):
    """Names come from whatever is on screen: one short line, no quotes to break out of."""
    return " ".join(str(text or "").replace('"', "'").split())[:limit]


class WindowsAccess:
    ROLES = {50000: "button", 50002: "checkbox", 50003: "dropdown", 50004: "field", 50005: "link",
             50007: "item", 50011: "menu item", 50013: "option", 50015: "slider", 50019: "tab",
             50024: "tree item", 50029: "row", 50030: "document", 50031: "button"}
    EDITABLE = {50003, 50004, 50030}

    def __init__(self):
        self.local = threading.local()

    def _uia(self):
        """UI Automation, set up once per thread."""
        if not hasattr(self.local, "uia"):
            import comtypes
            import comtypes.client
            try:
                comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
            except OSError:  # this thread already has COM
                pass
            comtypes.client.GetModule("UIAutomationCore.dll")
            from comtypes.gen import UIAutomationClient as api
            uia = comtypes.client.CreateObject(api.CUIAutomation8, interface=api.IUIAutomation2)
            uia.ConnectionTimeout, uia.TransactionTimeout = 2000, 3000  # a frozen app must not freeze us
            cache = uia.CreateCacheRequest()
            for prop in (30001, 30003, 30005, 30019, 30045):  # rect, type, name, is password, value
                cache.AddProperty(prop)
            kinds = None
            for role in self.ROLES:
                one = uia.CreatePropertyCondition(30003, role)
                kinds = uia.CreateOrCondition(kinds, one) if kinds else one
            usable = uia.CreateAndCondition(uia.CreatePropertyCondition(30010, True),   # enabled
                                            uia.CreatePropertyCondition(30022, False))  # on screen
            self.local.uia, self.local.api, self.local.cache = uia, api, cache
            self.local.wanted = uia.CreateAndCondition(kinds, usable)
        return self.local.uia, self.local.api

    def elements(self, window):
        uia, _ = self._uia()
        root = uia.ElementFromHandle(window)
        found = root.FindAllBuildCache(4, self.local.wanted, self.local.cache)
        out = []
        for i in range(min(found.Length, LIMIT * 3)):
            el = found.GetElement(i)
            kind = el.CachedControlType
            name = clean(el.CachedName)
            if el.CachedIsPassword or (not name and kind not in self.EDITABLE):
                continue
            r = el.CachedBoundingRectangle
            if r.right - r.left < 4 or r.bottom - r.top < 4:
                continue
            value = el.GetCachedPropertyValue(30045)
            out.append(Element(self.ROLES[kind], name, (r.left, r.top, r.right, r.bottom), window,
                               bool(isinstance(value, str) and value.strip()) or kind == 50030, el))
            if len(out) == LIMIT:
                break
        return out

    def texts(self, window):
        """What it says without being a button: a calculator's display, a question in a dialog. Of a page in a browser,
        which is all text, only what says that something went wrong."""
        uia, _ = self._uia()
        kind = ctypes.create_unicode_buffer(64)
        ctypes.windll.user32.GetClassNameW(ctypes.c_void_p(window), kind, 64)
        text = uia.CreatePropertyCondition(30003, 50020)
        if kind.value.startswith(("Chrome_WidgetWin", "Mozilla")):
            wrong = None
            for words in TROUBLE:
                one = uia.CreatePropertyConditionEx(30005, words, 3)  # part of the name, in capitals or not
                wrong = uia.CreateOrCondition(wrong, one) if wrong else one
            text = uia.CreateAndCondition(text, wrong)
        shown = uia.CreateAndCondition(text, uia.CreatePropertyCondition(30022, False))
        found = uia.ElementFromHandle(window).FindAllBuildCache(4, shown, self.local.cache)
        out = []
        for i in range(min(found.Length, 20)):
            el = found.GetElement(i)
            r = el.CachedBoundingRectangle
            out.append(Element("text", clean(el.CachedName, 120), (r.left, r.top, r.right, r.bottom), window))
        return out

    def current(self, el):
        """Its position now. Raises if it changed since it was listed."""
        try:
            same = clean(el.ref.CurrentName) == el.name and el.ref.CurrentIsEnabled
            r = el.ref.CurrentBoundingRectangle
        except (OSError, COMError):
            same = False
        if not same:
            raise Missed(f"{el} changed or went away, so I left it alone.")
        return r.left, r.top, r.right, r.bottom

    def _pattern(self, el, number, interface):
        pointer = el.ref.GetCurrentPattern(number)
        return pointer.QueryInterface(interface) if pointer else None

    @or_missed
    def press(self, el):
        """Presses it without the mouse. False when the app offers no way to."""
        _, api = self._uia()
        for number, interface, act in (
                (10015, api.IUIAutomationTogglePattern, "Toggle"),
                (10000, api.IUIAutomationInvokePattern, "Invoke"),
                (10010, api.IUIAutomationSelectionItemPattern, "Select"),
                (10005, api.IUIAutomationExpandCollapsePattern, "Expand"),
                (10018, api.IUIAutomationLegacyIAccessiblePattern, "DoDefaultAction")):
            pattern = self._pattern(el, number, interface)
            if pattern:
                try:
                    getattr(pattern, act)()
                except (OSError, COMError) as e:
                    # A button that opens a dialog may not return until the dialog closes.
                    if e.args and (e.args[0] & 0xFFFFFFFF) == 0x80131505:
                        return True
                    raise Missed(f"The app refused to press {el}.") from None
                return True
        return False

    @or_missed
    def fill(self, el, text):
        """Replaces the text of a field without the keyboard. False when the app offers no way to."""
        _, api = self._uia()
        pattern = self._pattern(el, 10002, api.IUIAutomationValuePattern)
        if not pattern or pattern.CurrentIsReadOnly:
            return False
        try:
            pattern.SetValue(text)
        except (OSError, COMError):
            raise Missed(f"The app refused text in {el}.") from None
        return True

    @or_missed
    def scroll(self, window, notches):
        uia, api = self._uia()
        area = uia.ElementFromHandle(window).FindFirst(4, uia.CreatePropertyCondition(30058, True))
        if not area:
            return False
        pattern = area.GetCurrentPattern(10004).QueryInterface(api.IUIAutomationScrollPattern)
        for _ in range(min(abs(notches), 20)):
            pattern.Scroll(2, 4 if notches > 0 else 1)  # 2 none, 4 small down, 1 small up
        return True

    def name_at(self, x, y):
        uia, _ = self._uia()
        from ctypes import wintypes
        el = uia.ElementFromPoint(wintypes.POINT(x, y))
        return clean(el.CurrentName) if el else ""


class MacAccess:
    ROLES = {"AXButton": "button", "AXCheckBox": "checkbox", "AXPopUpButton": "dropdown",
             "AXMenuButton": "button", "AXTextField": "field", "AXTextArea": "document",
             "AXComboBox": "field", "AXLink": "link", "AXMenuItem": "menu item",
             "AXRadioButton": "option", "AXSlider": "slider", "AXRow": "row", "AXCell": "item",
             "AXDisclosureTriangle": "button"}

    def __init__(self):
        import ApplicationServices
        self.ax = ApplicationServices
        self.read = {}  # window -> the texts passed on the way to its buttons
        self.system = self.ax.AXUIElementCreateSystemWide()

    def _get(self, ref, name):
        error, value = self.ax.AXUIElementCopyAttributeValue(ref, name, None)
        return None if error else value

    ALL = ("AXRole", "AXSubrole", "AXPosition", "AXSize", "AXTitle", "AXDescription", "AXEnabled", "AXValue", "AXChildren")

    def _all(self, ref):
        """{name: value} of everything in ALL, in one question to the app: each one takes it a moment to answer."""
        try:
            error, values = self.ax.AXUIElementCopyMultipleAttributeValues(ref, self.ALL, 0, None)
        except (AttributeError, TypeError, ValueError):
            error, values = 1, None
        if error or not values or len(values) != len(self.ALL):
            return {name: self._get(ref, name) for name in self.ALL}
        return dict(zip(self.ALL, values))  # what it doesn't have comes as an object that holds an error

    def _box(self, position, size):
        try:
            ok, p = self.ax.AXValueGetValue(position, self.ax.kAXValueCGPointType, None)
            fine, s = self.ax.AXValueGetValue(size, self.ax.kAXValueCGSizeType, None)
        except (TypeError, ValueError):  # it has none
            return None
        return (int(p.x), int(p.y), int(p.x + s.width), int(p.y + s.height)) if ok and fine else None

    def _rect(self, ref):
        return self._box(self._get(ref, "AXPosition"), self._get(ref, "AXSize"))

    def _name(self, ref):
        return self._called(self._get(ref, "AXTitle"), self._get(ref, "AXDescription"))

    @staticmethod
    def _called(*names):
        return clean(next((n for n in names if isinstance(n, str) and n), None))

    def _root(self, window):
        """window is (pid, window number)."""
        app = self.ax.AXUIElementCreateApplication(window[0])
        self.ax.AXUIElementSetMessagingTimeout(app, 2.0)
        # Browsers name what is on their pages only once someone asks: Chrome when the app's own role is read, and apps
        # built on Electron (Discord, Slack, VS Code) when this is set. Until then they offer nothing but their toolbar.
        self._get(app, "AXRole")
        self.ax.AXUIElementSetAttributeValue(app, "AXManualAccessibility", True)
        return self._get(app, "AXFocusedWindow") or self._get(app, "AXMainWindow") or app

    def _walk(self, window, seconds=2.0):
        """(element, all it says about itself), from the window down."""
        end, queue = time.monotonic() + seconds, [self._root(window)]
        while queue and time.monotonic() < end:
            ref = queue.pop(0)
            about = self._all(ref)
            yield ref, about
            try:
                queue.extend(about["AXChildren"] or ())
            except TypeError:  # it has none
                pass

    def texts(self, window):
        return self.read.get(window, [])

    def elements(self, window):
        out, said = [], []
        self.read = {window: said}
        for ref, about in self._walk(window):
            role = self.ROLES.get(about["AXRole"]) if isinstance(about["AXRole"], str) else None
            if about["AXRole"] == "AXStaticText" and len(said) < 200:
                words = about["AXValue"] if isinstance(about["AXValue"], str) else self._called(about["AXTitle"], about["AXDescription"])
                said.append(Element("text", clean(words, 120), self._box(about["AXPosition"], about["AXSize"]) or (0, 0, 0, 0), window))
            if not role or about["AXSubrole"] == "AXSecureTextField":
                continue
            rect, name = self._box(about["AXPosition"], about["AXSize"]), self._called(about["AXTitle"], about["AXDescription"])
            if about["AXEnabled"] is False or not rect or rect[2] - rect[0] < 4:
                continue
            if not name and role not in ("field", "document", "dropdown"):
                continue
            value = about["AXValue"]
            out.append(Element(role, name, rect, window,
                               isinstance(value, str) and bool(value.strip()), ref))
            if len(out) == LIMIT:
                break
        return out

    def current(self, el):
        rect = self._rect(el.ref)
        if not rect or self._name(el.ref) != el.name:
            raise Missed(f"{el} changed or went away, so I left it alone.")
        return rect

    def press(self, el):
        if self._get(el.ref, "ChromeAXNodeId") is not None:  # on a page in Chrome, Edge or an app built on them
            # There a press by name is reported as done and does nothing. A key does it, sent to that app alone.
            if not self._focus(el):
                return False
            return el.role in ("field", "document") or self._key(el, 36 if el.role in ("link", "menu item") else 49)
        return self.ax.AXUIElementPerformAction(el.ref, "AXPress") == 0

    def _focus(self, el):
        """Whether the keyboard of its app is on this now. A key must never land anywhere else."""
        self.ax.AXUIElementSetAttributeValue(el.ref, "AXFocused", True)
        for _ in range(10):
            time.sleep(0.05)
            if self._get(el.ref, "AXFocused"):
                return True
        return False

    def _key(self, el, code, flags=0, text=""):  # 36 is Return, 49 the space bar
        import Quartz
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
            Quartz.CGEventSetFlags(event, flags)
            if text:
                Quartz.CGEventKeyboardSetUnicodeString(event, len(text.encode("utf-16-le")) // 2, text)
            Quartz.CGEventPostToPid(el.window[0], event)
            time.sleep(0.03)
        return True

    a = 0  # the key of the letter A, which is not in the same place on every keyboard

    def fill(self, el, text):
        def there():
            time.sleep(0.15)
            value = self._get(el.ref, "AXValue")
            return not isinstance(value, str) or text.strip() in value
        if self.ax.AXUIElementSetAttributeValue(el.ref, "AXValue", text) == 0 and there():
            return True
        # Safari says yes and changes nothing on a page. Typed into that app alone it arrives. No line breaks: in a chat
        # those would send it.
        if "\n" in text or not self._focus(el):
            return False
        self._key(el, self.a, 1 << 20)  # cmd+a
        for start in range(0, len(text), 8):  # an event holds 20 units, and an emoji can take several
            self._key(el, 0, 0, text[start:start + 8])
        return there()

    def scroll(self, window, notches):
        for ref, about in self._walk(window):
            if about["AXRole"] == "AXScrollArea":
                action = "AXScrollDownByPage" if notches > 0 else "AXScrollUpByPage"
                return self.ax.AXUIElementPerformAction(ref, action) == 0
        return False

    def name_at(self, x, y):
        error, ref = self.ax.AXUIElementCopyElementAtPosition(self.system, x, y, None)
        return "" if error or ref is None else self._name(ref)
