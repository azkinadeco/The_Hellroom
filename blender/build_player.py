"""Build rigged & animated player_girl.glb from Laura/Tachy 4.0+.blend for The Hellroom.
Normalizes Laura to 1.68m facing +Y in Blender (-Z in Three.js), cleans materials &
downscales 8K/4K textures cleanly (preserving alpha on hair/eyelashes), builds a
20-bone A-pose humanoid armature fitted to her exact anatomy, bakes 7 animations
(Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock), exports GLB, and renders 4 previews.
"""
import bpy, math, os, sys
from mathutils import Vector, Matrix

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC_BLEND = os.path.join(ROOT, "Laura", "Tachy 4.0+.blend")
OUT_GLB = os.path.join(ROOT, "assets", "models", "player_girl.glb")
PREVIEW_DIR = os.path.join(ROOT, "blender", "previews")
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)
NO_RENDER = "--no-render" in sys.argv

print("[1/6] Opening Laura/Tachy 4.0+.blend...")
bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)

# Keep only the 7 character meshes; remove studio lights & empties
keep_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_viewport]
for o in list(bpy.data.objects):
    if o not in keep_meshes:
        bpy.data.objects.remove(o, do_unlink=True)
print(f"    Kept {len(keep_meshes)} meshes: {[m.name for m in keep_meshes]}")

print("[2/6] Cleaning materials & downscaling BaseColor textures (skipping heavy 12K normal/roughness)...")
CLIP_MATS = {"hair", "eyes_lashes"}
used_images = set()

for m in keep_meshes:
    for mat in m.data.materials:
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not bsdf:
            continue

        bc_img = None
        al_img = None
        if "Base Color" in bsdf.inputs and bsdf.inputs["Base Color"].is_linked:
            src = bsdf.inputs["Base Color"].links[0].from_node
            if src.type == 'TEX_IMAGE' and src.image:
                bc_img = src.image
            else:
                for inp in src.inputs:
                    if inp.is_linked and inp.links[0].from_node.type == 'TEX_IMAGE':
                        bc_img = inp.links[0].from_node.image
                        break
        if "Alpha" in bsdf.inputs and bsdf.inputs["Alpha"].is_linked:
            src = bsdf.inputs["Alpha"].links[0].from_node
            if src.type == 'TEX_IMAGE' and src.image:
                al_img = src.image
        bc_val = tuple(bsdf.inputs["Base Color"].default_value)

        # Rebuild ultra-clean Principled BSDF (zero SSS/Transmission/Coat/Normal grime)
        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        new_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        new_bsdf.inputs["Metallic"].default_value = 0.0
        new_bsdf.inputs["Roughness"].default_value = 0.70
        if "Specular" in new_bsdf.inputs:
            new_bsdf.inputs["Specular"].default_value = 0.25
        if "Subsurface" in new_bsdf.inputs:
            new_bsdf.inputs["Subsurface"].default_value = 0.0
        nt.links.new(new_bsdf.outputs["BSDF"], out.inputs["Surface"])

        if bc_img:
            used_images.add(bc_img)
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = bc_img
            nt.links.new(tex.outputs["Color"], new_bsdf.inputs["Base Color"])
            if mat.name in CLIP_MATS:
                nt.links.new(tex.outputs["Alpha"], new_bsdf.inputs["Alpha"])
        else:
            new_bsdf.inputs["Base Color"].default_value = bc_val

        if mat.name in CLIP_MATS and al_img and al_img != bc_img:
            used_images.add(al_img)
            atex = nt.nodes.new("ShaderNodeTexImage")
            atex.image = al_img
            nt.links.new(atex.outputs["Color"], new_bsdf.inputs["Alpha"])

        if mat.name in CLIP_MATS:
            mat.blend_method = 'CLIP'
            mat.alpha_threshold = 0.35
            mat.use_backface_culling = False
        else:
            mat.blend_method = 'OPAQUE'
            mat.use_backface_culling = False

