"""Copy the app's window and icon into the website, so the demo there is always the real one."""
import pathlib
import shutil

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = ROOT / "website"


def main():
    shutil.rmtree(SITE / "app", ignore_errors=True)
    shutil.copytree(ROOT / "deepdive" / "ui", SITE / "app")
    (SITE / "assets").mkdir(parents=True, exist_ok=True)
    Image.open(ROOT / "packaging" / "icon.png").resize((256, 256), Image.LANCZOS).save(SITE / "assets" / "icon.png")


if __name__ == "__main__":
    main()
