"""AI 從零學上樓梯（「AI 學會一件事」系列第 3 集）：姿勢全部讀 data_ai_stairs.npz（ai_stairs_sim.py 真的訓練出來的），這裡只負責外觀、鏡頭、渲染。
主角、材質、網格工具抄自 world_ai_walk.py（同一台機器人）；手臂、眼睛、天線是裝飾（模擬裡沒有手臂，也不會往側邊倒）。
由 render_scene.py 呼叫；goto(fr) 是 24 格制的格數，fr=1 是影片 0 秒。"""
import bpy, bmesh, math, random, json, sys, os, time
import numpy as np
from mathutils import Vector, Matrix
argv=sys.argv[sys.argv.index("--")+1:]; P=json.load(open(argv[0])); OUT=argv[1]; os.makedirs(OUT,exist_ok=True)
HERE=os.path.dirname(os.path.abspath(__file__)); D=np.load(os.path.join(HERE,"data_ai_stairs.npz")); INFO=json.loads(str(D["info"])); D={k:D[k].astype(float) for k in D.files if k!="info"}; json.dump(INFO,open(os.path.join(OUT,"stats.json"),"w"),indent=1)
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
# ---------------------------------------------------------------- 地形（和 ai_stairs_sim.py 的 hgt 同一條公式）
TER=INFO["ter"]; XS,RISE,RUN,NS,TOP=TER[0],TER[1],TER[2],int(TER[3]),TER[4]; XE=XS+(NS-1)*RUN+TOP; NC=INFO["nc"]; LANE=.55
def hgt(x):
    if x<XS: return 0.
    if x<XE: return RISE*min(NS,int((x-XS)/RUN)+1)
    return RISE*max(0,NS-1-int((x-XE)/RUN))
