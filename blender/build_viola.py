# v2.20 Viola, the ghost student with the candle: the ORIGINAL "Chill girl" model, untouched.
#
#   "Chill girl" by onurdk1 (https://sketchfab.com/3d-models/chill-girl-c7110840ed40400d978af7e0283d61f2),
#   CC BY 4.0. Source file chill_girl.glb (repo root, not committed).
#
# Nothing of the model is changed: every vertex, UV, normal, texture and the sculpted pose stay as
# they are in the source (no decimation, no re-UV, no bake, no colour grade, no leg straightening).
# What is added:
#   - an armature on a scaled root (the mesh data keeps its own units; the root scales her to 1.62 m
#     and lifts her feet to the floor). Upper body only: Pelvis, Spine, Chest, Neck, Head, HairBack.
#     The legs and skirt ride rigidly on the pelvis (a ghost glides; her sculpted stance never bends).
#     Arms and hands stay with the chest, holding the cup.
#   - a candle standing in her cup (separate mesh: wax + wick + an emissive flame on its own bone).
#   - clips Idle, Walk (a glide), LookBack, Turn, Point.
# The raw export is then packed with gltfpack (meshopt compression, 16-bit positions/UVs, no
# simplification, textures copied as they are) by scripts/pack_viola.sh.
#
#   /Applications/Blender.app/Contents/MacOS/Blender -b --factory-startup -P blender/build_viola.py [-- --no-render]
import bpy, math, os, sys
from mathutils import Vector, Matrix

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC = os.path.join(ROOT, "chill_girl.glb")
WORK = os.path.join(ROOT, "blender", "work")
RAW = os.path.join(WORK, "viola_raw.glb")
PREV = os.environ.get("VIOLA_PREV", os.path.join(ROOT, "blender", "previews"))
NO_RENDER = "--no-render" in sys.argv
os.makedirs(WORK, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=SRC)
scn = bpy.context.scene
meshes = [o for o in scn.objects if o.type == 'MESH']
# the Sketchfab empties carry identity transforms (checked): drop them, keep the mesh objects as they are
# the Sketchfab empties only turn Y-up into Z-up: bake that turn into the coordinates (a rotation, the
# shape is identical; custom normals are turned with it), so the measurements below match the source
print("    source node rotation", tuple(round(math.degrees(a), 1) for a in meshes[0].matrix_world.to_euler()), "scale", tuple(round(x, 4) for x in meshes[0].matrix_world.to_scale()))
for o in meshes:
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
for e in [x for x in scn.objects if x.type == 'EMPTY']:
    bpy.data.objects.remove(e)
bpy.ops.object.select_all(action='DESELECT')
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

zmin, zmax = 1e9, -1e9
for o in meshes:
    for v in o.data.vertices:
        z = (o.matrix_world @ v.co).z
        zmin = min(zmin, z); zmax = max(zmax, z)
H = zmax - zmin
S = 1.62 / H
print("    source height", round(H, 4), "floor", round(zmin, 4), "scale", round(S, 4), "verts", sum(len(o.data.vertices) for o in meshes))
assert all(o.matrix_world == Matrix.Identity(4) for o in meshes), "source objects are expected to sit at identity"

# all measurements below are the source's own (same numbers as blender/build_sekar.py, 1.1805 tall)
CUP = Vector((0.00616, -0.14485))
CUP_TOP = 0.897

# ---------------------------------------------------------------- candle (its own mesh)
def mat(name, color, emit=None, rough=0.6):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission"].default_value = (*emit, 1)
        if "Emission Strength" in b.inputs:
            b.inputs["Emission Strength"].default_value = 3.0
    return m

import bmesh
cme = bpy.data.meshes.new("ViolaCandle"); candle = bpy.data.objects.new("ViolaCandle", cme)
scn.collection.objects.link(candle)
cme.materials.append(mat("ViolaWax", (0.80, 0.76, 0.66), rough=0.45))
cme.materials.append(mat("EmitViolaFlame", (1.0, 0.62, 0.22), emit=(1.0, 0.55, 0.18), rough=1.0))
bm = bmesh.new()
def cyl(r, z0, z1, mi, seg=14):
    ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=z1 - z0)
    for v in ret["verts"]:
        v.co += Vector((CUP.x, CUP.y, (z0 + z1) / 2))
    for f in {f for v in ret["verts"] for f in v.link_faces}:
        f.material_index = mi
cyl(0.0125, 0.858, 0.925, 0)                  # wax, standing in the cup (the cup's rim is at 0.897)
cyl(0.0012, 0.925, 0.934, 0, seg=6)           # wick
fl = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=7, radius=0.006)
for v in fl["verts"]:
    v.co = Vector((v.co.x, v.co.y, v.co.z * 2.1 if v.co.z > 0 else v.co.z)) + Vector((CUP.x, CUP.y, 0.943))
