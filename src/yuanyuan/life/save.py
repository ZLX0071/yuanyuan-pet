"""本地 SQLite 存档。桌面应用在校验失败时保留原件，由用户选择恢复。"""
from __future__ import annotations

from contextlib import closing, contextmanager
import errno
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
import threading
import time
import uuid


class InvalidArchive(sqlite3.DatabaseError):
    pass


def storage_message(exc):
    """仅返回操作建议，避免在通知中泄露路径或内容。"""
    code = getattr(exc, "sqlite_errorcode", 0) & 255
    if (code == sqlite3.SQLITE_FULL or getattr(exc, "errno", None) == errno.ENOSPC
            or getattr(exc, "winerror", None) in (39, 112)):
        return "磁盘空间不足。请释放空间，再检查存档。"
    if code in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) or getattr(exc, "winerror", None) in (32, 33):
        return "存档正被占用。请关闭其他使用此存档的程序后重试。"
    if code in (sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB) or isinstance(exc, InvalidArchive):
        return "存档未通过完整性检查。请保留原件，选择之前导出的备份恢复。"
    if (code in (sqlite3.SQLITE_READONLY, sqlite3.SQLITE_PERM) or isinstance(exc, PermissionError)
            or getattr(exc, "errno", None) == errno.EROFS):
        return "目录或文件只读。请恢复写入权限，或将完整便携目录复制到可写位置。"
    return "存档读写失败。请检查磁盘空间、目录权限和设备连接。"


def _init_kv_table(conn):
    conn.execute("PRAGMA secure_delete=ON")
    conn.execute("CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, value TEXT)")
    conn.commit()


def _check(conn):
    conn.execute("PRAGMA trusted_schema=OFF")
    if conn.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
        raise InvalidArchive("数据库校验失败")
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE name='kv' AND type='table'").fetchone():
        raise InvalidArchive("不是缘缘存档")
    # 包括旧版在内，试写和更新都依赖 key 是唯一的主键列。
    columns = [(row[1], row[2].upper(), row[5]) for row in conn.execute("PRAGMA table_info(kv)")]
    if columns != [("key", "TEXT", 1), ("value", "TEXT", 0)]:
        raise InvalidArchive("存档结构不兼容")
    for key, value in conn.execute("SELECT key, value FROM kv"):
        try:
            if not isinstance(key, str) or not isinstance(value, str):
                raise ValueError
            data = json.loads(value)
            if key == "streak":
                # 与 Evolution._init_companionship 一致，在替换前发现无法载入的天数。
                int(data or 1)
        except (ValueError, TypeError, OverflowError, RecursionError) as exc:
            raise InvalidArchive("存档数据不完整") from exc


def _snapshot(conn, destination):
    # 只复制已提交的 KV 数据，不导入外部数据库的触发器或其他表。
    with closing(sqlite3.connect(destination)) as target:
        _init_kv_table(target)
        with target:
            target.executemany("INSERT INTO kv VALUES (?, ?)", conn.execute(
                "SELECT key, value FROM kv WHERE key NOT IN ('session_open', 'storage_checked_ns')"))
            if not target.execute("SELECT 1 FROM kv LIMIT 1").fetchone():
                raise InvalidArchive("没有可备份的进度")
        _check(target)


class Save:
    def __init__(self, db_path: str | Path, *, recover=True):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self.problem = ""
        self._conn = self._open(recover)

    def _open(self, recover):
        existing = self.path.exists()
        conn = sqlite3.connect(self.path, timeout=1, check_same_thread=False)
        try:
            if existing and not recover:
                _check(conn)
            _init_kv_table(conn)
            return conn
        except sqlite3.DatabaseError as exc:
            conn.close()
            # 仅旧版 API 保留自动隔离行为。交互版绝不默默重置。
            if not recover or getattr(exc, "sqlite_errorcode", 0) & 255 not in (
                    sqlite3.SQLITE_CORRUPT, sqlite3.SQLITE_NOTADB):
                raise
            self._quarantine()
            return self._open(False)

    def _quarantine(self):
        bad = self.path.with_name(f"{self.path.name}.corrupt-{int(time.time())}-{uuid.uuid4().hex}")
        self.path.rename(bad)

    @contextmanager
    def _access(self):
        with self._lock:
            try:
                yield
            except (sqlite3.Error, OSError) as exc:
                self.problem = storage_message(exc)
                raise

    def get(self, key: str, default=None):
        with self._access():
            row = self._conn.execute("SELECT value FROM kv WHERE key = ?", (key,)).fetchone()
            if row is None:
                return default
            try:
                return json.loads(row[0])
            except (ValueError, TypeError, RecursionError) as exc:
                raise InvalidArchive("存档字段无法读取") from exc

    @contextmanager
    def edit_list(self, key: str):
        """锁住整个读改写过程，并把相关键合并到同一事务。"""
        with self._access():
            items = self.get(key, [])
            if not isinstance(items, list):
                raise ValueError("存档列表格式异常")
            changes = {key: items}
            yield changes
            self.set_many(changes)

    def set(self, key: str, value) -> None:
        self.set_many({key: value})

    def set_many(self, values: dict) -> None:
        rows = [(key, json.dumps(value, ensure_ascii=False)) for key, value in values.items()]
        with self._access(), self._conn:
            self._conn.executemany(
                "INSERT INTO kv(key, value) VALUES(?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", rows)

    def probe(self):
        with self._access():
            _check(self._conn)
            self.set("storage_checked_ns", time.time_ns())
            self.problem = ""

    def export(self, directory):
        """用户选择备份位置。只发布已校验的单库副本。"""
        folder = Path(directory) / (time.strftime("Yuanyuan-%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8])
        folder.mkdir(mode=0o700)
        try:
            with self._lock, tempfile.TemporaryDirectory(dir=folder) as tmp:
                stage = Path(tmp) / self.path.name
                _snapshot(self._conn, stage)
                target = folder / self.path.name
                stage.rename(target)
                return target
        except Exception:
            if not any(folder.iterdir()):
                folder.rmdir()
            raise

    @staticmethod
    def restore(path, source):
        """仅允许在独占应用锁且数据库已关闭时调用。验证通过后原子替换。"""
        path, source = Path(path), Path(source)
        if source.name != path.name or source.resolve() == path.resolve() or path.is_symlink():
            raise ValueError("请选择另一个备份文件夹内同名的存档文件。")
        for db in (path, source):
            if any(Path(str(db) + ext).exists() for ext in ("-journal", "-wal", "-shm")):
                raise ValueError("存在未合并的数据库日志。请保留整个目录，暂勿替换。")
        with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
            stage = Path(tmp) / path.name
            uri = source.resolve().as_uri() + "?mode=ro&immutable=1"
            with closing(sqlite3.connect(uri, uri=True)) as conn:
                _check(conn)
                if not conn.execute("SELECT 1 FROM kv LIMIT 1").fetchone():
                    raise InvalidArchive("备份为空")
                _snapshot(conn, stage)
            old = path.with_name(path.name + ".corrupt-" + uuid.uuid4().hex)
            original = Path(tmp) / "original"
            with path.open("rb") as src, original.open("xb") as dest:
                shutil.copyfileobj(src, dest)
                dest.flush()
                os.fsync(dest.fileno())
            shutil.copymode(path, original)
            original.rename(old)
            os.replace(stage, path)
            return old

    def close(self):
        with self._lock:
            self._conn.close()
