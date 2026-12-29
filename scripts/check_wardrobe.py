"""Exercise the real Qt fitting room with an isolated SQLite archive."""
import os
from pathlib import Path
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.outfit import KEY, POSES, Outfit, decorate
from yuanyuan.engine.wardrobe import Wardrobe
from yuanyuan.life.save import Save


def click(button):
    assert button.isEnabled() and button.isVisible()
    QTest.mouseClick(button, Qt.MouseButton.LeftButton)


def pixels(image, fmt):
    # QPixmap copies can lose the sRGB tag on Cocoa. Compare the actual channels.
    normalized = image.convertToFormat(fmt)
    return normalized.constBits().asstring(normalized.sizeInBytes())


def main(folder):
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    path = Path(folder) / "test.db"
    store = Save(path)
    store.set("focus_session", {"remaining": 238})
    assert Outfit.read(store) == Outfit()
    store.set(KEY, {"head": [], "neck": "new", "dye": None})
    assert Outfit.read(store) == Outfit()
    store.set(KEY, None)
    look = Outfit("bow", "bell", "berry", "sailor", "lake")
    for invalid in ([], "other", None):
        store.set(KEY, {"head": "cap", "neck": "tie", "dye": "pine",
                        "body": invalid, "fabric": invalid})
        assert Outfit.read(store) == Outfit("cap", "tie", "pine")
    store.set(KEY, {"head": "daisy", "dye": "lake"})
    assert Outfit.read(store) == Outfit("daisy", "", "lake")
    store.set(KEY, None)
    frames = 0
    for name, poses in POSES.items():
        paths = pack.states[name].frame_paths
        assert len(paths) == len(poses), name
        for i, source in enumerate(paths):
            pix = QPixmap(str(source))
            assert not pix.isNull()
            assert decorate(pix, name, i, Outfit()).cacheKey() == pix.cacheKey()
            for outfit in (look, Outfit("cap", "tie"), Outfit("daisy", "bell", "pine")):
                image = decorate(pix, name, i, outfit).toImage()
                assert image != pix.toImage()
                assert not any(image.pixelColor(x, 0).alpha() for x in range(image.width())), (name, i)
            original = pix.toImage()
            fmt = QImage.Format.Format_ARGB32_Premultiplied
            source_pixels = pixels(original, fmt)
            alpha = pixels(original, QImage.Format.Format_Alpha8)
            top = pixels(original.copy(0, 0, 484, 115), fmt)
            for body in ("sailor", "knit", "denim"):
                image = decorate(pix, name, i, Outfit(body=body)).toImage()
                assert pixels(image, fmt) != source_pixels, (name, i, body)
                assert pixels(image, QImage.Format.Format_Alpha8) == alpha, (name, i, body)
                assert pixels(image.copy(0, 0, 484, 115), fmt) == top, (name, i, body)
            frames += 1
    print("逐帧换装与画布检查", frames)

    def open_room():
        room = Wardrobe(pack, Outfit.read(store), lambda draft: draft.write(store))
        room.show()
        app.processEvents()
        return room

    room = open_room()
    assert not room.apply.isEnabled()
    scroll = room.findChild(QScrollArea)
    if scroll:
        assert room.height() < room.screen().availableGeometry().height()
        scroll.ensureWidgetVisible(room.buttons["dye", "pine"])
        app.processEvents()
        assert room.apply.isVisible() and not room.buttons["dye", "pine"].visibleRegion().isEmpty()
        scroll.ensureWidgetVisible(room.stage)
    assert not room.buttons["fabric", "pine"].isEnabled()
    click(room.buttons["body", "knit"])
    click(room.buttons["fabric", "pine"])
    assert room.draft == Outfit(body="knit", fabric="pine")
    click(room.buttons["head", "cap"])
    click(room.poses["run"])
    assert room.timer.isActive()
    QTest.keyClick(room, Qt.Key.Key_Escape)
    assert not room.isVisible() and not room.timer.isActive() and store.get(KEY) is None
    room = open_room()
    for slot, key in vars(look).items():
        click(room.buttons[slot, key])
    assert room.draft == look
    if len(sys.argv) > 1:
        assert room.grab().save(sys.argv[1])
    for key in room.poses:
        click(room.poses[key])
        assert room.poses[key].isChecked()
        if key in ("run", "sleep", "side"):
            assert room.frame[0] == {"run": "run", "sleep": "sleep", "side": "walk"}[key]
        shown = set()
        while room.timer.isActive():
            shown.add(room.frame)
            room.timer.stop()
            room.advance()
        if key == "run":
            assert shown == {("run", i) for i in range(24)}
    click(room.poses["side"])
    assert room.frame == ("walk", 0)
    click(room.poses["sleep"])
    assert room.frame == ("sleep", 0)
    click(room.buttons["neck", "bell"])
    assert room.frame == ("idle", 0)
    store._conn.execute("PRAGMA query_only=ON")
    click(room.apply)
    assert room.isVisible() and "未能保存" in room.status.text() and store.get(KEY) is None
    store._conn.execute("PRAGMA query_only=OFF")
    click(room.apply)
    assert not room.isVisible()
    store.close()
    store = Save(path)
    assert Outfit.read(store) == look and store.get("focus_session") == {"remaining": 238}
    room = open_room()
    click(room.reset)
    click(room.cancel)
    assert Outfit.read(store) == look
    room = open_room()
    click(room.reset)
    click(room.apply)
    assert Outfit.read(store) == Outfit()
    store.close()
    print("衣橱预览、取消、只读回滚、重试、重启、恢复原装通过")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ[EDITION.env("PROFILE")] = tmp
        main(tmp)
