# Blender: строит сцену «🧊 Объём» из scene.json (выгрузка window.__export стиля 20) и рендерит кадры.
# blender -b -P scene.py -- scene.json photo.jpg font.ttf out_dir start end [engine] [res_scale] [samples] [fstop]
# photo.jpg = '-' — берётся путь из scene.json (photo); нет фото — процедурная кора. Кадры пишутся как 00000.jpg (кадр Blender 1 → 00000), как у rec.js.
import bpy,json,sys,math,mathutils
a=sys.argv[sys.argv.index('--')+1:]
D=json.load(open(a[0]));PHOTO=a[1] if a[1]!='-' else D.get('photo','');FONT=a[2];OUT=a[3];F0=int(a[4]);F1=int(a[5]);ENG=a[6] if len(a)>6 else 'EEVEE';RS=float(a[7]) if len(a)>7 else 1;SMP=int(a[8]) if len(a)>8 else 32
bpy.ops.wm.read_factory_settings(use_empty=True);sc=bpy.context.scene;fps=D['fps'];sc.render.fps=fps
def hexc(h,a=1):h=h.lstrip('#');c=[int(h[i:i+2],16)/255 for i in (0,2,4)];return [x**2.2 for x in c]+[a]   # sRGB → линейный
# мир: тёплый тусклый свет
w=bpy.data.worlds.new('w');sc.world=w;w.use_nodes=True;bg=w.node_tree.nodes['Background'];bg.inputs[0].default_value=(.32,.24,.18,1);bg.inputs[1].default_value=.45
# поверхность: одно фото + рельеф из него же
sx,sy,SW,SH=D['surf'];bpy.ops.mesh.primitive_plane_add(size=1,location=(sx,sy,0));pl=bpy.context.object;pl.scale=(SW,SH,1)
m=bpy.data.materials.new('surf');m.use_nodes=True;nt=m.node_tree;N=nt.nodes;L=nt.links;bs=N['Principled BSDF']
import os
if PHOTO and os.path.isfile(PHOTO):
    img=bpy.data.images.load(PHOTO)
else:   # процедурная кора: шум, вытянутый вдоль строк
    img=bpy.data.images.new('bark',1024,1024);import random;random.seed(7);px=[]
    for j in range(1024):
        v=.25+.15*math.sin(j*.21)+.1*random.random()
        px+= [v*1.25,v*.95,v*.75,1]*1024
    img.pixels=px
ti=N.new('ShaderNodeTexImage');ti.image=img;ti.extension='MIRROR'
tc=N.new('ShaderNodeTexCoord');mp=N.new('ShaderNodeMapping');L.new(tc.outputs['UV'],mp.inputs[0])
iw,ih=img.size
if D.get('rot'):
    iw,ih=ih,iw;mp.inputs['Rotation'].default_value=(0,0,math.pi/2);mp.inputs['Location'].default_value=(1,0,0)
ph=SW*ih/iw;mp.inputs['Scale'].default_value=(1,SH/ph,1) if not D.get('rot') else (SH/ph,1,1);L.new(mp.outputs[0],ti.inputs[0])
br=N.new('ShaderNodeBrightContrast');br.inputs['Bright'].default_value=0;L.new(ti.outputs[0],br.inputs[0])
mul=N.new('ShaderNodeMixRGB');mul.blend_type='MULTIPLY';mul.inputs[0].default_value=1;mul.inputs[2].default_value=(D['tk']*1.15,D['tk']*1.0,D['tk']*.85,1);L.new(br.outputs[0],mul.inputs[1]);L.new(mul.outputs[0],bs.inputs['Base Color'])
bump=N.new('ShaderNodeBump');bump.inputs['Strength'].default_value=.9;bump.inputs['Distance'].default_value=.12;L.new(ti.outputs[0],bump.inputs['Height']);L.new(bump.outputs[0],bs.inputs['Normal'])
bs.inputs['Roughness'].default_value=.85;pl.data.materials.append(m)
# буквы: настоящие объёмные символы (Plex Mono Bold), скруглённая фаска; цвет — через цвет объекта (белый → свой)
font=bpy.data.fonts.load(FONT)
lm=bpy.data.materials.new('let');lm.use_nodes=True;nt=lm.node_tree;oi=nt.nodes.new('ShaderNodeObjectInfo');b2=nt.nodes['Principled BSDF']
nt.links.new(oi.outputs['Color'],b2.inputs['Base Color']);b2.inputs['Roughness'].default_value=.38;b2.inputs['Specular IOR Level'].default_value=.6
nt.links.new(oi.outputs['Color'],b2.inputs['Emission Color']);b2.inputs['Emission Strength'].default_value=.08
cache={}
def glyph(c):
    if c in cache:return cache[c]
    cu=bpy.data.curves.new('g'+c,'FONT');cu.body=c;cu.font=font;cu.size=1.43;cu.extrude=.05;cu.bevel_depth=.018;cu.bevel_resolution=3;cu.resolution_u=6
    cu.materials.append(lm);cache[c]=cu;return cu
