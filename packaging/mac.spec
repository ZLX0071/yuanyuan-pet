# Run from repository root with scripts/build_mac.sh.
from pathlib import Path

base = Path(SPECPATH).parent
a = Analysis([str(base / 'main.py')], pathex=[str(base/'src')],
             datas=[(str(base/'pets'), 'pets')], excludes=['pynput','tkinter','PIL','PyQt6.QtTest'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='YuanyuanPet',
          console=False, target_arch='arm64')
coll = COLLECT(exe, a.binaries, a.datas, name='YuanyuanPet')
app = BUNDLE(coll, name='缘缘桌宠.app', icon=str(base/'build/yuanyuan.icns'),
             bundle_identifier='io.github.zlx0071.yuanyuan-pet',
             info_plist={'LSUIElement': True, 'CFBundleShortVersionString':'1.4.0',
                         'CFBundleVersion':'140', 'NSHighResolutionCapable': True,
                         'CFBundleDevelopmentRegion':'zh_CN'})