_BX=np.array([v.co.x for v in RP["body"].vertices]); _BZ=np.array([v.co.z for v in RP["body"].vertices])
def place(r,rec,t,y0,blink=0.,dz=0.):
    q=samp(rec,t).copy(); q[1]+=dz; q0=samp(rec,max(0,t-.05)); fallen=bool(q[11]>.9)
    bx=q[0]+_BX*math.cos(q[2])-_BZ*math.sin(q[2]); bz=q[1]+_BX*math.sin(q[2])+_BZ*math.cos(q[2]); i=int(np.argmin(bz)); q[1]+=max(0.,.003+hgt(float(bx[i]))-float(bz[i])) if fallen else 0.   # 外殼比碰撞點大：躺下後最低點不埋進踏面
    if fallen:                                 # 腿和腳的外殼也一樣：膝、踝加外殼半徑，鞋底四角直接比；最多墊高 5 公分（緊貼立面的點不算，免得整台跳一階）
        pen=0.
        for s in (0,1):
            k=3+3*s; kx=q[0]+math.sin(q[k])*LT; kz=q[1]-math.cos(q[k])*LT; ax=kx+math.sin(q[k+1])*LS; az=kz-math.cos(q[k+1])*LS; c_,s_=math.cos(q[k+2]),math.sin(q[k+2])
            for px,pz,rad in ((kx,kz,.052),((kx+ax)/2,(kz+az)/2,.036),(ax,az,.034),(ax-.072*c_+.05*s_,az-.072*s_-.05*c_,0.),(ax+.152*c_+.05*s_,az+.152*s_-.05*c_,0.),(ax+.05*c_-.044*s_,az+.05*s_+.044*c_,0.)):
                g_=min(hgt(px-.03),hgt(px+.03)); pen=max(pen,g_+rad-pz)
        q[1]+=min(.05,pen)
    B=Matrix.Translation((q[0],y0,q[1]))@ry(q[2]); r["body"].matrix_world=B
    bl=.08 if blink else 1.
    r["eyes"].matrix_world=B@Matrix.Translation((0,0,.56))@Matrix.Diagonal((1,1,bl,1))@Matrix.Translation((0,0,-.56)); r["eyes"].hide_render=fallen; r["xeyes"].hide_render=not fallen; r["xeyes"].matrix_world=B
    for s in (0,1):                            # 0＝左腿（遠側 +y），1＝右腿（近側 −y）
        y=.082*(1 if s==0 else -1); k=3+3*s; r["leg"][s][0].matrix_world=Matrix.Translation((q[0],y0+y,q[1]))@ry(q[k])
        kx=q[0]+math.sin(q[k])*LT; kz=q[1]-math.cos(q[k])*LT; r["leg"][s][1].matrix_world=Matrix.Translation((kx,y0+y,kz))@ry(q[k+1])
        ax=kx+math.sin(q[k+1])*LS; az=kz-math.cos(q[k+1])*LS; r["leg"][s][2].matrix_world=Matrix.Translation((ax,y0+y,az))@ry(q[k+2])
        sw=.62*(q[6-3*s]-q[2])-.12               # 手臂跟對側的腿一起擺（裝飾）
        w=(q[2]-q0[2])/.05; pan=s01((abs(q[2])-.30)/.55); fl=math.sin(t*24+s*2.4)*.35*pan*(1 if abs(w)>.5 else 0)
        ang=lerp(sw,2.95 if q[2]<0 else 2.45-q[2]+.25*(1 if s==0 else -1),pan)+fl
        SH=B@Matrix.Translation((0,(.178)*(1 if s==0 else -1),.29)); down=s01((abs(q[2])-1.0)/.32)
        if down>0 and q[2]<0:                    # 趴下以後手掌貼著它底下那一階：手掌高度＝z0＋C·cos＋S·sin，直接解角度
            hp=Matrix.Rotation(lerp(.12,.86,pan)*(1 if s==0 else -1),4,"X")@Vector((.062,0,-.268)); P_=[(SH@ry(a_)@hp) for a_ in (0,math.pi/2,math.pi)]; z_=[p.z for p in P_]; z0=(z_[0]+z_[2])/2; C_=(z_[0]-z_[2])/2; S_=z_[1]-z0; am=math.hypot(C_,S_)
            best=ang
            for _ in range(3):
                g_=hgt((SH@ry(best)@hp).x); w_=math.acos(max(-1,min(1,(g_+.040-z0)/max(am,1e-6)))); c0=math.atan2(S_,C_); best=min((c0+sg*w_+2*math.pi*n_ for sg in (-1,1) for n_ in (-1,0,1)),key=lambda v_:abs(v_-ang))
            ang=lerp(ang,best,down)
        r["arm"][s].matrix_world=SH@ry(ang)@Matrix.Rotation(lerp(.12,.86,pan)*(1 if s==0 else -1),4,"X")
    return q
# ---------------------------------------------------------------- 場地：倉庫改的訓練館，一座 12 公尺寬的木看台階梯
X0,X1=-16.,20.; Y0,Y1=-9.,14.; YA,YB=-.80,(NC-1)*LANE+.80
def worn(n,c,rough,dirt,scale,amt,bump=0.,stretch=(1,1,1),fine=140,coat=0.):       # 有使用痕跡的表面：大塊髒污＋細紋（抄自 world_ai_get_up.py）
    m=bpy.data.materials.new(n); m.use_nodes=True; N,L=m.node_tree.nodes,m.node_tree.links; b=next(x for x in N if x.type=="BSDF_PRINCIPLED")
    tc=N.new("ShaderNodeTexCoord"); mp=N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value=stretch; L.new(tc.outputs["Object"],mp.inputs["Vector"])
    a=N.new("ShaderNodeTexNoise"); a.inputs["Scale"].default_value=scale; a.inputs["Detail"].default_value=7; a.inputs["Roughness"].default_value=.68; L.new(mp.outputs["Vector"],a.inputs["Vector"])
    r=N.new("ShaderNodeMapRange"); r.inputs["From Min"].default_value=.50; r.inputs["From Max"].default_value=.72; r.inputs["To Max"].default_value=amt; L.new(a.outputs["Fac"],r.inputs["Value"])
    f=N.new("ShaderNodeTexNoise"); f.inputs["Scale"].default_value=fine; f.inputs["Detail"].default_value=2; L.new(tc.outputs["Object"],f.inputs["Vector"])
    x=N.new("ShaderNodeMix"); x.data_type="RGBA"; S=[s for s in x.inputs if s.type=="RGBA"]; S[0].default_value=(*c,1); S[1].default_value=(*dirt,1); L.new(r.outputs["Result"],next(s for s in x.inputs if s.name=="Factor" and s.type=="VALUE")); L.new(next(s for s in x.outputs if s.type=="RGBA"),b.inputs["Base Color"])
    rr_=N.new("ShaderNodeMapRange"); rr_.inputs["To Min"].default_value=rough-.10; rr_.inputs["To Max"].default_value=min(1,rough+.12); L.new(a.outputs["Fac"],rr_.inputs["Value"]); L.new(rr_.outputs["Result"],b.inputs["Roughness"])
    if bump: bp=N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value=bump; bp.inputs["Distance"].default_value=.002; L.new(f.outputs["Fac"],bp.inputs["Height"]); L.new(bp.outputs["Normal"],b.inputs["Normal"])
    b.inputs["Coat Weight"].default_value=coat; b.inputs["Coat Roughness"].default_value=.15; M[n]=m; return m
