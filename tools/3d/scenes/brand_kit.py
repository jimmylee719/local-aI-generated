"""三頻道門面（大頭貼 800²、橫幅 2560×1440）：全程式建模。用法 -- <impact|how|titan> <avatar|banner> out.png [TITLE] [SUB]"""
import bpy, math, sys, random, bmesh
from mathutils import Vector, Matrix
A=sys.argv[sys.argv.index("--")+1:]; which,mode,out=A[:3]; TITLE=A[3] if len(A)>3 else ""; SUB=A[4] if len(A)>4 else ""
bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene; rng=random.Random(5)
def mat(n,c,r=.35,e=0,m=0,coat=0):
    x=bpy.data.materials.new(n); x.use_nodes=True; b=next(k for k in x.node_tree.nodes if k.type=="BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value=(*c,1); b.inputs["Roughness"].default_value=r; b.inputs["Metallic"].default_value=m
    if coat: b.inputs["Coat Weight"].default_value=coat
    if e: b.inputs["Emission Color"].default_value=(*c,1); b.inputs["Emission Strength"].default_value=e
    return x
root=bpy.data.objects.new("root",None); sc.collection.objects.link(root)
def add(o,m,p=True):
    if o.name not in sc.collection.objects: sc.collection.objects.link(o)
    o.data.materials.append(m)
    if p: o.parent=root
    return o
def prism(pts,y0,y1,m,bev=.03,p=True):
    n=len(pts); bm=bmesh.new(); a=[bm.verts.new((x,y0,z)) for x,z in pts]; b=[bm.verts.new((x,y1,z)) for x,z in pts]
    bm.faces.new(a); bm.faces.new(b[::-1])
    for i in range(n): bm.faces.new((a[i],b[i],b[(i+1)%n],a[(i+1)%n]))
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces); me=bpy.data.meshes.new("p"); bm.to_mesh(me); bm.free()
    o=add(bpy.data.objects.new("p",me),m,p)
    if bev: k=o.modifiers.new("b","BEVEL"); k.width=bev; k.segments=3; k.limit_method="ANGLE"
    return o
def area(l,s,e,c=(1,1,1),t=(0,0,0)):
    d=bpy.data.lights.new("a","AREA"); d.energy=e; d.size=s; d.color=c; o=bpy.data.objects.new("a",d); sc.collection.objects.link(o); o.location=l; o.rotation_euler=(Vector(t)-Vector(l)).to_track_quat("-Z","Y").to_euler()
def world(c,s=1):
    w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; b=next(k for k in w.node_tree.nodes if k.type=="BACKGROUND"); b.inputs[0].default_value=(*c,1); b.inputs[1].default_value=s
def clip(poly,nx,nz,d):   # 保留 nx*x+nz*z<=d
    o=[]
    for i in range(len(poly)):
        p,q=poly[i],poly[(i+1)%len(poly)]; a=nx*p[0]+nz*p[1]-d; b=nx*q[0]+nz*q[1]-d
        if a<=0: o.append(p)
        if a*b<0: t=a/(a-b); o.append((p[0]+t*(q[0]-p[0]),p[1]+t*(q[1]-p[1])))
    return o
if which=="impact":
    BG=(1.0,.62,.0); world((.5,.42,.3),.8)
    yel=mat("y",(1,.98,.92),.3,.25,0,.4); blk=mat("k",(.008,.008,.01),.25,0,0,.5); hot=mat("h",(1,.09,.005),.5,3)
    R=2.25; cx,cz=.5,.42; angs=[.55,1.75,2.75,3.75,5.05]; n=len(angs)
    def edge(a):                     # 從撞擊點到圓周的鋸齒裂縫
        dx,dz=math.cos(a),math.sin(a); b=cx*dx+cz*dz; L=-b+math.sqrt(b*b-(cx*cx+cz*cz-R*R)); r=random.Random(int(a*100)); P=[]
        for k,t in enumerate((0,.22,.42,.62,.82,1)):
            w=0 if k in(0,5) else (.17 if k%2 else -.17)*(.8+.5*r.random()); P.append((cx+dx*L*t-dz*w,cz+dz*L*t+dx*w))
        return P
    E=[edge(a) for a in angs]
    for i in range(n):
        p0,p1=E[i],E[(i+1)%n]; t0=math.atan2(p0[-1][1],p0[-1][0]); t1=math.atan2(p1[-1][1],p1[-1][0])
        while t1<=t0: t1+=2*math.pi
        W=p0+[(R*math.cos(t0+(t1-t0)*k/40),R*math.sin(t0+(t1-t0)*k/40)) for k in range(1,40)]+p1[:0:-1]
        am=(angs[i]+(angs[(i+1)%n]+(2*math.pi if i==n-1 else 0)))/2; push=.17+.08*rng.random(); T=((rng.random()-.5)*.16,(rng.random()-.5)*.05,(rng.random()-.5)*.16)
        for q,(sx,sz) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            pts=clip(clip(W,-sx,0,0),0,-sz,0)
            if len(pts)<3: continue
            o=prism(pts,-.2,.2,blk if q%2==0 else yel,0); o.location=(push*math.cos(am),0,push*math.sin(am)); o.rotation_euler=T
    bpy.ops.mesh.primitive_circle_add(vertices=64,radius=2.05,fill_type="NGON",location=(0,.32,0),rotation=(math.pi/2,0,0)); add(bpy.context.object,hot)
    for i in range(0 if mode=="avatar" else 60):
        a=(rng.random()*2.9+1.75 if mode!='avatar' else rng.random()*6.28); d=2.45+rng.random()*(.5 if mode=="avatar" else 5.5); s=.06+.12*rng.random()
        o=prism([(-s,-s),(s,-s*.6),(s*.3,s)],-s*.5,s*.5,blk if i%2 else yel,0); o.location=(d*math.cos(a),-rng.random()*1.2,d*math.sin(a)); o.rotation_euler=(rng.random()*3,rng.random()*3,rng.random()*3)
