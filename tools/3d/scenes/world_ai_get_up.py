"""AI 從零學會跌倒後自己爬起來（「AI 學會一件事」系列第 2 集）：姿勢全部讀 data_ai_get_up.npz（ai_getup_sim.py 真的訓練出來的），這裡只負責外觀、鏡頭、渲染。
主角、材質、網格工具抄自 world_ai_walk.py；手臂改成有手肘的兩節（模擬裡真的有馬達）。模擬是側面平面，不會往側邊倒；眼睛、天線、手指是裝飾。
由 render_scene.py 呼叫；goto(fr) 是 24 格制的格數，fr=1 是影片 0 秒。"""
import numpy as np
import bpy, bmesh, math, random, json, sys, os, time
from mathutils import Vector, Matrix
argv=sys.argv[sys.argv.index("--")+1:]; P=json.load(open(argv[0])); OUT=argv[1]; os.makedirs(OUT,exist_ok=True)
HERE=os.path.dirname(os.path.abspath(__file__)); D=np.load(os.path.join(HERE,"data_ai_get_up.npz")); INFO=json.loads(str(D["info"])); D={k:D[k].astype(float) for k in D.files if k!="info"}; json.dump(INFO,open(os.path.join(OUT,"stats.json"),"w"),indent=1)
random.seed(3); bpy.ops.wm.read_factory_settings(use_empty=True); sc=bpy.context.scene; FPS=24; sc.render.fps=FPS; OUT_END=541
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
MATS=[mat("mt%d"%i,hexc(h),.65) for i,h in enumerate(("#d9462f","#2f6fc4","#f2b632","#2f9e6b"))]; LEAF=mat("leaf",hexc("#3f8a3c"),.6); CARD=mat("card",hexc("#b98a58"),.8)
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
    cyl(bm,(-.026,0,.712),(-.026,0,.7255),.060,.054,32,1); cyl(bm,(-.026,0,.7245),(-.026,0,.7290),.040,.037,32,3)
    for i in range(6): a=i*math.pi/3+.3; cyl(bm,(-.026+math.cos(a)*.0475,math.sin(a)*.0475,.7240),(-.026+math.cos(a)*.0475,math.sin(a)*.0475,.7285),.0052,seg=10,mi=0)
    for q in (-1,1):
        for i in range(4): box(bm,(-.020+i*.020-.004,q*.100-.020,.7000),(-.020+i*.020+.004,q*.100+.020,.7150),.002,1,1)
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
    seam((0,0,.560),(.166,.196,.160),2.9,0,-.045); seam((0,0,.560),(.166,.196,.160),2.9,2,-.098); seam((0,0,.560),(.166,.196,.160),2.9,2,.105)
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
    for i in range(7): box(bm,(-.058+i*.031,-.0585,-.0515),(-.046+i*.031,.0585,-.040),.001,1,2)       # 鞋底紋
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:]); R["foot"]=obj("foot",bm,[RUB,GREY,DARK],data=True)
    LU,LF=.15,.165                                       # 和 ai_getup_sim.py 一樣
    bm=bmesh.new(); ball(bm,(0,0,0),.034,1,seg=20); cyl(bm,(0,0,-.018),(0,0,-LU),.0225,.021,20,0); cyl(bm,(0,0,-.045),(0,0,-.112),.030,.028,24,2); cyl(bm,(0,0,-.072),(0,0,-.082),.0310,seg=24,mi=1); R["uarm"]=obj("uarm",bm,[DARK,ORANGE,CREAM],data=True)
    bm=bmesh.new(); disc(bm,(0,0,0),.029,.050,.008,1); cyl(bm,(0,0,-.015),(0,0,-LF+.02),.020,.018,20,0); cyl(bm,(0,0,-.040),(0,0,-LF+.026),.027,.037,28,2); cyl(bm,(0,0,-.062),(0,0,-.071),.0305,.0315,28,1); cyl(bm,(0,0,-LF+.030),(0,0,-LF+.022),.0385,seg=28,mi=0)
    for q in (-1,1): cyl(bm,(0,q*.024,0),(0,q*.028,0),.014,.012,16,0)
    R["farm"]=obj("farm",bm,[DARK,ORANGE,CREAM],data=True)
    bm=bmesh.new(); egg(bm,(0,0,-.012),(.022,.034,.032),2.6,0,24)                         # 手：掌＋四指，往 −z 伸；−x 是掌心
    for y,z0,l in ((-.024,-.030,.040),(0,-.036,.044),(.024,-.030,.040)):
        p0=Vector((0,y,z0)); p1=p0+Vector((-.003,0,-l*.55)); p2=p1+Vector((-.007,0,-l*.45)); cyl(bm,p0,p1,.0112,.0105,12,0); ball(bm,p1,.0112,1,seg=12); cyl(bm,p1,p2,.0105,.0088,12,0); ball(bm,p2,.0090,0,seg=12)
    p0=Vector((-.004,-.030,-.004)); p1=p0+Vector((-.010,-.016,-.020)); cyl(bm,p0,p1,.0105,.009,12,0); ball(bm,p1,.0095,0,seg=12)
    R["hand"]=obj("hand",bm,[DARK,ORANGE],data=True)
    bm=bmesh.new()                                                                       # 沙袋背包：帆布袋＋兩條肩帶＋扣環
    egg(bm,(-.262,0,.235),(.088,.135,.165),3.2,0,48); 
    for z in (.108,.362): box(bm,(-.354,-.137,z-.009),(-.18,.137,z+.009),.003,2,1)
    for q in (-1,1):
        pr=None
        for i in range(33):                                                               # 肩帶：沿軀幹外殼繞過肩膀到胸前（同一條超橢球公式）
            a=math.radians(205-i*245/32); ca,sa=math.cos(a),math.sin(a); t_=1-.30*(.5-.5*max(-1,min(1,sa*.85)))**1.5; yf=min(.93,.088/(.140*t_)); k=((1-yf**2.7)/(abs(ca)**2.7+abs(sa)**2.7))**(1/2.7); n=Vector((ca,0,sa)); X_,Z_=ca*k*.142*t_,.195+sa*k*.165
            e=[bm.verts.new((X_+n.x*o,q*.088+w_*.017,Z_+n.z*o)) for o,w_ in ((.013,-1),(.013,1),(-.006,1),(-.006,-1))]
            if pr:
                for k_ in range(4): bm.faces.new((pr[k_],pr[(k_+1)%4],e[(k_+1)%4],e[k_])).material_index=1
            pr=e
        box(bm,(.118,q*.088-.022,.225),(.140,q*.088+.022,.255),.004,2,2)
    bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:]); R["bag"]=obj("bag",bm,[mat("canvas",hexc("#2c5c9c"),.85,noise=(60,.80,1.15),bump=.35),mat("strap",hexc("#3b3a35"),.7),STEEL],data=True)
    return R