for f in {f for v in fl["verts"] for f in v.link_faces}:
    f.material_index = 1
bm.to_mesh(cme); bm.free()
for p in cme.polygons:
    p.use_smooth = True

# ---------------------------------------------------------------- armature
arm_data = bpy.data.armatures.new("ViolaRig")
arm = bpy.data.objects.new("ViolaRig", arm_data)
scn.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm_data.edit_bones
def bone(n, h, t, parent=None, connect=False):
    b = eb.new(n); b.head = Vector(h); b.tail = Vector(t)
    if parent:
        b.parent = eb[parent]; b.use_connect = connect
    return b
z0 = zmin
bone("Root", (0, 0, z0), (0, 0, z0 + 0.06))
bone("Pelvis", (0, 0.0, 0.600), (0, 0.0, 0.690), "Root")
bone("Spine", (0, 0.0, 0.690), (0, 0.004, 0.790), "Pelvis", True)
bone("Chest", (0, 0.004, 0.790), (0, -0.012, 0.950), "Spine", True)
bone("Neck", (0, -0.012, 0.950), (0, -0.030, 1.010), "Chest", True)
bone("Head", (0, -0.030, 1.010), (0, -0.026, 1.175), "Neck", True)
bone("HairBack", (0, 0.060, 0.990), (0, 0.085, 0.760), "Chest")
bone("Flame", (CUP.x, CUP.y, 0.936), (CUP.x, CUP.y, 0.960), "Chest")
segs = {b.name: (b.head.copy(), b.tail.copy()) for b in eb}
bpy.ops.object.mode_set(mode='OBJECT')
# the root object scales her to 1.62 m and stands her on the floor; the mesh data is not touched
arm.scale = (S, S, S)
arm.location = (0, 0, -z0 * S)

def sd(p, a, b):
    ab = b - a; l2 = ab.length_squared
    t = 0.0 if l2 < 1e-10 else max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

def weights(p):
    """rigid where the sculpt cannot bend cleanly, smooth ramps where it turns (waist, neck)"""
    if p.z > 0.755 and (abs(p.x) > 0.092 or p.y < -0.08) and p.z < 0.98:
        return {"Chest": 1.0}                                     # arms, hands, the cup
    if p.z < 0.66:
        return {"Pelvis": 1.0}                                    # legs, shoes, skirt: one piece
    if p.z < 0.80:
        w = {b: 1.0 / (sd(p, *segs[b]) ** 3 + 0.0004) for b in ("Pelvis", "Spine", "Chest")}
        t = max(0.0, min(1.0, (0.70 - p.z) / 0.04))              # fade into the rigid skirt below
        tot = sum(w.values()); w = {k: x / tot * (1 - t) for k, x in w.items()}; w["Pelvis"] += t
        return w
    if p.y > 0.08 and p.z < 1.0:                                  # hair down the back
        t = max(0.0, min(1.0, (0.96 - p.z) / 0.14))
        return {"Chest": 0.55 * (1 - t) + 0.25 * t, "HairBack": 0.75 * t, "Head": 0.45 * (1 - t)}
    if p.z > 0.88 and abs(p.x) > 0.042 and p.z < 1.04:            # locks beside the neck: a long, soft ramp
        t = max(0.0, min(1.0, (p.z - 0.88) / 0.16))
        return {"Chest": (1 - t) ** 2, "Neck": 2 * t * (1 - t), "Head": t * t}
    if p.z > 0.93:                                                # neck up: a smooth ramp by height
        t = min(1.0, (p.z - 0.93) / 0.065)
        return {"Chest": (1 - t) ** 2, "Neck": 2 * t * (1 - t), "Head": t * t}
    return {"Chest": 1.0}

def skin(o, fn):
    groups = {n: o.vertex_groups.new(name=n) for n in segs}
    buckets = {}
    for v in o.data.vertices:
        w = fn(v)
        top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
        tot = sum(x for _, x in top) or 1.0
        for b, x in top:
            if x > 1e-4:
                buckets.setdefault((b, round(x / tot, 4)), []).append(v.index)
    for (b, x), idx in buckets.items():
        groups[b].add(idx, x, 'REPLACE')
    # the mesh's own coordinates are the armature's local coordinates: the root's scale and lift
    # apply to it like to the bones (the vertex data itself stays the source's)
    o.parent = arm
    o.matrix_parent_inverse = Matrix.Identity(4)
    md = o.modifiers.new("Armature", 'ARMATURE'); md.object = arm

bpy.context.view_layer.update()
for o in meshes:
    skin(o, lambda v: weights(v.co))
    print("    skinned", o.name, len(o.data.vertices))
