import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import page


class Publishing(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.dest = self.root / "site"
        self.stage = self.root / "stage"
        for folder, content in [(self.dest, "old"), (self.stage, "new")]:
            (folder / "clips").mkdir(parents=True)
            (folder / "clips/a.wav").write_text(content)
            (folder / "index.html").write_text(content)
        (self.dest / "clips/keep.wav").write_text("keep")
        (self.stage / "clips/b.wav").write_text("new")

    def assert_preserved(self):
        self.assertEqual((self.dest / "index.html").read_text(), "old")
        self.assertEqual((self.dest / "clips/a.wav").read_text(), "old")
        self.assertFalse((self.dest / "clips/b.wav").exists())
        self.assertEqual((self.dest / "clips/keep.wav").read_text(), "keep")

    def test_missing_speech(self):
        with patch.object(page, "render", side_effect=SystemExit("missing")):
            with self.assertRaises(SystemExit):
                page.build([], {}, [], {}, None, self.dest)
        self.assert_preserved()

    def test_interrupted_install(self):
        replace = Path.replace

        def fail_last(src, dst):
            if src == self.stage / "index.html":
                raise OSError("write failed")
            return replace(src, dst)

        with patch.object(Path, "replace", fail_last):
            with self.assertRaisesRegex(OSError, "write failed"):
                page.install(self.stage, self.dest)
        self.assert_preserved()

    def test_success(self):
        page.install(self.stage, self.dest)
        for file in ("index.html", "clips/a.wav", "clips/b.wav"):
            self.assertEqual((self.dest / file).read_text(), "new")
        self.assertEqual((self.dest / "clips/keep.wav").read_text(), "keep")

    def test_symlink(self):
        outside = self.root / "other"
        outside.write_text("unchanged")
        (self.dest / "clips/b.wav").symlink_to(outside)
        with self.assertRaises(ValueError):
            page.install(self.stage, self.dest)
        self.assertEqual(outside.read_text(), "unchanged")
        self.assertEqual((self.dest / "clips/a.wav").read_text(), "old")