RP=parts()
_t=bpy.data.curves.new("bagtext","FONT"); _t.body="14 LB"; _t.size=.082; _t.extrude=.0015; _t.offset=.0022; _t.align_x="CENTER"; _t.align_y="CENTER"; _t.materials.append(mat("print",hexc("#f3efe4"),.7)); BAGTXT=bpy.data.objects.new("bagtext",_t); sc.collection.objects.link(BAGTXT)
BAGT=Matrix(((0,-1,0,-.262),(0,0,-1,-.1365),(1,0,0,.235),(0,0,0,1)))      # 沿身體方向寫，趴著時從側面讀是正的
def ry(a): return Matrix.Rotation(-a,4,"Y")    # 模擬的角度（x→z 為正）
def robot(n,bag=False):
    def mk(k,nm): o=bpy.data.objects.new(f"{n}_{nm}",RP[k]); sc.collection.objects.link(o); return o
    return dict(body=mk("body","body"),eyes=mk("eyes","eyes"),xeyes=mk("xeyes","xeyes"),leg=[[mk(k,f"{k}{s}") for k in ("thigh","shin","foot")] for s in (0,1)],arm=[[mk(k,f"{k}{s}") for k in ("uarm","farm","hand")] for s in (0,1)],bag=mk("bag","bag") if bag else None)
ALL=lambda r:[r["body"],r["eyes"],r["xeyes"],*r["leg"][0],*r["leg"][1],*r["arm"][0],*r["arm"][1]]
def show(r,on):
    for o in ALL(r): o.hide_render=o.hide_viewport=not on
    if r["bag"]: r["bag"].hide_render=r["bag"].hide_viewport=True; BAGTXT.hide_render=BAGTXT.hide_viewport=True
def samp(rec,t):
    f=min(max(t*50,0),len(rec)-1.001); i=int(f); u=f-i; return rec[i]*(1-u)+rec[i+1]*u
_BX=np.array([v.co.x for v in RP["body"].vertices]); _BZ=np.array([v.co.z for v in RP["body"].vertices])
_GX=np.array([v.co.x for v in RP["bag"].vertices]); _GZ=np.array([v.co.z for v in RP["bag"].vertices])
def seg(p,q,face):                             # 零件的 −z 指向 q，x 軸盡量朝 face
    z=(p-q).normalized(); y=z.cross(face).normalized(); x=y.cross(z); return Matrix(((x.x,y.x,z.x,p.x),(x.y,y.y,z.y,p.y),(x.z,y.z,z.z,p.z),(0,0,0,1)))