CONC=worn("conc",hexc("#8f9499"),.62,hexc("#5f656b"),.55,.75,.25,fine=60,coat=.12); PLY=worn("ply",hexc("#d2a56c"),.52,hexc("#9a6f3e"),1.8,.65,.12,(1,.12,1),fine=90,coat=.18); PLYR=worn("plyr",hexc("#b98850"),.6,hexc("#8a5f34"),2.2,.6,.1,(.15,1,1))
GRIP=worn("grip",hexc("#1d2024"),.88,hexc("#4a4d52"),6,.5,.5,fine=420); YEL=worn("yel",hexc("#f2b417"),.55,hexc("#a57a10"),5,.45); STRG=worn("stringer",hexc("#24405c"),.45,hexc("#16283a"),3,.6,.1,coat=.3)
WHITE=worn("paint",hexc("#e9e7e0"),.6,hexc("#9d9b94"),4,.55); TEAL=worn("teal",hexc("#2f6f78"),.55,hexc("#1d484f"),1.2,.6,.1); PLAS=worn("plas",hexc("#e6e1d6"),.88,hexc("#c9c2b2"),.9,.6,.15); STEELF=mat("steelf",hexc("#30353c"),.45,.6)
WIN=mat("win",hexc("#e3f0ff"),.9,emit=1.15); CONE=mat("cone",hexc("#f0691c"),.5,coat=.2); BOLT=mat("bolt",hexc("#9aa0a6"),.3,.9)
_sc=worn("cream_w",hexc("#efe8da"),.36,hexc("#a79c88"),9,.42,.0,(1,1,2.2),coat=.4)
for me_ in RP.values():
    for i_,m_ in enumerate(me_.materials):
        if m_==CREAM: me_.materials[i_]=_sc
def text(s,size,loc,rot,m,ext=.0006):
    c=bpy.data.curves.new("t","FONT"); c.body=s; c.size=size; c.extrude=ext; c.align_x="CENTER"; c.align_y="CENTER"; c.materials.append(m); o=bpy.data.objects.new("t_"+s,c); sc.collection.objects.link(o); o.location=loc; o.rotation_euler=rot; return o
