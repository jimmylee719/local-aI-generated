"""Put an animated character's feet on the origin for every clip (game ground = 0).

Game engines stand a character's origin on the floor. If the feet hang below the origin the
character sinks into the ground; if one clip's lowest pose is higher than another's, it floats.
This measures the lowest point of every frame of every action, then moves that action's root
bones (unparented bones) so its lowest point is exactly 0. Each clip is fixed on its own.

Usage:
  Blender -b --factory-startup --disable-autoexec IN.blend -P ground_to_origin.py -- ARMATURE OUT.blend OUT.glb
Saves a new .blend and .glb (never overwrites the input). Objects in a collection named
glTF_not_exported are skipped. Fur shells named FurShell* are ignored when measuring (outer
shells hang below the paw); everything else counts.
"""
import bpy, sys, os
from mathutils import Vector

args = sys.argv[sys.argv.index("--") + 1:]
ARM, OUT_BLEND, OUT_GLB = args[0], os.path.abspath(args[1]), os.path.abspath(args[2])
sc = bpy.context.scene
arm = bpy.data.objects[ARM]
SKIP = "glTF_not_exported"
export_meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render
                 and not any(c.name == SKIP for c in o.users_collection)]
measure = [o for o in export_meshes if not o.name.startswith("FurShell")] or export_meshes


def use(act):
    arm.animation_data.action = act
    if act.slots:
        arm.animation_data.action_slot = act.slots[0]


def lowest(act):
    use(act)
    f0, f1 = int(act.frame_range[0]), int(act.frame_range[1])
    lo = 1e9
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        dg = bpy.context.evaluated_depsgraph_get()
        for o in measure:
            e = o.evaluated_get(dg)
            m = e.to_mesh()
            if m.vertices:
                lo = min(lo, min((o.matrix_world @ v.co).z for v in m.vertices))
            e.to_mesh_clear()
    return lo


def shift(act, dz):
    """Move every root bone of this action by dz metres along world Z."""
    cb = act.layers[0].strips[0].channelbag(act.slots[0])
    inv = arm.matrix_world.to_3x3().inverted()
    for b in arm.data.bones:
        if b.parent is not None:
            continue
        d = b.matrix_local.to_3x3().inverted() @ (inv @ Vector((0, 0, dz)))
        for i in range(3):
            path = f'pose.bones["{b.name}"].location'
            fc = cb.fcurves.find(path, index=i)
            if fc is None:
                fc = cb.fcurves.new(path, index=i, group_name=b.name)
                fc.keyframe_points.insert(act.frame_range[0], arm.pose.bones[b.name].location[i])
            for k in fc.keyframe_points:
                k.co.y += d[i]
                k.handle_left.y += d[i]
                k.handle_right.y += d[i]


actions = [a for a in bpy.data.actions if a.layers and a.slots]
first = arm.animation_data.action
for act in actions:
    lo = lowest(act)
    shift(act, -lo)
    print(f"{act.name}: lowest {lo:+.4f} m -> moved {-lo:+.4f} m, now {lowest(act):+.4f} m")
if first:
    use(first)

bpy.ops.wm.save_as_mainfile(filepath=OUT_BLEND, copy=True)
bpy.ops.object.select_all(action="DESELECT")
for o in export_meshes + [arm]:
    o.select_set(True)
bpy.ops.export_scene.gltf(filepath=OUT_GLB, export_format="GLB", use_selection=True, export_apply=True,
                          export_yup=True, export_animations=True, export_animation_mode="ACTIONS",
                          export_force_sampling=True, export_def_bones=True)
print("saved", OUT_BLEND, OUT_GLB, os.path.getsize(OUT_GLB))
