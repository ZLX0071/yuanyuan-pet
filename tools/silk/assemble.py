"""Map imported atlas cells to state folders. Holds are milliseconds, not duplicate assets."""
import json
import shutil
from pathlib import Path

root = Path(__file__).resolve().parents[2]
dest = root / 'pets/yuanyuan-silk'
manifest = json.loads((dest / 'manifest.json').read_text())
manifest['meta'].update(version='1.4.0', description='缘缘 · 奶油卷毛，手绘质感的透明逐帧动画')
def clip(name, frames, fps=12, sequence='', loop=True):
    state = manifest['states'][name]
    state.pop('timeline', None)
    state.update(fps=fps, loop=loop)
    folder = dest / 'sprites' / name
    folder.mkdir(parents=True,exist_ok=True)
    frames = frames.split()
    if sequence:
        state['timeline'] = [[frames.index(k), int(ms)] for k,ms in
                             (pair.split(':') for pair in sequence.split())]
    for index, cell in enumerate(frames):
        shutil.copyfile(root / 'build/silk' / (cell+'.png'), folder / f'{index:02d}.png')

clip('idle','f0 f1 f2 f6 f7 f8 e0 f3', 16,
     'f0:2400 f1:75 f2:100 f1:75 f0:2300 f6:150 f7:150 f8:1050 f7:145 f6:140 '
     'f0:2700 f1:80 f2:100 f1:75 f0:1430 e0:850 f0:2050 f3:850')
clip('walk',' '.join(f'w{i}' for i in range(12)),16)
clip('run',' '.join(f'r{i}' for i in range(12)),30)
clip('rise','f0 f4 t0 t1 t2',16,loop=False)
clip('pivot','t2 t1 t0 f4 f0',20,loop=False)
clip('look','f0 f3 f4 f5',16,loop=False)
clip('catch','t6 t7 t8 c5',10,loop=False)
clip('settle','f0 t0 t3 t4 t5',10,loop=False)
clip('sleep','t5',4)
clip('dozy','t4 t5',5,'t4:2600 t5:4300 t4:1100 t5:5200')
clip('pet','c1 f1 f2 e1 f7 f8 f0',14,
     'f1:90 f2:140 c1:230 e1:540 c1:220 f2:120 f1:90 f7:110 f8:240 f7:130 f0:200')
clip('excited','t3 c2 t0 t1',10,'c2:310 t0:120 t1:120 t3:1110 t1:140 t0:140 c2:1120')
clip('drag','c4 e4',8,'e4:350 c4:920 e4:490 c4:1770',False)
clip('hungry','c8 e8',6,'c8:2160 e8:1350')
clip('eat','c6 e6',9,'c6:540 e6:330 c6:330 e6:360 c6:740 e6:350')
clip('play','c5 e5',10,'c5:870 e5:360 c5:1510 e5:180')
clip('bath','c7 e7',10,'c7:820 e7:670 c7:1500 e7:470')
clip('shake','c3 e3 c2',10,'c2:200 e3:150 c3:860 e3:240 c3:1020 e3:230 c2:300',False)
(dest/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
