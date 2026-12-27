"""Isolated Qt workshop checks. Optional argument: screenshot destination."""
from itertools import product
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

from yuanyuan.content.pack_loader import load_pack
from yuanyuan.engine.workshop import (KEY, EXAMPLES, Workshop, encode, decode,
                                      HEAD, NECK, BODY, DYES, Outfit)
from yuanyuan.life.save import Save


def click(b):
    assert b.isEnabled() and b.isVisible(), b.objectName()
    QTest.mouseClick(b, Qt.MouseButton.LeftButton)
    QApplication.processEvents()


def main(folder):
    app = QApplication([])
    pack = load_pack(ROOT / "pets/yuanyuan-silk")
    path = Path(folder) / "test.db"
    save = Save(path)
    looks = [Outfit(*args) for args in product(HEAD, NECK, DYES, BODY, DYES)]
    for look in looks:
        assert decode(encode(look)) == look
    current = Outfit("bow", "tie", "lake")
    current.write(save)
    calls = []

    def open_room():
        room = Workshop(pack, current, calls.append, save)
        room.show()
        app.processEvents()
        return room

    try:
        Workshop(SimpleNamespace(path=Path("other")), current, calls.append, save)
    except ValueError:
        pass
    else:
        raise AssertionError("unsupported pack")
    with patch.object(QApplication, "clipboard") as clipboard:
        w = open_room()
        if len(sys.argv) == 2:
            assert w.grab().save(sys.argv[1])
        print("Qt", app.platformName(), w.size(), w.stage.size())
        assert not w.entry.text()
        initial = w.stage.pixmap().toImage()
        click(w.cards[2])
        assert w.draft == EXAMPLES[2][1] and w.stage.pixmap().toImage() != initial
        click(w.mine)
        assert not w.apply.isEnabled() and w.draft == current
        clipboard.assert_not_called()
        click(w.copy)
        clipboard.return_value.setText.assert_called_once_with(encode(current))
        assert clipboard.call_count == 1
        click(w.cancel)
        assert not calls and not w.isVisible() and save.get(KEY) is None
    w = open_room()
    code = encode(looks[-1])
    for bad in (None, [], {}, "", code.lower(), code + " ", code + "\n",
                code[:4]+"4"+code[5:], code[:-1]+("A" if code[-1] != "A" else "B"),
                "YY2"+code[3:], "file:///tmp/xx", "x"*200):
        try:
            decode(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)
        if isinstance(bad, str):
            w.entry.setText(bad)
            click(w.check)
            assert "无效" in w.status.text() and w.draft == EXAMPLES[0][1]
    w.entry.setText(code)
    click(w.check)
    assert w.draft == looks[-1] and not calls and save.get(KEY) is None
    with patch.object(save, "set", side_effect=PermissionError):
        click(w.favorite)
        assert not w.saved and "未更新" in w.status.text()
    click(w.favorite)
    click(w.check)
    assert "已在" in w.status.text() and save.get(KEY) == [code]
    click(w.cancel)
    save.close()
    save = Save(path)
    w = open_room()
    click(w.local)
    assert w.draft == looks[-1] and Outfit.read(save) == current
    click(w.favorite)
    assert save.get(KEY) == [] and w.empty.isVisible()
    click(w.examples)
    w.commit = lambda _: False
    click(w.apply)
    assert w.isVisible() and "未能" in w.status.text()

    def fail(_):
        raise OSError("test")

    w.commit = fail
    click(w.apply)
    assert w.isVisible() and "未能" in w.status.text()
    w.commit = calls.append
    click(w.apply)
    assert calls == [EXAMPLES[0][1]] and not w.isVisible() and w.result() == 1
    save.set(KEY, [encode(item) for item in looks[:60]])
    w = open_room()
    click(w.favorite)
    assert "已满" in w.status.text()
    click(w.local)
    click(w.next)
    assert w.draft == looks[6]
    click(w.prev)
    assert w.draft == looks[0]
    w.close()
    for raw in ([code, {}], None, [code]*61):
        save.set(KEY, raw)
        w = open_room()
        assert not w.favorite.isEnabled() and save.get(KEY) == raw
        w.close()
    save.close()
    print(len(looks), "round trips, validation, preview, manual copy, restart, removal, "
          "pagination, storage and commit failures OK")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(dir=ROOT) as folder:
        os.environ["YUANYUAN_PROFILE"] = folder
        main(folder)