# Remove all unused images FIRST (so 250 MB 12K normal & 45 MB roughness are never loaded!)
for img in list(bpy.data.images):
    if img not in used_images:
        bpy.data.images.remove(img, do_unlink=True)

# Downscale used images cleanly & pack them so GLB is self-contained and fast
for img in used_images:
    img.reload()
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0:
        continue
    low_res = any(k in img.name.lower() for k in ("eye", "teeth", "lash"))
    cap = 512 if low_res else 1024
    if max(w, h) > cap:
        s = cap / max(w, h)
        img.scale(max(1, int(w * s)), max(1, int(h * s)))
    # Convert hair_opacity_basecolor.png (grayscale mask where RGB = opacity) into true RGBA
    # with rich silky dark-chestnut hair color + crisp alpha cutout for glTF/Three.js!
    if "hair_opacity" in img.name.lower():
        px = list(img.pixels[:])
        for i in range(0, len(px), 4):
            lum = 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2]
            # Rich warm chestnut-brown hair with natural strand sheen (never glowing white, never pitch black)
            shade = 0.55 + 0.45 * lum
            px[i]     = min(1.0, 0.22 * shade)
            px[i + 1] = min(1.0, 0.15 * shade)
            px[i + 2] = min(1.0, 0.12 * shade)
            px[i + 3] = min(1.0, lum * 1.45)
        img.pixels[:] = px
        img.update()
    img.pack()
    print(f"    Texture {img.name}: {img.size[0]}x{img.size[1]} (packed)")

print("[3/6] Normalizing Laura to 1.68m tall facing +Y in Blender (-Z in Three.js)...")
# Remove shape keys first so Basis shape key never overrides body vertex normalization!
for m in keep_meshes:
    if m.data.shape_keys:
        m.shape_key_clear()

# Bake world matrices into vertices directly
for m in keep_meshes:
    mw = m.matrix_world.copy()
    if mw != Matrix.Identity(4):
        for v in m.data.vertices:
            v.co = mw @ v.co
        m.matrix_world = Matrix.Identity(4)
        m.data.update()

all_co = [v.co for m in keep_meshes for v in m.data.vertices]
min_z = min(v.z for v in all_co)
max_z = max(v.z for v in all_co)
mid_x = 0.5 * (min(v.x for v in all_co) + max(v.x for v in all_co))
mid_y = 0.5 * (min(v.y for v in all_co) + max(v.y for v in all_co))
scale = 1.68 / (max_z - min_z)

for m in keep_meshes:
    for v in m.data.vertices:
        x = (v.co.x - mid_x) * scale
        y = (v.co.y - mid_y) * scale
        z = (v.co.z - min_z) * scale
        # Rotate 180° around Z so character faces +Y in Blender (-Z in Three.js)
        v.co = Vector((-x, -y, z))
    m.data.update()

# Measure exact normalized anatomy landmarks from body & dress
body_obj = bpy.data.objects.get("body")
dress_obj = bpy.data.objects.get("dress")
bvs = [v.co for v in body_obj.data.vertices] if body_obj else []
dvs = [v.co for v in dress_obj.data.vertices] if dress_obj else []

def slice_mean(verts, cond, fallback):
    pts = [v for v in verts if cond(v)]
    if not pts:
        return Vector(fallback)
    return sum(pts, Vector((0, 0, 0))) / len(pts)

# Auto-locate Left arm (+X) joints along her natural A-pose!
sh_L = slice_mean(bvs, lambda v: 0.12 <= v.x <= 0.16 and 1.24 <= v.z <= 1.38, (0.14, 0.0, 1.32))
el_L = slice_mean(bvs, lambda v: 0.19 <= v.x <= 0.23 and 1.04 <= v.z <= 1.18, (0.21, 0.06, 1.11))
wr_L = slice_mean(bvs, lambda v: 0.25 <= v.x <= 0.29 and 0.90 <= v.z <= 1.04, (0.27, 0.14, 0.96))
hd_L = slice_mean(bvs, lambda v: v.x >= 0.29 and 0.84 <= v.z <= 0.98, (0.31, 0.18, 0.90))

