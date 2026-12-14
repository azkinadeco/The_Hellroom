"""
Headless Blender pipeline to convert /Users/apple/Documents/CODING/3D Website/GIRL 3d/GIRL.fbx
into an optimized, cleanly rigged, brightly textured, animated GLB for The Hellroom (Three.js).

Animations baked: Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock.

Usage:
  "/Applications/Blender.app/Contents/MacOS/Blender" -b --factory-startup -P blender/build_player.py [-- --no-render]
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
NO_RENDER = "--no-render" in ARGS

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC_FBX = "/Users/apple/Documents/CODING/3D Website/GIRL 3d/GIRL.fbx"
OUT_GLB = os.path.join(ROOT, "assets", "models", "player_girl.glb")
PREVIEW_DIR = os.path.join(ROOT, "blender", "previews")
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)

print("[1/6] Importing GIRL.fbx...")
bpy.ops.import_scene.fbx(filepath=SRC_FBX)
meshes = [o for o in bpy.context.scene.objects if o.type == 'MESH']
assert meshes, "No mesh found in GIRL.fbx"

# Apply transforms and join all 23 parts into single multi-material PlayerGirl mesh
bpy.ops.object.select_all(action='DESELECT')
for m in meshes:
    m.select_set(True)
bpy.context.view_layer.objects.active = meshes[0]
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
if len(meshes) > 1:
    bpy.ops.object.join()

obj = bpy.context.active_object
obj.name = "PlayerGirl"

for o in list(bpy.context.scene.objects):
    if o != obj:
        bpy.data.objects.remove(o, do_unlink=True)

# Normalize to 1.65m tall, feet at Z=0, centered X/Y
verts_co = [v.co for v in obj.data.vertices]
min_x = min(v.x for v in verts_co); max_x = max(v.x for v in verts_co)
min_y = min(v.y for v in verts_co); max_y = max(v.y for v in verts_co)
min_z = min(v.z for v in verts_co); max_z = max(v.z for v in verts_co)
cx = (min_x + max_x) * 0.5
cy = (min_y + max_y) * 0.5
sc = 1.65 / max(max_z - min_z, 1e-4)

bm = bmesh.new()
bm.from_mesh(obj.data)
# Translate, scale, and rotate 180 deg around Z so face (-Y) becomes +Y in Blender (-> -Z in Three.js)
for v in bm.verts:
    nx = (v.co.x - cx) * sc
    ny = (v.co.y - cy) * sc
    nz = (v.co.z - min_z) * sc
    v.co = Vector((-nx, -ny, nz))
bm.normal_update()
bm.to_mesh(obj.data)
bm.free()

# Smooth shading
for p in obj.data.polygons:
    p.use_smooth = True

print(f"[2/6] Cleaning materials & deduplicating textures ({len(obj.data.vertices)} verts, {len(obj.data.polygons)} polys)...")
# Deduplicate image datablocks by filepath and downscale > 1024px to keep GLB compact & sharp
by_path = {}
for img in list(bpy.data.images):
    fp = os.path.abspath(bpy.path.abspath(img.filepath)) if img.filepath else ""
    if img.size[0] == 0 or not os.path.exists(fp):
        continue
    if fp not in by_path:
        by_path[fp] = img
        if img.size[0] > 1024 or img.size[1] > 1024:
            img.scale(min(1024, img.size[0]), min(1024, img.size[1]))
        img.pack()

for mat in obj.data.materials:
    if not mat or not mat.use_nodes:
        continue
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
    if not bsdf:
        continue
    # Ensure materials never look dark/metallic in dark corridors
    bsdf.inputs['Metallic'].default_value = 0.0
    if not bsdf.inputs['Roughness'].is_linked:
        bsdf.inputs['Roughness'].default_value = 0.65
    # Replace duplicate/missing texture nodes
    for node in list(nt.nodes):
        if node.type == 'TEX_IMAGE':
            img = node.image
            fp = os.path.abspath(bpy.path.abspath(img.filepath)) if (img and img.filepath) else ""
            if not img or img.size[0] == 0 or fp not in by_path:
                # Disconnect broken missing DDS texture so it doesn't turn black!
                for lnk in list(nt.links):
                    if lnk.from_node == node:
                        nt.links.remove(lnk)
                bsdf.inputs['Base Color'].default_value = (0.78, 0.72, 0.68, 1.0)
            else:
                node.image = by_path[fp]
    # Remove any specular/normal links from missing images and avoid black alpha
    if bsdf.inputs['Alpha'].is_linked:
        mat.blend_method = 'CLIP'
        mat.alpha_threshold = 0.35

# Measure key anatomy landmarks dynamically from normalized T-pose mesh
v_all = [v.co for v in obj.data.vertices]
arm_pts_L = [v for v in v_all if v.x > 0.20 and 1.15 < v.z < 1.45]
arm_pts_R = [v for v in v_all if v.x < -0.20 and 1.15 < v.z < 1.45]
arm_z = sum(v.z for v in arm_pts_L) / max(1, len(arm_pts_L)) if arm_pts_L else 1.29
arm_y = sum(v.y for v in arm_pts_L) / max(1, len(arm_pts_L)) if arm_pts_L else -0.02
max_arm_x = max((v.x for v in arm_pts_L), default=0.68)
min_arm_x = min((v.x for v in arm_pts_R), default=-0.68)

def leg_center(z_mid, is_left):
    pts = [v for v in v_all if abs(v.z - z_mid) < 0.04 and (v.x > 0.01 if is_left else v.x < -0.01)]
    if not pts:
        return (0.08 if is_left else -0.08, 0.0, z_mid)
    return (sum(v.x for v in pts) / len(pts), sum(v.y for v in pts) / len(pts), z_mid)

hip_L  = leg_center(0.84, True);  hip_R  = leg_center(0.84, False)
knee_L = leg_center(0.46, True);  knee_R = leg_center(0.46, False)
ank_L  = leg_center(0.11, True);  ank_R  = leg_center(0.11, False)
print(f"[3/6] Anatomy landmarks: arm_z={arm_z:.3f} arm_y={arm_y:.3f} spanX=[{min_arm_x:.3f},{max_arm_x:.3f}]")
print(f"      hip_L={tuple(round(c,3) for c in hip_L)} knee_L={tuple(round(c,3) for c in knee_L)} ank_L={tuple(round(c,3) for c in ank_L)}")

print("[4/6] Building 20-bone T-pose Humanoid Armature & clean weights...")
arm_data = bpy.data.armatures.new("PlayerRig")
arm = bpy.data.objects.new("PlayerRig", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')

sh_x = 0.145
elb_x = 0.37
wri_x = 0.56
hand_x = min(0.70, max_arm_x)

BONES = {
    "Root":       ((0.0, 0.0, 0.0),   (0.0, 0.0, 0.18),  None),
    "Pelvis":     ((0.0, 0.0, 0.86),  (0.0, 0.0, 1.00),  "Root"),
    "Spine":      ((0.0, 0.0, 1.00),  (0.0, 0.0, 1.18),  "Pelvis"),
    "Chest":      ((0.0, 0.0, 1.18),  (0.0, 0.0, 1.35),  "Spine"),
    "Neck":       ((0.0, 0.0, 1.35),  (0.0, 0.0, 1.43),  "Chest"),
    "Head":       ((0.0, 0.0, 1.43),  (0.0, 0.0, 1.64),  "Neck"),

    "Shoulder_L": ((+0.04, arm_y, arm_z + 0.01), (+sh_x,  arm_y, arm_z), "Chest"),
    "UpperArm_L": ((+sh_x, arm_y, arm_z),        (+elb_x, arm_y, arm_z), "Shoulder_L"),
    "Forearm_L":  ((+elb_x, arm_y, arm_z),       (+wri_x, arm_y, arm_z), "UpperArm_L"),
    "Hand_L":     ((+wri_x, arm_y, arm_z),       (+hand_x, arm_y, arm_z), "Forearm_L"),

    "Shoulder_R": ((-0.04, arm_y, arm_z + 0.01), (-sh_x,  arm_y, arm_z), "Chest"),
    "UpperArm_R": ((-sh_x, arm_y, arm_z),        (-elb_x, arm_y, arm_z), "Shoulder_R"),
    "Forearm_R":  ((-elb_x, arm_y, arm_z),       (-wri_x, arm_y, arm_z), "UpperArm_R"),
    "Hand_R":     ((-wri_x, arm_y, arm_z),       (-hand_x, arm_y, arm_z), "Forearm_R"),

    "Thigh_L":    (hip_L,  knee_L, "Pelvis"),
    "Shin_L":     (knee_L, ank_L,  "Thigh_L"),
    "Foot_L":     (ank_L,  (ank_L[0], ank_L[1] + 0.13, 0.02), "Shin_L"),

    "Thigh_R":    (hip_R,  knee_R, "Pelvis"),
    "Shin_R":     (knee_R, ank_R,  "Thigh_R"),
    "Foot_R":     (ank_R,  (ank_R[0], ank_R[1] + 0.13, 0.02), "Shin_R"),
}

ebones = {}
for bname, (head, tail, parent) in BONES.items():
    eb = arm_data.edit_bones.new(bname)
    eb.head = Vector(head)
    eb.tail = Vector(tail)
    # Zero roll so local X/Y/Z axes are completely predictable!
    eb.roll = 0.0
    ebones[bname] = eb
for bname, (_, _, parent) in BONES.items():
    if parent:
        ebones[bname].parent = ebones[parent]
        ebones[bname].use_connect = False

bpy.ops.object.mode_set(mode='OBJECT')

obj.parent = arm
arm_mod = obj.modifiers.new("Armature", 'ARMATURE')
arm_mod.object = arm

vgroups = {bname: obj.vertex_groups.new(name=bname) for bname in BONES}
bone_segs = {k: (Vector(v[0]), Vector(v[1])) for k, v in BONES.items()}

def seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-8:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

# Clean T-pose anatomical skinning (zero cross-limb artifacts!)
for v in obj.data.vertices:
    p = v.co
    z = p.z
    ax = abs(p.x)
    w = {}

    if ax > 0.175 and 1.10 < z < 1.44:
        # Pure outstretched T-pose arms!
        side = "_L" if p.x > 0 else "_R"
        cands = ["Shoulder" + side, "UpperArm" + side, "Forearm" + side, "Hand" + side]
        if ax < 0.23:
            cands.append("Chest")
        for bn in cands:
            d = seg_dist(p, *bone_segs[bn])
            w[bn] = 1.0 / (d * d * d + 0.00015)
    elif z < 0.80:
        # Legs strictly partitioned left vs right
        side = "_L" if p.x >= 0.0 else "_R"
        cands = ["Thigh" + side, "Shin" + side, "Foot" + side]
        if z > 0.70:
            cands.append("Pelvis")
        for bn in cands:
            d = seg_dist(p, *bone_segs[bn])
            w[bn] = 1.0 / (d * d * d + 0.00016)
    elif z < 0.98:
        # Hips / Pelvis / Shorts-Skirt area
        side = "_L" if p.x >= 0.0 else "_R"
        dp = seg_dist(p, *bone_segs["Pelvis"])
        dt = seg_dist(p, *bone_segs["Thigh" + side])
        ds = seg_dist(p, *bone_segs["Spine"])
        w["Pelvis"] = 1.8 / (dp * dp + 0.002)
        if z < 0.90:
            w["Thigh" + side] = ((0.90 - z) / 0.12) * 0.8 / (dt * dt + 0.003)
        if z > 0.90:
            w["Spine"] = ((z - 0.90) / 0.08) / (ds * ds + 0.003)
    elif z < 1.38:
        # Torso + shoulder blend
        cands = ["Spine", "Chest"]
        if z > 1.30:
            cands.append("Neck")
        if ax > 0.11 and z > 1.20:
            side = "_L" if p.x > 0 else "_R"
            cands.extend(["Shoulder" + side, "UpperArm" + side])
        for bn in cands:
            d = seg_dist(p, *bone_segs[bn])
            w[bn] = 1.0 / (d * d * d + 0.0003)
    else:
        # Neck + Head + Hair
        cands = ["Chest", "Neck", "Head"]
        for bn in cands:
            d = seg_dist(p, *bone_segs[bn])
            bias = 1.8 if bn == "Head" else 1.0
            w[bn] = bias / (d * d * d + 0.00025)

    top = sorted(w.items(), key=lambda kv: kv[1], reverse=True)[:3]
    tot = sum(val for _, val in top)
    if tot > 0:
        for bn, val in top:
            vgroups[bn].add([v.index], val / tot, 'REPLACE')

print("[5/6] Baking Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock animations...")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
for pb in arm.pose.bones:
    pb.rotation_mode = 'XYZ'

pb = arm.pose.bones

# Compute bone local-axis rotation helpers so world-space Euler angles map cleanly
# regardless of each bone's rest orientation!
def set_world_rot(bone_name, rx, ry, rz):
    """Apply an intuitive world-space delta rotation (rx=pitch, ry=roll, rz=yaw) to a pose bone."""
    b = arm.data.bones[bone_name]
    m_rest = b.matrix_local.to_3x3()
    m_world = Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rx, 3, 'X')
    m_local = m_rest.inverted() @ m_world @ m_rest
    pb[bone_name].rotation_euler = m_local.to_euler('XYZ')

def set_world_loc(bone_name, dx, dy, dz):
    b = arm.data.bones[bone_name]
    m_rest = b.matrix_local.to_3x3()
    pb[bone_name].location = m_rest.inverted() @ Vector((dx, dy, dz))

def reset_pose():
    for pbone in arm.pose.bones:
        pbone.location = (0.0, 0.0, 0.0)
        pbone.rotation_euler = (0.0, 0.0, 0.0)

def key_pose(frame):
    for pbone in arm.pose.bones:
        pbone.keyframe_insert(data_path="location", frame=frame)
        pbone.keyframe_insert(data_path="rotation_euler", frame=frame)

def make_action(name, n_frames, pose_fn, loop=True):
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    for f in range(n_frames + 1):
        u = f / n_frames
        phase = u * math.tau if loop else u
        reset_pose()
        pose_fn(phase)
        key_pose(f + 1)
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, act)
    strip.action_frame_end = n_frames + 1
    arm.animation_data.action = None
    return act

# World-space rotation convention (character faces +Y, +X is her Left, +Z is Up):
# Right-hand rule around +X: +Y -> +Z -> -Y -> -Z -> +Y.
# - Torso (+Z):  (-rx) leans FORWARD (+Y); (+rx) leans BACKWARD (-Y).
# - Legs (-Z):   (+rx) swings leg FORWARD (+Y); (-rx) swings leg / bends knee BACKWARD (-Y)!
# - Arms (+X/-X): Roll (+ry) drops Left arm (+X) DOWN toward -Z; (-ry) drops Right arm (-X) DOWN toward -Z.
#                 Then Pitch (+rx) swings the hanging arm FORWARD (+Y); (-rx) swings it BACKWARD (-Y)!

def set_arm_rot(side, drop, swing):
    """Drop arm from T-pose down to side by `drop` rad, then swing forward (+swing) / back (-swing)."""
    bn = "UpperArm_L" if side == "L" else "UpperArm_R"
    b = arm.data.bones[bn]
    m_rest = b.matrix_local.to_3x3()
    ry = drop if side == "L" else -drop
    m_world = Matrix.Rotation(swing, 3, 'X') @ Matrix.Rotation(ry, 3, 'Y')
    m_local = m_rest.inverted() @ m_world @ m_rest
    pb[bn].rotation_euler = m_local.to_euler('XYZ')

def arms_relaxed(swing_L=0.0, swing_R=0.0, elbow_L=0.22, elbow_R=0.22, drop=1.28):
    # Drop arms from horizontal T-pose naturally down to sides, with natural elbow bend & forward/back swing
    set_world_rot("Shoulder_L", 0.0,  0.10, 0.0)
    set_world_rot("Shoulder_R", 0.0, -0.10, 0.0)
    set_arm_rot("L", drop, swing_L)
    set_arm_rot("R", drop, swing_R)
    set_world_rot("Forearm_L",  0.0,  0.0,  elbow_L)
    set_world_rot("Forearm_R",  0.0,  0.0, -elbow_R)

def pose_idle(t):
    s = math.sin(t)
    set_world_loc("Pelvis", 0.0, 0.0, s * 0.008)
    set_world_rot("Chest", s * 0.025, 0.0, 0.0)
    set_world_rot("Head", -s * 0.015, 0.0, math.sin(t * 0.5) * 0.05)
    arms_relaxed(swing_L=0.05 + s * 0.03, swing_R=0.05 - s * 0.03, elbow_L=0.22, elbow_R=0.22, drop=1.28 + s * 0.02)

def pose_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(s) * 0.028
    set_world_loc("Pelvis", 0.0, 0.0, bob - 0.014)
    set_world_rot("Pelvis", -0.05, s * 0.035, -s * 0.06)
    set_world_rot("Spine",  -0.03, 0.0, s * 0.07)
    set_world_rot("Chest",  -0.02, 0.0, s * 0.06)
    set_world_rot("Head",    0.05, 0.0, -s * 0.06)
    # Legs (+rx = forward, -rx = backward/knee bend)
    set_world_rot("Thigh_L",  s * 0.44, 0.0, 0.0)
    set_world_rot("Thigh_R", -s * 0.44, 0.0, 0.0)
    set_world_rot("Shin_L",  -(max(0.0, -c) * 0.52 + 0.06), 0.0, 0.0)
    set_world_rot("Shin_R",  -(max(0.0,  c) * 0.52 + 0.06), 0.0, 0.0)
    set_world_rot("Foot_L",   c * 0.14, 0.0, 0.0)
    set_world_rot("Foot_R",  -c * 0.14, 0.0, 0.0)
    # Free natural arm swing opposite to legs!
    arms_relaxed(swing_L=-s * 0.42 + 0.06, swing_R=s * 0.42 + 0.06, elbow_L=0.35 + max(0.0, -s) * 0.25, elbow_R=0.35 + max(0.0, s) * 0.25, drop=1.26)

def pose_run(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(s) * 0.060
    set_world_loc("Pelvis", 0.0, 0.0, bob - 0.04)
    set_world_rot("Pelvis", -0.18, s * 0.05, -s * 0.10)
    set_world_rot("Spine",  -0.12, 0.0, s * 0.12)
    set_world_rot("Chest",  -0.08, 0.0, s * 0.10)
    set_world_rot("Head",    0.22, 0.0, -s * 0.10)
    # Energetic running stride (+rx = forward, -rx = knee bend back)
    set_world_rot("Thigh_L",  s * 0.72 + 0.12, 0.0, 0.0)
    set_world_rot("Thigh_R", -s * 0.72 + 0.12, 0.0, 0.0)
    set_world_rot("Shin_L",  -(max(0.0, -c) * 0.95 + 0.16), 0.0, 0.0)
    set_world_rot("Shin_R",  -(max(0.0,  c) * 0.95 + 0.16), 0.0, 0.0)
    set_world_rot("Foot_L",   c * 0.22, 0.0, 0.0)
    set_world_rot("Foot_R",  -c * 0.22, 0.0, 0.0)
    # Brisk bent-elbow running arms pumping freely!
    arms_relaxed(swing_L=-s * 0.72 + 0.15, swing_R=s * 0.72 + 0.15, elbow_L=1.20, elbow_R=1.20, drop=1.18)

def pose_crouch(t):
    s = math.sin(t)
    set_world_loc("Pelvis", 0.0, 0.0, -0.32 + s * 0.008)
    set_world_rot("Pelvis", -0.26, 0.0, 0.0)
    set_world_rot("Spine",  -0.16, 0.0, 0.0)
    set_world_rot("Chest",  -0.08 + s * 0.02, 0.0, 0.0)
    set_world_rot("Head",    0.34, 0.0, 0.0)
    set_world_rot("Thigh_L",  0.82, 0.0, 0.0)
    set_world_rot("Thigh_R",  0.76, 0.0, 0.0)
    set_world_rot("Shin_L",  -1.18, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.12, 0.0, 0.0)
    set_world_rot("Foot_L",   0.34, 0.0, 0.0)
    set_world_rot("Foot_R",   0.32, 0.0, 0.0)
    arms_relaxed(swing_L=0.35, swing_R=0.35, elbow_L=0.75, elbow_R=0.75, drop=1.18)

def pose_crouch_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    set_world_loc("Pelvis", 0.0, 0.0, -0.30 + abs(s) * 0.025)
    set_world_rot("Pelvis", -0.28, s * 0.04, -s * 0.06)
    set_world_rot("Spine",  -0.16, 0.0, s * 0.06)
    set_world_rot("Chest",  -0.08, 0.0, s * 0.05)
    set_world_rot("Head",    0.36, 0.0, -s * 0.05)
    set_world_rot("Thigh_L",  0.78 + s * 0.34, 0.0, 0.0)
    set_world_rot("Thigh_R",  0.78 - s * 0.34, 0.0, 0.0)
    set_world_rot("Shin_L", -(1.12 + max(0.0, -c) * 0.32), 0.0, 0.0)
    set_world_rot("Shin_R", -(1.12 + max(0.0,  c) * 0.32), 0.0, 0.0)
    set_world_rot("Foot_L",   0.30 + c * 0.14, 0.0, 0.0)
    set_world_rot("Foot_R",   0.30 - c * 0.14, 0.0, 0.0)
    arms_relaxed(swing_L=0.35 - s * 0.25, swing_R=0.35 + s * 0.25, elbow_L=0.80, elbow_R=0.80, drop=1.18)

def pose_hide(t):
    # Compact hiding pose (tucked low, arms pulled tight to chest, subtle trembling breath)
    s = math.sin(t)
    shiver = math.sin(t * 3.0) * 0.015
    set_world_loc("Pelvis", 0.0, 0.0, -0.42 + s * 0.006)
    set_world_rot("Pelvis", -0.34, 0.0, 0.0)
    set_world_rot("Spine",  -0.22, shiver, 0.0)
    set_world_rot("Chest",  -0.16 + s * 0.02, -shiver, 0.0)
    set_world_rot("Head",    0.18, 0.0, math.sin(t * 0.5) * 0.08)
    set_world_rot("Thigh_L",  1.05, 0.0, 0.0)
    set_world_rot("Thigh_R",  1.05, 0.0, 0.0)
    set_world_rot("Shin_L",  -1.52, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.52, 0.0, 0.0)
    set_world_rot("Foot_L",   0.45, 0.0, 0.0)
    set_world_rot("Foot_R",   0.45, 0.0, 0.0)
    arms_relaxed(swing_L=0.72, swing_R=0.72, elbow_L=1.45, elbow_R=1.45, drop=1.12)

def pose_knock(u):
    # Non-looping 0..1 dramatic knockback & collapse onto the floor when caught by enemy!
    k = min(1.0, u * 1.35)
    ease = 1.0 - (1.0 - k) ** 2
    fall = max(0.0, (u - 0.15) / 0.85)
    fall_e = 1.0 - (1.0 - fall) ** 3
    set_world_loc("Pelvis", 0.0, -0.42 * fall_e, -0.74 * fall_e)
    set_world_rot("Pelvis",  1.38 * fall_e + 0.20 * ease, 0.12 * ease, 0.15 * fall_e)
    set_world_rot("Spine",   0.22 * ease, 0.0, 0.0)
    set_world_rot("Chest",   0.18 * ease, 0.0, 0.0)
    set_world_rot("Head",    0.25 * ease, -0.18 * fall_e, 0.15 * fall_e)
    set_world_rot("Thigh_L",  0.35 * fall_e, 0.0,  0.12 * fall_e)
    set_world_rot("Thigh_R",  0.18 * fall_e, 0.0, -0.15 * fall_e)
    set_world_rot("Shin_L",  -0.45 * fall_e, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.22 * fall_e, 0.0, 0.0)
    # Arms flail outward on impact then drop
    arms_relaxed(swing_L=0.45 * (1.0 - fall_e) - 0.25 * fall_e, swing_R=0.35 * (1.0 - fall_e) - 0.35 * fall_e, elbow_L=0.45, elbow_R=0.35, drop=0.55 + 0.55 * fall_e)

bpy.context.scene.render.fps = 24
make_action("Idle",       36, pose_idle, loop=True)
make_action("Walk",       24, pose_walk, loop=True)
make_action("Run",        16, pose_run, loop=True)
make_action("Crouch",     36, pose_crouch, loop=True)
make_action("CrouchWalk", 28, pose_crouch_walk, loop=True)
make_action("Hide",       36, pose_hide, loop=True)
make_action("Knock",      20, pose_knock, loop=False)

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
        bg.inputs[0].default_value = (0.18, 0.20, 0.24, 1.0)
        bg.inputs[1].default_value = 1.4
    ldata = bpy.data.lights.new("Sun", 'SUN')
    ldata.energy = 3.5
    lobj = bpy.data.objects.new("Sun", ldata)
    lobj.rotation_euler = (0.7, 0.3, 2.5)
    scene.collection.objects.link(lobj)

    cam_data = bpy.data.cameras.new("Cam")
    cam = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam)
    scene.camera = cam

    def look_at(c_obj, tgt):
        c_obj.rotation_euler = (tgt - c_obj.location).to_track_quat('-Z', 'Y').to_euler()

    # Disable NLA during manual pose previews so stacked NLA tracks don't override frame 1
    if arm.animation_data:
        arm.animation_data.use_nla = False
        arm.animation_data.action = None
    bpy.ops.object.mode_set(mode='POSE')

    # 1. Idle front view (arms relaxed freely at sides, full color textures!)
    reset_pose(); pose_idle(0.0); bpy.context.view_layer.update()
    cam.location = Vector((0.0, 2.4, 0.95))
    look_at(cam, Vector((0.0, 0.0, 0.85)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "girl_idle_front.png")
    bpy.ops.render.render(write_still=True)

    # 2. Run side-3/4 view (free swinging arms & legs!)
    reset_pose(); pose_run(math.pi * 0.5); bpy.context.view_layer.update()
    cam.location = Vector((1.8, 1.5, 0.95))
    look_at(cam, Vector((0.0, 0.0, 0.85)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "girl_run_pose.png")
    bpy.ops.render.render(write_still=True)

    # 3. Hide pose (tucked low)
    reset_pose(); pose_hide(0.0); bpy.context.view_layer.update()
    cam.location = Vector((1.6, 1.4, 0.75))
    look_at(cam, Vector((0.0, 0.0, 0.50)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "girl_hide_pose.png")
    bpy.ops.render.render(write_still=True)

    # 4. Knock pose (collapsed on impact)
    reset_pose(); pose_knock(1.0); bpy.context.view_layer.update()
    cam.location = Vector((2.1, 1.3, 1.1))
    look_at(cam, Vector((0.0, -0.35, 0.30)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "girl_knock_pose.png")
    bpy.ops.render.render(write_still=True)

    print("Previews saved to", PREVIEW_DIR)