bm=bmesh.new(); box(bm,(X0,Y0,-.20),(X1,Y1,0.)); obj("floor",bm,CONC,smooth=False)
bm=bmesh.new()
for i in range(NC+1): y=(i-.5)*LANE; box(bm,(-9.,y-.018,-.004),(XS-.01,y+.018,.0022))
box(bm,(-.26,YA+.5,-.004),(-.20,YB-.5,.0024)); obj("lanes",bm,WHITE,smooth=False)
text("START",.13,(-.55,-.42,.0030),(0,0,math.pi/2),WHITE)
ST=bmesh.new(); NO=bmesh.new(); YL=bmesh.new(); SD=bmesh.new(); BT=bmesh.new(); NUM=[]; LED=[]; LEDOFF=mat("led_off",hexc("#10202c"),.35); NUMON=mat("num_on",hexc("#2cff6a"),.4,emit=4.)      # 上樓這一側的號碼：改計分後踩到哪一階，那一階的號碼就亮綠燈
for k in range(1,NS+1):
    xa=XS+(k-1)*RUN; xb=XE+(NS-k)*RUN; z0,z1=(k-1)*RISE,k*RISE
    box(ST,(xa,YA,z0+(.0 if k==1 else .001)),(xb,YB,z1),.004,2)
    for e,sg in ((xa,1),(xb,-1)):                                         # 每階前緣：黑色止滑條＋黃線
        a,b=sorted((e,e+sg*.040)); box(NO,(a-.0015*(sg>0),YA-.002,z1-.014),(b+.0015*(sg<0),YB+.002,z1+.0016),.0012,1)
        a,b=sorted((e+sg*.046,e+sg*.058)); box(YL,(a,YA,z1-.002),(b,YB,z1+.0009))
    box(SD,(xa-.012,YA-.022,z0),(xb+.012,YA,z1-.016),.003,1)               # 近側鋼側板，一階一片
    for e in (xa+.05,xb-.05): cyl(BT,(e,YA-.022,z0+.042),(e,YA-.030,z0+.042),.011,seg=6)
    for e,nm in ((xa+RUN/2,str(k)),)+(((xb-RUN/2,str(k)),) if k<NS else ()):
        o_=text(nm,.064,(e,YA-.0235,z0+.042),(math.pi/2,0,0),WHITE)
        if e<XS+NS*RUN and len(NUM)<k: NUM.append(o_)
    b_=bmesh.new(); box(b_,(xa+.012,YA-.027,z1-.031),(xa+RUN-.012,YA-.0215,z1-.019),.002,1); LED.append(obj(f"led{k}",b_,LEDOFF,smooth=False))      # 側板上緣的燈條，和號碼一起亮
obj("stairs",ST,PLY,smooth=False); obj("nosing",NO,GRIP,smooth=False); obj("edge_yel",YL,YEL,smooth=False); obj("stringer",SD,STRG,smooth=False); obj("bolts",BT,BOLT)
bm=bmesh.new()
for i in range(NC+1):                                                      # 踏面上的跑道線延續上去
    y=(i-.5)*LANE
    for k in range(1,NS+1):
        xa=XS+(k-1)*RUN+.062; xb=(XS+k*RUN-.002) if k<NS else XE-.062; box(bm,(xa,y-.014,k*RISE-.002),(xb,y+.014,k*RISE+.0010))
obj("lanes_up",bm,WHITE,smooth=False)
bm=bmesh.new(); xm=(XS+(NS-1)*RUN+XE)/2-.45; zt=NS*RISE                        # 頂層平台上方的吊牌（在主角後面那一道）
box(bm,(xm-.62,1.38,zt+1.42),(xm+.62,1.43,zt+1.80),.012,2,0); box(bm,(xm-.66,1.36,zt+1.38),(xm+.66,1.45,zt+1.42),.006,1,1); box(bm,(xm-.66,1.36,zt+1.80),(xm+.66,1.45,zt+1.84),.006,1,1)
for sx in (-.5,.5): cyl(bm,(xm+sx,1.405,zt+1.84),(xm+sx,1.405,5.2),.006,seg=8,mi=1)
SIGN=[obj("sign",bm,[mat("sign_face",hexc("#d9500c"),.6,emit=.75),STEELF]),text("TOP  %d cm"%round(NS*RISE*100),.215,(xm,1.376,zt+1.61),(math.pi/2,0,0),mat("sign_txt",hexc("#ffffff"),.5,emit=2.2),.002)]      # 牌面和字都自發光：屋樑的影子掃過時不會一半亮一半暗（盲評：14/20 壓在暗的那半最難讀）
bm=bmesh.new()                                                             # 後牆：腰板、柱、大窗
for x in np.arange(X0,X1,.60): box(bm,(x+.006,Y1,-.05),(x+.594,Y1+.10,1.25),.006,1,0)
box(bm,(X0,Y1-.03,1.25),(X1,Y1+.12,1.33),.008,2,1); box(bm,(X0,Y1+.05,1.3),(X1,Y1+.2,7),mi=2); box(bm,(X0,Y1-.05,4.55),(X1,Y1+.12,4.75),.01,2,1)
for k in range(10):
    x=X0+k*4.; box(bm,(x-.14,Y1-.14,0),(x+.14,Y1+.12,7),.012,2,1); a,b,z0,z1=x+.5,x+3.5,1.55,4.35; box(bm,(a,Y1-.005,z0),(b,Y1+.05,z1),mi=3)
    for i in range(7): xx=a+(b-a)*i/6; w_=.03 if i%3==0 else .012; box(bm,(xx-w_,Y1-.034,z0),(xx+w_,Y1-.004,z1),mi=1)
    for i in range(0,6): zz=z0+(z1-z0)*i/5; box(bm,(a,Y1-.028,zz-.012),(b,Y1-.003,zz+.012),mi=1)