# Auto-locate Left leg (+X) joints from dress/boots
hip_L  = Vector((0.095, 0.00, 0.88))
knee_L = slice_mean(dvs, lambda v: v.x > 0.02 and 0.42 <= v.z <= 0.50, (0.095, 0.01, 0.46))
ank_L  = slice_mean(dvs, lambda v: v.x > 0.02 and 0.08 <= v.z <= 0.14, (0.095, -0.01, 0.11))

print(f"    Landmarks L: sh={tuple(round(x,3) for x in sh_L)} el={tuple(round(x,3) for x in el_L)} wr={tuple(round(x,3) for x in wr_L)} hd={tuple(round(x,3) for x in hd_L)}")
print(f"    Legs L:      hip={tuple(round(x,3) for x in hip_L)} knee={tuple(round(x,3) for x in knee_L)} ank={tuple(round(x,3) for x in ank_L)}")

def mir(v):
    return Vector((-v.x, v.y, v.z))

print("[4/6] Building 20-bone A-pose Humanoid Armature & clean anatomical weights...")
arm_data = bpy.data.armatures.new("LauraRig")
arm = bpy.data.objects.new("LauraRig", arm_data)
bpy.context.scene.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm_data.edit_bones

def add_bone(name, head, tail, parent=None, connect=False):
    b = eb.new(name)
    b.head = Vector(head)
    b.tail = Vector(tail)
    if parent:
        b.parent = eb[parent]
        b.use_connect = connect
    return b

add_bone("Root",       (0.0, 0.0, 0.0),   (0.0, 0.0, 0.18))
add_bone("Pelvis",     (0.0, 0.0, 0.88),  (0.0, 0.0, 1.03), "Root")
add_bone("Spine",      (0.0, 0.0, 1.03),  (0.0, 0.0, 1.19), "Pelvis", True)
add_bone("Chest",      (0.0, 0.0, 1.19),  (0.0, 0.0, 1.38), "Spine",  True)
add_bone("Neck",       (0.0, 0.0, 1.38),  (0.0, 0.0, 1.46), "Chest",  True)
add_bone("Head",       (0.0, 0.0, 1.46),  (0.0, 0.0, 1.68), "Neck",   True)

# Arms (exact A-pose chain)
add_bone("Shoulder_L", (0.04, sh_L.y, sh_L.z + 0.02), sh_L, "Chest")
add_bone("UpperArm_L", sh_L, el_L, "Shoulder_L", True)
add_bone("Forearm_L",  el_L, wr_L, "UpperArm_L", True)
add_bone("Hand_L",     wr_L, hd_L, "Forearm_L",  True)

add_bone("Shoulder_R", (-0.04, sh_L.y, sh_L.z + 0.02), mir(sh_L), "Chest")
add_bone("UpperArm_R", mir(sh_L), mir(el_L), "Shoulder_R", True)
add_bone("Forearm_R",  mir(el_L), mir(wr_L), "UpperArm_R", True)
add_bone("Hand_R",     mir(wr_L), mir(hd_L), "Forearm_R",  True)

# Legs
add_bone("Thigh_L", hip_L,  knee_L, "Pelvis")
add_bone("Shin_L",  knee_L, ank_L,  "Thigh_L", True)
add_bone("Foot_L",  ank_L,  Vector((ank_L.x, ank_L.y + 0.14, 0.02)), "Shin_L", True)

add_bone("Thigh_R", mir(hip_L),  mir(knee_L), "Pelvis")
add_bone("Shin_R",  mir(knee_L), mir(ank_L),  "Thigh_R", True)
add_bone("Foot_R",  mir(ank_L),  Vector((-ank_L.x, ank_L.y + 0.14, 0.02)), "Shin_R", True)

