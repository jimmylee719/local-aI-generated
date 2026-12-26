#!/usr/bin/env python3
"""白底單一物件圖 → 遊戲用 .glb（TripoSR，MIT），在 16GB Apple Silicon 上跑。

用法：
  ~/ai-studio/3d-env/bin/python -I img2glb.py 圖.png 輸出.glb --size 2.2x0.8x0.9 --faces 8000 [--tex 1024] [--preview 預覽.png]

做的事：
1. 去背：從圖片四邊往內把接近白色的像素填成透明（物件有深色描邊時很準），物件縮到畫面 85%，墊 50% 灰底（TripoSR 的輸入格式）。
2. TripoSR 重建（MPS，失敗自動改 CPU），marching cubes 解析度 256。
3. 減面到 --faces 以下（fast-simplification），再烘焙一張 --tex 大小的貼圖（xatlas 展 UV＋moderngl）。
4. 轉成 Godot 座標：Y 朝上、正面朝 -Z；依 --size（寬x深x高，公尺）的「高」等比縮放；原點放在底部中心。
5. 輸出 .glb（貼圖包在裡面），可選輸出 4 個角度的預覽圖。
"""
import argparse, os, sys, time

if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] not in ("-h", "--help") and os.environ.get("STUDIO_LOCK_HELD") != "1":
    # 全機一次只跑一個大程式：自己去排隊（tools/heavy.py），輪到了再重新執行這支
    os.execv("/usr/bin/python3", ["python3", "-I", os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "heavy.py"),
                                  "--free", sys.executable, "-I", os.path.abspath(__file__), *sys.argv[1:]])

import numpy as np
import torch
import trimesh
from PIL import Image

STUDIO = os.environ.get("AI_STUDIO", os.path.expanduser("~/ai-studio"))
sys.path.insert(0, os.path.join(STUDIO, "vendor", "TripoSR"))
import types  # noqa: E402
sys.modules.setdefault("rembg", types.ModuleType("rembg"))  # 不用 rembg（會另外下載模型）；去背由下面的 remove_white_bg 處理
from tsr.system import TSR  # noqa: E402
from tsr.utils import resize_foreground  # noqa: E402
from tsr.bake_texture import bake_texture  # noqa: E402
import tsr.models.isosurface as iso  # noqa: E402
from torchmcubes import marching_cubes  # noqa: E402

iso.marching_cubes = marching_cubes
_orig_forward = iso.MarchingCubeHelper.forward


def _forward_cpu(self, level):  # torchmcubes 沒有 MPS 版：一律在 CPU 做 marching cubes
    self.mc_func = lambda lv, t: marching_cubes(lv.cpu(), t)
    return _orig_forward(self, level)


iso.MarchingCubeHelper.forward = _forward_cpu

ap = argparse.ArgumentParser()
ap.add_argument("image"); ap.add_argument("out")
ap.add_argument("--size", required=True, help="寬x深x高（公尺），例如 2.2x0.8x0.9")
ap.add_argument("--faces", type=int, default=8000)
ap.add_argument("--tex", type=int, default=1024)
ap.add_argument("--res", type=int, default=256)
ap.add_argument("--white", type=int, default=235, help="去背時視為白色的門檻")
ap.add_argument("--preview")
ap.add_argument("--fit", choices=["height", "stretch"], default="stretch", help="height＝依高度等比縮放；stretch＝拉成 --size 的寬深高")
ap.add_argument("--no-align", action="store_true", help="不做偏航對齊")
ap.add_argument("--yaw", type=float, default=0, help="先繞 Y 軸轉幾度（來源圖從左前方 45° 拍就試 45 或 -45）")
a = ap.parse_args()
W_, D_, H_ = [float(x) for x in a.size.lower().split("x")]
t0 = time.time()


def remove_white_bg(im):
    from skimage.segmentation import flood
    rgb = np.asarray(im.convert("RGB")).astype(np.int16)
    white = (rgb.min(-1) >= a.white)
    bg = np.zeros(white.shape, bool)
    h, w = white.shape
    for y, x in [(0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)] + [(0, i) for i in range(0, w, 64)] + [(h - 1, i) for i in range(0, w, 64)] \
            + [(i, 0) for i in range(0, h, 64)] + [(i, w - 1) for i in range(0, h, 64)]:
        if white[y, x] and not bg[y, x]:
            bg |= flood(white.astype(np.uint8), (y, x))
    rgba = np.dstack([rgb.astype(np.uint8), np.where(bg, 0, 255).astype(np.uint8)])
    return Image.fromarray(rgba, "RGBA")


img = remove_white_bg(Image.open(a.image))
img = resize_foreground(img, 0.85)
arr = np.asarray(img).astype(np.float32) / 255.0
arr = arr[:, :, :3] * arr[:, :, 3:4] + (1 - arr[:, :, 3:4]) * 0.5
inp = Image.fromarray((arr * 255).astype(np.uint8))
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
inp.save(os.path.splitext(a.out)[0] + "_input.png")