obj("wall",bm,[TEAL,STEELF,PLAS,WIN],smooth=False)
def wall2(n):
    bm=bmesh.new(); W_=24.
    for x in np.arange(-W_,W_,.60): box(bm,(x+.006,0,-.05),(x+.594,.1,1.25),.006,1,0)
    box(bm,(-W_,-.03,1.25),(W_,.12,1.33),mi=1); box(bm,(-W_,.05,1.3),(W_,.2,7),mi=2); box(bm,(-W_,-.05,4.55),(W_,.12,4.75),mi=1)
    for k in range(13):
        x=-W_+k*4; box(bm,(x-.14,-.14,0),(x+.14,.12,7),.012,2,1); a,b,z0,z1=x+.5,x+3.5,1.55,4.35; box(bm,(a,-.005,z0),(b,.05,z1),mi=3)
        for i in range(7): xx=a+(b-a)*i/6; w_=.03 if i%3==0 else .012; box(bm,(xx-w_,-.034,z0),(xx+w_,-.004,z1),mi=1)
        for i in range(0,6): zz=z0+(z1-z0)*i/5; box(bm,(a,-.028,zz-.012),(b,-.003,zz+.012),mi=1)
    o=obj(n,bm,[TEAL,STEELF,PLAS,WIN],smooth=False); o.visible_shadow=False; return o
o=wall2("wall_back"); o.location=(X0,2,0); o.rotation_euler=(0,0,math.pi/2)
o=wall2("wall_front"); o.location=(X1,2,0); o.rotation_euler=(0,0,-math.pi/2)
o=wall2("wall_near"); o.location=(2,Y0,0); o.rotation_euler=(0,0,math.pi)
bm=bmesh.new(); box(bm,(X0,Y0,6.2),(X1,Y1+.2,6.3),mi=0)
for k in range(10): box(bm,(X0+k*4-.12,Y0,5.7),(X0+k*4+.12,Y1,6.05),.01,1,1)
o=obj("ceiling",bm,[PLAS,STEELF],smooth=False); o.visible_shadow=False
rr=random.Random(5)
bm=bmesh.new()                                                             # 起跑線後面：交通錐、木跳箱、軟墊（都在跑道外）
for i in range(0,NC+1,2):
    x,y=-1.55+rr.uniform(-.04,.04),(i-.5)*LANE; cyl(bm,(x,y,.012),(x,y,.30),.075,.016,24,0); box(bm,(x-.10,y-.10,0),(x+.10,y+.10,.014),.004,1,0); cyl(bm,(x,y,.135),(x,y,.195),.0475,.034,24,1)
obj("cones",bm,[CONE,WHITE])
for k in range(5):
    x=-4.2-rr.uniform(0,.6); y=1.2+k*2.1; bm=bmesh.new()
    if k%2==0:
        for i in range(3): s_=.38-.05*i; box(bm,(x-s_,y-s_,i*.30+.002),(x+s_,y+s_,i*.30+.298),.012,2,0)
        obj("plyo",bm,PLYR)
    else:
        for i in range(4): j=rr.uniform(-.05,.05); box(bm,(x-.7+j,y-.45,i*.11+.002),(x+.7+j,y+.45,i*.11+.108),.03,3,mi=(i+k)%4)
        obj("mats",bm,MATS)
