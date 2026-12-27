import bpy as b, numpy as np, sys, os, math
from mathutils import Vector, Quaternion
from math import pi, sin, cos, exp
from pathlib import Path
os.chdir(Path(__file__).parent);sys.path.insert(0,os.getcwd())
b.ops.wm.read_factory_settings(use_empty=True)
s=b.context.scene
s.render.engine='CYCLES';s.cycles.samples=int(os.getenv('SPP','6'));s.cycles.use_denoising=True
s.cycles.max_bounces=3;s.cycles.diffuse_bounces=1;s.cycles.transparent_max_bounces=3
s.render.use_persistent_data=True;s.render.fps=18
s.render.resolution_percentage=100
s.render.resolution_x=s.render.resolution_y=int(os.getenv('SIZE','560'))
s.render.film_transparent=True
s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast'
s.world=b.data.worlds.new('Skylight');s.world.color=(.48,.52,.61)
if os.getenv('GPU'):
 p=b.context.preferences.addons['cycles'].preferences;p.compute_device_type='METAL';p.get_devices()
 for d in p.devices:d.use=d.type=='METAL'
 s.cycles.device='GPU'
rng=np.random.default_rng(39)
def obj(n,pa=None,loc=(0,0,0),data=None):
 o=b.data.objects.new(n,data);s.collection.objects.link(o);o.parent=pa;o.location=loc;return o
def mat(n,c,r=.65,metal=0,emit=0):
 m=b.data.materials.new(n);m.use_nodes=True;m.diffuse_color=(*c,1)
 q=m.node_tree.nodes.get('Principled BSDF').inputs
 q['Base Color'].default_value=(*c,1);q['Metallic'].default_value=metal;q['Roughness'].default_value=r
 if emit:q['Emission Color'].default_value=(*c,1);q['Emission Strength'].default_value=emit
 if r>.6:q['Sheen Weight'].default_value=.16
 return m
ginger=mat('Apricot',(.63,.208,.043));white=mat('Buttercream',(1,.87,.70));toast=mat('Toasted tips',(.47,.119,.02));peach=mat('Peach velvet',(.57,.235,.174))
ink=mat('Nose suede',(.024,.012,.016),.38);lip=mat('Smile',(.052,.009,.012),.55);pink=mat('Petal',(.97,.148,.224),.36)
eye=mat('Chestnut',(.065,.017,.005),.18);pupil=mat('Dark glass',(.007,.002,.002),.19);shine=mat('Catchlights',(1,.94,.83),.21,0,1.8)
teal=mat('Juniper',(.012,.24,.235));gold=mat('Brass',(.97,.52,.105),.28,.72)
def ball(name,parent,xyz,scale,m):
 b.ops.mesh.primitive_uv_sphere_add(segments=40,ring_count=24)
 o=b.context.object;o.name=name;o.parent=parent;o.location=xyz;o.scale=scale;o.data.materials.append(m)
 for f in o.data.polygons:f.use_smooth=True
 return o
def line(parent,pts,r,m,name='Embroidery'):
 d=b.data.curves.new(name,'CURVE');d.dimensions='3D';d.resolution_u=12;d.bevel_depth=r;d.bevel_resolution=4;d.use_fill_caps=True
 sp=d.splines.new('BEZIER');sp.bezier_points.add(len(pts)-1)
 for a,pt in zip(sp.bezier_points,pts):a.co=pt;a.handle_left_type=a.handle_right_type='AUTO'
 d.materials.append(m);return obj(name,parent,data=d)
def unit(x):return x/np.maximum(1e-9,np.linalg.norm(x,axis=1)[:,None])
def coat(parent,name,v,norm,m,L):
 N=len(v)
 if not N:return
 seed=rng.normal(size=(N,3))
 flow=np.tile([0.,.65,-.9],(N,1));flow[:,0]=v[:,0]*.95
 if 'Ear' in name:flow[:,2]=1
 if 'Body' in name:flow[:,1]=1.6
 if 'Tail' in name:flow[:,2]=1.2
 flow+=.26*np.sin(30*v[:,[2,0,1]]+9*v)+seed*.24
 flow=unit(flow-(flow*norm).sum(1)[:,None]*norm)
 h=L*rng.uniform(.56,1.39,(N,1))
 t=np.array([-.12,.32,.72,1.])[None,:,None]
 pts=v[:,None,:]+h[:,None,:]*(norm[:,None,:]*(t-.32*t*t)+flow[:,None,:]*(.42*t+.58*t*t)+seed[:,None,:]*.052*t)
 d=b.data.hair_curves.new(name+' • Groom');d.add_curves([4]*N)
 d.position_data.foreach_set('vector',pts.astype('f').ravel())
 radius=d.attributes.get('radius') or d.attributes.new('radius','FLOAT','POINT')
 radius.data.foreach_set('value',(rng.uniform(.85,1.18,(N,1))*np.array([.0022,.0019,.00115,.00011])).astype('f').ravel())
 d.materials.append(m);obj(name+' • Fibres',parent,data=d)
 if m==ginger or m==white:
  # Short, varied undercoat with a scattered second guard layer.
  n=int(N*.105)
  if n:
   k=rng.choice(N,n,replace=False)
   coat(parent,name+' tips',v[k],norm[k],sable if m==ginger else milk,L*1.37)