skin(candle, lambda v: {"Flame": 1.0} if v.co.z > 0.9345 and (Vector((v.co.x, v.co.y)) - CUP).length < 0.008 else {"Chest": 1.0})

# ---------------------------------------------------------------- animation
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones
for b in pb:
    b.rotation_mode = 'XYZ'

def rot(name, rx=0.0, ry=0.0, rz=0.0):
    b = arm.data.bones[name]
    mr = b.matrix_local.to_3x3()
    mw = Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rx, 3, 'X')
    pb[name].rotation_euler = (mr.inverted() @ mw @ mr).to_euler('XYZ')

def loc(name, x=0.0, y=0.0, z=0.0):
    b = arm.data.bones[name]
    pb[name].location = b.matrix_local.to_3x3().inverted() @ Vector((x, y, z))

def flick(u, k=1.0):
    a = math.sin(u * 2 * math.pi * 7) * 0.5 + math.sin(u * 2 * math.pi * 13 + 1.3) * 0.3 + math.sin(u * 2 * math.pi * 23 + 0.4) * 0.2
    pb["Flame"].scale = (1 - 0.08 * a * k, 1 + 0.22 * a * k, 1 - 0.08 * a * k)
    rot("Flame", 0.05 * math.sin(u * 2 * math.pi * 5) * k, 0, 0.06 * math.sin(u * 2 * math.pi * 3 + 0.7) * k)

def reset():
    for b in pb:
        b.location = (0, 0, 0); b.rotation_euler = (0, 0, 0); b.scale = (1, 1, 1)

def key(f):
    for b in pb:
        b.keyframe_insert("rotation_euler", frame=f)
        if b.name in ("Pelvis", "Root"):
            b.keyframe_insert("location", frame=f)
        if b.name == "Flame":
            b.keyframe_insert("scale", frame=f)

def action(name, n, fn, step=2):
    act = bpy.data.actions.new(name); act.use_fake_user = True
    arm.animation_data_create(); arm.animation_data.action = act
    for f in list(range(0, n, step)) + [n]:
        reset(); fn(f / n); key(f + 1)
    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'BEZIER'; kp.handle_left_type = kp.handle_right_type = 'AUTO_CLAMPED'
    tr = arm.animation_data.nla_tracks.new(); tr.name = name
    st = tr.strips.new(name, 1, act); st.action_frame_end = n + 1
    arm.animation_data.action = None

TAU = 2 * math.pi

def stand(u, sway=1.0):
    """a slow sway, a little too slow; she floats a finger's width above the floor"""
    s = math.sin(u * TAU)
    loc("Root", 0, 0, 0.012 + 0.004 * math.sin(u * TAU * 2))
    rot("Pelvis", 0, 0, 0.015 * s * sway)
    rot("Spine", 0.0, 0, -0.01 * s)
    rot("Chest", 0.01 * math.sin(u * TAU * 2), 0, -0.012 * s)
    rot("Neck", -0.02, 0, 0)
    rot("Head", -0.02 + 0.015 * math.sin(u * TAU + 1), 0.04 * s, 0)
    rot("HairBack", -0.03 * s, 0.02 * s, 0)

def pose_idle(u):
    stand(u); flick(u)

def pose_walk(u):
    """a ghost's walk: she glides, the body rocks gently, the candle held steady"""
    ph = u * TAU
    s = math.sin(ph)
    loc("Root", 0, 0, 0.02 + 0.008 * math.cos(2 * ph))
    rot("Pelvis", 0.03, 0.015 * s, 0.03 * s)
    rot("Spine", 0.02, -0.01 * s, -0.02 * s)
    rot("Chest", 0.0, -0.01 * s, -0.015 * s)
    rot("Neck", -0.02, 0, 0.015 * s)
    rot("Head", -0.03, 0, 0.02 * s)
    rot("HairBack", 0.05 + 0.03 * math.cos(2 * ph), 0.02 * s, 0)
    flick(u, 1.6)

def pose_lookback(u):
    e = math.sin(min(1.0, u / 0.35) * math.pi / 2) if u < 0.75 else math.cos((u - 0.75) / 0.25 * math.pi / 2)
    stand(u, 0.4)
    rot("Pelvis", 0, 0, -0.05 * e)
    rot("Spine", 0.0, 0, -0.04 * e)
    rot("Chest", 0.0, 0, -0.07 * e)
    rot("Neck", -0.06 * e, 0, -0.24 * e)
    rot("Head", -0.04 * e, 0.05 * e, -0.30 * e)
    flick(u)