bone_segs = {b.name: (b.head.copy(), b.tail.copy()) for b in eb}
bone_names = list(bone_segs.keys())
bpy.ops.object.mode_set(mode='OBJECT')

def seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-8:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

# Parent all meshes to LauraRig and assign clean anatomical vertex weights
for m in keep_meshes:
    m.parent = arm
    mod = m.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    m.vertex_groups.clear()
    vgroups = {bn: m.vertex_groups.new(name=bn) for bn in bone_names}
    nm = m.name.lower()

    if nm in ("eyes", "eyelashes", "teeth"):
        vgroups["Head"].add(list(range(len(m.data.vertices))), 1.0, 'REPLACE')
        continue

    if nm == "hair":
        for v in m.data.vertices:
            z = v.co.z
            if z >= 1.38:
                vgroups["Head"].add([v.index], 1.0, 'REPLACE')
            else:
                # Smooth blend for lower hair strands resting near shoulders/chest
                t = max(0.0, min(1.0, (z - 1.20) / 0.18))
                vgroups["Head"].add([v.index], 0.35 + 0.65 * t, 'REPLACE')
                vgroups["Chest"].add([v.index], 0.65 * (1.0 - t), 'REPLACE')
        continue

    for v in m.data.vertices:
        p = v.co
        w = {}
        if nm == "dress":
            # Dress/skirt/pants/boots: legs below Z=0.88, smoothly blended into Pelvis/Spine at waist
            if p.z < 0.86:
                side = "L" if p.x >= 0.0 else "R"
                cands = [f"Thigh_{side}", f"Shin_{side}", f"Foot_{side}"]
                if p.z > 0.72:
                    cands.append("Pelvis")
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0004)
            else:
                cands = ["Pelvis", "Spine", "Chest"]
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0005)
        else:
            # Body & Shirt
            side = "L" if p.x >= 0.0 else "R"
            arm_bones = [f"UpperArm_{side}", f"Forearm_{side}", f"Hand_{side}"]
            d_arm = min(seg_dist(p, *bone_segs[bn]) for bn in arm_bones)
            d_torso = min(seg_dist(p, *bone_segs[bn]) for bn in ["Pelvis", "Spine", "Chest", "Neck", "Head"])

            if p.z > 1.40:
                for bn in ["Chest", "Neck", "Head"]:
                    d = seg_dist(p, *bone_segs[bn])
                    bias = 1.8 if bn == "Head" else 1.0
                    w[bn] = bias / (d * d * d + 0.00025)
            elif p.z > 0.84 and ((p.z > 1.02 and abs(p.x) > 0.145) or abs(p.x) > 0.205) and d_arm < d_torso * 1.15:
                cands = [f"Shoulder_{side}", f"UpperArm_{side}", f"Forearm_{side}", f"Hand_{side}"]
                if abs(p.x) < 0.19 and p.z > 1.15:
                    cands.append("Chest")
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.00025)
            elif p.z < 0.86:
                cands = [f"Thigh_{side}", f"Shin_{side}"]
                if p.z > 0.72:
                    cands.append("Pelvis")
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0004)
            else:
                cands = ["Pelvis", "Spine", "Chest", f"Shoulder_{side}"]
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0005)

        top = sorted(w.items(), key=lambda kv: kv[1], reverse=True)[:3]
        tot = sum(val for _, val in top)
        if tot > 0:
            for bn, val in top:
                vgroups[bn].add([v.index], val / tot, 'REPLACE')

print("[5/6] Baking Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock animations...")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones
for pbone in pb:
    pbone.rotation_mode = 'XYZ'

