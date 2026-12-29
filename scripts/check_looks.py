"""Exercise whole looks and favorites in a temporary local Qt profile."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from yuanyuan.profile import EDITION
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt, QRect
from PyQt6.QtGui import QScreen, QImage, QPixmap
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QScrollArea

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.looks import FAVORITES, LOOKS, favorites
from yuanyuan.engine.outfit import BODY, DYES, POSES, Outfit, decorate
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
    print(f"{len(LOOKS)} 套造型正面、侧身、小跑、小睡面部像素及小跑衣摆检查通过")


def check_new_clothes(pack):
    assert tuple(BODY)[:6] == ("", "sailor", "knit", "denim", "moon", "heart")

    def channels(image, fmt):
        converted = image.convertToFormat(fmt)
        return converted.constBits().asstring(converted.sizeInBytes())

    alpha = QImage.Format.Format_Alpha8
    rgba = QImage.Format.Format_ARGB32_Premultiplied
    count = 0
    for state, poses in POSES.items():
        for i in range(len(poses)):
            source = QPixmap(str(pack.states[state].frame_paths[i]))
            original = source.toImage()
            mask = channels(original, alpha)
            seen = {channels(original, rgba)}
            for body in ("moon", "heart"):
                for dye in DYES:
                    outfit = Outfit(body=body, fabric=dye)
                    image = decorate(source, state, i, outfit).toImage()
                    assert channels(image, alpha) == mask, (state, i, body, dye)
                    pixels = channels(image, rgba)
                    assert pixels not in seen, (state, i, body, dye)
                    seen.add(pixels)
                    count += 1
    print(f"两款新衣全动作、换色与透明轮廓检查通过，共 {count} 帧次")


def main(path):
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    check_fit(pack)
    check_new_clothes(pack)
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

    old = Outfit("cap", "tie", "pine", "denim", "lake")
    old.write(store)
    # Exercise the short desktop used by hosted Mac runners on larger displays too.
    if app.primaryScreen().availableGeometry().width() >= 1024:
        with patch.object(QScreen, "availableGeometry", return_value=QRect(0, 25, 1024, 684)):
            room = open_room()
        room.resize(736, room.height())
        app.processEvents()
        assert room.width() <= 1024 and room.height() <= 684
        area = room.findChild(QScrollArea)
        if area:
            assert room.rect().contains(area.geometry()), (room.size(), area.geometry())
    else:
        room = open_room()
    assert room.draft == old and room.buttons["body", "denim"].isChecked()
    for key in ("moon", "heart"):
        click(room.buttons["body", key])
        assert room.draft == Outfit("cap", "tie", "pine", key, "lake")
    click(room.cancel)
    assert Outfit.read(store) == old
    Outfit().write(store)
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
    click(room.looks["heart"])
    click(room.buttons["fabric", "lake"])
    custom = room.draft
    assert not any(b.isChecked() for b in room.looks.values())
    store._conn.execute("PRAGMA query_only=ON")
    click(room.favorite)
    assert not room.items and "未能" in room.status.text()
    store._conn.execute("PRAGMA query_only=OFF")
    click(room.favorite)
    assert not room.favorite.isEnabled() and room.items == [custom]
    click(room.looks["moon"])
    if len(sys.argv) > 1:
        assert room.grab().save(sys.argv[1])
    click(room.looks["meadow"])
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
        os.environ[EDITION.env("PROFILE")] = folder
        main(Path(folder) / "looks.db")