def place(r,rec,t,x0,y0,blink=0.,dz=0.,bag=False,ko=None):
    q=samp(rec,t).copy(); low=float((_BX*math.sin(q[2])+_BZ*math.cos(q[2])).min())
    if bag: low=min(low,float((_GX*math.sin(q[2])+_GZ*math.cos(q[2])).min()))
    q[1]+=dz+max(0.,.003-q[1]-low); off=bool(q[17]<.5) if ko is None else bool(ko)
    B=Matrix.Translation((x0+q[0],y0,q[1]))@ry(q[2]); r["body"].matrix_world=B; bl=.08 if blink else 1.
    r["eyes"].matrix_world=B@Matrix.Translation((0,0,.56))@Matrix.Diagonal((1,1,bl,1))@Matrix.Translation((0,0,-.56)); r["eyes"].hide_render=off; r["xeyes"].hide_render=not off; r["xeyes"].matrix_world=B
    if bag: r["bag"].hide_render=False; r["bag"].matrix_world=B; BAGTXT.hide_render=False; BAGTXT.matrix_world=B@BAGT
    for s in (0,1):                            # 0＝左（遠側 +y），1＝右（近側 −y）
        sg=1 if s==0 else -1; y=y0+.082*sg; k=3+5*s; O=(x0+q[0],q[1]); r["leg"][s][0].matrix_world=Matrix.Translation((O[0],y,O[1]))@ry(q[k])
        kx=O[0]+math.sin(q[k])*LT; kz=O[1]-math.cos(q[k])*LT; r["leg"][s][1].matrix_world=Matrix.Translation((kx,y,kz))@ry(q[k+1])
        ax=kx+math.sin(q[k+1])*LS; az=kz-math.cos(q[k+1])*LS; r["leg"][s][2].matrix_world=Matrix.Translation((ax,y,az))@ry(q[k+2])
        S=Vector((O[0]-math.sin(q[2])*.29,y0+.192*sg,O[1]+math.cos(q[2])*.29)); a1,a2=q[k+3],q[k+4]
        E_=Vector((S.x+math.sin(a1)*.15,y0+.232*sg,max(.030,S.z-math.cos(a1)*.15))); W=Vector((E_.x+math.sin(a2)*.165,y0+.244*sg,max(.026,E_.z-math.cos(a2)*.165)))
        f1=Vector((math.cos(a1),0,math.sin(a1))); f2=Vector((math.cos(a2),0,math.sin(a2)))
        r["arm"][s][0].matrix_world=seg(S,E_,f1); r["arm"][s][1].matrix_world=seg(E_,W,f2)
        d=(W-E_).normalized(); w=s01((.115-W.z)/.075); fw=1. if d.x*1.+.25*math.cos(q[2])>=0 else -1.; fl=Vector((fw,0,-.10)); fd=(d*(1-w)+fl*w); fd=fd.normalized() if fd.length>.1 else fl.normalized()
        palm=Vector((0,0,1)) if w>.5 else f2                 # 掌心朝下貼地
        r["arm"][s][2].matrix_world=seg(W,W+fd,palm if abs(palm.dot(fd))<.95 else f2)
    return q
# ---------------------------------------------------------------- 場地：柔道館
X0,X1=-22,18; Y0,Y1=-9.,4.6
def worn(n,c,rough,dirt,scale,amt,bump=0.,stretch=(1,1,1),fine=140,weave=0):       # 有使用痕跡的表面：大塊髒污＋細紋＋拖痕
    m=bpy.data.materials.new(n); m.use_nodes=True; N,L=m.node_tree.nodes,m.node_tree.links; b=next(x for x in N if x.type=="BSDF_PRINCIPLED")
    tc=N.new("ShaderNodeTexCoord"); mp=N.new("ShaderNodeMapping"); mp.inputs["Scale"].default_value=stretch; L.new(tc.outputs["Object"],mp.inputs["Vector"])
    a=N.new("ShaderNodeTexNoise"); a.inputs["Scale"].default_value=scale; a.inputs["Detail"].default_value=7; a.inputs["Roughness"].default_value=.68; L.new(mp.outputs["Vector"],a.inputs["Vector"])
    r=N.new("ShaderNodeMapRange"); r.inputs["From Min"].default_value=.50; r.inputs["From Max"].default_value=.72; r.inputs["To Max"].default_value=amt; L.new(a.outputs["Fac"],r.inputs["Value"])
    f=N.new("ShaderNodeTexNoise"); f.inputs["Scale"].default_value=fine; f.inputs["Detail"].default_value=2; L.new(tc.outputs["Object"],f.inputs["Vector"])
    x=N.new("ShaderNodeMix"); x.data_type="RGBA"; S=[s for s in x.inputs if s.type=="RGBA"]; S[0].default_value=(*c,1); S[1].default_value=(*dirt,1); L.new(r.outputs["Result"],next(s for s in x.inputs if s.name=="Factor" and s.type=="VALUE")); L.new(next(s for s in x.outputs if s.type=="RGBA"),b.inputs["Base Color"])
    rr_=N.new("ShaderNodeMapRange"); rr_.inputs["To Min"].default_value=rough-.10; rr_.inputs["To Max"].default_value=min(1,rough+.12); L.new(a.outputs["Fac"],rr_.inputs["Value"]); L.new(rr_.outputs["Result"],b.inputs["Roughness"])
    if bump: bp=N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value=bump; bp.inputs["Distance"].default_value=.002; L.new(f.outputs["Fac"],bp.inputs["Height"]); L.new(bp.outputs["Normal"],b.inputs["Normal"])
    if weave:
        tw=N.new("ShaderNodeTexWave"); tw.bands_direction="X"; tw.inputs["Scale"].default_value=weave; tw.inputs["Distortion"].default_value=.6; tw.inputs["Detail"].default_value=1; L.new(tc.outputs["Object"],tw.inputs["Vector"])
        tv=N.new("ShaderNodeTexWave"); tv.bands_direction="Y"; tv.inputs["Scale"].default_value=weave*.36; L.new(tc.outputs["Object"],tv.inputs["Vector"])
        mm=N.new("ShaderNodeMath"); mm.operation="MULTIPLY"; L.new(tw.outputs["Fac"],mm.inputs[0]); L.new(tv.outputs["Fac"],mm.inputs[1])
        mr=N.new("ShaderNodeMapRange"); mr.inputs["To Min"].default_value=.80; mr.inputs["To Max"].default_value=1.16; L.new(mm.outputs[0],mr.inputs["Value"])
        x2=N.new("ShaderNodeMix"); x2.data_type="RGBA"; x2.blend_type="MULTIPLY"; next(q for q in x2.inputs if q.name=="Factor" and q.type=="VALUE").default_value=1.; T=[q for q in x2.inputs if q.type=="RGBA"]; L.new(next(q for q in x.outputs if q.type=="RGBA"),T[0]); L.new(mr.outputs["Result"],T[1]); L.new(next(q for q in x2.outputs if q.type=="RGBA"),b.inputs["Base Color"])
        bp=N.new("ShaderNodeBump"); bp.inputs["Strength"].default_value=.6; bp.inputs["Distance"].default_value=.003; L.new(mm.outputs[0],bp.inputs["Height"]); L.new(bp.outputs["Normal"],b.inputs["Normal"])
    M[n]=m; return m