device = "mps" if torch.backends.mps.is_available() else "cpu"
model = TSR.from_pretrained(os.path.join(STUDIO, "models-3d", "TripoSR"), config_name="config.yaml", weight_name="model.ckpt")
model.renderer.set_chunk_size(8192)
model.to(device)
with torch.no_grad():
    codes = model([inp], device=device)
    mesh = model.extract_mesh(codes, True, resolution=a.res)[0]
print(f"重建完成 {time.time() - t0:.0f}s，原始 {len(mesh.faces)} 面", flush=True)

# 只留最大的一塊（去掉漂浮的碎片）
parts = mesh.split(only_watertight=False)
if len(parts) > 1:
    mesh = max(parts, key=lambda m: len(m.faces))
if len(mesh.faces) > a.faces:
    import fast_simplification
    v, f = fast_simplification.simplify(mesh.vertices.astype(np.float32), mesh.faces.astype(np.int32), target_reduction=1 - a.faces / len(mesh.faces))
    mesh = trimesh.Trimesh(v, f, process=True)
print(f"減面後 {len(mesh.faces)} 面", flush=True)

model.to("cpu")  # 官方的烘焙程式假設在 CPU 上
bake = bake_texture(mesh, model, codes[0].cpu(), a.tex)
tex = Image.fromarray((bake["colors"] * 255.0).astype(np.uint8)).transpose(Image.FLIP_TOP_BOTTOM)
verts = mesh.vertices[bake["vmapping"]]
out = trimesh.Trimesh(verts, bake["indices"], process=False)
out.visual = trimesh.visual.TextureVisuals(uv=bake["uvs"], image=tex)

# TripoSR 座標 → Y 朝上（與官方 to_gradio_3d_orientation 相同），再轉 180° 讓正面朝 -Z（Godot 的前方）
R = trimesh.transformations
out.apply_transform(R.rotation_matrix(-np.pi / 2, [1, 0, 0]))
out.apply_transform(R.rotation_matrix(np.pi / 2, [0, 1, 0]))
out.apply_transform(R.rotation_matrix(np.pi, [0, 1, 0]))
if a.yaw:  # 來源圖是斜角拍時，先把已知的拍攝角度轉回來
    out.apply_transform(R.rotation_matrix(np.radians(a.yaw), [0, 1, 0]))
if not a.no_align:
    # 偏航對齊：把底面投影的最小外接矩形轉正（只轉 -45°~45°，保留原本的正面方向）
    from trimesh.bounds import oriented_bounds_2D
    T2, _ = oriented_bounds_2D(out.vertices[:, [0, 2]])
    ang = np.arctan2(T2[1, 0], T2[0, 0])
    ang = (ang + np.pi / 4) % (np.pi / 2) - np.pi / 4
    out.apply_transform(R.rotation_matrix(ang, [0, 1, 0]))
ext = out.bounds[1] - out.bounds[0]
if a.fit == "stretch":  # 直接拉成檔名的寬、深、高（玩具風物件適用）
    out.apply_transform(np.diag([W_ / ext[0], H_ / ext[1], D_ / ext[2], 1.0]))
else:
    out.apply_scale(H_ / ext[1])
b = out.bounds
out.apply_translation([-(b[0][0] + b[1][0]) / 2, -b[0][1], -(b[0][2] + b[1][2]) / 2])
os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
out.export(a.out)
e = out.bounds[1] - out.bounds[0]
print(f"輸出 {a.out}：{len(out.faces)} 面，實際大小 寬{e[0]:.2f} x 深{e[2]:.2f} x 高{e[1]:.2f} m（目標 {W_}x{D_}x{H_}），總時間 {time.time() - t0:.0f}s")

if a.preview:
    import matplotlib; matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection
    uv = out.visual.uv; t = np.asarray(tex.convert("RGB")) / 255.0; th, tw = t.shape[:2]
    fuv = uv[out.faces].mean(1)
    fc = t[np.clip(((1 - fuv[:, 1]) * (th - 1)).astype(int), 0, th - 1), np.clip((fuv[:, 0] * (tw - 1)).astype(int), 0, tw - 1)]
    fig = plt.figure(figsize=(16, 4.4))
    tri = out.vertices[out.faces][:, :, [0, 2, 1]] * np.array([1, -1, 1])  # 畫圖用 z 朝上；-Z 正面朝向觀看者
    lim = max(e) / 2 * 1.1
    for i, (az, name) in enumerate([(-90, "正面 (-Z)"), (-45, "斜前"), (0, "側面"), (90, "背面")]):
        ax = fig.add_subplot(1, 4, i + 1, projection="3d")
        ax.add_collection3d(Poly3DCollection(tri, facecolors=fc, edgecolors="none"))
        ax.set_xlim(-lim, lim); ax.set_ylim(-lim, lim); ax.set_zlim(0, 2 * lim); ax.set_box_aspect((1, 1, 1))  # 等比例，不然高度會被壓扁
        ax.view_init(elev=20, azim=az); ax.set_axis_off(); ax.set_title(name, fontname="PingFang TC")
    plt.tight_layout(); plt.savefig(a.preview, dpi=90)