def pose_turn(u):
    stand(u, 0.2)
    if u < 0.3:
        e = 0.0
    elif u < 0.36:
        e = (u - 0.3) / 0.06
    elif u < 0.8:
        e = 1.0 + 0.04 * math.sin((u - 0.36) * 60)
    else:
        e = 1.0 - (u - 0.8) / 0.2
    rot("Neck", -0.02 - 0.07 * e, 0, 0)
    rot("Head", -0.02 - 0.13 * e, 0.14 * e, 0)
    flick(u, 1 + e)

def pose_point(u):
    """both hands hold the candle: she looks hard to her left, leans that way and nods"""
    e = math.sin(min(1.0, u / 0.3) * math.pi / 2) if u < 0.8 else math.cos((u - 0.8) / 0.2 * math.pi / 2)
    nod = math.sin(max(0.0, u - 0.4) / 0.3 * math.pi) if 0.4 < u < 0.7 else 0.0
    stand(u, 0.3)
    rot("Pelvis", 0, 0, 0.05 * e)
    rot("Spine", 0.0, 0, 0.03 * e)
    rot("Chest", 0.02 * nod, 0, 0.06 * e)
    rot("Neck", -0.04 + 0.08 * nod, 0, 0.20 * e)
    rot("Head", -0.04 + 0.12 * nod, -0.04 * e, 0.26 * e)
    flick(u)

scn.render.fps = 30
action("Idle", 150, pose_idle, 2)
action("Walk", 60, pose_walk, 2)
action("LookBack", 90, pose_lookback, 2)
action("Turn", 75, pose_turn, 1)
action("Point", 75, pose_point, 2)
reset()
bpy.ops.object.mode_set(mode='OBJECT')

# ---------------------------------------------------------------- export (raw; packed afterwards)
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True); candle.select_set(True)
for o in meshes:
    o.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.export_scene.gltf(
    filepath=RAW, export_format='GLB', export_yup=True, use_selection=True,
    export_normals=True, export_skins=True, export_animations=True, export_nla_strips=True,
    export_bake_animation=True, export_image_format='AUTO', export_def_bones=False,
    export_colors=False, export_tangents=False, export_texcoords=True,
)
print("    exported", RAW, round(os.path.getsize(RAW) / 1048576, 2), "MB")

# ---------------------------------------------------------------- previews
if not NO_RENDER:
    os.makedirs(PREV, exist_ok=True)
    scn.render.engine = 'BLENDER_EEVEE'
    scn.eevee.taa_render_samples = 32
    scn.render.resolution_x = 720; scn.render.resolution_y = 1080
    world = bpy.data.worlds.new("w"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.013, 0.016, 1)
    def light(n, t, loc_, e, col=(1, 1, 1), size=1.0):
        L = bpy.data.lights.new(n, t); L.energy = e; L.color = col
        if t == 'AREA':
            L.size = size
        ob = bpy.data.objects.new(n, L); ob.location = loc_; scn.collection.objects.link(ob)
        ob.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc_)).to_track_quat('-Z', 'Y').to_euler()
    light("key", 'AREA', (1.4, -2.2, 2.4), 170, (0.95, 0.95, 1.0), 1.5)
    light("rim", 'AREA', (-1.6, 1.8, 2.0), 160, (0.6, 0.7, 1.0), 1.0)
    light("candle", 'POINT', (0.0, -0.35, 1.3), 6, (1.0, 0.6, 0.25))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scn.collection.objects.link(cam); scn.camera = cam
    cam.data.lens = 55
    shots = [("viola_idle_front", "Idle", 40, (0.0, -3.6, 1.05), (0, 0, 0.95)),
             ("viola_idle_34", "Idle", 80, (2.2, -2.8, 1.2), (0, 0, 0.95)),
             ("viola_walk_34", "Walk", 20, (2.4, -2.6, 1.1), (0, 0, 0.95)),
             ("viola_lookback", "LookBack", 45, (-1.6, -3.2, 1.2), (0, 0, 0.95)),
             ("viola_point", "Point", 40, (0.6, -3.0, 1.2), (0, 0, 0.95)),
             ("viola_turn", "Turn", 45, (0.0, -2.2, 1.45), (0, 0, 1.3)),
             ("viola_back", "Idle", 10, (0.4, 3.4, 1.1), (0, 0, 0.95)),
             ("viola_portrait", "Idle", 40, (0.22, -1.2, 1.50), (0, -0.05, 1.47))]
    for name, clip, frame, cp, tgt in shots:
        for tr in arm.animation_data.nla_tracks:
            tr.mute = tr.name != clip
        scn.frame_set(frame + 1)
        cam.location = cp
        cam.rotation_euler = (Vector(tgt) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scn.render.filepath = os.path.join(PREV, name + ".png")
        bpy.ops.render.render(write_still=True)
print("done")