MATG=worn("tatami_g",hexc("#3f9a72"),.72,hexc("#2c6d53"),2.6,.5,0,(1,1,1),weave=14); MATR=worn("tatami_r",hexc("#c8452f"),.72,hexc("#93301f"),2.6,.5,0,(1,1,1),weave=14)
WOOD=worn("wood",hexc("#a8713f"),.50,hexc("#7a4b27"),1.6,.7,.0,(1,1,.16)); WOODF=worn("woodf",hexc("#a87a48"),.74,hexc("#a0713f"),1.4,.6,.0,(.16,1.6,1)); PLAS=worn("plas",hexc("#e4d8c2"),.88,hexc("#cdbd9f"),.9,.6,.15)
_sc=worn("cream_w",hexc("#efe8da"),.36,hexc("#a79c88"),9,.42,.0,(1,1,2.2)); next(n for n in _sc.node_tree.nodes if n.type=="BSDF_PRINCIPLED").inputs["Coat Weight"].default_value=.4
for me_ in RP.values():
    for i_,m_ in enumerate(me_.materials):
        if m_==CREAM: me_.materials[i_]=_sc
SHOJI=mat("shoji",hexc("#ffe9c4"),.9,emit=1.05); BEAM=mat("beam",hexc("#4a2e1c"),.55,noise=(4,.8,1.15)); GOLD=mat("gold",hexc("#d9a441"),.35,.8); DRED=mat("dred",hexc("#c3231c"),.32,coat=.5); PAPER=mat("paper",hexc("#f3ead6"),.85); INK=mat("ink",hexc("#17181b"),.6); LEATH=mat("leath",hexc("#8f2b20"),.5,noise=(9,.8,1.12),coat=.15); CHAIN=mat("chain",hexc("#8d9298"),.35,.9)
bm=bmesh.new(); box(bm,(X0,Y0,-.20),(X1,Y1,-.045)); obj("floor",bm,WOODF,smooth=False)
bm=bmesh.new()
for y in np.arange(Y0,Y1,.22): box(bm,(X0,y-.003,-.0455),(X1,y+.003,-.0440))
obj("planks",bm,BEAM,smooth=False)
RX0,RX1,RY0,RY1=-20.,14.,-5.,3.; rr=random.Random(4)                                    # 柔道墊 2×1 公尺一片，外圈紅、中間綠
for nm,m,red in (("mat_g",MATG,0),("mat_r",MATR,1)):
    bm=bmesh.new()
    for i in range(17):
        for j in range(8):
            isred=i in (0,16) or j in (0,7)
            if isred!=bool(red): continue
            dx=(1. if j%2 else 0.); x=RX0+i*2+dx-.5; y=RY0+j; box(bm,(x+.007,y+.007,-.044),(x+1.993,y+.993,0.),.012,2)
    obj(nm,bm,m,smooth=False)
bm=bmesh.new()                                                                            # 後牆：腰板、柱、障子窗、白牆、樑
for x in np.arange(X0,X1,.30): box(bm,(x+.004,Y1,-.05),(x+.296,Y1+.10,.95),.005,1,0)
box(bm,(X0,Y1-.03,.95),(X1,Y1+.12,1.03),.008,2,1); box(bm,(X0,Y1+.05,1.0),(X1,Y1+.2,6),mi=2); box(bm,(X0,Y1-.05,3.30),(X1,Y1+.12,3.52),.01,2,1); box(bm,(X0,Y1-.04,-.045),(X1,Y1+.1,.10),.006,1,1)
for k in range(10):
    x=X0+k*4.; box(bm,(x-.11,Y1-.10,-.045),(x+.11,Y1+.12,6),.012,2,1)
    if k%3!=2:                                                                            # 障子
        a,b,z0,z1=x+.55,x+3.45,1.12,3.18; box(bm,(a,Y1-.005,z0),(b,Y1+.05,z1),mi=3); box(bm,(a-.05,Y1-.045,z0-.05),(b+.05,Y1+.05,z0+.01),mi=1); box(bm,(a-.05,Y1-.045,z1-.01),(b+.05,Y1+.05,z1+.05),mi=1)
        for i in range(9): xx=a+(b-a)*i/8; w_=.026 if i%4==0 else .009; box(bm,(xx-w_,Y1-.032,z0),(xx+w_,Y1-.004,z1),mi=1)
        for i in range(1,6): zz=z0+(z1-z0)*i/6; box(bm,(a,Y1-.026,zz-.008),(b,Y1-.003,zz+.008),mi=1)
