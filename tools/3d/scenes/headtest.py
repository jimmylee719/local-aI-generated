"""女孩頭部快速試片：blender -b --factory-startup -noaudio -P headtest.py -- 輸出.png"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import bpy
import craft_giants as G, craft_girl as L, craft_people as P
from mathutils import Vector as V3
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
a = L.Girl(); a.update(3.2); a.gul.hide_render = True; [setattr(o,'hide_render',True) for o in a.gul.children_recursive]; bpy.context.view_layer.update()
P.sky([(0., (.74, .70, .60)), (.26, (.30, .47, .68)), (.8, (.08, .19, .42))], (.34, .78, .56), 5.4, (1., .87, .68), .62, ((-.75, -.45, .40), 2.0, (.72, .84, 1.)))
sc = bpy.context.scene; sc.render.engine = "BLENDER_EEVEE"; sc.eevee.taa_render_samples = 24; sc.eevee.use_raytracing = True; sc.view_settings.view_transform = "AgX"
sc.view_settings.look = next(i.identifier for i in type(sc.view_settings).bl_rna.properties["look"].enum_items if "Medium High" in i.identifier) if False else sc.view_settings.look
try: sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError: pass
cam = bpy.data.objects.new("c", bpy.data.cameras.new("c")); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 70; sc.render.resolution_x = sc.render.resolution_y = 640
h = a.head.matrix_world
for i, d in enumerate(((0, 1, 0), (.75, .8, -.1), (1, .05, 0), (.45, .9, -.35))):
    c = h @ V3((0, .01, .095)); v = (h.to_3x3() @ V3(d)).normalized(); cam.location = c + v * 4.6; cam.rotation_euler = v.to_track_quat("Z", "Y").to_euler()
    sc.render.filepath = f"{sys.argv[-1]}_{i}.png"; bpy.ops.render.render(write_still=True)
