"""Build ultra-articulated, 60 FPS rigged & animated player_girl.glb from Laura/Tachy 4.0+.blend.
32-bone full humanoid rig:
  - Spine chain: Root -> Pelvis -> Spine -> Spine2 -> Chest -> Neck -> Head
  - Facial blink: Eyelid_L, Eyelid_R (smooth anatomical eye blinking over eyeballs)
  - Arms & Hands: Shoulder -> UpperArm -> Forearm -> Hand (wrist) -> Fingers -> FingersTip + Thumb (L/R)
  - Legs & Feet: Thigh -> Shin -> Foot (ankle) -> Toe (heel-strike / toe-off roll) (L/R)
60 FPS biomechanical animations (BEZIER smooth curves, phase lag, weight shift, hip sway,
wrist drag, finger curl, ankle/toe roll, breathing, eye blink):
  Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock.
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

keep_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and not o.hide_viewport]
for o in list(bpy.data.objects):
    if o not in keep_meshes:
        bpy.data.objects.remove(o, do_unlink=True)
print(f"    Kept {len(keep_meshes)} meshes: {[m.name for m in keep_meshes]}")

print("[2/6] Cleaning materials & packing optimized textures...")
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

for img in list(bpy.data.images):
    if img not in used_images:
        bpy.data.images.remove(img, do_unlink=True)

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
    if "hair_opacity" in img.name.lower():
        px = list(img.pixels[:])
        for i in range(0, len(px), 4):
            lum = 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2]
            shade = 0.55 + 0.45 * lum
            px[i]     = min(1.0, 0.22 * shade)
            px[i + 1] = min(1.0, 0.15 * shade)
            px[i + 2] = min(1.0, 0.12 * shade)
            px[i + 3] = min(1.0, lum * 1.45)
        img.pixels[:] = px
        img.update()
    img.pack()

print("[3/6] Normalizing Laura to 1.68m tall facing +Y in Blender (-Z in Three.js)...")
for m in keep_meshes:
    if m.data.shape_keys:
        m.shape_key_clear()
for m in keep_meshes:
    mw = m.matrix_world.copy()
    if mw != Matrix.Identity(4):
        for v in m.data.vertices:
            v.co = mw @ v.co
        m.matrix_world = Matrix.Identity(4)
        m.data.update()

all_co = [v.co for m in keep_meshes for v in m.data.vertices]
min_z, max_z = min(v.z for v in all_co), max(v.z for v in all_co)
mid_x = 0.5 * (min(v.x for v in all_co) + max(v.x for v in all_co))
mid_y = 0.5 * (min(v.y for v in all_co) + max(v.y for v in all_co))
scale = 1.68 / (max_z - min_z)

for m in keep_meshes:
    for v in m.data.vertices:
        x = (v.co.x - mid_x) * scale
        y = (v.co.y - mid_y) * scale
        z = (v.co.z - min_z) * scale
        v.co = Vector((-x, -y, z))
    m.data.update()

# Exact measured anatomical joints
sh_L  = Vector((0.138, -0.032, 1.308))
el_L  = Vector((0.212,  0.004, 1.114))
wr_L  = Vector((0.262,  0.095, 0.992))
kn_L  = Vector((0.278,  0.142, 0.944))
fm_L  = Vector((0.289,  0.178, 0.916))
ft_L  = Vector((0.295,  0.210, 0.895))
th0_L = Vector((0.264,  0.132, 0.985))
th1_L = Vector((0.252,  0.182, 0.968))

hip_L  = Vector((0.095,  0.000, 0.880))
knee_L = Vector((0.101, -0.034, 0.460))
ank_L  = Vector((0.118, -0.040, 0.108))
ball_L = Vector((0.118,  0.024, 0.022))
toe_L  = Vector((0.118,  0.074, 0.015))

eye_L  = Vector((0.030,  0.048, 1.550))

def mir(v):
    return Vector((-v.x, v.y, v.z))

print("[4/6] Building 32-bone Full Humanoid Rig (spine, eyelids, wrists, fingers, thumbs, ankles, toes)...")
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

# Articulated Spine + Neck + Head + Eyelids
add_bone("Root",     (0.0, 0.0, 0.0),   (0.0, 0.0, 0.16))
add_bone("Pelvis",   (0.0, 0.0, 0.88),  (0.0, 0.0, 0.99), "Root")
add_bone("Spine",    (0.0, 0.0, 0.99),  (0.0, 0.0, 1.12), "Pelvis", True)
add_bone("Spine2",   (0.0, 0.0, 1.12),  (0.0, 0.0, 1.25), "Spine",  True)
add_bone("Chest",    (0.0, 0.0, 1.25),  (0.0, 0.0, 1.38), "Spine2", True)
add_bone("Neck",     (0.0, 0.0, 1.38),  (0.0, 0.0, 1.46), "Chest",  True)
add_bone("Head",     (0.0, 0.0, 1.46),  (0.0, 0.0, 1.68), "Neck",   True)
add_bone("Eyelid_L", eye_L, eye_L + Vector((0.0, 0.032, 0.006)), "Head")
add_bone("Eyelid_R", mir(eye_L), mir(eye_L) + Vector((0.0, 0.032, 0.006)), "Head")

# Left & Right Arms + Wrists + Fingers + Finger Tips + Thumbs
for side, fn in (("L", lambda v: v), ("R", mir)):
    sx = 0.038 if side == "L" else -0.038
    add_bone(f"Shoulder_{side}",   (sx, sh_L.y, sh_L.z + 0.02), fn(sh_L), "Chest")
    add_bone(f"UpperArm_{side}",   fn(sh_L),  fn(el_L),  f"Shoulder_{side}", True)
    add_bone(f"Forearm_{side}",    fn(el_L),  fn(wr_L),  f"UpperArm_{side}", True)
    add_bone(f"Hand_{side}",       fn(wr_L),  fn(kn_L),  f"Forearm_{side}",  True)
    add_bone(f"Fingers_{side}",    fn(kn_L),  fn(fm_L),  f"Hand_{side}",     True)
    add_bone(f"FingersTip_{side}", fn(fm_L),  fn(ft_L),  f"Fingers_{side}",  True)
    add_bone(f"Thumb_{side}",      fn(th0_L), fn(th1_L), f"Hand_{side}",     False)

# Left & Right Legs + Ankles + Toes
for side, fn in (("L", lambda v: v), ("R", mir)):
    add_bone(f"Thigh_{side}", fn(hip_L),  fn(knee_L), "Pelvis")
    add_bone(f"Shin_{side}",  fn(knee_L), fn(ank_L),  f"Thigh_{side}", True)
    add_bone(f"Foot_{side}",  fn(ank_L),  fn(ball_L), f"Shin_{side}",  True)
    add_bone(f"Toe_{side}",   fn(ball_L), fn(toe_L),  f"Foot_{side}",  True)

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

# Assign smooth anatomical weights across all 7 meshes (including eyelids, fingers, thumbs, toes)
for m in keep_meshes:
    m.parent = arm
    mod = m.modifiers.new("Armature", 'ARMATURE')
    mod.object = arm
    m.vertex_groups.clear()
    vgroups = {bn: m.vertex_groups.new(name=bn) for bn in bone_names}
    nm = m.name.lower()

    if nm in ("eyes", "teeth"):
        vgroups["Head"].add(list(range(len(m.data.vertices))), 1.0, 'REPLACE')
        continue

    if nm == "eyelashes":
        # Upper eyelashes follow Eyelid_L/R smoothly for realistic blinking!
        for v in m.data.vertices:
            p = v.co
            side = "L" if p.x >= 0.0 else "R"
            if p.z >= 1.551:
                t = max(0.0, min(1.0, (p.z - 1.551) / 0.008))
                w_lid = 0.25 + 0.75 * t
                vgroups[f"Eyelid_{side}"].add([v.index], w_lid, 'REPLACE')
                if w_lid < 1.0:
                    vgroups["Head"].add([v.index], 1.0 - w_lid, 'REPLACE')
            else:
                vgroups["Head"].add([v.index], 1.0, 'REPLACE')
        continue

    if nm == "hair":
        for v in m.data.vertices:
            z = v.co.z
            if z >= 1.38:
                vgroups["Head"].add([v.index], 1.0, 'REPLACE')
            else:
                t = max(0.0, min(1.0, (z - 1.18) / 0.20))
                vgroups["Head"].add([v.index], 0.30 + 0.70 * t, 'REPLACE')
                vgroups["Chest"].add([v.index], 0.70 * (1.0 - t), 'REPLACE')
        continue

    for v in m.data.vertices:
        p = v.co
        w = {}
        side = "L" if p.x >= 0.0 else "R"

        if nm == "dress":
            if p.z < 0.86:
                cands = [f"Thigh_{side}", f"Shin_{side}", f"Foot_{side}", f"Toe_{side}"]
                if p.z > 0.72:
                    cands.append("Pelvis")
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    # Crisp foot/toe bend near the ball of the foot
                    if bn == f"Toe_{side}" and p.y > 0.015 and p.z < 0.055:
                        w[bn] = 2.4 / (d * d * d + 0.00012)
                    elif bn == f"Foot_{side}" and p.z < 0.11:
                        w[bn] = 1.6 / (d * d * d + 0.00018)
                    else:
                        w[bn] = 1.0 / (d * d * d + 0.0004)
            else:
                for bn in ["Pelvis", "Spine", "Spine2"]:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0005)
        else:
            # Body & Shirt
            # Subtle upper-eyelid skin rim follows Eyelid_L/R during blink!
            if nm == "body" and 1.552 <= p.z <= 1.571 and p.y > 0.042 and 0.010 <= abs(p.x) <= 0.052:
                ey = eye_L if side == "L" else mir(eye_L)
                dx = (p.x - ey.x) / 0.022
                dz = (p.z - 1.560) / 0.010
                r2 = dx * dx + dz * dz
                if r2 < 1.0:
                    wl = 0.85 * (1.0 - r2)
                    vgroups[f"Eyelid_{side}"].add([v.index], wl, 'REPLACE')
                    vgroups["Head"].add([v.index], 1.0 - wl, 'REPLACE')
                    continue

            arm_bones = [f"UpperArm_{side}", f"Forearm_{side}", f"Hand_{side}", f"Fingers_{side}", f"FingersTip_{side}", f"Thumb_{side}"]
            d_arm = min(seg_dist(p, *bone_segs[bn]) for bn in arm_bones)
            d_torso = min(seg_dist(p, *bone_segs[bn]) for bn in ["Pelvis", "Spine", "Spine2", "Chest", "Neck", "Head"])

            if p.z > 1.40:
                for bn in ["Chest", "Neck", "Head"]:
                    d = seg_dist(p, *bone_segs[bn])
                    bias = 1.9 if bn == "Head" else 1.0
                    w[bn] = bias / (d * d * d + 0.00025)
            elif p.z > 0.84 and ((p.z > 1.02 and abs(p.x) > 0.145) or abs(p.x) > 0.205) and d_arm < d_torso * 1.15:
                # Fine hand/finger/thumb weighting when past the wrist!
                if p.z < 1.015 and p.y > 0.085 and abs(p.x) > 0.235:
                    # Thumb sits higher/more medial (smaller |x|, higher z) than the 4 fingers
                    is_thumb = (p.z > 0.955 and p.y > 0.125 and abs(p.x) < 0.272)
                    if is_thumb:
                        cands = [f"Hand_{side}", f"Thumb_{side}"]
                    else:
                        cands = [f"Forearm_{side}", f"Hand_{side}", f"Fingers_{side}", f"FingersTip_{side}"]
                    for bn in cands:
                        d = seg_dist(p, *bone_segs[bn])
                        w[bn] = 1.0 / (d * d * d + 0.00004)
                else:
                    cands = [f"Shoulder_{side}", f"UpperArm_{side}", f"Forearm_{side}", f"Hand_{side}"]
                    if abs(p.x) < 0.19 and p.z > 1.15:
                        cands.append("Chest")
                    for bn in cands:
                        d = seg_dist(p, *bone_segs[bn])
                        w[bn] = 1.0 / (d * d * d + 0.00022)
            elif p.z < 0.86:
                cands = [f"Thigh_{side}", f"Shin_{side}"]
                if p.z > 0.72:
                    cands.append("Pelvis")
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0004)
            else:
                cands = ["Pelvis", "Spine", "Spine2", "Chest", f"Shoulder_{side}"]
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.00045)

        top = sorted(w.items(), key=lambda kv: kv[1], reverse=True)[:3]
        tot = sum(val for _, val in top)
        if tot > 0:
            for bn, val in top:
                vgroups[bn].add([v.index], val / tot, 'REPLACE')

print("[5/6] Baking 60 FPS natural biomechanical animations (Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock)...")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones
for pbone in pb:
    pbone.rotation_mode = 'XYZ'

# World-space helpers (Laura faces +Y, +X is her Left, +Z is Up):
# - Torso (+Z): (-rx) leans FORWARD (+Y), (+rx) leans BACK (-Y); (+ry) rolls right, (+rz) twists CCW
# - Legs (-Z):  (+rx) swings leg FORWARD (+Y), (-rx) swings leg / bends knee BACK (-Y)
# - Foot (+Y):  (+rx) toes UP (heel strike), (-rx) toes DOWN (push-off)
# - Toe (+Y):   (+rx) toes bend UP to stay flat while heel lifts!
# - Eyelid (+Y):(-rx) closes upper eyelid DOWN over eyeball!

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

def set_arm_rot(side, drop, swing, twist=0.0):
    bn = f"UpperArm_{side}"
    b = arm.data.bones[bn]
    m_rest = b.matrix_local.to_3x3()
    ry = drop if side == "L" else -drop
    rz = twist if side == "L" else -twist
    m_world = Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(swing, 3, 'X') @ Matrix.Rotation(ry, 3, 'Y')
    m_local = m_rest.inverted() @ m_world @ m_rest
    pb[bn].rotation_euler = m_local.to_euler('XYZ')

def set_hand_curl(side, wrist_flex=0.0, wrist_yaw=0.0, curl=0.45, thumb=0.35):
    sgn = 1.0 if side == "L" else -1.0
    # Natural relaxed wrist angle + lag
    set_world_rot(f"Hand_{side}", wrist_flex, -sgn * 0.08, sgn * wrist_yaw)
    # Curl fingers inward toward the palm (eliminates stiff splayed mannequin hands!)
    set_world_rot(f"Fingers_{side}",    0.10 * curl, -sgn * 0.55 * curl,  sgn * 0.72 * curl)
    set_world_rot(f"FingersTip_{side}", 0.12 * curl, -sgn * 0.65 * curl,  sgn * 0.85 * curl)
    # Tuck thumb softly inward across palm
    set_world_rot(f"Thumb_{side}",     -0.25 * thumb, -sgn * 0.35 * thumb, -sgn * 0.45 * thumb)

def set_blink(amount):
    """amount in 0..1: 0 = eyes open, 1 = eyes smoothly closed."""
    a = -0.56 * max(0.0, min(1.0, amount))
    set_world_rot("Eyelid_L", a, 0.0, 0.0)
    set_world_rot("Eyelid_R", a, 0.0, 0.0)

def blink_pulse(u, center=0.62, half_width=0.032):
    """Natural crisp 0.13s blink pulse centered at normalized cycle time `center`."""
    d = abs(u - center)
    if d >= half_width:
        return 0.0
    # Smooth bell curve (fast close, slightly softer open)
    x = 1.0 - d / half_width
    return x * x * (3.0 - 2.0 * x)

def arms_natural(swing_L=0.0, swing_R=0.0, elbow_L=0.14, elbow_R=0.14, drop_L=0.22, drop_R=0.22,
                 twist_L=0.0, twist_R=0.0, shrug_L=0.04, shrug_R=0.04,
                 wrist_L=0.0, wrist_R=0.0, curl_L=0.42, curl_R=0.42):
    set_world_rot("Shoulder_L",  swing_L * 0.12,  shrug_L, -swing_L * 0.14)
    set_world_rot("Shoulder_R",  swing_R * 0.12, -shrug_R,  swing_R * 0.14)
    set_arm_rot("L", drop_L, swing_L, twist_L)
    set_arm_rot("R", drop_R, swing_R, twist_R)
    set_world_rot("Forearm_L", elbow_L, 0.0,  twist_L * 0.45)
    set_world_rot("Forearm_R", elbow_R, 0.0, -twist_R * 0.45)
    set_hand_curl("L", wrist_flex=wrist_L, wrist_yaw=0.06, curl=curl_L, thumb=curl_L * 0.85)
    set_hand_curl("R", wrist_flex=wrist_R, wrist_yaw=0.06, curl=curl_R, thumb=curl_R * 0.85)

def reset_pose():
    for pbone in pb:
        pbone.location = (0.0, 0.0, 0.0)
        pbone.rotation_euler = (0.0, 0.0, 0.0)

def key_pose(frame):
    for pbone in pb:
        if pbone.name == "Pelvis":
            pbone.keyframe_insert(data_path="location", frame=frame)
        pbone.keyframe_insert(data_path="rotation_euler", frame=frame)

def make_action(name, n_frames, pose_fn, loop=True, step=2):
    """Sample at 60 FPS with smooth BEZIER f-curves (step=2 => 30 keys/sec interpolated at 60fps)."""
    act = bpy.data.actions.new(name=name)
    act.use_fake_user = True
    arm.animation_data_create()
    arm.animation_data.action = act
    frames = list(range(0, n_frames, step)) + [n_frames]
    for f in frames:
        u = f / n_frames
        reset_pose()
        pose_fn(u)
        key_pose(f + 1)
    # Set smooth BEZIER interpolation on all f-curves for ultra-fluid 60fps playback
    for fc in act.fcurves:
        for kp in fc.keyframe_points:
            kp.interpolation = 'BEZIER'
            kp.handle_left_type = 'AUTO_CLAMPED'
            kp.handle_right_type = 'AUTO_CLAMPED'
    track = arm.animation_data.nla_tracks.new()
    track.name = name
    strip = track.strips.new(name, 1, act)
    strip.action_frame_end = n_frames + 1
    arm.animation_data.action = None
    return act

# ----- 1. IDLE (3.0s @ 60fps = 180 frames): contrapposto weight shift, breathing, head look, soft hands, blink -----
def pose_idle(u):
    t = u * math.tau
    br = math.sin(t * 2.0)       # 2 natural breaths per 3s cycle
    sway = math.sin(t)           # slow organic weight shift
    look = math.sin(t - 0.6)
    # Soft contrapposto hip shift & subtle knee unlock
    set_world_loc("Pelvis", sway * 0.016, 0.0, br * 0.005 - 0.010)
    set_world_rot("Pelvis", -0.02, sway * 0.028, -sway * 0.025)
    set_world_rot("Spine",   0.01 + br * 0.010, -sway * 0.018, sway * 0.018)
    set_world_rot("Spine2",  0.01 + br * 0.014, -sway * 0.014, sway * 0.014)
    set_world_rot("Chest",   br * 0.022, 0.0, 0.0)
    set_world_rot("Neck",   -br * 0.012, look * 0.025, look * 0.045)
    set_world_rot("Head",   -br * 0.014 + math.sin(t * 2.0 + 0.5) * 0.012, -look * 0.02, look * 0.065)
    # Subtle relaxed knees & grounded ankles
    set_world_rot("Thigh_L",  0.05 + sway * 0.025,  0.015, 0.02)
    set_world_rot("Thigh_R",  0.05 - sway * 0.025, -0.015, -0.02)
    set_world_rot("Shin_L",  -0.09 - sway * 0.04, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.09 + sway * 0.04, 0.0, 0.0)
    set_world_rot("Foot_L",   0.04 + sway * 0.015, 0.0, 0.0)
    set_world_rot("Foot_R",   0.04 - sway * 0.015, 0.0, 0.0)
    set_world_rot("Toe_L",    0.02, 0.0, 0.0)
    set_world_rot("Toe_R",    0.02, 0.0, 0.0)
    # Relaxed hanging arms with gentle breathing rise & curled fingers
    arms_natural(
        swing_L=0.03 + br * 0.018 - sway * 0.02,
        swing_R=0.03 + br * 0.018 + sway * 0.02,
        elbow_L=0.14 + br * 0.025,
        elbow_R=0.14 + br * 0.025,
        drop_L=0.22 - br * 0.016,
        drop_R=0.22 - br * 0.016,
        shrug_L=0.05 - br * 0.02,
        shrug_R=0.05 - br * 0.02,
        wrist_L=-0.06 - br * 0.03,
        wrist_R=-0.06 - br * 0.03,
        curl_L=0.45 + br * 0.05,
        curl_R=0.45 + br * 0.05,
    )
    set_blink(blink_pulse(u, center=0.58, half_width=0.028))

# ----- 2. WALK (1.0s @ 60fps = 60 frames): hip figure-8, counter-spine, phase-lagged arms/wrists, heel-toe roll -----
def pose_walk(u):
    t = u * math.tau
    s = math.sin(t)
    c = math.cos(t)
    # Double-frequency vertical bounce (peaks at mid-stance, dips at contact)
    bob = -math.cos(2.0 * t) * 0.020
    # Lateral weight shift onto stance foot + hip drop + pelvic twist
    set_world_loc("Pelvis", s * 0.022, 0.0, bob - 0.016)
    set_world_rot("Pelvis", -0.045, -s * 0.055, -s * 0.085)
    # Smooth counter-rotation up the spine
    set_world_rot("Spine",  -0.025,  s * 0.035,  s * 0.055)
    set_world_rot("Spine2", -0.020,  s * 0.025,  s * 0.055)
    set_world_rot("Chest",  -0.015,  s * 0.015,  s * 0.045)
    set_world_rot("Neck",    0.030, -s * 0.015, -s * 0.035)
    set_world_rot("Head",    0.040 + math.cos(2.0 * t) * 0.012, -s * 0.015, -s * 0.035)

    # Legs with realistic swing & knee flexion + heel-strike / toe-off roll
    th_L =  s * 0.42 + 0.04
    th_R = -s * 0.42 + 0.04
    # Knee bends sharply on swing-through, slight cushion bend on heel contact
    kn_L = -(max(0.0, -c) * 0.62 + max(0.0, s) * 0.10 + 0.05)
    kn_R = -(max(0.0,  c) * 0.62 + max(0.0, -s) * 0.10 + 0.05)
    # Ankle: toes UP at heel-strike (s>0, c>0), plantar-flex push-off at back (s<0)
    ft_L =  max(0.0, s) * 0.18 - max(0.0, -s) * 0.28 + c * 0.08
    ft_R =  max(0.0, -s) * 0.18 - max(0.0, s) * 0.28 - c * 0.08
    # Toe bends up to stay flat on floor during heel-lift push-off!
    to_L =  max(0.0, -s) * 0.38
    to_R =  max(0.0,  s) * 0.38

    set_world_rot("Thigh_L", th_L, 0.01, 0.0)
    set_world_rot("Thigh_R", th_R, -0.01, 0.0)
    set_world_rot("Shin_L",  kn_L, 0.0, 0.0)
    set_world_rot("Shin_R",  kn_R, 0.0, 0.0)
    set_world_rot("Foot_L",  ft_L, 0.0, 0.0)
    set_world_rot("Foot_R",  ft_R, 0.0, 0.0)
    set_world_rot("Toe_L",   to_L, 0.0, 0.0)
    set_world_rot("Toe_R",   to_R, 0.0, 0.0)

    # Phase-delayed arm swing (trails legs by 0.24 rad for organic momentum!) + loose wrist lag
    sa = math.sin(t - 0.24)
    sw = math.sin(t - 0.58)
    arms_natural(
        swing_L=-sa * 0.40 + 0.04,
        swing_R= sa * 0.40 + 0.04,
        elbow_L=0.18 + max(0.0, -sa) * 0.28,
        elbow_R=0.18 + max(0.0,  sa) * 0.28,
        drop_L=0.22,
        drop_R=0.22,
        twist_L=max(0.0, -sa) * 0.10,
        twist_R=max(0.0,  sa) * 0.10,
        wrist_L=-sw * 0.14 - 0.05,
        wrist_R= sw * 0.14 - 0.05,
        curl_L=0.46 + max(0.0, -sa) * 0.12,
        curl_R=0.46 + max(0.0,  sa) * 0.12,
    )
    set_blink(blink_pulse(u, center=0.72, half_width=0.055))

# ----- 3. RUN (0.67s @ 60fps = 40 frames): athletic drive, crisp knee lift, diagonal pumping arms, curled hands -----
def pose_run(u):
    t = u * math.tau
    s = math.sin(t)
    c = math.cos(t)
    bob = -math.cos(2.0 * t) * 0.046
    set_world_loc("Pelvis", s * 0.018, 0.0, bob - 0.042)
    set_world_rot("Pelvis", -0.16, -s * 0.065, -s * 0.12)
    set_world_rot("Spine",  -0.07,  s * 0.040,  s * 0.08)
    set_world_rot("Spine2", -0.06,  s * 0.030,  s * 0.08)
    set_world_rot("Chest",  -0.05,  s * 0.020,  s * 0.06)
    set_world_rot("Neck",    0.12, -s * 0.020, -s * 0.05)
    set_world_rot("Head",    0.16 + math.cos(2.0 * t) * 0.025, -s * 0.020, -s * 0.05)

    # Athletic stride: high knee drive + sharp heel kick-up + springy ankle push-off
    th_L =  s * 0.72 + 0.14
    th_R = -s * 0.72 + 0.14
    kn_L = -(max(0.0, -c) * 1.08 + max(0.0, s) * 0.14 + 0.12)
    kn_R = -(max(0.0,  c) * 1.08 + max(0.0, -s) * 0.14 + 0.12)
    ft_L =  max(0.0, s) * 0.16 - max(0.0, -s) * 0.42 + c * 0.12
    ft_R =  max(0.0, -s) * 0.16 - max(0.0, s) * 0.42 - c * 0.12
    to_L =  max(0.0, -s) * 0.46
    to_R =  max(0.0,  s) * 0.46

    set_world_rot("Thigh_L", th_L, 0.01, 0.0)
    set_world_rot("Thigh_R", th_R, -0.01, 0.0)
    set_world_rot("Shin_L",  kn_L, 0.0, 0.0)
    set_world_rot("Shin_R",  kn_R, 0.0, 0.0)
    set_world_rot("Foot_L",  ft_L, 0.0, 0.0)
    set_world_rot("Foot_R",  ft_R, 0.0, 0.0)
    set_world_rot("Toe_L",   to_L, 0.0, 0.0)
    set_world_rot("Toe_R",   to_R, 0.0, 0.0)

    # Energetic diagonal runner arms with curled fingers & wrist snap
    sa = math.sin(t - 0.18)
    sw = math.sin(t - 0.42)
    arms_natural(
        swing_L=-sa * 0.72 + 0.14,
        swing_R= sa * 0.72 + 0.14,
        elbow_L=0.92 + max(0.0, -sa) * 0.32,
        elbow_R=0.92 + max(0.0,  sa) * 0.32,
        drop_L=0.16,
        drop_R=0.16,
        twist_L=0.16 + max(0.0, -sa) * 0.14,
        twist_R=0.16 + max(0.0,  sa) * 0.14,
        shrug_L=0.02,
        shrug_R=0.02,
        wrist_L=-sw * 0.16,
        wrist_R= sw * 0.16,
        curl_L=0.82,
        curl_R=0.82,
    )
    set_blink(0.0)

# ----- 4. CROUCH (2.5s @ 60fps = 150 frames): grounded stealth stance, breathing, alert head scan, blink -----
def pose_crouch(u):
    t = u * math.tau
    br = math.sin(t * 2.0)
    scan = math.sin(t)
    set_world_loc("Pelvis", scan * 0.010, 0.0, -0.32 + br * 0.008)
    set_world_rot("Pelvis", -0.24, scan * 0.02, 0.0)
    set_world_rot("Spine",  -0.10, 0.0, 0.0)
    set_world_rot("Spine2", -0.08 + br * 0.015, 0.0, 0.0)
    set_world_rot("Chest",  -0.06 + br * 0.018, 0.0, 0.0)
    set_world_rot("Neck",    0.16, 0.0, scan * 0.05)
    set_world_rot("Head",    0.22 - br * 0.015, -scan * 0.02, scan * 0.09)
    set_world_rot("Thigh_L",  0.82, 0.02, 0.0)
    set_world_rot("Thigh_R",  0.76, -0.02, 0.0)
    set_world_rot("Shin_L",  -1.18, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.12, 0.0, 0.0)
    set_world_rot("Foot_L",   0.36, 0.0, 0.0)
    set_world_rot("Foot_R",   0.36, 0.0, 0.0)
    set_world_rot("Toe_L",    0.05, 0.0, 0.0)
    set_world_rot("Toe_R",    0.05, 0.0, 0.0)
    arms_natural(
        swing_L=0.26 + br * 0.02,
        swing_R=0.26 + br * 0.02,
        elbow_L=0.60 + br * 0.03,
        elbow_R=0.60 + br * 0.03,
        drop_L=0.18,
        drop_R=0.18,
        twist_L=0.14,
        twist_R=0.14,
        wrist_L=-0.10,
        wrist_R=-0.10,
        curl_L=0.58,
        curl_R=0.58,
    )
    set_blink(blink_pulse(u, center=0.45, half_width=0.032))

# ----- 5. CROUCH WALK (1.1s @ 60fps = 66 frames): stealthy low creeping stride with ankle/toe roll -----
def pose_crouch_walk(u):
    t = u * math.tau
    s = math.sin(t)
    c = math.cos(t)
    bob = -math.cos(2.0 * t) * 0.020
    set_world_loc("Pelvis", s * 0.020, 0.0, -0.31 + bob)
    set_world_rot("Pelvis", -0.26, -s * 0.045, -s * 0.07)
    set_world_rot("Spine",  -0.10,  s * 0.025,  s * 0.05)
    set_world_rot("Spine2", -0.08,  s * 0.020,  s * 0.04)
    set_world_rot("Chest",  -0.06,  0.0,        s * 0.04)
    set_world_rot("Neck",    0.16,  0.0,       -s * 0.04)
    set_world_rot("Head",    0.24,  0.0,       -s * 0.04)
    set_world_rot("Thigh_L",  0.78 + s * 0.32, 0.02, 0.0)
    set_world_rot("Thigh_R",  0.78 - s * 0.32, -0.02, 0.0)
    set_world_rot("Shin_L", -(1.12 + max(0.0, -c) * 0.34), 0.0, 0.0)
    set_world_rot("Shin_R", -(1.12 + max(0.0,  c) * 0.34), 0.0, 0.0)
    set_world_rot("Foot_L",   0.32 + c * 0.16 - max(0.0, -s) * 0.18, 0.0, 0.0)
    set_world_rot("Foot_R",   0.32 - c * 0.16 - max(0.0,  s) * 0.18, 0.0, 0.0)
    set_world_rot("Toe_L",    max(0.0, -s) * 0.34, 0.0, 0.0)
    set_world_rot("Toe_R",    max(0.0,  s) * 0.34, 0.0, 0.0)
    sa = math.sin(t - 0.22)
    arms_natural(
        swing_L=0.24 - sa * 0.22,
        swing_R=0.24 + sa * 0.22,
        elbow_L=0.64 + max(0.0, -sa) * 0.16,
        elbow_R=0.64 + max(0.0,  sa) * 0.16,
        drop_L=0.18,
        drop_R=0.18,
        twist_L=0.14,
        twist_R=0.14,
        wrist_L=-0.10 - sa * 0.08,
        wrist_R=-0.10 + sa * 0.08,
        curl_L=0.60,
        curl_R=0.60,
    )
    set_blink(blink_pulse(u, center=0.65, half_width=0.05))

# ----- 6. HIDE (2.5s @ 60fps = 150 frames): compact tense hiding, scared breathing, micro-tremor, quick blink -----
def pose_hide(u):
    t = u * math.tau
    br = math.sin(t * 3.0)       # faster scared shallow breathing
    trem = math.sin(t * 9.0) * 0.008
    glance = math.sin(t)
    set_world_loc("Pelvis", 0.0, 0.0, -0.42 + br * 0.005)
    set_world_rot("Pelvis", -0.32, 0.0, 0.0)
    set_world_rot("Spine",  -0.14, trem, 0.0)
    set_world_rot("Spine2", -0.12 + br * 0.018, -trem, 0.0)
    set_world_rot("Chest",  -0.10 + br * 0.022, trem, 0.0)
    set_world_rot("Neck",    0.10, 0.0, glance * 0.06)
    set_world_rot("Head",    0.16, -glance * 0.03, glance * 0.11)
    set_world_rot("Thigh_L",  1.04, 0.02, 0.0)
    set_world_rot("Thigh_R",  1.04, -0.02, 0.0)
    set_world_rot("Shin_L",  -1.50, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.50, 0.0, 0.0)
    set_world_rot("Foot_L",   0.46, 0.0, 0.0)
    set_world_rot("Foot_R",   0.46, 0.0, 0.0)
    set_world_rot("Toe_L",    0.08, 0.0, 0.0)
    set_world_rot("Toe_R",    0.08, 0.0, 0.0)
    arms_natural(
        swing_L=0.52 + br * 0.02,
        swing_R=0.52 + br * 0.02,
        elbow_L=1.22 + trem * 2.0,
        elbow_R=1.22 - trem * 2.0,
        drop_L=0.14,
        drop_R=0.14,
        twist_L=0.32,
        twist_R=0.32,
        shrug_L=-0.04,
        shrug_R=-0.04,
        wrist_L=-0.12,
        wrist_R=-0.12,
        curl_L=0.78,
        curl_R=0.78,
    )
    set_blink(blink_pulse(u, center=0.35, half_width=0.030))

# ----- 7. KNOCK (0.8s @ 60fps = 48 frames, non-looping): impact recoil -> collapse -> settle bounce -> eyes shut -----
def pose_knock(u):
    imp = min(1.0, u * 3.0)
    imp_e = 1.0 - (1.0 - imp) ** 2
    fall = max(0.0, min(1.0, (u - 0.12) / 0.72))
    fall_e = 1.0 - (1.0 - fall) ** 3
    # Tiny realistic floor impact settle bounce at u in [0.80, 1.0]
    bounce = math.sin(max(0.0, (u - 0.80) / 0.20) * math.pi) * 0.028 if u > 0.80 else 0.0
    set_world_loc("Pelvis", 0.0, -0.44 * fall_e, -0.74 * fall_e + bounce)
    set_world_rot("Pelvis",  1.38 * fall_e + 0.18 * imp_e, 0.10 * imp_e, 0.14 * fall_e)
    set_world_rot("Spine",   0.14 * imp_e, 0.0, 0.0)
    set_world_rot("Spine2",  0.12 * imp_e, 0.0, 0.0)
    set_world_rot("Chest",   0.12 * imp_e, 0.0, 0.0)
    set_world_rot("Neck",    0.10 * imp_e, -0.08 * fall_e, 0.08 * fall_e)
    set_world_rot("Head",    0.16 * imp_e, -0.14 * fall_e, 0.14 * fall_e)
    set_world_rot("Thigh_L",  0.34 * fall_e,  0.04 * fall_e,  0.12 * fall_e)
    set_world_rot("Thigh_R",  0.16 * fall_e, -0.04 * fall_e, -0.14 * fall_e)
    set_world_rot("Shin_L",  -0.44 * fall_e, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.22 * fall_e, 0.0, 0.0)
    set_world_rot("Foot_L",  -0.28 * fall_e, 0.0, 0.0)
    set_world_rot("Foot_R",  -0.32 * fall_e, 0.0, 0.0)
    set_world_rot("Toe_L",   -0.12 * fall_e, 0.0, 0.0)
    set_world_rot("Toe_R",   -0.12 * fall_e, 0.0, 0.0)
    arms_natural(
        swing_L=0.45 * (1.0 - fall_e) - 0.18 * fall_e,
        swing_R=0.35 * (1.0 - fall_e) - 0.28 * fall_e,
        elbow_L=0.38 * (1.0 - 0.4 * fall_e),
        elbow_R=0.30 * (1.0 - 0.4 * fall_e),
        drop_L=-0.22 + 0.34 * fall_e,
        drop_R=-0.18 + 0.30 * fall_e,
        wrist_L=0.20 * (1.0 - fall_e) - 0.15 * fall_e,
        wrist_R=0.18 * (1.0 - fall_e) - 0.15 * fall_e,
        curl_L=0.22 + 0.25 * fall_e,
        curl_R=0.22 + 0.25 * fall_e,
    )
    set_blink(min(1.0, u * 4.0))

bpy.context.scene.render.fps = 60
make_action("Idle",       180, pose_idle,        loop=True,  step=3)
make_action("Walk",        60, pose_walk,        loop=True,  step=2)
make_action("Run",         40, pose_run,         loop=True,  step=2)
make_action("Crouch",     150, pose_crouch,      loop=True,  step=3)
make_action("CrouchWalk",  66, pose_crouch_walk, loop=True,  step=2)
make_action("Hide",       150, pose_hide,        loop=True,  step=3)
make_action("Knock",       48, pose_knock,       loop=False, step=2)

reset_pose()
bpy.ops.object.mode_set(mode='OBJECT')

print(f"[6/6] Exporting 60fps 32-bone Laura to {OUT_GLB}...")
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
    print("Rendering verification previews (Idle, Blink closeup, Run with curled hands & foot roll, Hide)...")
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

    reset_pose(); pose_idle(0.25); bpy.context.view_layer.update()
    cam.location = Vector((0.0, 2.5, 0.96))
    look_at(cam, Vector((0.0, 0.0, 0.86)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_v2_idle.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_run(0.25); bpy.context.view_layer.update()
    cam.location = Vector((1.9, 1.5, 0.96))
    look_at(cam, Vector((0.0, 0.0, 0.86)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_v2_run.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_idle(0.58); bpy.context.view_layer.update()
    cam.location = Vector((0.0, 0.72, 1.56))
    look_at(cam, Vector((0.0, 0.0, 1.54)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_v2_blink.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_hide(0.25); bpy.context.view_layer.update()
    cam.location = Vector((1.7, 1.4, 0.76))
    look_at(cam, Vector((0.0, 0.0, 0.50)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "laura_v2_hide.png")
    bpy.ops.render.render(write_still=True)

    print("Previews saved to", PREVIEW_DIR)