obj("wall",bm,[WOOD,BEAM,PLAS,SHOJI],smooth=False)
for k in range(9):                                                                        # 牆邊的東西
    x=X0+k*4.+2.
    if k%3==2:                                                                            # 掛軸＋不倒翁架
        bm=bmesh.new(); box(bm,(x-.42,Y1-.02,1.35),(x+.42,Y1+.045,3.05),mi=0); cyl(bm,(x-.50,Y1-.02,1.33),(x+.50,Y1-.02,1.33),.028,mi=2); cyl(bm,(x-.50,Y1-.02,3.07),(x+.50,Y1-.02,3.07),.028,mi=2)
        pr=None
        for i in range(61):                                                               # 一筆圓
            a=math.radians(80+i*338/60); w_=.050*(1-.75*(i/60)**1.6)+.004; e=[bm.verts.new((x+math.cos(a)*(.25+o),Y1-.024,2.22+math.sin(a)*(.25+o))) for o in (-w_,w_)]
            if pr: bm.faces.new((pr[0],pr[1],e[1],e[0])).material_index=1
            pr=e
        obj("scroll",bm,[PAPER,INK,BEAM])
        bm=bmesh.new(); box(bm,(x-1.1,Y1-.62,-.045),(x+1.1,Y1-.12,.40),.012,2,3); box(bm,(x-1.18,Y1-.66,.40),(x+1.18,Y1-.10,.45),.008,2,3)
        for i,s_ in enumerate((.15,.20,.26,.20,.15)):
            c=(x-.86+i*.43,Y1-.38,.45+s_*.92); egg(bm,c,(s_*.92,s_*.86,s_),2.35,0,40); egg(bm,(c[0],c[1]-s_*.42,c[2]+s_*.22),(s_*.60,s_*.47,s_*.50),2.3,1,32)
            for q in (-1,1): ball(bm,(c[0]+q*s_*.26,c[1]-s_*.845,c[2]+s_*.30),s_*.135,1 if (i+q)%4==0 else 2,(1,.4,1),16)
            box(bm,(c[0]-s_*.12,c[1]-s_*.87,c[2]-s_*.52),(c[0]+s_*.12,c[1]-s_*.80,c[2]-s_*.32),.004,1,4)
        obj("daruma",bm,[DRED,PAPER,INK,WOOD,GOLD])
    elif k%3==0:                                                                          # 沙包
        bm=bmesh.new(); y=Y1-1.05; cyl(bm,(x+.9,y,.62),(x+.9,y,1.74),.185,seg=40,mi=0)
        for z in (.62,.98,1.36,1.70): cyl(bm,(x+.9,y,z),(x+.9,y,z+.045),.1885,seg=40,mi=1)
        for a in range(4): cyl(bm,(x+.9+.17*math.cos(a*math.pi/2),y+.17*math.sin(a*math.pi/2),1.74),(x+.9,y,2.10),.007,seg=8,mi=2)
        cyl(bm,(x+.9,y,2.10),(x+.9,y,5.2),.012,seg=10,mi=2); obj("punchbag",bm,[LEATH,INK,CHAIN])
        bm=bmesh.new()
        for i in range(5): j=rr.uniform(-.05,.05); box(bm,(x-1.35+j,Y1-1.05,-.044+i*.075),(x-.05+j,Y1-.18,-.044+i*.075+.071),.016,3,mi=(i+k)%4)
        obj("stack",bm,MATS)
    else:                                                                                 # 藥球架＋盆栽
        bm=bmesh.new()
        for z in (.20,.62,1.02): box(bm,(x-.75,Y1-.55,z),(x+.75,Y1-.16,z+.035),.006,1,0)
        for sx in (-.75,.75): box(bm,(x+sx-.035,Y1-.57,-.045),(x+sx+.035,Y1-.14,1.20),.008,1,0)
        for z in (.235,.655,1.055):
            for i in range(4): ball(bm,(x-.52+i*.345,Y1-.36,z+.14),.14,1+(i+int(z*3))%4,seg=22)
        obj("rack",bm,[BEAM,*MATS])
        bm=bmesh.new(); cyl(bm,(x+1.35,Y1-.5,-.045),(x+1.35,Y1-.5,.34),.16,.21,mi=1)
        for i in range(9):                                                                # 竹子
            a=i*2.4; px,py=x+1.35+math.cos(a)*.09,Y1-.5+math.sin(a)*.09; h_=1.1+.7*rr.random(); tx_=rr.uniform(-.14,.14); cyl(bm,(px,py,.3),(px+tx_,py,h_),.013,.009,8,0)
            for z_ in range(9):
                b_a=rr.uniform(0,6.28); c=Vector((px+tx_*(z_/9),py,.62+(h_-.6)*z_/8)); d=Vector((math.cos(b_a),math.sin(b_a)*.7,rr.uniform(-.35,.25))).normalized()*rr.uniform(.13,.22); sd=d.cross(Vector((0,0,1))).normalized()*.018
                v=[bm.verts.new(c),bm.verts.new(c+d*.45+sd),bm.verts.new(c+d),bm.verts.new(c+d*.45-sd)]; bm.faces.new(v).material_index=2
        obj("bamboo",bm,[mat("culm",hexc("#6f9a45"),.5),mat("pot",hexc("#3d4a57"),.35,coat=.4),LEAF])
