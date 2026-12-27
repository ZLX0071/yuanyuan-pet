"""Exercise whole looks and favorites in a temporary local Qt profile."""
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.looks import FAVORITES, LOOKS, favorites
from yuanyuan.engine.outfit import Outfit, decorate
from yuanyuan.engine.wardrobe import Wardrobe
from yuanyuan.life.save import Save


def check_fit(pack):
    # Face regions measured on the original sprites, independent of outfit anchors.
    faces = {"idle": (66, 35, 33, 26), "walk": (116, 40, 26, 26),
             "sleep": (87, 84, 39, 21)}
    for state in (*faces, "run"):
        for i, path in enumerate(pack.states[state].frame_paths):
            if state == "idle" and i:
                break
            source = QPixmap(str(path))
            original = source.toImage()
            if state == "run":
                eye = (48, 54, 55, 56, 59, 54, 53, 50, 47, 46, 45, 42)[i]
                face = (119, eye-6, 27, 23)
            else:
                face = faces[state]
            rect = [round(v * source.width()/161) for v in face]
            fmt = QImage.Format.Format_ARGB32_Premultiplied

            def pixels(image):
                region = image.copy(*rect).convertToFormat(fmt)
                return region.constBits().asstring(region.sizeInBytes())

            for name, outfit, _ in LOOKS.values():
                dressed = decorate(source, state, i, outfit).toImage()
                assert pixels(original) == pixels(dressed), (name, state, i, "遮脸")
                if state == "run":
                    # The hem must end before the translucent belly fringe.
                    for x in range(60, 90):
                        px = round(x * original.width()/161)
                        edge = max(y for y in range(original.height())
                                   if original.pixelColor(px, y).alpha() >= 128)
                        assert original.pixel(px, edge) == dressed.pixel(px, edge), (name, i, x)
    print("四套造型正面、侧身、小跑、小睡面部像素及小跑衣摆检查通过")


def main(path):
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    check_fit(pack)
    store = Save(path)

    def open_room():
        room = Wardrobe(pack, Outfit.read(store), lambda draft: draft.write(store), save=store)
        room.show()
        app.processEvents()
        print(room.size(), room.screen().availableGeometry())
        return room

    def click(button):
        assert button.isVisible() and button.isEnabled(), button.text()
        scroll = room.findChild(QScrollArea)
        if scroll and scroll.widget().isAncestorOf(button):
            scroll.ensureWidgetVisible(button)
            app.processEvents()
        assert button.visibleRegion().contains(button.rect().center()), button.text()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
        app.processEvents()

    bad = {"head": [], "body": "unknown"}
    store.set(FAVORITES, [bad])
    room = open_room()
    assert not room.recall.isEnabled()
    click(room.poses["sleep"])
    for key, button in room.looks.items():
        click(button)
        assert room.draft == LOOKS[key][1] and button.isChecked()
        assert room.frame == ("idle", 0)
        assert all(room.buttons[k, v].isChecked() for k, v in vars(room.draft).items())
    click(room.buttons["fabric", "lake"])
    custom = room.draft
    assert not any(b.isChecked() for b in room.looks.values())
    store._conn.execute("PRAGMA query_only=ON")
    click(room.favorite)
    assert not room.items and "未能" in room.status.text()
    store._conn.execute("PRAGMA query_only=OFF")
    click(room.favorite)
    assert not room.favorite.isEnabled() and room.items == [custom]
    click(room.looks["meadow"])
    if len(sys.argv) > 1:
        assert room.grab().save(sys.argv[1])
    click(room.favorite)
    click(room.cancel)
    store.close()
    store = Save(path)
    room = open_room()
    assert room.draft == Outfit() and len(room.items) == 2
    room.collection.setCurrentIndex(1)
    click(room.recall)
    assert room.draft == custom and Outfit.read(store) == Outfit()
    click(room.apply)
    assert Outfit.read(store) == custom
    room = open_room()
    click(room.remove)
    room.collection.setCurrentIndex(1)
    click(room.remove)
    assert len(room.items) == 2
    store._conn.execute("PRAGMA query_only=ON")
    click(room.remove)
    assert len(room.items) == 2 and "未能" in room.status.text()
    store._conn.execute("PRAGMA query_only=OFF")
    click(room.remove)
    click(room.remove)
    assert favorites(store.get(FAVORITES)) == [LOOKS["meadow"][1]]
    assert Outfit.read(store) == custom and room.draft == custom
    click(room.remove)
    click(room.remove)
    assert store.get(FAVORITES) == [bad] and not room.remove.isEnabled()
    room.reject()
    store.close()
    print("套装、单件微调、收藏、取消、重启、穿回、删除、异常记录与只读重试通过")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        os.environ["YUANYUAN_PROFILE"] = folder
        main(Path(folder) / "looks.db")
