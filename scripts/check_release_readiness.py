"""发布输入检查回归。仅用临时构建配置与模拟素材，无需 Qt。"""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory

from release_readiness import main


def check(root, expected, *fragments):
    for strict in (False, True):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["--strict"] if strict else [], root)
        result = out.getvalue()
        assert code == (expected if strict else 0), result
        assert all(text in result for text in fragments), result
        assert "不构成发行许可" in result and "fixture-secret" not in result


def run(root):
    def write(path, text):
        file = root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        return file

    def manifest(terms):
        return write("pets/demo/manifest.json", json.dumps({"meta": {"license": terms}}))

    write("LICENSE", "MIT License")
    write("src/yuanyuan/app.py", 'APP_VERSION = "2.0.0"')
    spec = """Analysis([], datas=[(str(base / 'pets' / name), 'pets/' + name) for name in EDITION.packs])
BUNDLE(info_plist={'CFBundleShortVersionString': '2.0.0'})"""
    write("packaging/mac.spec", spec)
    builder = """PACKS = "demo".split()
for name in PACKS:
    options.extend(["--add-data", f"pets/{name}"])
raise RuntimeError("must never execute")
"""
    write("scripts/build_windows.py", builder)
    write("scripts/mac_icon.py", 'dog = QPixmap("pets/demo/sprites/icon.png")')
    frame = write("pets/demo/sprites/icon.png", "")
    manifest("CC0")
    check(root, 0, "demo (Mac/Windows)", "外发阻断项 0")
    manifest("私有素材，仅限本人使用")
    check(root, 1, "仅限本人", "双端图标也使用")
    for terms in ("", "CC0 except fixture-secret", None):
        manifest(terms)
        check(root, 1, "[阻断]")
    write("pets/demo/manifest.json", "{fixture-secret")
    check(root, 1, "manifest")
    manifest("CC0")
    extra = write("pets/demo/fixture-secret.db", "fixture-secret")
    check(root, 1, "意外文件")
    extra.unlink()
    frame.rename(frame.with_name("other.png"))
    check(root, 1, "缺少应用图标源文件")
    frame.with_name("other.png").rename(frame)
    write("scripts/build_windows.py", builder.replace('"demo"', '"demo missing"'))
    check(root, 1, "清单为空或不一致", "missing (Windows)")
    write("scripts/build_windows.py", builder.replace('"demo".split()', 'get_packs()'))
    check(root, 1, "build_windows.py")
    write("scripts/build_windows.py", builder)
    write("packaging/mac.spec", spec.replace("2.0.0", "1.4.0"))
    check(root, 1, "APP_VERSION")
    write("packaging/mac.spec", spec.replace("/ 'pets'", "/ 'other'"))
    check(root, 1, "mac.spec")
    write("packaging/mac.spec", spec)
    write("packaging/mac.spec", spec.replace("EDITION.packs", "unknown_packs()"))
    check(root, 1, "mac.spec")
    write("packaging/mac.spec", spec.replace("[(str(base / 'pets' / name), 'pets/' + name) for name in EDITION.packs]",
                                             "[(str(base / 'pets'), 'pets')]"))
    check(root, 1, "mac.spec")
    write("packaging/mac.spec", spec)
    link = frame.parent / "cycle"
    try:
        link.symlink_to(root, target_is_directory=True)
    except OSError:
        print("当前系统无法创建测试目录链接，未验证链接拦截")
    else:
        check(root, 1, "意外文件或链接")
        link.unlink()
    (root / "LICENSE").unlink()
    check(root, 1, "LICENSE")


if __name__ == "__main__":
    with TemporaryDirectory() as temp:
        run(Path(temp))
    print("通过：发布清单与许可、图标、异常输入、版本及双模式退出码")
