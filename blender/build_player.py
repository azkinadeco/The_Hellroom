"""
Headless Blender pipeline to convert chill_girl.glb into an optimized,
cup-removed, rigged, animated player character GLB for The Hellroom (Three.js).

Usage:
  "/Applications/Blender.app/Contents/MacOS/Blender" -b --factory-startup -P blender/build_player.py [-- --no-render]
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Euler, Matrix

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NO_RENDER = "--no-render" in ARGS

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC_GLB = os.path.join(ROOT, "chill_girl.glb")
OUT_GLB = os.path.join(ROOT, "assets", "models", "player_girl.glb")
PREVIEW_DIR = os.path.join(ROOT, "blender", "previews")
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)

print("[1/6] Importing source GLB...")
bpy.ops.import_scene.gltf(filepath=SRC_GLB)
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
assert meshes, "No mesh found in chill_girl.glb"

# Unparent keeping world transforms, apply transforms, join into single mesh
bpy.ops.object.select_all(action='DESELECT')
for m in meshes:
    m.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if len(meshes) > 1:
    bpy.ops.object.join()

obj = bpy.context.active_object
obj.name = "PlayerGirl"

# Delete leftover empty parent nodes
for o in list(bpy.context.scene.objects):
    if o != obj:
        bpy.data.objects.remove(o, do_unlink=True)

# Rotate mesh vertices directly by 180 deg around Z via bmesh so she is GUARANTEED
# to face +Y in Blender (-> -Z in Three.js, matching player.yaw = 0)!
bm_rot = bmesh.new()
bm_rot.from_mesh(obj.data)
bmesh.ops.rotate(bm_rot, cent=(0.0, 0.0, 0.0), matrix=Matrix.Rotation(math.pi, 3, 'Z'), verts=bm_rot.verts)
bm_rot.to_mesh(obj.data)
bm_rot.free()

# Normalize: feet at Z=0, height = 1.65m, centered X/Y
verts_co = [v.co for v in obj.data.vertices]
min_x = min(v.x for v in verts_co); max_x = max(v.x for v in verts_co)
min_y = min(v.y for v in verts_co); max_y = max(v.y for v in verts_co)
min_z = min(v.z for v in verts_co); max_z = max(v.z for v in verts_co)
cx, cy = (min_x + max_x) * 0.5, (min_y + max_y) * 0.5
sc = 1.65 / max(max_z - min_z, 1e-4)
obj.location = (-cx * sc, -cy * sc, -min_z * sc)
obj.scale = (sc, sc, sc)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

print(f"[2/6] Welding & decimating ({len(obj.data.polygons)} raw polys)...")
bm = bmesh.new()
bm.from_mesh(obj.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0006)
bm.to_mesh(obj.data)
bm.free()

# Decimate to ~28,000 tris for smooth 60 FPS on desktop & mobile while preserving detail
target_polys = 28000
ratio = min(1.0, target_polys / max(1, len(obj.data.polygons)))
mod = obj.modifiers.new("Decimate", 'DECIMATE')
mod.ratio = ratio
mod.use_collapse_triangulate = True
bpy.ops.object.modifier_apply(modifier="Decimate")
print(f"    Optimized mesh: {len(obj.data.vertices)} verts, {len(obj.data.polygons)} tris")

# Downscale oversized packed textures to max 1024px so final GLB is fast (~2-4 MB)
for img in bpy.data.images:
    w, h = img.size
    if w > 1024 or h > 1024:
        nw = min(1024, w)
        nh = min(1024, h)
        print(f"    Resizing texture {img.name}: {w}x{h} -> {nw}x{nh}")
        img.scale(nw, nh)
        img.pack()

print("[3/6] Removing cup (gelas) cleanly from hands/chest...")
# Find base color texture image to distinguish brownish/tan cup from pale skin fingers
base_img = None
if obj.data.materials:
    mat = obj.data.materials[0]
    if mat and mat.use_nodes:
        for node in mat.node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                # Pick the color texture (usually largest or linked to Base Color)
                for out in node.outputs:
                    for lnk in out.links:
                        if lnk.to_socket.name == 'Base Color':
                            base_img = node.image
                            break

img_pixels = None
img_w = img_h = 0
if base_img and base_img.size[0] > 0:
    img_w, img_h = base_img.size[0], base_img.size[1]
    img_pixels = list(base_img.pixels[:])
    print(f"    Sampling base texture {base_img.name} ({img_w}x{img_h}) for surgical cup detection")

def sample_rgb(u, v):
    if not img_pixels:
        return (0.5, 0.5, 0.5)
    px = int(max(0, min(img_w - 1, (u % 1.0) * img_w)))
    py = int(max(0, min(img_h - 1, (v % 1.0) * img_h)))
    idx = (py * img_w + px) * 4
    return (img_pixels[idx], img_pixels[idx + 1], img_pixels[idx + 2])

bm = bmesh.new()
bm.from_mesh(obj.data)
uv_layer = bm.loops.layers.uv.active
bm.verts.ensure_lookup_table()
bm.faces.ensure_lookup_table()

# Remove faces belonging to the cup in front of her chest (she faces +Y):
# - Upper cup rim sticking above fingers: |x| < 0.048, y > 0.115, z in [1.215, 1.32]
# - Cup body between hands (brownish/tan cup color, preserving pale skin fingers):
#   |x| < 0.048, y > 0.115, z in [1.12, 1.31]
cup_faces = []
for f in bm.faces:
    c = f.calc_center_median()
    if -0.048 < c.x < 0.048 and c.y > 0.115 and 1.12 < c.z < 1.32:
        # Upper rim above fingers is always cup
        if c.z > 1.218 and -0.045 < c.x < 0.045 and c.y > 0.120:
            cup_faces.append(f)
            continue
        # Center of cup between/behind fingers
        if uv_layer and img_pixels:
            uvs = [l[uv_layer].uv for l in f.loops]
            au = sum(u.x for u in uvs) / len(uvs)
            av = sum(u.y for u in uvs) / len(uvs)
            r, g, b = sample_rgb(au, av)
            # Pale skin fingers: bright & pinkish-white (r > 0.50, g > 0.38, b > 0.35)
            # Brown/tan cup: noticeably darker or warmer brown/olive
            is_skin = (r > 0.52 and g > 0.40 and b > 0.37 and (r - b) < 0.20)
            if not is_skin and -0.044 < c.x < 0.044 and c.y > 0.125:
                cup_faces.append(f)
        else:
            if -0.036 < c.x < 0.036 and c.y > 0.135 and 1.14 < c.z < 1.30:
                cup_faces.append(f)

print(f"    Removing {len(cup_faces)} cup faces...")
bmesh.ops.delete(bm, geom=cup_faces, context='FACES')

# Remove any tiny floating disconnected shards (< 60 verts) left over from cup removal
bm.verts.ensure_lookup_table()
visited = set()
small_verts = []
for v in bm.verts:
    if v.index in visited:
        continue
    stack = [v]
    comp = []
    visited.add(v.index)
    while stack:
        cur = stack.pop()
        comp.append(cur)
        for e in cur.link_edges:
            o = e.other_vert(cur)
            if o.index not in visited:
                visited.add(o.index)
                stack.append(o)
    if len(comp) < 60:
        small_verts.extend(comp)
if small_verts:
    print(f"    Cleaning {len(small_verts)} floating debris verts...")
    bmesh.ops.delete(bm, geom=small_verts, context='VERTS')

# Fill only tiny boundary holes (sides <= 8) so we never stretch big ugly polygons
open_edges = [e for e in bm.edges if e.is_boundary]
if open_edges:
    bmesh.ops.holes_fill(bm, edges=open_edges, sides=8)

bm.normal_update()
bm.to_mesh(obj.data)
bm.free()

# Smooth shading
for p in obj.data.polygons:
    p.use_smooth = True

print("[4/6] Building humanoid armature & clean anatomical weights...")
arm_data = bpy.data.armatures.new("PlayerRig")
arm = bpy.data.objects.new("PlayerRig", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')

# Compute exact left/right leg bone centers dynamically from post-rotation mesh vertices
# so every bone sits 100% dead-center inside its leg & shoe (zero stretching!)
v_all = [v.co for v in obj.data.vertices]
def leg_center(z_mid, is_left):
    pts = [v for v in v_all if abs(v.z - z_mid) < 0.035 and (v.x >= 0.0 if is_left else v.x < 0.0)]
    if not pts:
        return (0.06 if is_left else -0.06, 0.0, z_mid)
    return (sum(v.x for v in pts) / len(pts), sum(v.y for v in pts) / len(pts), z_mid)

hip_L  = leg_center(0.82, True);  hip_R  = leg_center(0.82, False)
knee_L = leg_center(0.45, True);  knee_R = leg_center(0.45, False)
ank_L  = leg_center(0.11, True);  ank_R  = leg_center(0.11, False)
print(f"    Dynamic leg bones L: hip={tuple(round(c,3) for c in hip_L)} knee={tuple(round(c,3) for c in knee_L)} ank={tuple(round(c,3) for c in ank_L)}")
print(f"    Dynamic leg bones R: hip={tuple(round(c,3) for c in hip_R)} knee={tuple(round(c,3) for c in knee_R)} ank={tuple(round(c,3) for c in ank_R)}")

# Bone definitions: name -> (head, tail, parent)
BONES = {
    "Root":       ((0.0,    0.0,    0.0),  (0.0,    0.0,    0.20), None),
    "Pelvis":     ((0.0,    0.0,    0.85), (0.0,    0.0,    0.98), "Root"),
    "Spine":      ((0.0,    0.0,    0.98), (0.0,    0.0,    1.15), "Pelvis"),
    "Chest":      ((0.0,    0.0,    1.15), (0.0,    0.0,    1.35), "Spine"),
    "Neck":       ((0.0,    0.0,    1.35), (0.0,    0.0,    1.43), "Chest"),
    "Head":       ((0.0,    0.0,    1.43), (0.0,    0.0,    1.64), "Neck"),

    "UpperArm_R": ((-0.145, -0.01,  1.32), (-0.175, 0.005,  1.07), "Chest"),
    "Forearm_R":  ((-0.175, 0.005,  1.07), (-0.065, 0.165,  1.18), "UpperArm_R"),
    "UpperArm_L": ((+0.145, -0.01,  1.32), (+0.175, 0.005,  1.07), "Chest"),
    "Forearm_L":  ((+0.175, 0.005,  1.07), (+0.065, 0.165,  1.18), "UpperArm_L"),

    "Thigh_R":    (hip_R,  knee_R, "Pelvis"),
    "Shin_R":     (knee_R, ank_R,  "Thigh_R"),
    "Foot_R":     (ank_R,  (ank_R[0], ank_R[1] + 0.11, 0.02), "Shin_R"),

    "Thigh_L":    (hip_L,  knee_L, "Pelvis"),
    "Shin_L":     (knee_L, ank_L,  "Thigh_L"),
    "Foot_L":     (ank_L,  (ank_L[0], ank_L[1] + 0.11, 0.02), "Shin_L"),
}

ebones = {}
for bname, (head, tail, parent) in BONES.items():
    eb = arm_data.edit_bones.new(bname)
    eb.head = Vector(head)
    eb.tail = Vector(tail)
    ebones[bname] = eb
for bname, (_, _, parent) in BONES.items():
    if parent:
        ebones[bname].parent = ebones[parent]
        ebones[bname].use_connect = False

bpy.ops.object.mode_set(mode='OBJECT')

# Parent mesh to armature with Armature modifier
obj.parent = arm
arm_mod = obj.modifiers.new("Armature", 'ARMATURE')
arm_mod.object = arm

# Create vertex groups
vgroups = {bname: obj.vertex_groups.new(name=bname) for bname in BONES}

def seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-8:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

bone_segs = {k: (Vector(v[0]), Vector(v[1])) for k, v in BONES.items()}

# Clean anatomical distance-based skinning (zero cross-leg or arm-to-chest glitches!)
for v in obj.data.vertices:
    p = v.co
    w = {}
    z = p.z

    if z < 0.76:
        # Strictly partition left vs right leg -> ZERO cross-leg gluing
        # Compare 3D distance to the entire left leg chain vs right leg chain
        dL = min(seg_dist(p, *bone_segs["Thigh_L"]), seg_dist(p, *bone_segs["Shin_L"]), seg_dist(p, *bone_segs["Foot_L"]))
        dR = min(seg_dist(p, *bone_segs["Thigh_R"]), seg_dist(p, *bone_segs["Shin_R"]), seg_dist(p, *bone_segs["Foot_R"]))
        side = "_L" if dL <= dR else "_R"
        cands = ["Thigh" + side, "Shin" + side, "Foot" + side]
        if z > 0.65:
            cands.append("Pelvis")
        for bn in cands:
            a, b = bone_segs[bn]
            d = seg_dist(p, a, b)
            w[bn] = 1.0 / (d * d * d + 0.00018)
    elif z < 0.96:
        # Skirt & hips: smooth blend between Pelvis, Spine, and nearest Thigh so skirt moves naturally
        side = "_L" if p.x >= 0.0 else "_R"
        a_p, b_p = bone_segs["Pelvis"]
        a_t, b_t = bone_segs["Thigh" + side]
        a_s, b_s = bone_segs["Spine"]
        dp = seg_dist(p, a_p, b_p)
        dt = seg_dist(p, a_t, b_t)
        ds = seg_dist(p, a_s, b_s)
        w["Pelvis"] = 1.6 / (dp * dp + 0.002)
        # Skirt hem follows thigh gently
        thigh_fac = max(0.0, (0.88 - z) / 0.14) * 0.75
        if thigh_fac > 0.01:
            w["Thigh" + side] = thigh_fac / (dt * dt + 0.003)
        if z > 0.88:
            w["Spine"] = ((z - 0.88) / 0.08) / (ds * ds + 0.003)
    elif z < 1.38:
        # Torso + Arms: detect arms cleanly (outer |x| > 0.115 or forward hands y > 0.095 & z in 1.05..1.30)
        is_arm_r = (p.x < -0.115) or (p.x < 0.0 and p.y > 0.105 and 1.04 < z < 1.29)
        is_arm_l = (p.x > +0.115) or (p.x >= 0.0 and p.y > 0.105 and 1.04 < z < 1.29)
        cands = ["Spine", "Chest"]
        if z > 1.30:
            cands.append("Neck")
        if is_arm_r:
            cands.extend(["UpperArm_R", "Forearm_R"])
        elif is_arm_l:
            cands.extend(["UpperArm_L", "Forearm_L"])
        for bn in cands:
            a, b = bone_segs[bn]
            d = seg_dist(p, a, b)
            bias = 1.4 if (bn.startswith("UpperArm") or bn.startswith("Forearm")) else 1.0
            w[bn] = bias / (d * d * d + 0.0004)
    else:
        # Neck & Head (including hair above shoulder line)
        cands = ["Chest", "Neck", "Head"]
        for bn in cands:
            a, b = bone_segs[bn]
            d = seg_dist(p, a, b)
            bias = 1.6 if bn == "Head" else 1.0
            w[bn] = bias / (d * d * d + 0.0003)

    # Keep top 3 weights and normalize
    top = sorted(w.items(), key=lambda kv: kv[1], reverse=True)[:3]
    tot = sum(val for _, val in top)
    if tot > 0:
        for bn, val in top:
            vgroups[bn].add([v.index], val / tot, 'REPLACE')

print("[5/6] Baking Idle, Walk, Run, Crouch, CrouchWalk animations...")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
for pb in arm.pose.bones:
    pb.rotation_mode = 'XYZ'

def reset_pose():
    for pb in arm.pose.bones:
        pb.location = (0.0, 0.0, 0.0)
        pb.rotation_euler = (0.0, 0.0, 0.0)

def key_pose(frame):
    for pb in arm.pose.bones:
        pb.keyframe_insert(data_path="location", frame=frame)
        pb.keyframe_insert(data_path="rotation_euler", frame=frame)

def make_action(name, n_frames, pose_fn):
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    for f in range(n_frames + 1):
        phase = (f / n_frames) * math.tau
        reset_pose()
        pose_fn(phase)
        key_pose(f + 1)
    # Push to NLA track so glTF exporter exports ALL clips cleanly!
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, act)
    strip.action_frame_end = n_frames + 1
    arm.animation_data.action = None
    return act

pb = arm.pose.bones

def pose_idle(t):
    s = math.sin(t)
    pb["Pelvis"].location = (0.0, 0.0, s * 0.008)
    pb["Chest"].rotation_euler = (s * 0.025, 0.0, 0.0)
    pb["Head"].rotation_euler = (-s * 0.015, 0.0, math.sin(t * 0.5) * 0.04)
    pb["UpperArm_L"].rotation_euler = (0.0, s * 0.02, 0.0)
    pb["UpperArm_R"].rotation_euler = (0.0, -s * 0.02, 0.0)

def pose_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(math.sin(t)) * 0.028
    pb["Pelvis"].location = (0.0, 0.0, bob - 0.012)
    pb["Pelvis"].rotation_euler = (-0.04, s * 0.03, -s * 0.05)
    pb["Spine"].rotation_euler = (-0.03, 0.0, s * 0.05)
    pb["Chest"].rotation_euler = (-0.02, 0.0, s * 0.04)
    pb["Head"].rotation_euler = (0.05, 0.0, -s * 0.04)
    # Downward leg bones have local Z pointing -Y/+Y; positive X swings thigh forward (+Y), negative X bends knee back (-Y)
    pb["Thigh_L"].rotation_euler = (s * 0.38, 0.0, 0.0)
    pb["Thigh_R"].rotation_euler = (-s * 0.38, 0.0, 0.0)
    pb["Shin_L"].rotation_euler = (-max(0.0, -c) * 0.45 - 0.05, 0.0, 0.0)
    pb["Shin_R"].rotation_euler = (-max(0.0, c) * 0.45 - 0.05, 0.0, 0.0)
    pb["Foot_L"].rotation_euler = (c * 0.12, 0.0, 0.0)
    pb["Foot_R"].rotation_euler = (-c * 0.12, 0.0, 0.0)
    pb["UpperArm_L"].rotation_euler = (-s * 0.12, 0.0, 0.0)
    pb["UpperArm_R"].rotation_euler = (s * 0.12, 0.0, 0.0)
    pb["Forearm_L"].rotation_euler = (s * 0.06, 0.0, 0.0)
    pb["Forearm_R"].rotation_euler = (-s * 0.06, 0.0, 0.0)

def pose_run(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(math.sin(t)) * 0.055
    pb["Pelvis"].location = (0.0, 0.0, bob - 0.035)
    pb["Pelvis"].rotation_euler = (-0.15, s * 0.04, -s * 0.08)
    pb["Spine"].rotation_euler = (-0.10, 0.0, s * 0.09)
    pb["Chest"].rotation_euler = (-0.06, 0.0, s * 0.08)
    pb["Head"].rotation_euler = (0.18, 0.0, -s * 0.07)
    pb["Thigh_L"].rotation_euler = (s * 0.62 + 0.08, 0.0, 0.0)
    pb["Thigh_R"].rotation_euler = (-s * 0.62 + 0.08, 0.0, 0.0)
    pb["Shin_L"].rotation_euler = (-max(0.0, -c) * 0.80 - 0.12, 0.0, 0.0)
    pb["Shin_R"].rotation_euler = (-max(0.0, c) * 0.80 - 0.12, 0.0, 0.0)
    pb["Foot_L"].rotation_euler = (c * 0.18, 0.0, 0.0)
    pb["Foot_R"].rotation_euler = (-c * 0.18, 0.0, 0.0)
    pb["UpperArm_L"].rotation_euler = (-s * 0.22, 0.0, 0.0)
    pb["UpperArm_R"].rotation_euler = (s * 0.22, 0.0, 0.0)
    pb["Forearm_L"].rotation_euler = (s * 0.12, 0.0, 0.0)
    pb["Forearm_R"].rotation_euler = (-s * 0.12, 0.0, 0.0)

def pose_crouch(t):
    s = math.sin(t)
    pb["Pelvis"].location = (0.0, 0.0, -0.28 + s * 0.008)
    pb["Pelvis"].rotation_euler = (-0.22, 0.0, 0.0)
    pb["Spine"].rotation_euler = (-0.12, 0.0, 0.0)
    pb["Chest"].rotation_euler = (-0.06 + s * 0.02, 0.0, 0.0)
    pb["Head"].rotation_euler = (0.28, 0.0, 0.0)
    pb["Thigh_L"].rotation_euler = (0.70, 0.0, 0.0)
    pb["Thigh_R"].rotation_euler = (0.66, 0.0, 0.0)
    pb["Shin_L"].rotation_euler = (-1.02, 0.0, 0.0)
    pb["Shin_R"].rotation_euler = (-0.98, 0.0, 0.0)
    pb["Foot_L"].rotation_euler = (0.28, 0.0, 0.0)
    pb["Foot_R"].rotation_euler = (0.26, 0.0, 0.0)

def pose_crouch_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    pb["Pelvis"].location = (0.0, 0.0, -0.26 + abs(s) * 0.022)
    pb["Pelvis"].rotation_euler = (-0.24, s * 0.035, -s * 0.05)
    pb["Spine"].rotation_euler = (-0.12, 0.0, s * 0.05)
    pb["Chest"].rotation_euler = (-0.06, 0.0, s * 0.04)
    pb["Head"].rotation_euler = (0.30, 0.0, -s * 0.04)
    pb["Thigh_L"].rotation_euler = (0.66 + s * 0.30, 0.0, 0.0)
    pb["Thigh_R"].rotation_euler = (0.66 - s * 0.30, 0.0, 0.0)
    pb["Shin_L"].rotation_euler = (-0.98 - max(0.0, -c) * 0.28, 0.0, 0.0)
    pb["Shin_R"].rotation_euler = (-0.98 - max(0.0, c) * 0.28, 0.0, 0.0)
    pb["Foot_L"].rotation_euler = (0.24 + c * 0.12, 0.0, 0.0)
    pb["Foot_R"].rotation_euler = (0.24 - c * 0.12, 0.0, 0.0)
    pb["UpperArm_L"].rotation_euler = (-s * 0.08, 0.0, 0.0)
    pb["UpperArm_R"].rotation_euler = (s * 0.08, 0.0, 0.0)

bpy.context.scene.render.fps = 24
make_action("Idle",       36, pose_idle)
make_action("Walk",       24, pose_walk)
make_action("Run",        16, pose_run)
make_action("Crouch",     36, pose_crouch)
make_action("CrouchWalk", 28, pose_crouch_walk)

reset_pose()
bpy.ops.object.mode_set(mode='OBJECT')

print(f"[6/6] Exporting rigged & animated GLB to {OUT_GLB}...")
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
obj.select_set(True)
bpy.context.view_layer.objects.active = arm

bpy.ops.export_scene.gltf(
    filepath=OUT_GLB,
    export_format='GLB',
    export_yup=True,
    use_selection=True,
    export_normals=True,
    export_skins=True,
    export_animations=True,
    export_nla_strips=True,
    export_bake_animation=True,
    export_image_format='JPEG',
    export_jpeg_quality=85,
)
print(f"    Exported! Size = {os.path.getsize(OUT_GLB) / (1024*1024):.2f} MB")

if not NO_RENDER:
    print("Rendering verification previews...")
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 10
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 400
    scene.render.resolution_y = 600
    scene.world = bpy.data.worlds.new("W")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.16, 0.18, 0.22, 1.0)
        bg.inputs[1].default_value = 1.2
    ldata = bpy.data.lights.new("Sun", 'SUN')
    ldata.energy = 3.2
    lobj = bpy.data.objects.new("Sun", ldata)
    lobj.rotation_euler = (0.7, 0.3, 2.5)
    scene.collection.objects.link(lobj)

    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def look_at(c_obj, tgt):
        c_obj.rotation_euler = (tgt - c_obj.location).to_track_quat('-Z', 'Y').to_euler()

    # 1. Close-up front chest/hands (verify cup removal!)
    bpy.ops.object.mode_set(mode='POSE')
    reset_pose()
    cam.location = Vector((0.0, 1.15, 1.22))
    look_at(cam, Vector((0.0, 0.0, 1.20)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "player_nocup_closeup.png")
    bpy.ops.render.render(write_still=True)

    # 2. Full body Run mid-stride (side-3/4 view to verify clean rigging & zero leg/skirt tearing!)
    pose_run(math.pi * 0.5)
    cam.location = Vector((1.9, 1.6, 0.95))
    look_at(cam, Vector((0.0, 0.0, 0.85)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "player_run_pose.png")
    bpy.ops.render.render(write_still=True)

    # 3. Full body Crouch pose (back-3/4 TPS camera view!)
    reset_pose()
    pose_crouch(0.0)
    cam.location = Vector((0.6, -2.1, 1.15))
    look_at(cam, Vector((0.0, 0.0, 0.75)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "player_crouch_tps.png")
    bpy.ops.render.render(write_still=True)
    print("Previews saved to", PREVIEW_DIR)