# World-space rotation convention (Laura faces +Y, +X is her Left, +Z is Up):
# Right-hand rule around +X: +Y -> +Z -> -Y -> -Z -> +Y.
# - Torso (+Z):  (-rx) leans FORWARD (+Y); (+rx) leans BACKWARD (-Y).
# - Legs (-Z):   (+rx) swings leg FORWARD (+Y); (-rx) swings leg / bends knee BACKWARD (-Y).
# - Arms (A-pose ~60° down from horizontal): (+ry) drops Left arm further DOWN toward -Z; (-ry) drops Right arm DOWN;
#                then (+rx) swings hanging arm FORWARD (+Y); (-rx) swings BACKWARD (-Y).
# - Forearms:    (+rz) bends Left forearm FORWARD (+Y); (-rz) bends Right forearm FORWARD (+Y).

def set_world_rot(bn, rx, ry, rz):
    b = arm.data.bones[bn]
    m_rest = b.matrix_local.to_3x3()
    m_world = Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rx, 3, 'X')
    m_local = m_rest.inverted() @ m_world @ m_rest
    pb[bn].rotation_euler = m_local.to_euler('XYZ')

def set_world_loc(bn, dx, dy, dz):
    b = arm.data.bones[bn]
    m_rest = b.matrix_local.to_3x3()
    pb[bn].location = m_rest.inverted() @ Vector((dx, dy, dz))

def set_arm_rot(side, drop, swing):
    bn = f"UpperArm_{side}"
    b = arm.data.bones[bn]
    m_rest = b.matrix_local.to_3x3()
    ry = drop if side == "L" else -drop
    m_world = Matrix.Rotation(swing, 3, 'X') @ Matrix.Rotation(ry, 3, 'Y')
    m_local = m_rest.inverted() @ m_world @ m_rest
    pb[bn].rotation_euler = m_local.to_euler('XYZ')

def arms_relaxed(swing_L=0.0, swing_R=0.0, elbow_L=0.16, elbow_R=0.16, drop=0.22):
    set_world_rot("Shoulder_L", 0.0,  0.05, 0.0)
    set_world_rot("Shoulder_R", 0.0, -0.05, 0.0)
    set_arm_rot("L", drop, swing_L)
    set_arm_rot("R", drop, swing_R)
    # Elbow bend around +X (since forearm hangs down-forward in A-pose, +rx curls forearm forward/up!)
    set_world_rot("Forearm_L", elbow_L, 0.0, 0.0)
    set_world_rot("Forearm_R", elbow_R, 0.0, 0.0)

def reset_pose():
    for pbone in pb:
        pbone.location = (0.0, 0.0, 0.0)
        pbone.rotation_euler = (0.0, 0.0, 0.0)

def key_pose(frame):
    for pbone in pb:
        if pbone.name == "Pelvis":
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

def pose_idle(t):
    s = math.sin(t)
    set_world_loc("Pelvis", 0.0, 0.0, s * 0.008)
    set_world_rot("Chest", s * 0.022, 0.0, 0.0)
    set_world_rot("Head", -s * 0.014, 0.0, math.sin(t * 0.5) * 0.04)
    arms_relaxed(swing_L=s * 0.025, swing_R=-s * 0.025, elbow_L=0.10, elbow_R=0.10, drop=0.20 + s * 0.015)

def pose_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(s) * 0.026
    set_world_loc("Pelvis", 0.0, 0.0, bob - 0.014)
    set_world_rot("Pelvis", -0.04, s * 0.03, -s * 0.05)
    set_world_rot("Spine",  -0.02, 0.0, s * 0.06)
    set_world_rot("Chest",  -0.02, 0.0, s * 0.05)
    set_world_rot("Head",    0.04, 0.0, -s * 0.05)
    set_world_rot("Thigh_L",  s * 0.38, 0.0, 0.0)
    set_world_rot("Thigh_R", -s * 0.38, 0.0, 0.0)
    set_world_rot("Shin_L",  -(max(0.0, -c) * 0.48 + 0.05), 0.0, 0.0)
    set_world_rot("Shin_R",  -(max(0.0,  c) * 0.48 + 0.05), 0.0, 0.0)
    set_world_rot("Foot_L",   c * 0.14, 0.0, 0.0)
    set_world_rot("Foot_R",  -c * 0.14, 0.0, 0.0)
    arms_relaxed(swing_L=-s * 0.36, swing_R=s * 0.36, elbow_L=0.18 + max(0.0, -s) * 0.22, elbow_R=0.18 + max(0.0, s) * 0.22, drop=0.20)

