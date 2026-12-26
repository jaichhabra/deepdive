"""Click for the Mac checks, at a place that follows Deepdive's window or the screen, whatever the screen's size.

    python packaging/tap.py window -27 31     27 points from the window's right edge, 31 from its top
    python packaging/tap.py screen -92 -140   from the screen's right and bottom edges
    python packaging/tap.py middle -59 -46    from the middle of the screen
    python packaging/tap.py find              no click: is the window on the screen, and where?
    python packaging/tap.py drawn photo.png   no click: does this photo of the screen show Dip and the water?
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


def drawn(photo, box, scale=1):
    """Whether the top of the window holds water and a dark mask. Without them it is one pale colour."""
    left, top, width, _ = box
    part = photo.convert("RGB").crop([int(v * scale) for v in (left, top + 45, left + width, top + 240)])
    dots = [part.getpixel((x, y)) for x in range(0, part.width, 4) for y in range(0, part.height, 4)]
    water = sum(b - r > 80 for r, g, b in dots) / len(dots)
    mask = sum(max(d) < 90 for d in dots) / len(dots)
    return water > .1 and mask > .02, f"{water:.0%} water, {mask:.0%} mask"


def main():
    import Quartz
    if sys.argv[1] == "drawn":
        from PIL import Image
        photo = Image.open(sys.argv[2])
        box = window_box(Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, 0))
        fine, seen = drawn(photo, box, photo.width / Quartz.CGDisplayBounds(Quartz.CGMainDisplayID()).size.width)
        return print("Dip and the water:", "drawn" if fine else "MISSING", f"({seen})")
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
