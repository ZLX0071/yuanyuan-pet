"""Verify that staging changes configuration and assets, never shared source."""
from pathlib import Path
import subprocess
import sys
import tempfile

from prepare_community import prepare
from prepare_dual_mac import prepare as prepare_dual

ROOT = Path(__file__).resolve().parents[1]


def check(base):
    community, dual = base / "community", base / "dual"
    icon = base / "test.icns"
    icon.write_bytes(b"fixture")
    prepare(community, preview=True)
    prepare_dual(dual, icon, preview=True)
    private = {"local_profiles.py", "ai/work_service.py", "ai/local_endpoint.py"}
    for tree in (community, dual):
        package = tree / "src/yuanyuan"
        files = {p.relative_to(package).as_posix() for p in package.rglob("*.py")}
        assert (files & private) == (private if tree == dual else set())
        for name in files - private - {"_edition.py"}:
            assert (package / name).read_bytes() == (ROOT / "src/yuanyuan" / name).read_bytes(), name
        for script in (tree / "scripts").glob("*.py"):
            source = ROOT / ("packaging/community" if script.name == "check_community.py" else "scripts")
            assert script.read_bytes() == (source / script.name).read_bytes(), script
        assert {p.name for p in (tree / "pets").iterdir()} == {
            "bunny-blob", "demo-blob", "orange-blob", "yuanyuan-silk"}
        assert not (tree / "data").exists()
        result = subprocess.run([sys.executable, "scripts/release_readiness.py", "--strict"],
                                cwd=tree, capture_output=True, encoding="utf8", check=False)
        assert result.returncode == int(tree == dual), (result.stdout, result.stderr)
        assert f"外发阻断项 {int(tree == dual)}。" in result.stdout, result.stdout
    print("✓ 共享源码与测试逐字节一致，社区快照无双宠私有模块，双宠禁止外发")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp).resolve())
