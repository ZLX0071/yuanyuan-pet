"""Record provenance at packaging time, without requiring git on the user's device."""
from pathlib import Path
import subprocess


def _revision(root):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True,
                                       stderr=subprocess.DEVNULL, timeout=10).strip()
    try:
        revision = git("rev-parse", "--short=10", "HEAD")
        if git("status", "--porcelain", "--untracked-files=normal"):
            revision += "+local"
    except (OSError, subprocess.SubprocessError):
        revision = "unknown"
    return revision


def make_hook(root, work):
    from yuanyuan.profile import REVISION
    revision = REVISION or _revision(root)
    hook = Path(work) / "yy_build.py"
    hook.parent.mkdir(parents=True, exist_ok=True)
    hook.write_text(f"import sys\nsys._yy_build = {revision!r}\n", encoding="utf-8")
    return str(hook)
