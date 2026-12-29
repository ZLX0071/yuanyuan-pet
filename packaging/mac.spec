# Run from repository root with scripts/build_mac.sh.
from pathlib import Path

base = Path(SPECPATH).parent
import sys
sys.path.insert(0, str(base / 'scripts'))
sys.path.insert(0, str(base / 'src'))
from yuanyuan.profile import EDITION
from build_stamp import make_hook
icon = 'yuanyuan-white.icns' if EDITION.dual else 'yuanyuan.icns'
identifier = 'io.github.zlx0071.yuanyuan-pet' + ('.community' if EDITION.community else '')
a = Analysis([str(base / 'main.py')], pathex=[str(base/'src')],
             runtime_hooks=[make_hook(base, workpath)],
             datas=[(str(base / 'pets' / name), 'pets/' + name) for name in EDITION.packs],
             excludes=['pynput','tkinter','PIL','PyQt6.QtTest'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='YuanyuanPet',
          console=False, target_arch='arm64')
coll = COLLECT(exe, a.binaries, a.datas, name='YuanyuanPet')
app = BUNDLE(coll, name=EDITION.bundle, icon=str(base/'build'/icon),
             bundle_identifier=identifier,
             info_plist={'LSUIElement': True, 'CFBundleShortVersionString':EDITION.version,
                         'CFBundleVersion':EDITION.build, 'NSHighResolutionCapable': True,
                         'CFBundleDevelopmentRegion':'zh_CN'})