# ---------------------------------------------------------------- 燈
def light(kind,n,e,rot=None,loc=(0,0,0),size=1,col=(1,1,1),shadow=True):
    l=bpy.data.lights.new(n,kind); l.energy=e; l.color=col; l.use_shadow=shadow
    if not shadow: l.specular_factor=P.get("spec",.25)          # 不投影的補光在上了清漆的地板上會反出一團白斑（盲評連三輪點名第 1 階角落）
    if kind=="SUN":
        l.angle=math.radians(.7)
        for k,v in (("use_shadow_jitter",True),("shadow_maximum_resolution",.002)):
            try: setattr(l,k,v)
            except Exception: pass
    o=bpy.data.objects.new(n,l); sc.collection.objects.link(o); o.location=loc
    if rot is not None: o.rotation_euler=Vector(rot).to_track_quat("-Z","Y").to_euler()
    return o
light("SUN","key",P.get("key",8.0),(-.62,.60,-.72),col=(1,.82,.58)); light("SUN","rim",P.get("rim",1.5),(.55,-.62,-.45),col=(.62,.80,1),shadow=False); light("SUN","back",P.get("back",5.5),(-.80,-.62,-.30),col=(1,.80,.58),shadow=False)
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; bg=next(n for n in w.node_tree.nodes if n.type=="BACKGROUND"); bg.inputs[0].default_value=(.80,.88,1,1); bg.inputs[1].default_value=P.get("amb",.27)
_L=Vector((-.62,.60,-.72)).normalized(); _q=_L.to_track_quat("-Z","Y").to_matrix().to_4x4(); bm=bmesh.new()   # 看不見的窗框：只投影子
for i in range(-22,23):
    w_=.55 if i%3==0 else .05; box(bm,(i*.8-w_/2,-16,-.01),(i*.8+w_/2,16,.01))
for i in range(-22,23):
    w_=.40 if i%4==0 else .05; box(bm,(-16,i*.8-w_/2,-.012),(16,i*.8+w_/2,.012))
