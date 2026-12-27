"""Blender 4.5 background rendering of the community rig's 18 animation clips."""
from pathlib import Path
import os,sys
base=Path(__file__).resolve().parent
sys.path.insert(0,str(base))
from corgi import *
import shutil
folder=Path(os.environ.get('ATLAS','renders')).resolve()
s.render.resolution_x=484;s.render.resolution_y=380
clips=dict(idle=8,walk=12,run=12,rise=5,catch=4,look=4,shake=3,pet=7,sleep=1,settle=5,dozy=2,drag=2,hungry=2,excited=4,eat=2,bath=2,play=2)
balltoy=ball('Tennis',head,(0,-.99,-.42),(.174,)*3,mat('Tangerine',(1,.243,.024)))
for sign in [-1,1]:
 line(balltoy,[(sign*(.39+.18*cos(v*2)), -.88*cos(v),.88*sin(v)) for v in np.linspace(-pi,pi,48)],.05,white)
foam=[ball('Foam',body,loc,(r,)*3,mat('Soap'+str(r),(.52,.88,1),.24)) for loc,r in [((-.69,-.81,1.14),.084),((.73,-.76,.88),.085),((.08,-.85,1.05),.132),((.18,-.82,1.09),.106),((-.08,-.85,1.1),.091)]]
def draw(k,i,n):
 u=i/n;phase=2*pi*u
 side=k in ('walk','run')
 tongue.location.y=-.855
 b.data.objects["Bib"].scale.z=1
 b.data.objects['Smile'].scale.z=.128
 tongue.scale=(1,1,1)
 move(0,False);neck.rotation_euler=(0,0,0)
 yaw=.058;zoom=3.55
 if side:
  move((u+.12)*2/3,True)
  yaw=1.32;zoom=3.83
  if k=='run':
   body.location.z-=.09+.069*sin(phase)
   neck.rotation_euler.x+=.154
   body.rotation_euler.x=.066*cos(phase)
   for j,(hip,leg,foot) in enumerate(legs):
    foot.location.y=hip[1]+1.45*(foot.location.y-hip[1])
    foot.location.z+=.092*(sin(phase+pi*(j%2))**4)
    top=body.location+body.rotation_euler.to_matrix()@Vector(hip)
    leg.location=(foot.location+top)*.5;leg.scale.z=(top-foot.location).length/.6;leg.rotation_quaternion=(top-foot.location).to_track_quat('Z','Y')
 if k in ('rise','catch'):
  yaw=([.058,.262,.59,1.06,1.32] if k=='rise' else [1.32,1.32,.59,.058])[i]
  zoom=3.55+.31*yaw/1.32
  if k=='catch' and not i:neck.rotation_euler.x=.49;neck.location.z-=.17
 if k=='idle':
  neck.rotation_euler.y=[0,.012,.016,-.019,-.247,.245,.04,-.062][i]
  neck.rotation_euler.x=[0,-.022,.02,.03,0,-.03,.039,-.063][i]
  if i in (1,2,3):
   for eye,lid in zip(eyes,lids):
    if i==2:eye.scale=(.00001,)*3;lid.scale=(1,)*3
    else:eye.scale.z*=.51
 if k=='look':neck.rotation_euler.z=i*.16
 if k in ('shake','pet'):
  extra(k,([7,11,0] if k=='shake' else [0,3,6,8,10,14,18])[i], 24 if k=='shake' else 20)
 if k in ('sleep','dozy','settle'):
  v=1 if k=='sleep' else ([.53,1] if k=='dozy' else [0,.21,.47,.74,1])[i]
  extra('sleep',0,16)
  body.location.z+=.255*(1-v);neck.location.z+=.086*(1-v);neck.rotation_euler.x*=v
  yaw+=v*.48
  if v<.4:
   for eye,lid in zip(eyes,lids):eye.scale=(.793,.79,.68);lid.scale=(.00001,)*3
 if k=='eat':neck.rotation_euler.x=.39+.186*i;neck.location.z-=.105*i
 if k=='play':neck.rotation_euler.y=.17*(-1)**i
 if k=='bath':neck.rotation_euler.y=.096*(-1)**i
 if k=='hungry':neck.rotation_euler.y=.14*(-1)**i;neck.rotation_euler.x=.11
 if k=='excited':
  neck.rotation_euler.y=.138*cos(phase);yaw=[.27,.06,.52,1.27][i];zoom+=.23*yaw
  if not i:neck.rotation_euler.x=.39
 if k=='drag':
  for h,l,f in legs:f.location.z+=.12+.055*sin(phase+.6);f.location.y+=.16*cos(phase)
  neck.rotation_euler.y=.1*cos(phase)
 for o in foam:o.hide_render=k!='bath'
 balltoy.hide_render=k not in ('catch','play')
 for ob in balltoy.children:ob.hide_render=balltoy.hide_render
 if not balltoy.hide_render:tongue.scale=(.001,)*3
 if k in ('sleep','dozy','settle'):zoom=4.09
 elif yaw<.7:
  neck.location.z+=.19;zoom=3.97
  neck.rotation_euler.x-=.227
  body.location.z+=.036
  b.data.objects['Bib'].scale.z=1.26
 else:zoom=max(zoom,3.94)
 if (k=="idle" and i in (4,5)) or (k=="pet" and i in (2,3)):neck.location.z-=.095
 camera(-yaw);cam.data.ortho_scale=zoom
 cam.location.z=1.78
 cam.rotation_euler=(Vector((0,-.181,1.205))-cam.location).to_track_quat('-Z','Y').to_euler()
 out=folder/k/f'{i:02}.png'
 if not out.exists():render(str(out))
for k,n in clips.items():
 for i in range(n):
  if not os.getenv('SELECT') or f'{k}{i}' in os.getenv('SELECT').split(','):draw(k,i,n)
if not os.getenv('SELECT'):
 (folder/'pivot').mkdir(exist_ok=True,parents=True)
 for i in range(5):shutil.copyfile(folder/'rise'/f'{4-i:02}.png',folder/'pivot'/f'{i:02}.png')