elif which=="how":
    BG=(.004,.012,.035); world((.12,.25,.5),.5)
    shells=[(2.05,mat("b",(.01,.19,.95),.22,.12,0,.6)),(1.62,mat("w",(.92,.95,1),.35,.1)),(1.22,mat("o",(1,.2,.0),.35,.8)),(.78,mat("g",(1,.62,.05),.4,5))]
    for i,(r,m) in enumerate(shells):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=256,ring_count=128,radius=r*(1.18 if mode=="avatar" else 1)); o=bpy.context.object; add(o,m)
        if i<3:                      # 挖掉朝鏡頭的八分之一：每層切面都看得見
            bpy.ops.mesh.primitive_cube_add(size=6,location=(3,-3,3)); c=bpy.context.object; c.hide_render=True; c.parent=root; c.display_type="WIRE"; c.data.materials.append(m)
            k=o.modifiers.new("c","BOOLEAN"); k.operation="DIFFERENCE"; k.object=c; k.solver="EXACT"
    root.rotation_euler=(math.radians(8),0,math.radians(-42))
    for t,sp in((.35,0),(1.9,1)):
        bpy.ops.mesh.primitive_torus_add(major_radius=2.55,minor_radius=.035,major_segments=128,rotation=(math.pi/2+t*.35,t,0)); 
        if mode=="banner": add(bpy.context.object,mat("r",(.1,.6,1),.3,4),False)
        else: bpy.data.objects.remove(bpy.context.object)
else:
    BG=(.004,.001,.008); world((.35,.12,.3),.35)
    st=mat("s",(.32,.20,.13),.55,0,.35); go=mat("g",(1,.50,.10),.22,.05,1); dk=mat("d",(.01,.006,.012),.7); ey=mat("e",(.05,.85,1),.3,14)
    def sym(pts): return pts+[(-x,z) for x,z in pts[::-1]]
    prism(sym([(0,2.15),(1.05,1.95),(1.6,1.2),(1.72,.1),(1.35,-1.25),(.7,-2.05),(0,-2.25)][::1]),-.1,.9,st,.1)
    prism(sym([(0,2.35),(.38,2.25),(.3,.35),(.42,-.35),(0,-.55)]),-.75,0,go,.07)                 # 鼻樑到頭冠
    for s in(1,-1):
        f=lambda P:[(s*x,z) for x,z in P]
        prism(f([(.3,1.0),(1.62,1.45),(1.72,.85),(.42,.38)]),-.55,0,go,.07)                       # 眉
        prism(f([(.36,.36),(1.5,.72),(1.42,.2),(.5,-.02)]),-.14,-.02,dk,0)
        prism(f([(.5,.30),(1.34,.55),(1.26,.27),(.6,.10)]),-.3,-.1,ey,.03)                        # 眼
        prism(f([(.55,-.2),(1.62,.1),(1.3,-1.2),(.72,-1.55)]),-.35,0,st,.09)                      # 頰
        prism(f([(1.45,1.3),(2.35,2.55),(2.1,1.1),(1.7,.2)]),-.25,.35,go,.07)                     # 角
    prism(sym([(0,-.85),(.62,-.8),(.5,-1.15),(0,-1.22)]),-.42,-.05,dk,.02)
    prism(sym([(0,-1.35),(.62,-1.3),(.8,-1.8),(.45,-2.5),(0,-2.7)]),-.55,.2,go,.07)
    if mode=="avatar": root.scale=(.9,.9,.9)