def shell(name,parent,loc,radii,m,L=.058,density=9000,form=None,patch=None):
 o=obj(name,parent,loc,b.data.meshes.new(name));d=o.data
 def sample(a,z):
  r=np.sqrt(1-z*z);x=r*np.cos(a);y=r*np.sin(a)
  if form:x,y,z=form(x,y,z)
  return np.stack((x,y,z),1)*radii
 U=112 if patch else 52;V=64 if patch else 32
 a=np.tile(np.arange(U)*2*pi/U,V+1);z=np.repeat(np.sin(np.linspace(-pi/2,pi/2,V+1)),U)
 vs=sample(a,z)
 faces=[(i,i+1 if (i+1)%U else i+1-U,(i+1)%U+i//U*U+U,i+U) for i in range(U*V)]
 d.from_pydata(vs.tolist(),[],faces);d.update()
 d.polygons.foreach_set('use_smooth',np.ones(len(faces),dtype=bool))
 ms=m if isinstance(m,list) else [m]
 for ma in ms:d.materials.append(ma)
 if patch:d.polygons.foreach_set('material_index',patch(*vs[np.array(faces)].mean(1).T).astype('i'))
 count=int(density*sum(f.area for f in d.polygons)*float(os.getenv('HAIR','1')))
 a=rng.uniform(0,2*pi,count);z=rng.uniform(-.9998,.9998,count);v=sample(a,z)
 normal=unit(np.cross(sample(a+.001,z)-v,sample(a,z+.0001)-v))
 ids=patch(*v.T) if patch else np.zeros(count)
 for j,ma in enumerate(ms):coat(o,name,v[ids==j],normal[ids==j],ma,L)
 return o
sable=mat("Sable",(.345,.106,.025));milk=mat("Ivory",(1,.946,.833))
root=obj('杏仁 • Motion');body=obj('Spine',root,(0,0,.78));neck=obj('Neck',body,(0,-.65,.40));head=obj('Head',neck,(0,-.11,.22))
shell('Body',body,(0,.154,-.034),(.537,1.052,.48),[ginger,white],.087,8500,patch=lambda x,y,z:((z<-.24+.12*y*y)|(y<-.41+.09*np.cos(11*x))).astype(int))
shell('Bib',body,(0,-.49,-.016),(.475,.493,.526),white,.125)
tail=obj('Wag',body,(0,1.065,.12))
shell('Tail',tail,(0,.155,.106),(.168,.19,.153),[ginger,white],.11,8500,patch=lambda x,y,z:(y+z>.165).astype(int))
def face(x,y,z):
 blaze=.042+.158*np.exp(-((z+.14)/.19)**2)+.032*np.exp(-((z-.425)/.15)**2)
 return (((abs(x+.013*np.sin(10*z))<blaze)&(y<-.05))|(z<-.084-.064*np.cos(6*x)+.11*y+.018*np.sin(x*14))).astype(int)
shell('Face',head,(0,0,0),(.666,.607,.585),[ginger,white],.054,16500,lambda x,y,z:(x*(1-.035*z+.052*np.exp(-((z+.315)/.32)**2)),y,z),face)
honeyfur=mat("Wheat",(.92,.49,.168))
ears=[];eyes=[];lids=[]
for i in [-1,1]:
 ear=obj('Pinna',head,(i*.412,-.032,.346));ears.append(ear)
 def shape(x,y,z):
  return x*(1-.31*z),y+np.where(y<0,.89*y*y,0),z
 shell('Ear',ear,(0,0,.145),(.266,.196,.478),[ginger,peach,toast],.039,13000,shape,lambda x,y,z:np.where((y<0)&((x/(.211*(1-.76*z)))**2+(z/.378)**2<1),1,np.where(z>.29,2,0)))
 socket=obj('Blink',head,(i*.271,-.551,.029));socket.rotation_euler.z=i*.28;eyes.append(socket)
 lid=obj('Happy blink',head,socket.location);lid.rotation_euler.z=i*.28;lids.append(lid)
 line(lid,[(-.102,-.078,-.014),(0,-.084,.017),(.102,-.078,-.014)],.014,ink)
 ball('Eye rim',socket,(0,0,0),(.148,.097,.157),ink)
 ball('Amber iris',socket,(0,-.018,0),(.14,.106,.146),eye)
 ball('Pupil',socket,(-i*.012,-.052,.013),(.119,.087,.122),pupil)
 ball('Star',socket,(-.045,-.13,.065),(.022,)*3,shine)
 ball('Dew',socket,(.042,-.136,.008),(.006,)*3,shine)
 brow=shell('Brows',head,(i*.29,-.510,.197),(.078,.025,.033),honeyfur,.022,15000);brow.rotation_euler.y=i*.22
 if i<0:ball('Smile',head,(0,-.766,-.249),(.202,.123,.128),lip)
 shell('Muzzle',head,(i*.108,-.683,-.159),(.201,.237,.142),white,.026,19000)
 line(head,[(0,-.924,-.204),(i*.084,-.878,-.268),(i*.167,-.836,-.262),(i*.224,-.808,-.224)],.012,lip)
nose=shell('Heart nose',head,(0,-.933,-.098),(.143,.095,.093),ink,0,0,lambda x,y,z:(x*(1+.30*z),y,z))
nodes=ink.node_tree.nodes
noise=nodes.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=62
bump=nodes.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.32;bump.inputs['Distance'].default_value=.006
ink.node_tree.links.new(noise.outputs[0],bump.inputs['Height'])
ink.node_tree.links.new(bump.outputs[0],nodes['Principled BSDF'].inputs['Normal'])
shell('Bridge',head,(0,-.63,-.063),(.19,.254,.139),white,.02,14500)
line(head,[(0,-.969,-.153),(0,-.926,-.206)],.009,lip)
whisker=mat('Whisker',(.57,.37,.196))
for i in [-1,1]:
 for k in range(4):
  w=line(head,[(i*.16,-.9,-.126-.021*k),(i*.266,-.924,-.13-.024*k),(i*(.36+.023*k),-.92+.02*k,-.15-.032*k)],.0022,whisker)
  w.data.splines[0].bezier_points[-1].radius=.05
for i in [-1,1]:ball('Nostril' ,head,(i*.076,-1.008,-.11),(.031,.016,.021),pupil)
tongue=obj('Pant',head,(0,-.855,-.304))
ball('Tongue',tongue,(0,-.016,-.048),(.101,.052,.106),pink)
line(tongue,[(0,-.063,-.05),(0,-.056,-.105)],.0035,peach)
legs=[]
for j in range(4):
 i=(-1,1)[j%2];rear=j>=2
 hip=(i*.32,.67 if rear else -.46,-.044)
 leg=obj('Hock' if rear else 'Foreleg',root);foot=obj('Paw',root)
 shell('Leg',leg,(0,0,0),(.212 if rear else .176,.245 if rear else .18,.38),[ginger,white],.041,6600,lambda x,y,z:(x*(1+.18*z),y*(1+.15*z),z),lambda x,y,z:(z<-.127).astype(int))
 shell('Mittens',foot,(0,-.036,0),(.179,.217,.127),white,.023,8000)
 for k in [-1,0,1]:ball('Toe',foot,(k*.077,-.181+.016*k*k,-.02),(.073,.09,.078),white)
 legs.append((hip,leg,foot))
def light(loc,power,size,c):
 d=b.data.lights.new('Silk','AREA');d.energy=power;d.shape='DISK';d.size=size;d.color=c
 o=obj('Softbox',None,loc,d);o.rotation_euler=(Vector((0,0,1))-o.location).to_track_quat('-Z','Y').to_euler()
light((-3,-4,5),405,4,(1,.854,.72));light((2,2,4),610,3,(1,.748,.49));light((4,-3,2),155,3,(.73,.85,1))
cam=obj('Camera',data=b.data.cameras.new('Portrait'));s.camera=cam;cam.data.type='ORTHO'
def camera(ang):
 cam.location=(7*sin(ang),-7*cos(ang),3.17)
 cam.rotation_euler=(Vector((0,-.29,1.19))-cam.location).to_track_quat('-Z','Y').to_euler();cam.data.ortho_scale=3.13
camera(-.33)
from gait import pose
def move(t,walk):
 p=pose(t);a=t*pi
 z,pitch,roll=p['body'] if walk else (.012*sin(a),.014*sin(a-.4),0)
 body.location.z=.78+z;body.rotation_euler=(pitch,roll,0)
 hz,nod,tilt,look=p['head'] if walk else (.009*sin(a-.46),.048*sin(a-.6),.108*cos(a),.155*sin(a)-.13)
 neck.location.y=-.65;neck.location.z=.40+hz;neck.rotation_euler=(nod,tilt,look)
 tail.rotation_euler.z=p['tail'] if walk else .66*sin(3*a)
 for i,o in zip([-1,1],ears):o.rotation_euler=(.06+(p['ears'] if walk else .16*exp(-((t-1.21-i*.05)/.05)**2)),i*(.39+.027*sin(3*a-.6)),i*.13)
 blink=p['blink'] if walk else exp(-((t-.66667)/.065)**2)
 for lid,o in zip(lids,eyes):
  lid.scale=(1,)*3 if blink>.86 else (.00001,)*3
  o.scale=(.00001,)*3 if blink>.86 else (.793,.79,.684*(1-.94*blink))
 tongue.rotation_euler.x=.17+.12*sin(4*a);tongue.scale.z=.94+.1*sin(4*a)
 for j,(hip,leg,foot) in enumerate(legs):
  pt=Vector(p['feet'][j] if walk else (hip[0],.725 if j>=2 else -.50,.135))
  top=body.location+body.rotation_euler.to_matrix()@Vector(hip)
  leg.location=(pt+top)*.5;leg.scale.z=(top-pt).length/.6;leg.rotation_mode='QUATERNION';leg.rotation_quaternion=(top-pt).to_track_quat('Z','Y')
  foot.location=pt
def render(path):
 s.render.filepath=os.path.abspath(path);b.ops.render.render(write_still=True)
move(0,False)
if os.getenv('TEST'):render('test.png')

if os.getenv('TEST'):
 camera(-1.12);cam.data.ortho_scale=3.45;move(.4,True);render('side.png')
if os.getenv('SEQ'):
 for state in ['idle','walk']:
  walking=state=='walk'
  camera(-1.12 if walking else -.33);cam.data.ortho_scale=3.45 if walking else 3.26
  for f in range(36):
   move(f/18,walking)
   render('frames/%s/%03d.png'%(state,f))
if os.getenv('STUDIO'):
 # A continuous moving shot and a separate reaction portrait
 s.render.film_transparent=False
 b.ops.mesh.primitive_plane_add(size=80,location=(0,0,.003))
 floor=b.context.object;floor.name='Sage • cyclorama';floor.data.materials.append(mat('Pistachio',(.276,.509,.475)))
 petals=mat('Daisy',(.95,.795,.575));honey=mat('Honey',(.96,.42,.047))
 for x,y,size in [(-1.58,.94,.75),(1.45,-1.4,.54),(-1.05,-2.85,.88),(.92,-4.56,.57),(-1.17,-5.35,.75),(1.65,-3.18,.85)]:
  for i in range(6):
   a=i*pi/3
   o=ball('Petal',None,(x+.125*size*cos(a),y+.125*size*sin(a),.012),(.114*size,.055*size,.014),petals);o.rotation_euler.z=a
  ball('Pollen',None,(x,y,.027),(.078*size,.078*size,.048*size),honey)
 # Track lighting with pup
 lights=[o for o in s.objects if o.type=='LIGHT']
 for light in lights:light.parent=root
 def key(o,props,f):
  for path in props:o.keyframe_insert(data_path=path,frame=f)
 s.frame_end=108
 for f in range(1,109):
  walking=f>36;t=(f-37 if walking else f-1)/18
  move(t,walking);root.location.y=-t if walking else 0
  camera(-.65-.71*sin(t*pi/4) if walking else -.53+.57*t/2)
  cam.data.ortho_scale=4.08 if walking else 3.39
  cam.location.y+=root.location.y
  for o in [root,body,neck,tail,tongue,cam,*ears,*eyes,*lids]+[p for _,a,c in legs for p in (a,c)]:
   key(o,['location','rotation_quaternion' if o.rotation_mode=='QUATERNION' else 'rotation_euler','scale'],f)
  key(cam.data,['ortho_scale'],f)
 for act in b.data.actions:
  for fc in act.fcurves:
   for pt in fc.keyframe_points:pt.interpolation='LINEAR'
 s.timeline_markers.new('歪头 • Hello',frame=1);s.timeline_markers.new('散步 • Stroll',frame=37)
 s.frame_set(1)
 for area in b.context.screen.areas:
  if area.type=='VIEW_3D':
   area.spaces.active.region_3d.view_perspective='CAMERA'
   area.spaces.active.shading.color_type='MATERIAL';area.spaces.active.overlay.show_overlays=False
 s.render.filepath='//frames/Almond-'
 if os.getenv('SAVE'):b.ops.wm.save_as_mainfile(filepath=os.path.abspath('Almond.blend'),compress=True)
 if os.getenv('MASTER'):pass
 elif os.getenv('HERO'):
  s.frame_set(4);render('hero.png')
 elif os.getenv('SHOT'):
  for f in map(int,os.getenv('SHOT').split(',')):
   s.frame_set(f);render('shot%d.png'%f)
 else:
  for f in range(1,109):
   s.frame_set(f);render('studio/%03d.png'%f)

if os.getenv('FIX'):
 for state,index in [('idle',12),('walk',27)]:
  walk=state=='walk'
  camera(-1.12 if walk else -.33);cam.data.ortho_scale=3.45 if walk else 3.26
  move(index/18,walk);render('fixed/'+state+'.png')
def extra(kind,f,n):
 u=f/n;a=2*pi*u
 w=min(1,(1-cos(a))*1.4);w=w*w*(3-2*w)
 move(0,False)
 camera(-.33);cam.data.ortho_scale=3.26
 nap=kind=='sleep';pat=kind=='pet'
 body.location.z+=(-.255+.013*sin(a)) if nap else -.03*w
 neck.rotation_euler.x+=(.36+.02*sin(a-.28)) if nap else w*(-.122 if pat else -.042)
 neck.rotation_euler.y+=.12 if nap else w*(-.31+.075*sin(2*a) if pat else .125)
 neck.rotation_euler.z+=-.11 if nap else .135*w
 if nap:neck.location.y-=.049;neck.location.z-=.086
 for lid,ey in zip(lids,eyes):
  close=1 if nap else min(1,1.7*w) if pat else 0
  lid.scale=(1,)*3 if close>.86 else (.00001,)*3
  ey.scale=(.00001,)*3 if close>.86 else (.793,.79,.684*(1-.94*close))
 for i,ear in zip([-1,1],ears):
  ear.rotation_euler.y+=i*(.49 if nap else w*(.22+.074*sin(2*a+i)) if pat else w*.057)
  ear.rotation_euler.x+=.21 if nap else .14*w
 tail.rotation_euler.z=.08*sin(a) if nap else .75*sin(a*3)
 tongue.scale.z=.001 if nap else .94-.57*w if pat else .96
 b.data.objects["Smile"].scale.z=.027 if nap else .128
 if nap:tongue.location.y=-.53
 else:tongue.location.y=-.855
 for j,(hip,leg,foot) in enumerate(legs):
  top=body.location+body.rotation_euler.to_matrix()@Vector(hip)
  pt=foot.location.copy()
  if nap:pt.y+=-.65 if j<2 else .31
  if kind=='shake' and j==0:
   pt.y-=.671*w;pt.x-=.12*w;pt.z+=w*(.423+.051*sin(3*a))
  leg.location=(pt+top)*.5;leg.scale.z=(top-pt).length/.6;leg.rotation_quaternion=(top-pt).to_track_quat('Z','Y')
  foot.location=pt
if os.getenv('EXTRA'):
 for kind,n in [('shake',24),('sleep',16),('pet',20)]:
  if os.getenv('EXTRA')=='pat' and kind!='pet':continue
  if os.getenv('EXTRA')=='nap' and kind!='sleep':continue
  for f in ([n//2] if os.getenv('EXTRA')=='test' else range(n)):
   extra(kind,f,n);render('frames/%s/%03d.png'%(kind,f))
if os.getenv('MASTER'):
 s.frame_end=228
 mouth=b.data.objects['Smile']
 key(mouth,['scale'],1);key(mouth,['scale'],108)
 for kind,start,count,title in [('shake',109,36,'握手 • Shake'),('pet',145,30,'摸头 • Nuzzle'),('sleep',175,54,'趴睡 • Nap')]:
  s.timeline_markers.new(title,frame=start)
  for i in range(count):
   f=start+i;extra(kind,i,count)
   root.location.y=0
   for o in [root,body,neck,tail,tongue,cam,mouth,*ears,*eyes,*lids]+[p for _,a,c in legs for p in (a,c)]:
    key(o,['location','rotation_quaternion' if o.rotation_mode=='QUATERNION' else 'rotation_euler','scale'],f)
   key(cam.data,['ortho_scale'],f)
 for act in b.data.actions:
  for fc in act.fcurves:
   for pt in fc.keyframe_points:pt.interpolation='LINEAR'
 s.frame_set(4)
 b.ops.wm.save_as_mainfile(filepath=os.path.abspath('Studio.blend'),compress=True)
