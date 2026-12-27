# Run from repository root with scripts/build_mac.sh.
from pathlib import Path

base = Path(SPECPATH).parent
import sys
sys.path.insert(0, str(base / 'scripts'))
from build_stamp import make_hook
a = Analysis([str(base / 'main.py')], pathex=[str(base/'src')],
             runtime_hooks=[make_hook(base, workpath)],
             datas=[(str(base/'pets'), 'pets')], excludes=['pynput','tkinter','PIL','PyQt6.QtTest'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='YuanyuanPet',
          console=False, target_arch='arm64')
coll = COLLECT(exe, a.binaries, a.datas, name='YuanyuanPet')
app = BUNDLE(coll, name='缘缘桌宠.app', icon=str(base/'build/yuanyuan.icns'),
             bundle_identifier='io.github.zlx0071.yuanyuan-pet',
             info_plist={'LSUIElement': True, 'CFBundleShortVersionString':'2.0.1',
                         'CFBundleVersion':'201', 'NSHighResolutionCapable': True,
                         'CFBundleDevelopmentRegion':'zh_CN'})
