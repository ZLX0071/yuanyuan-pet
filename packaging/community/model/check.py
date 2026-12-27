import bpy,sys
from mathutils import Vector
s=bpy.context.scene
feet=sorted([o for o in s.objects if o.name.startswith('Paw')],key=lambda o:o.name)
assert len(feet)==4
print('Groom',sum(len(d.curves) for d in bpy.data.hair_curves),'strands')
last={};drifts=[];offsets=[]
for f in range(37,109):
 s.frame_set(f)
 p={i:o.matrix_world.translation.copy() for i,o in enumerate(feet)}
 contacts={i:x for i,x in p.items() if abs(x.z-.135)<1.e-6}
 assert 2<=len(contacts)<=3,(f,contacts)
 for k,v in contacts.items():
  if k in last:drifts.append((last[k]-v).length)
  foot=next(c for c in feet[k].children if c.name.startswith('Mittens'))
  offsets.append(min((foot.matrix_world@v.co).z for v in foot.data.vertices)-.003)
 last=contacts
assert max(drifts)<.00001
print('Support pairs',len(drifts),'max displacement',max(drifts),'min and max sole distance',min(offsets),max(offsets))
from bpy_extras.object_utils import world_to_camera_view
import numpy as np
head=bpy.data.objects['Head']
offsets=[]
for f in range(1,s.frame_end+1):
 s.frame_set(f)
 delta=head.matrix_world.translation-bpy.data.objects['Spine'].matrix_world.translation
 assert -.93<delta.y<-.58, (f,delta)
 if f>=175:offsets.append(delta.y)
 for n in ('Ear','Ear.001','Tail','Heart nose','Mittens','Mittens.001','Mittens.002','Mittens.003'):
  o=bpy.data.objects[n]
  cam=s.camera
  w=np.array(cam.matrix_world.inverted()@o.matrix_world)
  xyz=np.empty(len(o.data.vertices)*3,dtype='f')
  o.data.vertices.foreach_get('co',xyz)
  xy=np.einsum("ij,kj->ik",xyz.reshape(-1,3),w[:2,:3])+w[:2,3]
  assert np.isfinite(xy).all()
  margin=.5-abs(xy).max()/cam.data.ortho_scale
  assert margin>.012,(f,n,margin)
print('Framing verified:',s.frame_end,'frames. Nap head travel',max(offsets)-min(offsets))
