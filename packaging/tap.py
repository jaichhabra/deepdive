"""Click for the Mac checks, at a place that follows Deepdive's window or the screen, whatever the screen's size.

    python packaging/tap.py window -27 31     27 points from the window's right edge, 31 from its top
    python packaging/tap.py screen -92 -140   from the screen's right and bottom edges
    python packaging/tap.py middle -59 -46    from the middle of the screen
    python packaging/tap.py find              no click: is the window on the screen, and where?
"""
import sys
import time


def place(box, where, dx, dy):
    """box is (left, top, width, height); like Python's indexes, a negative number counts from the far edge."""
    left, top, width, height = box
    if where == "middle":
        return left + width // 2 + dx, top + height // 2 + dy
    return left + dx + (width if dx < 0 else 0), top + dy + (height if dy < 0 else 0)


def window_box(windows):
    """Deepdive's window among what is on screen: its icon and its drawing layer are smaller."""
    found = [w["kCGWindowBounds"] for w in windows if "eepdive" in str(w.get("kCGWindowOwnerName"))]
    found = [b for b in found if b["Height"] > 300 and b["Width"] > 300]
    if not found:
        sys.exit("Deepdive's window is not on the screen")
    best = max(found, key=lambda b: b["Height"] * b["Width"])
    return tuple(int(best[k]) for k in ("X", "Y", "Width", "Height"))


def main():
    import Quartz
    if sys.argv[1] == "find":
        return print("window at", *window_box(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0)))
    where, dx, dy = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    if where == "window":
        box = window_box(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0))
    else:
        size = Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size
        box = (0, 0, int(size.width), int(size.height))
    point = place(box, where, dx, dy)
    print("click at", *point)
    for kind in (Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, Quartz.CGEventCreateMouseEvent(None, kind, point, 0))
        time.sleep(.1)


if __name__ == "__main__":
    main()