def pose_run(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(s) * 0.055
    set_world_loc("Pelvis", 0.0, 0.0, bob - 0.038)
    set_world_rot("Pelvis", -0.16, s * 0.045, -s * 0.08)
    set_world_rot("Spine",  -0.10, 0.0, s * 0.10)
    set_world_rot("Chest",  -0.08, 0.0, s * 0.08)
    set_world_rot("Head",    0.20, 0.0, -s * 0.08)
    set_world_rot("Thigh_L",  s * 0.65 + 0.10, 0.0, 0.0)
    set_world_rot("Thigh_R", -s * 0.65 + 0.10, 0.0, 0.0)
    set_world_rot("Shin_L",  -(max(0.0, -c) * 0.88 + 0.14), 0.0, 0.0)
    set_world_rot("Shin_R",  -(max(0.0,  c) * 0.88 + 0.14), 0.0, 0.0)
    set_world_rot("Foot_L",   c * 0.20, 0.0, 0.0)
    set_world_rot("Foot_R",  -c * 0.20, 0.0, 0.0)
    arms_relaxed(swing_L=-s * 0.62 + 0.08, swing_R=s * 0.62 + 0.08, elbow_L=0.95, elbow_R=0.95, drop=0.16)

def pose_crouch(t):
    s = math.sin(t)
    set_world_loc("Pelvis", 0.0, 0.0, -0.32 + s * 0.008)
    set_world_rot("Pelvis", -0.24, 0.0, 0.0)
    set_world_rot("Spine",  -0.14, 0.0, 0.0)
    set_world_rot("Chest",  -0.08 + s * 0.02, 0.0, 0.0)
    set_world_rot("Head",    0.32, 0.0, 0.0)
    set_world_rot("Thigh_L",  0.80, 0.0, 0.0)
    set_world_rot("Thigh_R",  0.74, 0.0, 0.0)
    set_world_rot("Shin_L",  -1.15, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.10, 0.0, 0.0)
    set_world_rot("Foot_L",   0.32, 0.0, 0.0)
    set_world_rot("Foot_R",   0.30, 0.0, 0.0)
    arms_relaxed(swing_L=0.25, swing_R=0.25, elbow_L=0.58, elbow_R=0.58, drop=0.18)

def pose_crouch_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    set_world_loc("Pelvis", 0.0, 0.0, -0.30 + abs(s) * 0.024)
    set_world_rot("Pelvis", -0.26, s * 0.035, -s * 0.05)
    set_world_rot("Spine",  -0.14, 0.0, s * 0.05)
    set_world_rot("Chest",  -0.08, 0.0, s * 0.04)
    set_world_rot("Head",    0.34, 0.0, -s * 0.04)
    set_world_rot("Thigh_L",  0.76 + s * 0.30, 0.0, 0.0)
    set_world_rot("Thigh_R",  0.76 - s * 0.30, 0.0, 0.0)
    set_world_rot("Shin_L", -(1.10 + max(0.0, -c) * 0.30), 0.0, 0.0)
    set_world_rot("Shin_R", -(1.10 + max(0.0,  c) * 0.30), 0.0, 0.0)
    set_world_rot("Foot_L",   0.28 + c * 0.12, 0.0, 0.0)
    set_world_rot("Foot_R",   0.28 - c * 0.12, 0.0, 0.0)
    arms_relaxed(swing_L=0.25 - s * 0.22, swing_R=0.25 + s * 0.22, elbow_L=0.62, elbow_R=0.62, drop=0.18)

def pose_hide(t):
    s = math.sin(t)
    shiver = math.sin(t * 3.0) * 0.014
    set_world_loc("Pelvis", 0.0, 0.0, -0.42 + s * 0.006)
    set_world_rot("Pelvis", -0.32, 0.0, 0.0)
    set_world_rot("Spine",  -0.20, shiver, 0.0)
    set_world_rot("Chest",  -0.14 + s * 0.02, -shiver, 0.0)
    set_world_rot("Head",    0.18, 0.0, math.sin(t * 0.5) * 0.07)
    set_world_rot("Thigh_L",  1.02, 0.0, 0.0)
    set_world_rot("Thigh_R",  1.02, 0.0, 0.0)
    set_world_rot("Shin_L",  -1.48, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.48, 0.0, 0.0)
    set_world_rot("Foot_L",   0.42, 0.0, 0.0)
    set_world_rot("Foot_R",   0.42, 0.0, 0.0)
    arms_relaxed(swing_L=0.52, swing_R=0.52, elbow_L=1.15, elbow_R=1.15, drop=0.14)

def pose_knock(u):
    k = min(1.0, u * 1.35)
    ease = 1.0 - (1.0 - k) ** 2
    fall = max(0.0, (u - 0.15) / 0.85)
    fall_e = 1.0 - (1.0 - fall) ** 3
    set_world_loc("Pelvis", 0.0, -0.42 * fall_e, -0.74 * fall_e)
    set_world_rot("Pelvis",  1.38 * fall_e + 0.18 * ease, 0.10 * ease, 0.14 * fall_e)
    set_world_rot("Spine",   0.18 * ease, 0.0, 0.0)
    set_world_rot("Chest",   0.16 * ease, 0.0, 0.0)
    set_world_rot("Head",    0.22 * ease, -0.15 * fall_e, 0.12 * fall_e)
    set_world_rot("Thigh_L",  0.32 * fall_e, 0.0,  0.10 * fall_e)
    set_world_rot("Thigh_R",  0.16 * fall_e, 0.0, -0.12 * fall_e)
    set_world_rot("Shin_L",  -0.40 * fall_e, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.20 * fall_e, 0.0, 0.0)
    arms_relaxed(swing_L=0.35 * (1.0 - fall_e) - 0.20 * fall_e, swing_R=0.25 * (1.0 - fall_e) - 0.28 * fall_e, elbow_L=0.30, elbow_R=0.25, drop=-0.15 + 0.25 * fall_e)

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

print(f"[6/6] Exporting Laura to {OUT_GLB}...")
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
for m in keep_meshes:
    m.select_set(True)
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
    export_image_format='AUTO',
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
        bg.inputs[1].default_value = 1.4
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

    if arm.animation_data:
        arm.animation_data.use_nla = False
        arm.animation_data.action = None
    bpy.context.view_layer.objects.active = arm
    bpy.ops.object.mode_set(mode='POSE')

    reset_pose(); pose_idle(0.0); bpy.context.view_layer.update()
    cam.location = Vector((0.0, 2.5, 0.96))
    look_at(cam, Vector((0.0, 0.0, 0.86)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_idle_front.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_run(math.pi * 0.5); bpy.context.view_layer.update()
    cam.location = Vector((1.9, 1.5, 0.96))
    look_at(cam, Vector((0.0, 0.0, 0.86)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_run_pose.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_hide(0.0); bpy.context.view_layer.update()
    cam.location = Vector((1.7, 1.4, 0.76))
    look_at(cam, Vector((0.0, 0.0, 0.50)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_hide_pose.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_knock(1.0); bpy.context.view_layer.update()
    cam.location = Vector((2.2, 1.3, 1.1))
    look_at(cam, Vector((0.0, -0.35, 0.30)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_knock_pose.png")
    bpy.ops.render.render(write_still=True)

    print("Previews saved to", PREVIEW_DIR)