def key(o,path,f,v):setattr(o,path,v);o.keyframe_insert(path,frame=f)
for g in D['chars']+[dict(n,col=D['gray'],we=n['t'],glow=-1,num=1) for n in D['nums']]:
    if not g['c'].strip():continue
    o=bpy.data.objects.new('c',glyph(g['c']));bpy.context.collection.objects.link(o)
    s=.62 if g.get('num') else 1;x=g['x'];y=g['y']+(.08 if g.get('num') else 0)
    o.location=(x,y+.26,.05);o.scale=(s,s,s)
    base=hexc(g['col']);t=g['t']
    if t<0:o.color=base;continue
    f=t*fps+1
    key(o,'scale',f-1,(s*.001,s*.001,s*.001));key(o,'scale',f+2,(s,s,s))
    if g.get('num'):o.color=base;continue
    key(o,'color',f-1,(1,1,1,1));key(o,'color',max(f+1,(g['we']+.15)*fps+1),(1,1,1,1));key(o,'color',(g['we']+.75)*fps+1,base)
# каретка — красный блок, по кадрам
bpy.ops.mesh.primitive_cube_add(size=1);cr=bpy.context.object;cr.scale=(.5,.82,.12);cm=bpy.data.materials.new('car');cm.use_nodes=True
cb=cm.node_tree.nodes['Principled BSDF'];cb.inputs['Base Color'].default_value=hexc(D['caret']);cb.inputs['Emission Color'].default_value=hexc(D['caret']);cb.inputs['Emission Strength'].default_value=.6;cr.data.materials.append(cm)
# камера по кадрам (матрица из three.js: та же система z-вверх, камера смотрит по −Z)
cd=bpy.data.cameras.new('cam');cam=bpy.data.objects.new('cam',cd);bpy.context.collection.objects.link(cam);sc.camera=cam
cd.sensor_fit='VERTICAL';cd.angle_y=math.radians(D['fov']);cd.dof.use_dof=True;cd.dof.aperture_fstop=float(a[9]) if len(a)>9 else .35;cd.clip_end=300
for i,fr in enumerate(D['frames']):
    f=i+1
    M=mathutils.Matrix([fr['m'][0:4],fr['m'][4:8],fr['m'][8:12],fr['m'][12:16]]).transposed();cam.matrix_world=M
    cam.keyframe_insert('location',frame=f);cam.keyframe_insert('rotation_euler',frame=f);cd.dof.focus_distance=fr['f'];cd.dof.keyframe_insert('focus_distance',frame=f)
    cr.location=(fr['cx']+.3,fr['cy']+.62-.26+.26-.36+.36,.06);cr.keyframe_insert('location',frame=f)
for fc in (cam.animation_data.action.fcurves if cam.animation_data else []):
    for k in fc.keyframe_points:k.interpolation='LINEAR'
# свет: мягкое солнце сверху-слева (тени от букв)
sun=bpy.data.lights.new('sun','SUN');sun.energy=3.2;sun.angle=math.radians(8);sun.color=(1,.9,.78);so=bpy.data.objects.new('sun',sun);bpy.context.collection.objects.link(so);so.rotation_euler=(math.radians(38),math.radians(-22),math.radians(-30))
# рендер
r=sc.render;r.resolution_x=int(1080*RS);r.resolution_y=int(1920*RS);r.image_settings.file_format='JPEG';r.image_settings.quality=92
r.use_motion_blur=True;r.motion_blur_shutter=.5
if ENG=='CYCLES':
    r.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=SMP;sc.cycles.use_denoising=True;sc.cycles.max_bounces=3
else:
    r.engine='BLENDER_EEVEE_NEXT';sc.eevee.taa_render_samples=SMP;sc.eevee.use_shadows=True
sc.view_settings.view_transform='AgX';sc.view_settings.look='AgX - Punchy' if False else 'None'
sc.frame_start=F0;sc.frame_end=F1;r.filepath=OUT+'/'
import os,time
FL=os.environ.get('FRAMES')
if FL:
    for f in map(int,FL.split(',')):
        t0=time.time();sc.frame_set(f);r.filepath=OUT+'/%05d.jpg'%(f-1);bpy.ops.render.render(write_still=True);print('FRAMETIME',f,round(time.time()-t0,1))
else:
    for f in range(F0,F1+1):
        sc.frame_set(f);r.filepath=OUT+'/%05d.jpg'%(f-1);bpy.ops.render.render(write_still=True)
