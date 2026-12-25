"""Build the local 3-D pet pack from the original behavior manifest."""
from pathlib import Path
import subprocess as sp
from concurrent.futures import ThreadPoolExecutor
from PyQt6.QtGui import QImage
import json
import sys

base = Path(__file__).resolve().parent
root = base.parents[1]
out = root/'pets/yuanyuan-3d'
exe = root/'build/puppy/render'
exe.parent.mkdir(parents=True, exist_ok=True)
sp.run(['clang++','-O3','-std=c++17',str(base/'puppy.cpp'),'-o',str(exe)], check=True)
# frames, fps; locomotion phase is overridden by travelled distance in the player
clips = dict(idle=(36,9),walk=(32,36),run=(32,72),rise=(10,30),pivot=(7,30),
             settle=(15,24),dozy=(16,6),sleep=(16,5),excited=(18,16),drag=(12,10),
             hungry=(15,8),eat=(20,14),play=(18,12),bath=(20,10),shake=(20,13),pet=(20,12))
clips['catch']=(14,28)
clips['look']=(15,24)
oneshot = {'rise','pivot','settle','catch','look'}
manifest = json.loads((root/'pets/yuanyuan/manifest.json').read_text())
manifest['meta'].update(version='1.3.0',description='缘缘 · 奶油绒，四足步态与追球')
manifest['display'].update(scale=.28)
manifest['states'] = {}
manifest['startup_state']='idle'
manifest['startup_duration_s']=1.0
manifest['life']['interactions']['pet'].update(state='pet',duration_s=1.65)
for b in manifest['behaviors']:
    if b['id']=='playful':
        b['to']='excited'
    if b['id']=='wander':
        b['duration_s']=[4,8]
for name,(count,fps) in clips.items():
    (out/'sprites'/name).mkdir(parents=True,exist_ok=True)
    manifest['states'][name]=dict(frames=f'sprites/{name}/*.png',fps=fps,loop=name not in oneshot)
manifest['states']['walk']['movement']={'speed':46}
(out/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')

def render(spec):
    action,i,count=spec
    t = i/(count-1 if action in oneshot else count)
    buf=sp.check_output([str(exe), 'bow' if action=='excited' else action, str(t)])
    image=QImage(buf,484,380,QImage.Format.Format_RGBA8888)
    assert image.save(str(out/f'sprites/{action}/{i:02}.png'))
with ThreadPoolExecutor(6) as pool:
    list(pool.map(render,[(key,i,count) for key,(count,_) in clips.items()
                          if not sys.argv[1:] or key in sys.argv[1:] for i in range(count)]))