def wall2(n):
    bm=bmesh.new(); W_=20.
    for x in np.arange(-W_,W_,.30): box(bm,(x+.004,0,-.05),(x+.296,.1,.95),.005,1,0)
    box(bm,(-W_,-.03,.95),(W_,.12,1.03),mi=1); box(bm,(-W_,.05,1.),(W_,.2,6),mi=2); box(bm,(-W_,-.05,3.30),(W_,.12,3.52),mi=1)
    for k in range(11):
        x=-W_+k*4; box(bm,(x-.11,-.1,-.05),(x+.11,.12,6),.012,2,1); a,b,z0,z1=x+.55,x+3.45,1.12,3.18; box(bm,(a,-.005,z0),(b,.05,z1),mi=3)
        for i in range(9): xx=a+(b-a)*i/8; w_=.026 if i%4==0 else .009; box(bm,(xx-w_,-.032,z0),(xx+w_,-.004,z1),mi=1)
        for i in range(0,7): zz=z0+(z1-z0)*i/6; box(bm,(a,-.026,zz-.008),(b,-.003,zz+.008),mi=1)
    o=obj(n,bm,[WOOD,BEAM,PLAS,SHOJI],smooth=False); o.visible_shadow=False; return o
o=wall2("wall_back"); o.location=(X0,0,0); o.rotation_euler=(0,0,math.pi/2)
o=wall2("wall_front"); o.location=(X1,0,0); o.rotation_euler=(0,0,-math.pi/2)
o=wall2("wall_near"); o.location=(-2,Y0,0); o.rotation_euler=(0,0,math.pi)
bm=bmesh.new(); box(bm,(X0,Y0,5.2),(X1,Y1+.2,5.3),mi=0)
for k in range(10): box(bm,(X0+k*4-.12,Y0,4.75),(X0+k*4+.12,Y1,5.05),.01,1,1)
for y in (-5,-1.5,2): box(bm,(X0,y-.1,4.95),(X1,y+.1,5.2),.01,1,1)
o=obj("ceiling",bm,[WOOD,BEAM],smooth=False); o.visible_shadow=False
# ---------------------------------------------------------------- 藥球
bm=bmesh.new(); ball(bm,(0,0,0),.17,0,seg=48)
for ax in ("x","y","z"):
    R_={"x":Matrix.Rotation(math.pi/2,4,"Y"),"y":Matrix.Rotation(math.pi/2,4,"X"),"z":Matrix()}[ax]; bmesh.ops.create_cone(bm,cap_ends=False,segments=64,radius1=.1712,radius2=.1712,depth=.007,matrix=R_)
for f in bm.faces:
    c_=f.calc_center_median()
    if len(f.verts)==4 and abs(c_.length-.1712)<.0009: f.material_index=1
    elif c_.x*c_.y*c_.z>0: f.material_index=2
BIG=obj("medball",bm,[mat("medb",hexc("#b3261e"),.60,noise=(90,.80,1.15),bump=.35),mat("stitch",hexc("#e9dcc0"),.7),mat("medk",hexc("#26282d"),.55,noise=(90,.8,1.2),bump=.35)]); BIG.rotation_mode="XYZ"; BIG2=bpy.data.objects.new("medball2",BIG.data); sc.collection.objects.link(BIG2); BALLS=(BIG,BIG2)

# ---------------------------------------------------------------- 燈
def light(kind,n,e,rot=None,loc=(0,0,0),size=1,col=(1,1,1),shadow=True):
    l=bpy.data.lights.new(n,kind); l.energy=e; l.color=col; l.use_shadow=shadow
    if kind=="AREA": l.size=size
    if kind=="SUN":
        l.angle=math.radians(.7)
        for k,v in (("use_shadow_jitter",True),("shadow_maximum_resolution",.002)):
            try: setattr(l,k,v)
            except Exception: pass
    o=bpy.data.objects.new(n,l); sc.collection.objects.link(o); o.location=loc
    if rot is not None: o.rotation_euler=Vector(rot).to_track_quat("-Z","Y").to_euler()
    return o
