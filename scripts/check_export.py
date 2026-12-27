"""验证分享仅发送声明过的宠物帧，且失败时不破坏已有文件。"""
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PyQt6.QtGui import QImage

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from yuanyuan.content.pack_import import import_pack_zip
from yuanyuan.content.pack_export import export_pack_zip


class ExportTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.base = Path(sandbox.name)
        self.pet = self.base / "demo"
        self.frame = self.pet / "sprites/idle/idle_0.png"
        self.frame.parent.mkdir(parents=True)
        image = QImage(2, 2, QImage.Format.Format_ARGB32)
        image.fill(0)
        self.assertTrue(image.save(str(self.frame)))
        self.manifest = self.pet / "manifest.json"
        self.describe("sprites/idle/idle_*.png")
        self.out = self.base / "pet.zip"
        self.out.write_bytes(b"original")

    def describe(self, pattern):
        self.manifest.write_text(json.dumps({
            "meta": {"name": "Test", "license": "CC0"},
            "states": {"idle": {"frames": pattern}, "alert": {"frames": pattern}},
        }), encoding="utf-8")

    def test_round_trip(self):
        (self.pet / "private.txt").write_bytes(b"private")
        (self.frame.parent / "unused.png").write_bytes(self.frame.read_bytes())
        self.assertTrue(export_pack_zip(self.pet, self.out))
        with zipfile.ZipFile(self.out) as archive:
            self.assertCountEqual(archive.namelist(),
                                  ["demo/manifest.json", "demo/sprites/idle/idle_0.png"])
        name, _ = import_pack_zip(self.out, self.base / "imported")
        self.assertEqual(name, "Test")

    def test_cancel(self):
        for cancelled in ("", None):
            self.assertFalse(export_pack_zip(self.pet, cancelled))
        self.assertEqual(self.out.read_bytes(), b"original")

    def reject(self, target=None):
        before = set(self.base.rglob("*"))
        with self.assertRaises((ValueError, OSError)):
            export_pack_zip(self.pet, target or self.out)
        self.assertEqual(set(self.base.rglob("*")), before)
        self.assertEqual(self.out.read_bytes(), b"original")

    def test_output_inside(self):
        self.reject(self.frame.parent / "new.zip")
        self.reject(self.manifest)

    def test_traversal(self):
        for pattern in ("sprites/../../*.png", "../*.png", str(self.frame),
                        r"sprites\..\private.png", "sprites/idle/*.txt"):
            self.describe(pattern)
            self.reject()

    def test_invalid_frame(self):
        self.frame.write_bytes(b"private")
        self.reject()

    def test_hard_link(self):
        (self.base / "outside.png").hardlink_to(self.frame)
        self.reject()

    def test_broken_manifest(self):
        self.manifest.write_bytes(b"{")
        self.reject()

    def test_links(self):
        for item in (self.frame, self.frame.parent, self.manifest, self.pet, self.out):
            other = self.base / "outside"
            item.rename(other)
            try:
                item.symlink_to(other, target_is_directory=other.is_dir())
            except OSError as exc:
                if getattr(exc, "winerror", None) == 1314:
                    self.skipTest("Windows 未授予创建符号链接权限")
                raise
            self.reject()
            item.unlink()
            other.rename(item)
        alias = self.base / "alias"
        alias.symlink_to(self.frame.parent, target_is_directory=True)
        self.reject(alias / "new.zip")

    def test_rollback(self):
        with patch.object(zipfile.ZipFile, "writestr", side_effect=OSError("disk full")):
            self.reject()
        with patch("os.replace", side_effect=OSError("busy")):
            self.reject()


if __name__ == "__main__":
    unittest.main()
