"""Mirror windowed output to the active profile and rate-limit storage errors."""
import sqlite3
import sys
import time
import traceback

from yuanyuan.life.save import storage_message


def install_logging(log_file):
    class _Tee:
        def __init__(self, *streams):
            self._streams = streams

        def write(self, s):
            for st in self._streams:
                try:
                    st.write(s)
                except Exception:
                    pass

        def flush(self):
            for st in self._streams:
                try:
                    st.flush()
                except Exception:
                    pass

    sys.stdout = _Tee(sys.stdout, log_file)
    sys.stderr = _Tee(sys.stderr, log_file)
    last_warning = -float("inf")

    def exception_hook(tp, val, tb):
        nonlocal last_warning
        if isinstance(val, (sqlite3.Error, OSError)):
            now = time.monotonic()
            if now - last_warning > 60:
                last_warning = now
                sys.stderr.write("[存档] " + storage_message(val) + "\n")
            return
        sys.stderr.write("".join(traceback.format_exception(tp, val, tb)) + "\n")

    sys.excepthook = exception_hook