GOBO=obj("gobo",bm,STEELF,smooth=False); GOBO.matrix_world=Matrix.Translation(Vector((XS+1.,2.,0))-_L*9.+Vector((P.get("gx",.35),0,.0)))@_q; GOBO.visible_camera=False; GOBO.visible_glossy=False; GOBO.visible_diffuse=False
# ---------------------------------------------------------------- 角色與時間表（影片秒）：每段對到錄影的哪一刻寫在 INFO[段]["t0"]
HERO=robot("hero"); CROWD=[robot(f"c{i:02d}") for i in range(NC)]
LG,LR=[obj(n_,(lambda b_:(ball(b_,(-.057,0,.830),.085,0,seg=24),b_)[1])(bmesh.new()),mat(n_,hexc(h_),.4,emit=1.5),data=True) for n_,h_ in (("lamp_g","#00b340"),("lamp_r","#e01000"))]
LAMP=[]
for i in range(NC): o_=bpy.data.objects.new(f"lamp{i:02d}",LR); sc.collection.objects.link(o_); LAMP.append(o_)
SHOTS=INFO["shots"]; END=SHOTS[-1][2]; OUT_END=int(round(END*FPS))
cam=bpy.data.objects.new("cam",bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera=cam; cam.data.clip_start=.1
def look(p,g,lens,f=None,fs=4.5):
    cam.location=p; cam.rotation_euler=(Vector(g)-Vector(p)).to_track_quat("-Z","Y").to_euler(); cam.data.lens=lens
    cam.data.dof.use_dof=True; cam.data.dof.focus_distance=f or (Vector(g)-Vector(p)).length; cam.data.dof.aperture_fstop=fs
def ctr(rec,t,wd=.35):                          # 身體前後緣的中點和髖高，前後平均讓鏡頭平穩
    X=[];Z=[]
    for d in np.linspace(-wd,wd,9):
        q=samp(rec,max(0,t+d)); h=q[0]-math.sin(q[2])*.60; X.append((min(q[0],h)+max(q[0],h))/2); Z.append(q[1])
    return float(np.mean(X)),float(np.mean(Z))
def top_at(rec):                               # 第一次站上頂層的時刻（沒有就無限大）
    ok=(rec[:,11]<.4)&(rec[:,0]>XS+(NS-1)*RUN+.05); return float(np.argmax(ok))/50 if ok.any() else 1e9
TOPT={n:[top_at(D[n][i]) for i in range(NC)] for n in "bf"}; FSHIFT={"b":.5,"f":1.0}      # 兩段群體都晚一點開始看：登頂的綠燈在這一幕的中段就亮（評審：字卡前半沒有畫面可對）
def lanes(n):                                   # 成功和失敗交錯排：最近的幾道兩種都看得到
    best=INFO[n]["best"]; ok=[i for i in range(NC) if best[i]>=NS]; no=[i for i in range(NC) if best[i]<NS]; out=[]
    while ok or no:
        for L_,k in ((no,2),(ok,1)) if len(ok)<=len(no) else ((ok,2),(no,1)):
            for _ in range(k):
                if L_: out.append(L_.pop(0))
    return out
ORD={n:lanes(n) for n in "bf"}; STAG=[((j*7919)%13)/13*P.get("stag",.45) for j in range(NC)]      # 每條跑道晚 0–0.45 秒出發：同一代的 20 台步伐太像，同時出發會像複製人（每台照樣是模擬裡真的那一次）
SIGN0=[tuple(o_.location) for o_ in SIGN]; SGN={"a":(.0,1.1),"h":(.0,1.1),"s":(.18,1.46),"c":(2.35,2.25,6.0,1.),"e":(.8,1.9,6.0,.7),"g":(2.75,-5.)}     # 下樓那一幕不掛牌（鏡頭一路跟拍，牌一定會掃過頭後面；考的也不是第幾次）。單機段吊牌掛的位置（x、牌心高度）：每個鏡位都要整塊入鏡、不進上方字卡區
def reached(n,t):                              # 這一幕到目前為止，身體最遠到過第幾階（模擬裡的位置）
    rec=D[n]; i0=int(INFO[n]["t0"]*50); i1=max(i0+1,min(len(rec),int(t*50)+1)); x=float(rec[i0:i1,0].max())+.13; return 0 if x<XS else min(NS,int((x-XS)/RUN)+1)
def shot(T):
    n,a,b=next(s for s in SHOTS if T<s[2] or s is SHOTS[-1]); u=T-a; k=u/(b-a); crowd=n in "bf"
    show(HERO,not crowd); [show(r,crowd) for r in CROWD]
    for o in LAMP: o.hide_render=o.hide_viewport=not crowd
    sx_,sz_,sy_,k_=(tuple(P.get("sg",SGN).get(n,(xm,zt+1.61)))+(1.405,.55))[:4] if not crowd else (xm,zt+1.61,1.405,1.)     # 側拍跟著主角橫移的那一幕，牌掛遠一點（y=6）才不會被帶出畫面
    if n=="c" and u>2.0: sz_=-5.                                        # 往後摔、鏡頭低頭時牌會跑到畫面最上緣的字卡區，收掉
    c0=Vector((xm,1.405,zt+1.61)); c1=Vector((sx_,sy_,sz_))                 # 單機段用小一號的牌（大牌在直式近景裡放不下）
    SIGN[0].matrix_world=Matrix.Translation(c1)@Matrix.Scale(k_,4)@Matrix.Translation(-c0); SIGN[1].matrix_world=Matrix.Translation(c1+(Vector(SIGN0[1])-c0)*k_)@Matrix.Rotation(math.pi/2,4,'X')@Matrix.Scale(k_,4)
    SIGN[1].data.body="TRY {:,}".format(INFO["a" if n=="h" else n]["tries"])                      # 吊牌當計數牌：單機段寫第幾次嘗試，群體段寫現在幾台到頂（數的就是綠燈）
    if n=="h": t=INFO["a"]["t0"]; place(HERO,D["a"],t,0,dz=.32*max(0.,1-(u/.25)**2)); look(*CAM_A(0.)); return n,t
    t=INFO[n]["t0"]+u+FSHIFT.get(n,0.)
    if crowd:
        for k_,o_ in enumerate(NUM): o_.data.materials[0]=WHITE; LED[k_].data.materials[0]=LEDOFF
        for j,i in enumerate(ORD[n]):
            tj=t-STAG[j]; r=CROWD[j]; place(r,D[n][i],tj,j*LANE); LAMP[j].data=LG if tj>=TOPT[n][i] else LR; LAMP[j].matrix_world=r["body"].matrix_world
        SIGN[1].data.body="TOP  %d / %d"%(sum(1 for o_ in LAMP if o_.data is LG),NC)
        if P.get("bcam") and n=="b": c_=P["bcam"]; look((c_[0]-.3*k,c_[1],c_[2]-.12*k),c_[3:6],c_[6],fs=8)
        elif n=="b": look((lerp(-1.0,-.7,k),-3.2,lerp(2.8,2.6,k)),(3.0,3.0,.55),33,fs=8)
        elif P.get("fcam"): c_=P["fcam"]; look((c_[0]-.3*k,c_[1],c_[2]-.12*k),c_[3:6],c_[6],fs=8)            # 試鏡位用
        else: look((lerp(-.2,.1,k),-2.9,lerp(2.3,2.15,k)),(3.95,3.0,1.45),36,fs=8)                            # 和第一段同一側、低一點近一點的俯角：每條跑道的階梯、倒在哪一階、頭上的紅綠燈都看得到（2027-01-02 盲評：從平台前方低角度看，倒在階梯上的會像躺在平台上、前景一大片空木板、前排被切）
        return n,round(t,3)
    lit=reached(n,t) if n in "ce" else 0
    for k_,o_ in enumerate(NUM): o_.data.materials[0]=NUMON if k_<lit else WHITE; LED[k_].data.materials[0]=NUMON if k_<lit else LEDOFF
    q=place(HERO,D[n],t,0,blink=(n=="e" and 1.0<u<1.1) or (n=="s" and (.55<u<.65 or 1.45<u<1.55))); cx,cz=ctr(D[n],t)
    if n=="a": look(*CAM_A(s01((u-.15)/1.2)))
    elif n=="s": look((lerp(3.0,2.8,k),lerp(-1.75,-1.6,k),lerp(1.0,.95,k)),(q[0]+.12,0,.73),40,fs=2.6)        # 從樓梯這邊回頭看：看得到臉，前景是第 1 階
    elif n=="c": e=s01((u-1.95)/.45); bx=q[0]-.10; look((lerp(cx+lerp(.55,.35,k),bx+.45,e),lerp(-3.4,-3.3,e),lerp(.55,1.35,e)+cz*.55),(lerp(cx+.05,bx,e),0,cz+lerp(.12,-.12,e)),lerp(48,35,e),fs=2.6)   # 往後倒時拉遠，整個身體都在畫面裡
    elif n=="e": cx,cz=ctr(D[n],t,.2); e=1. if u>.80 else 0.; look((cx+lerp(.95,1.75,e),lerp(-1.7,-2.7,e),cz+lerp(.0,.45,e)),(cx+lerp(.04,.0,e),0,cz+lerp(-.62,.16,e)),lerp(54,48,e),fs=2.8)   # 先看腳踩上 1、2、3 階，再拉開看全身
    else: e=s01((t-INFO["g"]["fell_at"]+.05)/.5); bx=q[0]+.05; look((lerp(cx+.8,bx+.6,e),lerp(-3.4,-3.35,e),lerp(.95,.9,e)),(lerp(cx+.1,bx+.02,e),0,lerp(cz+.13,.42,e)),lerp(46,41,e),fs=2.8)   # 倒下後對準整個身體的中點
    return n,round(t,3)
def CAM_A(e): return (lerp(3.25,3.45,e),lerp(-2.45,-2.75,e),lerp(.95,1.6,e)),(lerp(.70,1.62,e),0,lerp(.60,.345,e)),lerp(51,38,s01(e*1.7)),None,2.2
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
goto(1); r.resolution_percentage=10; bpy.ops.render.render(write_still=False); r.resolution_percentage=P.get("pct",100)      # 暖機：整個工作階段的第一張偶爾用到還沒更新的姿勢（2027-01-01 預覽第 1 格和第 480 格對不起來）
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
