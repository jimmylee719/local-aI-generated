"""奧林帕斯山幾個鏡位的快速試片：blender … -P peaktest.py -- 輸出"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import craft_peaks as K
from mathutils import Vector as V3
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
a = K.Olympus(); a.check(); print("TRIS 聖母峰腳下", round(a.ground(*a.EV), 2)); st = K.mars(a)
sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 12; sc.eevee.use_raytracing = True; sc.view_settings.view_transform = "AgX"
try: sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError: pass
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; sc.render.resolution_x, sc.render.resolution_y = 960, 540; cam.data.clip_start, cam.data.clip_end = 1, 6000
import json
for i, (p, t, l, T) in enumerate(json.loads(sys.argv[-1])):
    cam.location, cam.data.lens = p, l; cam.rotation_euler = (V3(t) - V3(p)).to_track_quat("-Z", "Y").to_euler(); st(T)
    sc.render.filepath = f"{sys.argv[-2]}_{i}.png"; bpy.ops.render.render(write_still=True)
