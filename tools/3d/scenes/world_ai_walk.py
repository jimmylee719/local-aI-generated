"""AI 從零學走路（「AI 學會一件事」系列第 1 集）：姿勢全部讀 data_ai_walk.npz（ai_walk_sim.py 真的訓練出來的），這裡只負責外觀、鏡頭、渲染。
手臂、眼睛、天線是裝飾（模擬裡沒有手臂，也不會往側邊倒）。由 render_scene.py 呼叫；goto(fr) 是 24 格制的格數，fr=1 是影片 0 秒。"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix
argv=sys.argv[sys.argv.index("--")+1:]; P=json.load(open(argv[0])); OUT=argv[1]; os.makedirs(OUT,exist_ok=True)
HERE=os.path.dirname(os.path.abspath(__file__)); D=np.load(os.path.join(HERE,"data_ai_walk.npz")); INFO=json.loads(str(D["info"])); D={k:D[k].astype(float) for k in D.files if k!="info"}; json.dump(INFO,open(os.path.join(OUT,"stats.json"),"w"),indent=1)
random.seed(3); bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene; FPS=24; sc.render.fps=FPS; OUT_END=540
LT=LS=.26; SOLE=-.05
def s01(x): x=min(1.,max(0.,x)); return x*x*(3-2*x)
def lerp(a,b,t): return a+(b-a)*t
def hexc(h): h=h.lstrip("#"); return tuple(((int(h[i:i+2],16)/255)**2.2) for i in (0,2,4))
# ---------------------------------------------------------------- 材質
M={}
def mat(n,c,rough=.5,metal=0.,emit=0.,coat=0.,noise=None,bump=0.,alpha=None):
    if n in M: return M[n]
    m=bpy.data.materials.new(n); m.use_nodes=True; N,L=m.node_tree.nodes,m.node_tree.links
    b=next(x for x in N if x.type=="BSDF_PRINCIPLED"); I=b.inputs
    I["Base Color"].default_value=(*c,1); I["Roughness"].default_value=rough; I["Metallic"].default_value=metal; I["Coat Weight"].default_value=coat; I["Coat Roughness"].default_value=.1
    if emit: I["Emission Color"].default_value=(*c,1); I["Emission Strength"].default_value=emit
    if noise:                       # (尺度, 暗倍, 亮倍)
        tc=N.new("ShaderNodeTexCoord"); t=N.new("ShaderNodeTexNoise"); t.inputs["Scale"].default_value=noise[0]; t.inputs["Detail"].default_value=4; L.new(tc.outputs["Object"],t.inputs["Vector"])
        r=N.new("ShaderNodeMapRange"); L.new(t.outputs["Fac"],r.inputs["Value"])
        for k,v in (("From Min",.35),("From Max",.65),("To Min",noise[1]),("To Max",noise[2])): r.inputs[k].default_value=v
        x=N.new("ShaderNodeMix"); x.data_type="RGBA"; x.blend_type="MULTIPLY"; x.inputs["Factor"].default_value=1; S=[s for s in x.inputs if s.type=="RGBA"]; S[0].default_value=(*c,1); L.new(r.outputs["Result"],S[1])
        L.new(next(s for s in x.outputs if s.type=="RGBA"),I["Base Color"])
        if bump: bp=N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value=bump; bp.inputs["Distance"].default_value=.002; L.new(t.outputs["Fac"],bp.inputs["Height"]); L.new(bp.outputs["Normal"],I["Normal"])
    M[n]=m; return m
CREAM=mat("cream",hexc("#efe8da"),.34,coat=.45,noise=(7,.94,1.04)); ORANGE=mat("orange",hexc("#f0691c"),.42,coat=.25); DARK=mat("dark",hexc("#2b2f36"),.42,.35)
RUB=mat("rub",hexc("#e85f17"),.7); GLASS=mat("visor",hexc("#07090d"),.06,coat=1.); EYE=mat("eye",hexc("#19e0d2"),.4,emit=5.); GREY=mat("grey",hexc("#c5c8cb"),.4)
STEEL=mat("steel",hexc("#9aa0a6"),.3,.9)
TRACK=mat("track",hexc("#2467b3"),.74,noise=(150,.62,1.30),bump=.55); LINE=mat("line",(.86,.87,.86),.65); FLOOR=mat("floor",hexc("#c9a983"),.5,noise=(3,.92,1.06))
WALL=mat("wall",hexc("#b9bfc6"),.85); WAIN=mat("wain",hexc("#c08d57"),.55,noise=(5,.85,1.1)); FRAME=mat("frame",hexc("#3a4048"),.5,.3); SKY=mat("sky",hexc("#cfe6fb"),1.,emit=1.12)
MATS=[mat("mt%d"%i,hexc(h),.65) for i,h in enumerate(("#d9462f","#2f6fc4","#f2b632","#2f9e6b"))]; LEAF=mat("leaf",hexc("#3f8a3c"),.6); CARD=mat("card",hexc("#b98a58"),.8)
n_=SKY.node_tree.nodes; l_=SKY.node_tree.links; b_=next(x for x in n_ if x.type=="BSDF_PRINCIPLED"); tc=n_.new("ShaderNodeTexCoord"); mp=n_.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value=(.35,.35,.9); tx=n_.new("ShaderNodeTexNoise"); tx.inputs["Scale"].default_value=1.1; tx.inputs["Detail"].default_value=5
rp=n_.new("ShaderNodeValToRGB"); rp.color_ramp.elements[0].position=.50; rp.color_ramp.elements[1].position=.62; rp.color_ramp.elements[0].color=(*hexc("#7fc1f2"),1); rp.color_ramp.elements[1].color=(*hexc("#f4f9ff"),1)
l_.new(tc.outputs["Object"],mp.inputs["Vector"]); l_.new(mp.outputs["Vector"],tx.inputs["Vector"]); l_.new(tx.outputs["Fac"],rp.inputs["Fac"]); l_.new(rp.outputs["Color"],b_.inputs["Emission Color"]); b_.inputs["Base Color"].default_value=(0,0,0,1)
# ---------------------------------------------------------------- 網格工具
def obj(n,bm,mats,parent=None,smooth=True,data=False):
    me=bpy.data.meshes.new(n); bm.to_mesh(me); bm.free()
    for m in (mats if isinstance(mats,(list,tuple)) else [mats]): me.materials.append(m)
    if smooth:
        me.polygons.foreach_set("use_smooth",[True]*len(me.polygons)); me.set_sharp_from_angle(angle=math.radians(40))
    if data: return me
    o=bpy.data.objects.new(n,me); sc.collection.objects.link(o); o.parent=parent; return o
def box(bm,lo,hi,bv=0.,seg=3,mi=0,taper=None):
    vs=bmesh.ops.create_cube(bm,size=1.)["verts"]
    for v in vs:
        t=[v.co[i]+.5 for i in range(3)]; v.co=Vector([lerp(lo[i],hi[i],t[i]) for i in range(3)])
        if taper: k=lerp(taper[0],taper[1],t[2]); v.co.x*=k; v.co.y*=k
    if bv:
        r=bmesh.ops.bevel(bm,geom=list({e for v in vs for e in v.link_edges}),offset=bv,segments=seg,affect="EDGES",profile=.5); vs=list({v for f in r["faces"] for v in f.verts}|{v for v in vs if v.is_valid})
    for f in {f for v in vs for f in v.link_faces}: f.material_index=mi
def cyl(bm,a,b,r0,r1=None,seg=24,mi=0):
    a,b=Vector(a),Vector(b); d=b-a
    vs=bmesh.ops.create_cone(bm,cap_ends=True,segments=seg,radius1=r0,radius2=r0 if r1 is None else r1,depth=d.length,matrix=Matrix.Translation((a+b)/2)@d.to_track_quat("Z","Y").to_matrix().to_4x4())["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index=mi
def disc(bm,c,r,h,bv=.008,mi=0,seg=28):       # 沿 y 的圓餅，邊緣倒角
    x,y,z=c; cyl(bm,(x,y-h/2+bv,z),(x,y+h/2-bv,z),r,seg=seg,mi=mi); cyl(bm,(x,y-h/2,z),(x,y-h/2+bv,z),r-bv,r,seg,mi); cyl(bm,(x,y+h/2-bv,z),(x,y+h/2,z),r,r-bv,seg,mi)
def ball(bm,c,r,mi=0,s=(1,1,1),seg=24):
    vs=bmesh.ops.create_uvsphere(bm,u_segments=seg,v_segments=seg//2,radius=r,matrix=Matrix.Translation(c)@Matrix.Diagonal((*s,1)))["verts"]
    for f in {f for v in vs for f in v.link_faces}: f.material_index=mi
def egg(bm,c,h,n=2.6,mi=0,seg=48,taper=0.):      # 圓潤的方塊（超橢球）；taper>0 下面收窄
    vs=bmesh.ops.create_uvsphere(bm,u_segments=seg,v_segments=seg//2,radius=1.)["verts"]
    for v in vs:
        d=v.co.normalized(); k=(abs(d.x)**n+abs(d.y)**n+abs(d.z)**n)**(-1/n); q=d*k; t=1-taper*(.5-.5*q.z)**1.5; v.co=Vector((c[0]+q.x*h[0]*t,c[1]+q.y*h[1]*t,c[2]+q.z*h[2]))
    for f in {f for v in vs for f in v.link_faces}: f.material_index=mi
# ---------------------------------------------------------------- 機器人零件（原點＝各關節；x 前、z 上）
def parts():
    R={}
    bm=bmesh.new(); box(bm,(-.10,-.075,-.035),(.10,.075,.05),.025,mi=1)                       # 骨盆
    egg(bm,(0,0,.195),(.142,.140,.165),2.7,0,taper=.30)
    box(bm,(.118,-.046,.215),(.1485,.046,.255),.012,3,3)
    box(bm,(-.172,-.085,.12),(-.10,.085,.30),.024,3,1)
    cyl(bm,(0,0,.33),(0,0,.42),.052,mi=1)
    egg(bm,(0,0,.560),(.166,.196,.160),2.9,0)
    def head(y,z,o=0.): return .166*max(1e-6,1-(abs(y)/.196)**2.9-(abs(z-.560)/.160)**2.9)**(1/2.9)+o      # 頭殼表面（同上面那顆 egg）
    def rim(a,k=1.,Y=.156,Z=.094,n=4.2): ca,sa=math.cos(a),math.sin(a); m=(abs(ca)**n+abs(sa)**n)**(-1/n)*k; return ca*m*Y,.556+sa*m*Z
    pr=None; c=bm.verts.new((head(0,.556,.004),0,.556)); N=96                                   # 面罩：貼著頭殼浮起 4 mm 的一片，不和頭殼相交，邊才乾淨
    for q in range(1,13):
        ring=[]
        for i in range(N): y,z=rim(i*2*math.pi/N,q/12); ring.append(bm.verts.new((head(y,z,.004),y,z)))
        for i in range(N): j=(i+1)%N; f=bm.faces.new((c,ring[i],ring[j]) if pr is None else (pr[i],ring[i],ring[j],pr[j])); f.material_index=2
        pr=ring
    P0=[Vector((head(*rim(i*2*math.pi/N),.0015),*rim(i*2*math.pi/N))) for i in range(N)]; pr=first=None   # 黑膠框
    for i in range(N):
        t=(P0[(i+1)%N]-P0[i-1]).normalized(); u=Vector((1,0,0)); u=(u-t*u.dot(t)).normalized(); v=t.cross(u); e=[bm.verts.new(P0[i]+(u*math.cos(b*math.pi/4)+v*math.sin(b*math.pi/4))*.0058) for b in range(8)]
        if pr: 
            for b in range(8): f=bm.faces.new((pr[b],pr[(b+1)%8],e[(b+1)%8],e[b])); f.material_index=1
        else: first=e
        pr=e
    for b in range(8): f=bm.faces.new((pr[b],pr[(b+1)%8],first[(b+1)%8],first[b])); f.material_index=1
    for q in (-1,1): disc(bm,(0,q*.196,.555),.074,.030,.010,4); disc(bm,(0,q*.212,.555),.056,.026,.008,3); disc(bm,(0,q*.226,.555),.020,.008,.003,1)
    for q in (-1,1): ball(bm,(0,q*.150,.285),.052,3,(1,.8,1))
    cyl(bm,(-.03,0,.70),(-.055,0,.79),.007,mi=1); ball(bm,(-.057,0,.803),.024,3,seg=16)
    def seam(c,h,n,ax,pos,w=.0035,taper=0.):                                                  # 外殼分件線：貼在表面上的深色細環
        pr=None; o1,o2=[i for i in range(3) if i!=ax]; first=None
        for i in range(97):
            a=i*math.pi/48; e=[]
            for dw in (-w,w):
                p=(pos+dw)/h[ax]; m=(1-abs(p)**n)**(1/n); ca,sa=math.cos(a),math.sin(a); k=m*(abs(ca)**n+abs(sa)**n)**(-1/n); q=[0,0,0]; q[ax]=p; q[o1]=ca*k; q[o2]=sa*k
                t=1-taper*(.5-.5*q[2])**1.5; e.append(bm.verts.new((c[0]+q[0]*h[0]*t*1.004,c[1]+q[1]*h[1]*t*1.004,c[2]+q[2]*h[2]*1.004)))
            if pr: f=bm.faces.new((pr[0],pr[1],e[1],e[0])); f.material_index=1
            pr=e
    seam((0,0,.560),(.166,.196,.160),2.9,0,-.045); seam((0,0,.560),(.166,.196,.160),2.9,2,-.098)
    seam((0,0,.195),(.142,.140,.165),2.7,2,-.070,taper=.30); seam((0,0,.195),(.142,.140,.165),2.7,2,.118,taper=.30)
    for q in (-1,1):
        for i in range(6): a=i*math.pi/3; cyl(bm,(math.cos(a)*.040,q*.222,.555+math.sin(a)*.040),(math.cos(a)*.040,q*.2268,.555+math.sin(a)*.040),.0060,seg=12,mi=1)
    for i in range(4): box(bm,(-.1755,-.055,.150+i*.030),(-.168,.055,.162+i*.030),.002,1,4)      # 背包散熱孔
    R["body"]=obj("body",bm,[CREAM,DARK,GLASS,ORANGE,mat("ring",hexc("#58b7dc"),.4,coat=.3)],data=True)
    def vis(y,z): return head(y,z,.0053)      # 眼睛貼在面罩上
    bm=bmesh.new()
    for s in (-1,1):
        c=bm.verts.new((vis(s*.062,.557),s*.062,.557)); prev=None
        for q in range(1,7):
            ring=[]
            for i in range(32): a=i*math.pi/16; y,z=s*.062+math.cos(a)*.028*q/6,.557+math.sin(a)*.045*q/6; ring.append(bm.verts.new((vis(y,z),y,z)))
            for i in range(32): j=(i+1)%32; bm.faces.new((c,ring[i],ring[j]) if prev is None else (prev[i],ring[i],ring[j],prev[j]))
            prev=ring
    R["eyes"]=obj("eyes",bm,EYE,data=True)
    bm=bmesh.new()
    for s in (-1,1):
        for a in (-1,1):
            pr=None
            for q in range(9):
                k=q/4-1; y0,z0=s*.060+a*k*.021,.557+k*.025; w=.0052; e=[bm.verts.new((vis(y0+o*w*.76,z0-o*a*w*.64)+.0004*(a>0),y0+o*w*.76,z0-o*a*w*.64)) for o in (-1,1)]
                if pr: bm.faces.new((pr[0],pr[1],e[1],e[0]))
                pr=e
    R["xeyes"]=obj("xeyes",bm,EYE,data=True)
    bm=bmesh.new(); disc(bm,(0,0,0),.050,.074,.010,1); box(bm,(-.036,-.030,-.225),(.036,.030,-.02),.016,3,0,None)
    for q in (-1,1):
        cyl(bm,(0,q*.034,0),(0,q*.0405,0),.022,.020,20,0); cyl(bm,(0,q*.040,0),(0,q*.0425,0),.009,seg=6,mi=2); box(bm,(-.022,q*.0315-.003,-.185),(.022,q*.0315+.003,-.075),.0025,2,2)
    R["thigh"]=obj("thigh",bm,[DARK,ORANGE,CREAM],data=True)
    bm=bmesh.new(); disc(bm,(0,0,0),.040,.068,.009,1); box(bm,(-.030,-.027,-.225),(.032,.027,-.015),.014,3,0); box(bm,(.012,-.031,-.185),(.044,.031,-.055),.012,3,2); disc(bm,(0,0,-LS),.030,.062,.007,0)
    for q in (-1,1): cyl(bm,(0,q*.031,0),(0,q*.0370,0),.018,.016,20,0); cyl(bm,(0,q*.0365,0),(0,q*.039,0),.0075,seg=6,mi=2)
    box(bm,(.0425,-.020,-.150),(.0465,.020,-.140),.0015,1,0); box(bm,(.0425,-.020,-.132),(.0465,.020,-.122),.0015,1,0); cyl(bm,(.001,0,-LS+.026),(.001,0,-LS+.052),.047,.043,28,0); R["shin"]=obj("shin",bm,[DARK,ORANGE,CREAM],data=True)
    bm=bmesh.new(); box(bm,(-.072,-.056,-.050),(.152,.056,-.030),.008,2,1); 
    XS=(-.071,-.066,-.054,-.034,-.010,.018,.044,.070,.094,.098,.120,.138,.148,.151); TOP=(-.010,.012,.032,.042,.044,.040,.026,.014,.008,.0085,.003,-.008,-.020,-.027); WD=(.020,.036,.045,.047,.047,.048,.051,.054,.0555,.0560,.052,.041,.025,.010); pr=None   # 一體鞋身：沿前後放樣，前段是鞋頭片
    for x,tp,wd in zip(XS,TOP,WD):
        e=[]
        for i in range(25): a=i*math.pi/24; ca,sa=math.cos(a),math.sin(a); e.append(bm.verts.new((x,math.copysign(abs(ca)**.72,ca)*wd,-.033+(tp+.033)*sa**.72)))
        if pr:
            for i in range(24): f=bm.faces.new((pr[i],pr[i+1],e[i+1],e[i])); f.material_index=1 if x>.095 else 0
        else: bm.faces.new(e)
        pr=e
    bm.faces.new(pr).material_index=1
    for k,(x,z) in enumerate(((.040,.0285),(.058,.0205),(.076,.0135))): box(bm,(x-.0045,-.026,z-.005),(x+.0045,.026,z+.0025),.002,2,1)      # 鞋帶
    for i in range(7): box(bm,(-.058+i*.031,-.0585,-.047),(-.046+i*.031,.0585,-.040),.001,1,2)       # 鞋底紋
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:]); R["foot"]=obj("foot",bm,[RUB,GREY,DARK],data=True)
    bm=bmesh.new(); cyl(bm,(0,0,0),(.012,0,-.135),.021,mi=0); ball(bm,(.012,0,-.135),.027,1,seg=16); cyl(bm,(.022,0,-.155),(.058,0,-.238),.030,.040,mi=2); cyl(bm,(.030,0,-.176),(.034,0,-.186),.0345,seg=24,mi=1); ball(bm,(.062,0,-.248),.029,0,(1,.9,1),20)
    for y,x in ((-.017,.012),(.017,.012),(0,-.022)):                                         # 三指夾爪：掌＋兩節手指
        p0=Vector((.062+x,y,-.262)); p1=p0+Vector((.012 if x>0 else -.012,y*.5,-.026)); p2=p1+Vector((-.004 if x>0 else .012,0,-.022)); cyl(bm,p0,p1,.0115,.0105,12,0); ball(bm,p1,.0115,1,seg=12); cyl(bm,p1,p2,.0105,.0085,12,0); ball(bm,p2,.0088,0,seg=12)
    R["arm"]=obj("arm",bm,[DARK,ORANGE,CREAM],data=True)
    return R
RP=parts()
def ry(a): return Matrix.Rotation(-a,4,"Y")    # 模擬的角度（x→z 為正）
def robot(n):
    def mk(k,nm): o=bpy.data.objects.new(f"{n}_{nm}",RP[k]); sc.collection.objects.link(o); return o
    return dict(body=mk("body","body"),eyes=mk("eyes","eyes"),xeyes=mk("xeyes","xeyes"),leg=[[mk(k,f"{k}{s}") for k in ("thigh","shin","foot")] for s in (0,1)],arm=[mk("arm",f"arm{s}") for s in (0,1)])
ALL=lambda r:[r["body"],r["eyes"],r["xeyes"],*r["leg"][0],*r["leg"][1],*r["arm"]]
def show(r,on):
    for o in ALL(r): o.hide_render=o.hide_viewport=not on
def samp(rec,t):
    f=min(max(t*50,0),len(rec)-1.001); i=int(f); u=f-i; return rec[i]*(1-u)+rec[i+1]*u
_BX=np.array([v.co.x for v in RP["body"].vertices]); _BZ=np.array([v.co.z for v in RP["body"].vertices])
def place(r,rec,t,x0,y0,blink=0.,dz=0.):
    q=samp(rec,t).copy(); q[1]+=dz+max(0.,.003-q[1]-float((_BX*math.sin(q[2])+_BZ*math.cos(q[2])).min())); q0=samp(rec,max(0,t-.05)); fallen=bool(q[11]>.9)
    H=Matrix.Translation((x0+q[0],y0,q[1])); B=H@ry(q[2]); r["body"].matrix_world=B
    bl=.08 if blink else 1.
    r["eyes"].matrix_world=B@Matrix.Translation((0,0,.56))@Matrix.Diagonal((1,1,bl,1))@Matrix.Translation((0,0,-.56)); r["eyes"].hide_render=fallen; r["xeyes"].hide_render=not fallen; r["xeyes"].matrix_world=B
    for s in (0,1):                            # 0＝左腿（遠側 +y），1＝右腿（近側 −y）
        y=.082*(1 if s==0 else -1); k=3+3*s; a=Matrix.Translation((x0+q[0],y0+y,q[1]))@ry(q[k]); r["leg"][s][0].matrix_world=a
        kx=q[0]+math.sin(q[k])*LT; kz=q[1]-math.cos(q[k])*LT; r["leg"][s][1].matrix_world=Matrix.Translation((x0+kx,y0+y,kz))@ry(q[k+1])
        ax=kx+math.sin(q[k+1])*LS; az=kz-math.cos(q[k+1])*LS; r["leg"][s][2].matrix_world=Matrix.Translation((x0+ax,y0+y,az))@ry(q[k+2])
        sw=.62*(q[6-3*s]-q[2])-.12               # 手臂跟對側的腿一起擺（裝飾）
        w=(q[2]-q0[2])/.05; pan=s01((abs(q[2])-.30)/.55); fl=math.sin(t*24+s*2.4)*.35*pan*(1 if abs(w)>.5 else 0)
        ang=lerp(sw,2.95 if q[2]<0 else -2.6,pan)+fl
        SH=B@Matrix.Translation((0,(.178)*(1 if s==0 else -1),.29)); down=s01((abs(q[2])-1.0)/.32)
        if down>0:                               # 躺下以後手掌貼地：手掌高度＝z0＋C·cos＋S·sin，直接解角度
            hp=Matrix.Rotation(lerp(.12,.86,pan)*(1 if s==0 else -1),4,"X")@Vector((.062,0,-.268)); z_=[(SH@ry(a_)@hp).z for a_ in (0,math.pi/2,math.pi)]; z0=(z_[0]+z_[2])/2; C_=(z_[0]-z_[2])/2; S_=z_[1]-z0; am=math.hypot(C_,S_)
            w_=math.acos(max(-1,min(1,(.040-z0)/max(am,1e-6)))); c0=math.atan2(S_,C_); best=min((c0+g_*w_+2*math.pi*n_ for g_ in (-1,1) for n_ in (-1,0,1)),key=lambda v_:abs(v_-ang)); ang=lerp(ang,best,down)
        r["arm"][s].matrix_world=SH@ry(ang)@Matrix.Rotation(lerp(.12,.86,pan)*(1 if s==0 else -1),4,"X")
    return q
# ---------------------------------------------------------------- 場地：室內跑道
X0,X1=-14,40
bm=bmesh.new(); box(bm,(X0,-9,-.10),(X1,5.6,-.012)); obj("floor",bm,FLOOR,smooth=False)
bm=bmesh.new(); box(bm,(X0,-4.4,-.05),(X1,4.4,0)); obj("track",bm,TRACK,smooth=False)
bm=bmesh.new()
for y in [-4.3,4.3]+[k*.8+.4 for k in range(-5,5)]: box(bm,(X0,y-.02,-.004),(X1,y+.02,.0022))
obj("lanes",bm,LINE,smooth=False)
bm=bmesh.new()
for x in range(X0,X1): box(bm,(x-.016,-1.16,-.004),(x+.016,-.44,.0030))
obj("ticks",bm,LINE,smooth=False)
def text(s,size,loc,rot,m):
    c=bpy.data.curves.new("t","FONT"); c.body=s; c.size=size; c.extrude=.0006; c.align_x="CENTER"; c.align_y="CENTER"; c.offset=.008; c.materials.append(m); o=bpy.data.objects.new("t_"+s,c); sc.collection.objects.link(o); o.location=loc; o.rotation_euler=rot; return o
for x in range(-2,X1): text(f"{x} m" if x else "START",.20 if x else .15,(x+(.26 if x else .32),-.98,.0036),(0,0,0),LINE)
bm=bmesh.new(); box(bm,(X0,5.6,0),(X1,5.8,.9),mi=1); box(bm,(X0,5.585,.88),(X1,5.62,.95),mi=2); box(bm,(X0,5.62,.9),(X1,5.8,1.25),mi=0); box(bm,(X0,5.57,4.6),(X1,5.62,4.75),mi=3); box(bm,(X0,5.6,4.2),(X1,5.8,6),mi=0)
for k in range(int((X1-X0)/3)+1):
    x=X0+k*3; box(bm,(x-.28,5.5,0),(x+.28,5.8,6),.02,2,0)
    box(bm,(x+1.47,5.66,1.25),(x+1.53,5.72,4.2),mi=2)
for z in (1.25,2.7,4.17): box(bm,(X0,5.66,z),(X1,5.72,z+.05),mi=2)
obj("wall",bm,[WALL,WAIN,FRAME,ORANGE],smooth=False)
bm=bmesh.new(); box(bm,(X0,5.9,1.0),(X1,5.95,4.4)); sk=obj("sky",bm,SKY,smooth=False); sk.visible_shadow=False
def wall2(n,flip):
    bm=bmesh.new(); L=18.
    box(bm,(-L,0,0),(L,.2,.9),mi=1); box(bm,(-L,-.03,.88),(L,.02,.97),mi=3); box(bm,(-L,.02,.97),(L,.2,1.25),mi=0); box(bm,(-L,0,4.2),(L,.2,6),mi=0); box(bm,(-L,-.03,4.6),(L,.02,4.75),mi=3)
    for k in range(13): x=-L+k*3; box(bm,(x-.28,-.1,0),(x+.28,.2,6),.02,2,0); box(bm,(x+1.47,.06,1.25),(x+1.53,.12,4.2),mi=2)
    for z in (1.25,2.7,4.17): box(bm,(-L,.06,z),(L,.12,z+.05),mi=2)
    box(bm,(-L,.3,1.0),(L,.35,4.4),mi=4); o=obj(n,bm,[WALL,WAIN,FRAME,ORANGE,SKY],smooth=False); o.visible_shadow=False; return o
o=wall2("wall_back",0); o.location=(X0,0,0); o.rotation_euler=(0,0,math.pi/2)
o=wall2("wall_near",0); o.location=(X0+17,-9,0); o.rotation_euler=(0,0,math.pi)
bm=bmesh.new(); box(bm,(X0,-9,5.9),(X1,5.8,6.0),mi=0)
for k in range(10): box(bm,(X0+k*4,-9,5.6),(X0+k*4+.25,5.8,5.9),mi=1); box(bm,(X0+k*4+1.6,-5,5.80),(X0+k*4+2.0,3,5.86),mi=2)
o=obj("ceiling",bm,[WALL,FRAME,mat("lamp",(1,.95,.86),.5,emit=6.)],smooth=False); o.visible_shadow=False
rr=random.Random(11)
for k in range(int((X1-X0)/3)):                 # 牆邊的東西：體操墊、層架紙箱、盆栽、藥球架
    x=X0+k*3+1.5; kind=k%4; bm=bmesh.new()
    if kind==0:
        for i in range(4): j=rr.uniform(-.05,.05); box(bm,(x-.8+j,4.75,i*.13+.002),(x+.8+j,5.45,i*.13+.128),.03,3,mi=(i+k//4)%4)
        obj("mats",bm,MATS)
    elif kind==1:
        for sx in (-.6,.6):
            for y in (4.95,5.4): box(bm,(x+sx-.02,y-.02,0),(x+sx+.02,y+.02,1.7),mi=0)
        for z in (.15,.7,1.25,1.68): box(bm,(x-.63,4.92,z),(x+.63,5.43,z+.03),mi=0)
        for z in (.18,.73,1.28):
            xx=x-.55
            while xx<x+.35: wd=rr.uniform(.22,.36); box(bm,(xx,5.0,z),(xx+wd,5.36,z+rr.uniform(.2,.36)),.01,1,mi=rr.choice((1,1,2,3))); xx+=wd+.04
        obj("shelf",bm,[FRAME,CARD,MATS[1],MATS[2]])
    elif kind==2:
        cyl(bm,(x,5.1,0),(x,5.1,.34),.17,.22,mi=1)
        for i in range(16): a=i*2.4; d=Vector((math.cos(a)*.42,math.sin(a)*.3,.55+.45*rr.random())); ball(bm,Vector((x,5.1,.42))+d*.62,.16,0,(1,.8,1.2),10)
        obj("plant",bm,[LEAF,WALL])
    else:
        for z in (.25,.68,1.1): box(bm,(x-.7,4.95,z),(x+.7,5.3,z+.03),.005,1,0)
        for sx in (-.7,.7): box(bm,(x+sx-.025,4.95,0),(x+sx+.025,5.3,1.25),.005,1,0)
        for z in (.28,.71,1.13):
            for i in range(4): ball(bm,(x-.5+i*.33,5.12,z+.135),.135,1+(i+int(z*3))%4,seg=20)
        obj("rack",bm,[FRAME,*MATS])
# ---------------------------------------------------------------- 球
def soccer():
    bm=bmesh.new(); bmesh.ops.create_icosphere(bm,subdivisions=5,radius=.11)
    g=(1+5**.5)/2; V=[Vector(v).normalized() for a in (-1,1) for b in (-g,g) for v in ((0,a,b),(a,b,0),(b,0,a))]
    import itertools; near=lambda a,b:a.dot(b)>.44                                                   # 截角二十面體：12 個五邊形、20 個六邊形，沿真的邊切開
    H=[(a+b+c).normalized() for a,b,c in itertools.combinations(V,3) if near(a,b) and near(b,c) and near(a,c)]
    done=[]
    for v in V:
        for h in sorted(H,key=lambda h:-h.dot(v))[:5]:
            n=(v/2.32744-h/2.26728).normalized()
            if any(abs(n.dot(m))>.99999 for m in done): continue
            done.append(n); bmesh.ops.bisect_plane(bm,geom=bm.verts[:]+bm.edges[:]+bm.faces[:],dist=1e-6,plane_co=(0,0,0),plane_no=n)
    def blk(c): return max(c.dot(v) for v in V)/2.32744>max(c.dot(h) for h in H)/2.26728
    for f in bm.faces: f.material_index=1 if blk(f.calc_center_median().normalized()) else 0
    return obj("soccer",bm,[mat("sw",(.86,.86,.84),.45,coat=.2),mat("sb",(.02,.02,.025),.45,coat=.2)],data=True)
SM=soccer(); SB=[]
for i in range(3): o=bpy.data.objects.new(f"soccer{i}",SM); sc.collection.objects.link(o); SB.append(o)
bm=bmesh.new(); ball(bm,(0,0,0),.17,0,seg=40); 
for a in ("x","z"): bmesh.ops.create_cone(bm,cap_ends=False,segments=48,radius1=.1715,radius2=.1715,depth=.014,matrix=Matrix.Rotation(math.pi/2,4,"Y") if a=="x" else Matrix())
text_m=mat("medb",hexc("#b3261e"),.62,noise=(90,.85,1.1),bump=.3); BIG=obj("medball",bm,[text_m]); BIG.rotation_mode="XYZ"
g=INFO["g"]; G=D["g"]
_BV=np.array([v.co[:] for v in RP["body"].vertices])
def touch(r,zh):                               # 球心在身體座標高 zh 時，最近可以靠到多前面（球面剛好碰到外殼）
    d2=_BV[:,1]**2+(_BV[:,2]-zh)**2; k=d2<r*r; return float((_BV[k,0]+np.sqrt(r*r-d2[k])).max())
TOUCH={r:touch(r,z) for r,z in ((.11,.30),(.17,.30))}
def ballpos(t,th,r,vin,vout,zh):
    """撞擊前後都是拋物線：撞擊點＝機器人前緣。th 撞擊時刻。"""
    q=samp(G,th); lean=q[2]; cx=TOUCH[r]; hx=q[0]-math.sin(lean)*zh+math.cos(lean)*cx; hz=q[1]+math.cos(lean)*zh+math.sin(lean)*cx
    d=t-th
    if d<0: vz=.9; return hx-vin*d, hz+vz*d-4.905*d*d+0*d if d>-1.2 else hz
    x=hx+vout*d; vz=.8; z=hz+vz*d-4.905*d*d; tt=d; z0=hz; 
    for _ in range(6):                         # 落地彈跳
        tl=(vz+math.sqrt(vz*vz+2*9.81*max(0,z0-r)))/9.81
        if tt<tl: z=z0+vz*tt-4.905*tt*tt; break
        tt-=tl; vz=.55*(9.81*tl-vz); z0=r; z=r
        if vz<.3: break
    return x,max(r,z)
# ---------------------------------------------------------------- 燈
def light(kind,n,e,rot=None,loc=(0,0,0),size=1,col=(1,1,1),shadow=True):
    l=bpy.data.lights.new(n,kind); l.energy=e; l.color=col; l.use_shadow=shadow
    if kind=="AREA": l.size=size
    if kind=="SUN":
        l.angle=math.radians(1.6)
        for k,v in (("use_shadow_jitter",True),("shadow_maximum_resolution",.002)):
            try: setattr(l,k,v)
            except Exception: pass
    o=bpy.data.objects.new(n,l); sc.collection.objects.link(o); o.location=loc
    if rot is not None: o.rotation_euler=Vector(rot).to_track_quat("-Z","Y").to_euler()
    return o
light("SUN","key",P.get("key",5.6),(-.62,.60,-.72),col=(1,.86,.66)); light("SUN","rim",P.get("rim",.6),(.25,-.75,-.55),col=(.80,.90,1),shadow=False); light("SUN","back",P.get("back",6.5),(-.80,-.62,-.30),col=(1,.80,.58),shadow=False)
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; bg=next(n for n in w.node_tree.nodes if n.type=="BACKGROUND"); bg.inputs[0].default_value=(.80,.88,1,1); bg.inputs[1].default_value=P.get("amb",.30)
# ---------------------------------------------------------------- 時間表（影片秒）
SHOTS=[("a",0.,2.7),("b",2.7,5.5),("c",5.5,8.0),("d",8.0,10.9),("e",10.9,13.4),("f",13.4,16.4),("g",16.4,22.0),("h",22.0,22.5)]
END=22.5
HERO=robot("hero"); NC=54; CROWD=[robot(f"c{i:02d}") for i in range(NC)]
YS=[-2.4+.8*k for k in range(6)]; SLOT=[(-(c)*1.15+(.0 if r%2 else .55),YS[r]) for c in range(9) for r in range(6)]
def order(rec,t):
    idx=sorted(range(NC),key=lambda i:-(samp(rec[i],t)[0]-(99 if samp(rec[i],t)[11]>.4 else 0))); out=[None]*NC
    for j,i in enumerate(idx): out[j]=i                        # 第 j 快的給第 j//6 排
    return out
OB=order(D["b"],.2); OF=order(D["f"],4.5)
SLOT=[(-(j//6)*1.2+(.35 if (j%6)%2 else 0),YS[j%6]) for j in range(NC)]
def spread(rec,O,t0,t1,k):
    def ext(i,t): q=samp(rec[i],t); h=q[0]-math.sin(q[2])*.72; kx=[q[0]+math.sin(q[a])*LT+math.sin(q[a+1])*LS for a in (3,6)]; hd=.17*abs(math.cos(q[2]))+.12*abs(math.sin(q[2])); return min(q[0]-.17,h-hd,kx[0]-.08,kx[1]-.08),max(q[0]+.15,h+hd,kx[0]+.16,kx[1]+.16)
    T=np.arange(t0,t1+.01,.1); out=[]
    for j in range(NC):
        x=SLOT[j][0]*k; e=[ext(O[j],t) for t in T]
        if j>=6: ahead=out[j-6][1]; x=min(x,min(a[0]-b[1] for a,b in zip(ahead,e))-.16)
        out.append((x,[(a+x,b+x) for a,b in e]))
    return [o[0] for o in out]
XB=spread(D["b"],OB,.25,3.05,1.2); XF=spread(D["f"],OF,.9,3.9,1.)
print("排距",[round(XB[j]-XB[j-6],2) for j in range(6,NC,6)],[round(XF[j]-XF[j-6],2) for j in range(6,NC,6)],"貼球",TOUCH)
cam=bpy.data.objects.new("cam",bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera=cam; cam.data.clip_start=.1
def look(p,g,lens,f=None,fs=4.5):
    cam.location=p; cam.rotation_euler=(Vector(g)-Vector(p)).to_track_quat("-Z","Y").to_euler(); cam.data.lens=lens
    cam.data.dof.use_dof=True; cam.data.dof.focus_distance=f or (Vector(g)-Vector(p)).length; cam.data.dof.aperture_fstop=fs
def hipx(rec,t,wd=.5): return float(np.mean([samp(rec,max(0,t+d))[0] for d in np.linspace(-wd,wd,9)]))
BIGT=g["big_t"]; ST=g["soccer_t"]
def gtime(u):                                  # 砸球段：正常速度 → 藥球撞上前後 4 倍慢動作 → 正常
    a=ST[0]-.75; n1=BIGT-.12-a
    if u<n1: return a+u
    u-=n1; sl=1.5
    if u<sl: return BIGT-.12+u*.25
    return BIGT-.12+sl*.25+(u-sl)
def shot(T):
    n,a,b=next(s for s in SHOTS if T<s[2] or s is SHOTS[-1]); u=T-a; k=u/(b-a); solo=n not in "bf"
    show(HERO,solo); [show(r,not solo) for r in CROWD]
    for o in SB+[BIG]: o.hide_render=True
    if n=="a":
        t=.10+u; place(HERO,D["a"],t,0,0); e=s01((u-.22)/.80)
        look((lerp(1.95,2.3,e),lerp(-2.35,-3.05,e),lerp(.85,.95,e)),(lerp(.05,.90,e),0,lerp(.725,.42,e)),lerp(48,46,e),fs=2.0)
    elif n in "bf":
        t=(.25+u) if n=="b" else .9+u; O=OB if n=="b" else OF
        for j,r in enumerate(CROWD): place(r,D[n][O[j]],t,(XB if n=='b' else XF)[j],SLOT[j][1])
        if n=="b": look((lerp(6.9,6.4,k),-.62,lerp(3.0,2.8,k)),(-2.3,-.42,.10),46,fs=5.6)
        else: c=hipx(D["f"][OF[6]],t,.6); look((c+lerp(4.3,3.9,k),-.95,lerp(1.25,1.05,k)),(c-1.2,-.42,.66),42,fs=5.6)
    elif n=="c": t=1.2+u; place(HERO,D["c"],t,3,0,blink=1.1<u<1.2); c=3+hipx(D["c"],t); e=s01((u-.55)/.50); look((c+lerp(.85,1.75,e),lerp(-1.25,-2.25,e),lerp(.17,.60,e)),(c+lerp(.07,.02,e),0,lerp(.15,.73,e)),lerp(50,49,e),fs=2.6)
    elif n=="d": t=2.+u; place(HERO,D["d"],t,2,0); c=2+hipx(D["d"],t); look((c+lerp(.55,.15,k),-2.85,.36),(c+.10,0,.725),50,fs=2.6)
    elif n=="e": t=2.+u; place(HERO,D["e"],t,2,0,blink=1.3<u<1.42); c=2+hipx(D["e"],t); look((c+lerp(2.7,2.2,k),lerp(-1.6,-2.2,k),lerp(.40,.60,k)),(c+.02,0,.67),52,fs=2.2)
    elif n=="h":                                # 重新放回起點＝下一次嘗試，最後一格＝第 1 格
        t=.10; place(HERO,D["a"],t,0,0,dz=.32*max(0.,1-(u/.25)**2)); look((1.95,-2.35,.85),(.05,0,.725),48,fs=2.2)
    else:
        t=gtime(u); q=place(HERO,G,t,0,0); c=hipx(G,min(t,BIGT+.1),.45); e=s01((t-BIGT-.10)/.75); g2=samp(G,99)[0]-.28
        look((lerp(c+1.75,g2+.50,e),lerp(-3.1,-2.75,e),lerp(.72,1.95,e)),(lerp(c+.26,g2+.24,e),0,lerp(.70,.22,e)),lerp(50,41,e),fs=2.6)
        for i,o in enumerate(SB):
            d=t-ST[i]
            if -.75<d<2.2: x,zz=ballpos(t,ST[i],.11,9.5,3.0,.30); o.location=(x,-.25*max(0,d)*(i-1),zz); o.rotation_euler=(0,-d*18,0); o.hide_render=False
        d=t-BIGT
        if d>-.6: x,zz=ballpos(t,BIGT,.17,5.,.35,.30); BIG.location=(x,0,zz); BIG.rotation_euler=(0,-d*3,0); BIG.hide_render=False
    return n,round(t,3)
r=sc.render
for eng in ("BLENDER_EEVEE","BLENDER_EEVEE_NEXT"):
    try: r.engine=eng; break
    except TypeError: pass
for k,v in (("taa_render_samples",P.get("samples",16)),("use_raytracing",True),("use_shadows",True)):
    try: setattr(sc.eevee,k,v)
    except Exception as ex: print("eevee",k,ex)
r.resolution_x,r.resolution_y,r.resolution_percentage=1080,1920,P.get("pct",100)
sc.view_settings.view_transform="AgX"; sc.view_settings.look="AgX - Punchy"; sc.view_settings.exposure=P.get("exposure",.42)
r.image_settings.file_format="PNG"; r.image_settings.compression=30; r.use_motion_blur=False
try:                                            # 眼睛微光＋飽和一點
    ng=bpy.data.node_groups.new("Comp","CompositorNodeTree"); sc.compositing_node_group=ng; ng.interface.new_socket("Image",in_out="OUTPUT",socket_type="NodeSocketColor")
    rl=ng.nodes.new("CompositorNodeRLayers"); hs=ng.nodes.new("CompositorNodeHueSat"); gl=ng.nodes.new("CompositorNodeGlare"); go_=ng.nodes.new("NodeGroupOutput"); hs.inputs["Saturation"].default_value=P.get("sat",1.03)
    for k_,v_ in (("Type","Bloom"),("Threshold",1.6),("Strength",.22),("Size",.45)): gl.inputs[k_].default_value=v_
    ng.links.new(rl.outputs["Image"],hs.inputs["Image"]); ng.links.new(hs.outputs[0],gl.inputs["Image"]); ng.links.new(gl.outputs["Image"],go_.inputs[0]); r.use_compositing=True
except Exception as ex: print("COMP 失敗",ex)
def goto(fr): return shot((float(fr)-1)/FPS)
bpy.app.driver_namespace["goto"]=goto; sc.frame_start,sc.frame_end=1,OUT_END
if P.get("anim"):
    sys.path.insert(0,HERE); import _smooth
    F0,F1=P.get("frames",[1,OUT_END])
    for i,t in _smooth.out_times(F0,F1,FPS,P.get("out_fps",FPS)):
        p=os.path.join(OUT,f"f{i:04d}.png")
        if os.path.exists(p): continue
        goto(t); r.filepath=p; bpy.ops.render.render(write_still=True)
else:
    for fr in P.get("preview_frames",[1]):
        sc.frame_set(int(fr)); t0=time.time(); q=goto(fr); r.filepath=os.path.join(OUT,f"prev_{int(fr):04d}.png"); bpy.ops.render.render(write_still=True); print("RENDER",fr,q,round(time.time()-t0,2),flush=True)
print("DONE")
