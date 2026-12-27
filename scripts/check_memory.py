"""Exercise ordinary AI controls without network, accounts or a personal profile."""
from pathlib import Path
import os
import sqlite3
import sys
import tempfile
import threading
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PyQt6.QtCore import Qt
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication, QMessageBox

from yuanyuan.ai import memory
from yuanyuan.engine.memory_dialog import MemoryDialog
from yuanyuan.life.save import Save


def test(root):
    app = QApplication([])
    path = root / "pet.db"
    db, lock = Save(path), threading.Lock()
    facts = ["喜欢公园里的小路", "爱收集秋天的落叶"]
    rows = [{"role": "user", "content": "测试"}] * 20
    db.set_many({"memory_facts": facts, "chat_history": rows, "notes": ["独立记事"]})
    model = Mock()
    model.chat.side_effect = TimeoutError
    assert memory.maintain(db, model) == [] and db.get("chat_history") == rows
    model.chat.side_effect = None
    model.chat.return_value = ('["一件小事"]', 1)
    db._conn.execute("PRAGMA query_only=ON")
    try:
        memory.maintain(db, model)
    except sqlite3.OperationalError:
        pass
    else:
        raise AssertionError("必须报告写入失败")
    assert db.get("chat_history") == rows and db.get("memory_facts") == facts
    db._conn.execute("PRAGMA query_only=OFF")
    d = MemoryDialog(db, lock)
    d.show()
    QTest.qWait(60)
    if len(sys.argv) > 1:
        assert d.grab().save(str(Path(sys.argv[1]) / "memory.png"))
    d.remove.click()
    QTest.keyClick(d, Qt.Key.Key_Escape)
    assert db.get("memory_facts") == facts and not d.isVisible()
    d = MemoryDialog(db, lock)
    d.show()
    d.active.click()
    d.remove.click()
    with lock:
        d.apply.click()
        assert d.isVisible() and "正在" in d.hint.text()
    db._conn.execute("PRAGMA query_only=ON")
    d.apply.click()
    assert "没有保存" in d.hint.text() and db.get("memory_facts") == facts
    db._conn.execute("PRAGMA query_only=OFF")
    d.apply.click()
    assert d.result() == 1
    db.close()
    db = Save(path, recover=False)
    model.reset_mock()
    assert db.get("memory_facts") == facts[1:] and not memory.inject_block(db)
    assert not memory.maintain(db, model) and not model.chat.called
    d = MemoryDialog(db, lock)
    db.set("chat_history", rows[:1])
    d.apply.click()
    assert "已变化" in d.hint.text() and db.get("chat_history") == rows[:1]
    d = MemoryDialog(db, lock)
    d.show()
    d.erase.click()
    d.remove.click()
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.No):
        d.apply.click()
    assert d.isVisible() and db.get("chat_history")
    with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
        d.apply.click()
    assert memory.snapshot(db) == (False, [], []) and db.get("notes") == ["独立记事"]
    db.close()
    print("通过：断网、摘要原子写入、取消、只读、并发、禁用、重启、删除确认及记事隔离")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(tmp))