light("SUN","key",P.get("key",8.2),(-.62,.60,-.72),col=(1,.80,.54)); light("SUN","rim",P.get("rim",1.5),(.55,-.62,-.45),col=(.62,.80,1),shadow=False); light("SUN","back",P.get("back",6.5),(-.80,-.62,-.30),col=(1,.80,.58),shadow=False)
w=bpy.data.worlds.new("w"); sc.world=w; w.use_nodes=True; bg=next(n for n in w.node_tree.nodes if n.type=="BACKGROUND"); bg.inputs[0].default_value=(.80,.88,1,1); bg.inputs[1].default_value=P.get("amb",.27)
# 看不見的格窗：擋在太陽和場地之間，把障子的格影投在墊子上（只有陰影，鏡頭看不到）
_L=Vector((-.62,.60,-.72)).normalized(); _q=_L.to_track_quat("-Z","Y").to_matrix().to_4x4(); bm=bmesh.new()
for i in range(-15,16):
    w_=.42 if i%3==0 else .035; box(bm,(i*.62-w_/2,-10,-.01),(i*.62+w_/2,10,.01))
for i in range(-15,16):
    w_=.30 if i%4==0 else .035; box(bm,(-10,i*.62-w_/2,-.012),(10,i*.62+w_/2,.012))
GOBO=obj("gobo",bm,BEAM,smooth=False); GOBO.matrix_world=Matrix.Translation(-_L*7.+Vector((P.get("gx",.35),0,.0)))@_q; GOBO.visible_camera=False; GOBO.visible_glossy=False; GOBO.visible_diffuse=False
# ---------------------------------------------------------------- 時間表（影片秒）：段名、開始、結束；每段對到哪個錄影時刻寫在 INFO[段]["t0"]
HERO=robot("hero",bag=True); NC=54; LG,LR=[obj(n_,(lambda b_:(ball(b_,(-.057,0,.803),.058,0,seg=20),b_)[1])(bmesh.new()),mat(n_,hexc(h_),.4,emit=1.1),data=True) for n_,h_ in (("lamp_g","#00d45a"),("lamp_r","#ff1008"))]
CROWD=[robot(f"c{i:02d}") for i in range(NC)]
LAMP=[]; EYER={k:RP[k].copy() for k in ("eyes","xeyes")}; _er=mat("eye_r",hexc("#ff2a12"),.4,emit=3.2)      # 群體：還沒站穩的眼睛和燈都是紅的
for m_ in EYER.values(): m_.materials.clear(); m_.materials.append(_er)
for i in range(NC): o_=bpy.data.objects.new(f"lamp{i:02d}",LR); sc.collection.objects.link(o_); LAMP.append(o_)
SHOTS=[tuple(x) for x in INFO["shots"]]; END=SHOTS[-1][2]; OUT_END=int(round(END*FPS))+1
_BV=np.array([v.co[:] for v in RP["body"].vertices])
def touch(r,zh,sg):                             # 球心在身體座標高 zh 時，最近可以靠到多前（sg=1）或多後（−1）
    d2=_BV[:,1]**2+(_BV[:,2]-zh)**2; k=d2<r*r; return float((sg*_BV[k,0]+np.sqrt(r*r-d2[k])).max())
TOUCH={s:touch(.17,.30,s) for s in (1,-1)}
def ballpos(rec,t,th,sg,vin=5.6,vout=-.25,zh=.30):
    """撞擊前後都是拋物線；sg=1 從前面打來（往 −x），−1 從背後。"""
    q=samp(rec,th+.02); lean=q[2]; cx=sg*TOUCH[sg]; hx=q[0]-math.sin(lean)*zh+math.cos(lean)*cx; hz=q[1]+math.cos(lean)*zh+math.sin(lean)*cx; d=t-th
    if d<0: return hx-sg*vin*d,hz+.9*d-4.905*d*d
    tt=d; z0=hz; vz=.6; z=hz; x=hx+sg*vout*d
    for _ in range(6):
        tl=(vz+math.sqrt(vz*vz+2*9.81*max(0,z0-.17)))/9.81
        if tt<tl: z=z0+vz*tt-4.905*tt*tt; break
        tt-=tl; vz=.35*(9.81*tl-vz); z0=.17; z=.17
        if vz<.3: break
    return x,max(.17,z)
def showball(rec,t,hits):                       # 每一球各一顆；反彈後往鏡頭這邊滾，留在畫面裡，看得出是誰打倒它
    for o,(th,sg) in zip(BALLS,hits):
        d=t-th
        if -.75<d<4.: x,z=ballpos(rec,t,th,sg); dy=.66*(1-math.exp(-4.2*max(0,d-.11))); o.location=(x,-dy,z); o.rotation_euler=(dy/.17,-sg*d*4,0); o.hide_render=False
