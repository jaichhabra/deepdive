"""What the Windows installer unpacks, and what it leaves alone. Uses folders of its own; nothing is registered."""
import importlib.util
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

PACKAGING = pathlib.Path(__file__).parent.parent / "packaging"


def load(name):
    spec = importlib.util.spec_from_file_location(name, PACKAGING / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(sys.platform == "win32", "the Windows installer")
class Installer(unittest.TestCase):
    def setUp(self):
        self.build, self.setup = load("build"), load("setup_window")
        self.dir = pathlib.Path(tempfile.mkdtemp())
        app = self.dir / "app"
        (app / "_internal" / "deep").mkdir(parents=True)
        (app / "Deepdive.exe").write_bytes(b"MZ" + bytes(300_000))
        (app / "_internal" / "deep" / "Größe.txt").write_text("here", encoding="utf-8")
        self.build.pack(app, self.dir / "payload.tar.xz")
        for what in (mock.patch.object(self.setup, "HERE", self.dir), mock.patch.object(self.setup, "running", lambda: False)):
            what.start()
            self.addCleanup(what.stop)

    def test_everything_arrives_and_a_second_time_replaces_it(self):
        target, seen = self.dir / "there", []
        for _ in range(2):
            exe = self.setup.install(target, register=False, progress=seen.append)
            self.assertEqual(exe.stat().st_size, 300_002)
            self.assertEqual((target / "_internal" / "deep" / "Größe.txt").read_text(encoding="utf-8"), "here")
            (target / "old.dll").write_text("of the version before")
        self.assertTrue(all(0 < p <= 1 for p in seen))
        self.assertEqual(seen[-1], 1)
        self.setup.install(target, register=False)
        self.assertFalse((target / "old.dll").exists())

    def test_a_folder_with_other_things_in_it_is_left_alone(self):
        target = self.dir / "mine"
        target.mkdir()
        (target / "letter.txt").write_text("dear")
        with self.assertRaisesRegex(RuntimeError, "left it alone"):
            self.setup.install(target, register=False)
        self.assertEqual([p.name for p in target.iterdir()], ["letter.txt"])


if __name__ == "__main__":
    unittest.main()
