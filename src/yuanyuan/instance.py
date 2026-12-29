"""Maintain one owner for every writable profile, including a dual app's selected pet."""
import os

from PyQt6.QtCore import QLockFile


class InstanceLocks:
    def __init__(self, home, active):
        folders = dict.fromkeys((home / "data", active / "data"))
        self.locks = {path: QLockFile(str(path / "yuanyuan.lock")) for path in folders}

    def acquire(self):
        for path, lock in self.locks.items():
            if not lock.tryLock(200):
                self.release()
                return path, lock
        return None

    def release(self):
        for lock in reversed(self.locks.values()):
            if lock.isLocked():
                lock.unlock()

    def requested(self):
        pending = False
        for folder in self.locks:
            request = folder / f".recall-{os.getpid()}"
            if request.exists():
                try:
                    request.unlink()
                except OSError:
                    continue
                pending = True
        return pending