av=mode=="avatar"; OX=-5.6 if which!="titan" else -6.9
bg=mat("bg",BG,.9,1.0 if which=="impact" else .6)
bpy.ops.mesh.primitive_plane_add(size=80,location=(0,3.2,0),rotation=(math.pi/2,0,0)); bpy.context.object.data.materials.append(bg)
if which!="impact":                 # 背後光暈，讓輪廓跳出來
    c=(.02,.35,1) if which=="how" else (1,.16,.03); area((0 if av else -5.2,2.6,0),.5,0); 
    d=bpy.data.lights.new("halo","POINT"); d.energy=1100 if which=="how" else 1500; d.color=c; d.shadow_soft_size=.5; o=bpy.data.objects.new("halo",d); sc.collection.objects.link(o); o.location=((0 if av else OX),2.0,0)
cam=bpy.data.cameras.new("c"); co=bpy.data.objects.new("c",cam); sc.collection.objects.link(co); sc.camera=co; cam.lens=85
if av: co.location=(0,-13.6 if which!="titan" else -14.2,0); sc.render.resolution_x=sc.render.resolution_y=800
else:
    co.location=(0,-34,0); cam.lens=62; sc.render.resolution_x,sc.render.resolution_y=2560,1440; root.location.x=OX
    root.scale=(.8,)*3
    for o in sc.objects:
        if o.type=="MESH" and o.parent is None and o.name.startswith("Torus"): o.location.x=OX; o.scale=(.8,)*3
    def text(s,size,x,z,m,font):
        cu=bpy.data.curves.new("t","FONT"); cu.body=s; cu.size=size; cu.extrude=.09; cu.bevel_depth=0; cu.space_character=1.07 if size>1 else 1.03; cu.font=bpy.data.fonts.load(font); cu.align_x="LEFT"; cu.align_y="CENTER"
        o=bpy.data.objects.new("t",cu); sc.collection.objects.link(o); o.data.materials.append(m); o.location=(x,-.3,z); o.rotation_euler=(math.pi/2,0,0); bpy.context.view_layer.update(); return o
    F="/System/Library/Fonts/Supplemental/"
    tc=(.008,.008,.01) if which=="impact" else (1,1,1); tm=mat("t",tc,1,0 if which=="impact" else .7)
    sm=mat("ts",(.45,.03,0) if which=="impact" else ((.25,.7,1) if which=="how" else (1,.5,.12)),.4,0 if which=="impact" else 1.2)
    t=text(TITLE,2.3 if which!='impact' else 1.95,-3.35,.5 if which=='impact' else .58,tm,F+"Impact.ttf"); k=min(1,9.1/t.dimensions.x); t.scale=(k,k,k)
    u=text(SUB,.66,-3.28,-.68,sm,F+"DIN Alternate Bold.ttf"); k=min(1,9.0/u.dimensions.x); u.scale=(k,k,k)
co.rotation_euler=(math.pi/2,0,0)
if not av and which=="titan":        # 兩尊巨人對峙，字放中間
    root.rotation_euler.z=math.radians(24)
    r2=root.copy(); sc.collection.objects.link(r2); r2.location.x=6.9; r2.rotation_euler.z=-math.radians(24)
    cold={}
    for o in [o for o in sc.objects if o.parent==root]:
        k=o.copy(); k.data=o.data.copy(); sc.collection.objects.link(k); k.parent=r2; n=k.data.materials[0].name
        if n not in cold: cold[n]={"g":mat("g2",(.35,.6,.9),.2,.05,1),"s":mat("s2",(.12,.17,.28),.5,0,.4),"e":mat("e2",(1,.25,.03),.3,14)}.get(n,k.data.materials[0])
        k.data.materials[0]=cold[n]
    d=bpy.data.lights.new("h2","POINT"); d.energy=1500; d.color=(.05,.3,1); d.shadow_soft_size=.5; o=bpy.data.objects.new("h2",d); sc.collection.objects.link(o); o.location=(6.9,2.0,0)
    for o,w in((t,0),(u,0)): bpy.context.view_layer.update(); f=min(1,8.6/o.dimensions.x); o.scale*=f; bpy.context.view_layer.update(); o.location.x=-o.dimensions.x/2
area((-6,-9,7),4,1500); area((7,-8,2),5,450)
if not av: area((-9,-14,8),6,3500); area((8,-14,3),8,2500)
if which=="titan": area((3.5,-1,-4),2,500,(1,.25,.05))
sc.render.engine="CYCLES"; sc.cycles.samples=40; sc.cycles.use_denoising=True; sc.view_settings.view_transform="Standard"; sc.render.filepath=out
bpy.ops.render.render(write_still=True)
