"""Developer tool: turn dip.js into Dip's pictures, and the mark in ui/mark.js into the app icon.

Run after changing either:  python packaging/sprites.py   (needs Microsoft Edge or Chrome)
"""
import pathlib
import shutil
import subprocess
import sys
import tempfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "deepdive" / "sprites"
W, H, COLUMNS = 520, 540, 6
MOODS = ["idle", "thinking", "working", "listening", "happy", "love", "sleeping", "oops", "surprised", "shy"]
EXTRAS = ["happy", "love", "working", "thinking", "sleeping", "oops", "shy"]
CELLS = (["halo", "paint", "goggles", "tile", "small"] + [f"face-{m}" for m in MOODS]
         + [f"extra-{m}" for m in EXTRAS])


def browser():
    for path in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
                 r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if pathlib.Path(path).exists():
            return path
    return shutil.which("chromium") or sys.exit("No Edge or Chrome found.")


def main():
    rows = -(-len(CELLS) // COLUMNS)
    call = {"face": "DipArt.face('{}')", "extra": "DipArt.extra('{}')"}
    cells = "".join(f"<i data-c=\"{call[c.split('-')[0]].format(c.split('-')[1]) if '-' in c else f'DipArt.{c}()'}\"></i>"
                    for c in CELLS)
    page = (f"<!doctype html><style>*{{margin:0}}body{{width:{W * COLUMNS}px;display:grid;"
            f"grid-template-columns:repeat({COLUMNS},{W}px)}}i,svg{{display:block;width:{W}px;height:{H}px}}</style>"
            f"{cells}<script>{(ROOT / 'packaging/dip.js').read_text(encoding='utf-8')}</script>"
            f"<script>{(ROOT / 'deepdive/ui/mark.js').read_text(encoding='utf-8')}</script><script>"
            "DipArt.tile=()=>DipMark();DipArt.small=()=>DipMark('14 13 172 172',16);"
            # ids repeat between drawings, so give each drawing its own
            "document.querySelectorAll('i').forEach((el,n)=>{el.innerHTML=eval(el.dataset.c)"
            ".replace(/id=\"([\\w-]+)\"/g,`id=\"$1_${n}\"`).replace(/url\\(#([\\w-]+)\\)/g,`url(#$1_${n})`)})</script>")
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        html, shot = pathlib.Path(folder) / "sprites.html", pathlib.Path(folder) / "sprites.png"
        html.write_text(page, encoding="utf-8")
        subprocess.run([browser(), "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
                        "--default-background-color=00000000", "--force-device-scale-factor=1",
                        f"--user-data-dir={folder}/profile", f"--window-size={W * COLUMNS},{H * rows}",
                        f"--screenshot={shot}", html.as_uri()], check=True, timeout=90, capture_output=True)
        sheet = Image.open(shot).convert("RGBA")
        for n, name in enumerate(CELLS):
            x, y = n % COLUMNS * W, n // COLUMNS * H
            sheet.crop((x, y, x + W, y + H)).save(OUT / f"{name}.png", optimize=True)
    # the app icon; the smallest sizes get a bigger drawing so it stays readable
    big, small = (Image.open(OUT / f"{n}.png").convert("RGBA").crop((0, 10, 520, 530)) for n in ("tile", "small"))
    for name in ("tile", "small"):
        (OUT / f"{name}.png").unlink()
    big.resize((512, 512), Image.LANCZOS).save(ROOT / "packaging" / "icon.png")
    sizes = [(n, n) for n in (16, 20, 24, 32, 40, 48, 64, 128, 256)]
    pictures = [(small if n[0] <= 32 else big).resize(n, Image.LANCZOS) for n in sizes]
    pictures[-1].save(ROOT / "packaging" / "deepdive.ico", sizes=sizes, append_images=pictures[:-1])


if __name__ == "__main__":
    main()
