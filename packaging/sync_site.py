"""Copy the app's window and icon into the website, so the demo there is always the real one, and write the version
number that installed copies look up (deepdive/news.py). It counts from the moment the website is deployed.

Also gives every script and style link the same new version, so browsers never mix old files with new ones.
Run it after any change to deepdive/ui or to the website's own .css and .js files.
"""
import hashlib
import json
import pathlib
import re
import shutil

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "website"
LINK = re.compile(r'((?:src|href)="(?:app/)?(?:[\w-]+\.(?:js|css)|app/index\.html\?mode=\w+))(?:[?&]v=\w+)?"')


def main():
    shutil.rmtree(SITE / "app", ignore_errors=True)
    shutil.copytree(ROOT / "deepdive" / "ui", SITE / "app")
    page = SITE / "app" / "index.html"  # only this copy may play the scripted demo
    page.write_text(page.read_text(encoding="utf-8").replace("<html ", "<html data-demo ", 1), encoding="utf-8", newline="\n")
    (SITE / "assets").mkdir(parents=True, exist_ok=True)
    Image.open(ROOT / "packaging" / "icon.png").resize((256, 256), Image.LANCZOS).save(SITE / "assets" / "icon.png")
    number = re.search(r'__version__ = "([\d.]+)"', (ROOT / "deepdive" / "__init__.py").read_text(encoding="utf-8"))[1]
    (SITE / "version.json").write_text(json.dumps({"version": number}) + "\n", encoding="utf-8", newline="\n")
    parts = [p for folder in (SITE, SITE / "app") for p in sorted(folder.iterdir()) if p.suffix in (".js", ".css")]
    version = hashlib.sha256(b"".join(p.read_bytes().replace(b"\r\n", b"\n") for p in parts)).hexdigest()[:8]
    for page in [*SITE.glob("*.html"), SITE / "app" / "index.html"]:
        text = page.read_text(encoding="utf-8")
        new = LINK.sub(lambda m: f'{m[1]}{"&" if "?" in m[1] else "?"}v={version}"', text)
        page.write_text(new, encoding="utf-8", newline="\n")
    print("version", version)


if __name__ == "__main__":
    main()