YS=[-1.60+.70*k for k in range(6)]
def extent(rec,t0,t1):                          # 一台在整段時間的前後緣
    lo,hi=9e9,-9e9
    for t in np.arange(t0,t1+.01,.12):
        q=samp(rec,t); hx=q[0]-math.sin(q[2])*.56; xs=[q[0],hx-.22,hx+.22]
        for k in (3,8):
            kx=q[0]+math.sin(q[k])*LT; ax=kx+math.sin(q[k+1])*LS; xs+=[kx,ax-.16,ax+.16]; sx=q[0]-math.sin(q[2])*.29; ex=sx+math.sin(q[k+3])*.15; xs+=[ex,ex+math.sin(q[k+4])*.24]
        lo=min(lo,min(xs)); hi=max(hi,max(xs))
    return lo,hi
def layout(recs,t0,t1,order):                   # 6 排，前後不重疊；order 前面的放近鏡頭
    X=[0.]*NC; Y=[0.]*NC; front=[0.]*6
    for j,i in enumerate(order):
        r_=j%6; lo,hi=extent(recs[i],t0,t1); x=front[r_]-hi-(.18*(r_%2) if j<6 else 0); X[i]=x; Y[i]=YS[r_]; front[r_]=x+lo-.20
    return X,Y
def mixed(n):                                   # 沒站起來的挑掙扎得最用力的兩台，一台排最前排、一台排第 3 排，觀眾才看得到「不是全部」
    o=list(INFO[n]["order"])
    if INFO[n]["standing_at_cut"]>NC/2: fl=sorted(o[INFO[n]["standing_at_cut"]:],key=lambda i:-float(np.abs(np.diff(D[n][i][40:165,:13],axis=0)).sum())); a_,b_=fl[:2]; o.remove(a_); o.remove(b_); o.insert(3,a_); o.insert(13,b_)
    return o
LAY={n:layout(D[n],INFO[n]["t0"],INFO[n]["t0"]+b-a,mixed(n)) for n,a,b in SHOTS if n in D and D[n].ndim==3}
cam=bpy.data.objects.new("cam",bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera=cam; cam.data.clip_start=.1
def look(p,g,lens,f=None,fs=4.5):
    cam.location=p; cam.rotation_euler=(Vector(g)-Vector(p)).to_track_quat("-Z","Y").to_euler(); cam.data.lens=lens
    cam.data.dof.use_dof=True; cam.data.dof.focus_distance=f or (Vector(g)-Vector(p)).length; cam.data.dof.aperture_fstop=fs
def cx(rec,t,wd=.30):                           # 身體前後緣的中點，前後平均讓鏡頭平穩
    v=[]
    for d in np.linspace(-wd,wd,13): lo,hi=extent(rec,max(0,t+d),max(0,t+d)); v.append((lo+hi)/2)
    return float(np.mean(v))
# 三分側視：看得到臉，也看得到前後動作；每幕（起點、終點、看的高度起訖、焦距）
CAM={"a":((1.75,-3.0,1.00),(1.95,-2.55,1.45),(.72,.50),50),"c":((2.55,-1.45,.34),(2.35,-1.95,.72),(.66,.86),50),"d":((1.95,-2.95,.80),(1.70,-2.95,1.00),(.62,.55),50),"e":((2.15,-2.05,.95),(2.0,-2.35,.70),(.70,.82),52),"g":((1.78,-3.24,.88),(2.0,-3.25,.98),(.70,.70),50),"k":((2.05,-3.0,.70),(1.9,-3.05,1.0),(.80,.64),56)}
def shot(T):
    n,a,b=next((s for s in SHOTS if T<s[2]),SHOTS[-1]); u=T-a; k=min(1,u/(b-a)); crowd=n in LAY; I=INFO[n] if n in INFO else {}
    show(HERO,not crowd); [show(r,crowd) for r in CROWD]; 
    for o in LAMP: o.hide_render=o.hide_viewport=not crowd
    
    for o in BALLS: o.hide_render=True; o.location=(0,0,-5)
    if n=="z":                                  # 放回起點，最後一格＝第 1 格
        n="a"; I=INFO["a"]; t=I["t0"]; dz=.10*max(0.,1-(u/(b-a-1/60))**2); k=0; u=0
    else: t=I["t0"]+u; dz=0.
    if crowd:
        X,Y=LAY[n]
        for i,r in enumerate(CROWD): place(r,D[n][i],t,X[i],Y[i]); up_=D[n][i][min(int(t*50),len(D[n][i])-1),18]>0; LAMP[i].data=LG if up_ else LR; r["eyes"].data,r["xeyes"].data=[(RP if up_ else EYER)[k_] for k_ in ("eyes","xeyes")]; LAMP[i].matrix_world=r["body"].matrix_world.copy()
        look((lerp(4.0,3.7,k),.15,lerp(3.55,3.35,k)),(-2.3,.15,.86),39,fs=5.6); return n,round(t,3)
    rec=D[n]; place(HERO,rec,t,0,0,blink=I.get("blink",-9)<u<I.get("blink",-9)+.12,dz=dz,bag=n=="k",ko=False if dz>0 else None); showball(rec,t,I.get("hits",[]))
    p0,p1,gz,ln=CAM[n]; c=cx(rec,t)+.07; look((c+lerp(p0[0],p1[0],k),lerp(p0[1],p1[1],k),lerp(p0[2],p1[2],k)),(c,0,lerp(gz[0],gz[1],k)),ln,fs=2.8)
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

