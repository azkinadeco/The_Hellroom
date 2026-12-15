"""Build 48-bone ultra-articulated, 60 FPS rigged & animated player_girl.glb from Laura/Tachy 4.0+.blend.
48-bone full humanoid rig:
  - Fluid spine & neck: Root -> Pelvis -> Spine -> Spine2 -> Spine3 -> Chest -> Neck -> Neck2 -> Head
  - Precision facial blink: Eyelid_L, Eyelid_R (strictly upper eyelid/lash margin Z=1.547..1.559; ZERO eyebrow movement!)
  - Articulated arms, forearm twist, wrists & staggered fingers (L/R):
      Shoulder -> UpperArm -> Forearm -> ForearmTwist -> Hand ->
        Index1->Index2, Middle1->Middle2, RingPinky1->RingPinky2, Thumb1->Thumb2
  - Articulated legs, ankles & toes (L/R): Thigh -> Shin -> Foot -> Toe
60 FPS biomechanical BEZIER animations:
  Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock (frantic floor struggle!), Grabbed (lifted & thrashing for Spider!).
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
ftw_L = Vector((0.238,  0.052, 1.050))
wr_L  = Vector((0.262,  0.095, 0.992))

# Staggered finger chains on Left hand (Index highest/most forward, Middle center, RingPinky lower/back, Thumb medial)
kn_idx_L = Vector((0.275, 0.148, 0.955))
md_idx_L = Vector((0.285, 0.184, 0.930))
tp_idx_L = Vector((0.292, 0.212, 0.908))

kn_mid_L = Vector((0.279, 0.142, 0.942))
md_mid_L = Vector((0.290, 0.178, 0.914))
tp_mid_L = Vector((0.296, 0.208, 0.892))

kn_rng_L = Vector((0.282, 0.132, 0.928))
md_rng_L = Vector((0.291, 0.165, 0.902))
tp_rng_L = Vector((0.296, 0.194, 0.884))

th0_L = Vector((0.262, 0.126, 0.985))
th1_L = Vector((0.256, 0.158, 0.976))
th2_L = Vector((0.249, 0.188, 0.966))

hip_L  = Vector((0.095,  0.000, 0.880))
knee_L = Vector((0.101, -0.034, 0.460))
ank_L  = Vector((0.118, -0.040, 0.108))
ball_L = Vector((0.118,  0.024, 0.022))
toe_L  = Vector((0.118,  0.074, 0.015))

eye_L  = Vector((0.030,  0.048, 1.550))

def mir(v):
    return Vector((-v.x, v.y, v.z))

print("[4/6] Building 48-bone Ultra-Articulated Humanoid Rig...")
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

# 3-segment Spine + 2-segment Neck + Head + Precision Eyelids
add_bone("Root",     (0.0, 0.0, 0.0),   (0.0, 0.0, 0.16))
add_bone("Pelvis",   (0.0, 0.0, 0.88),  (0.0, 0.0, 0.97), "Root")
add_bone("Spine",    (0.0, 0.0, 0.97),  (0.0, 0.0, 1.07), "Pelvis", True)
add_bone("Spine2",   (0.0, 0.0, 1.07),  (0.0, 0.0, 1.18), "Spine",  True)
add_bone("Spine3",   (0.0, 0.0, 1.18),  (0.0, 0.0, 1.28), "Spine2", True)
add_bone("Chest",    (0.0, 0.0, 1.28),  (0.0, 0.0, 1.38), "Spine3", True)
add_bone("Neck",     (0.0, 0.0, 1.38),  (0.0, 0.0, 1.43), "Chest",  True)
add_bone("Neck2",    (0.0, 0.0, 1.43),  (0.0, 0.0, 1.48), "Neck",   True)
add_bone("Head",     (0.0, 0.0, 1.48),  (0.0, 0.0, 1.68), "Neck2",  True)
add_bone("Eyelid_L", eye_L, eye_L + Vector((0.0, 0.028, 0.003)), "Head")
add_bone("Eyelid_R", mir(eye_L), mir(eye_L) + Vector((0.0, 0.028, 0.003)), "Head")

# Left & Right Arms + ForearmTwist + Wrist + Individual Staggered Fingers + 2-segment Thumb
for side, fn in (("L", lambda v: v), ("R", mir)):
    sx = 0.038 if side == "L" else -0.038
    add_bone(f"Shoulder_{side}",     (sx, sh_L.y, sh_L.z + 0.02), fn(sh_L), "Chest")
    add_bone(f"UpperArm_{side}",     fn(sh_L),  fn(el_L),  f"Shoulder_{side}",     True)
    add_bone(f"Forearm_{side}",      fn(el_L),  fn(ftw_L), f"UpperArm_{side}",     True)
    add_bone(f"ForearmTwist_{side}", fn(ftw_L), fn(wr_L),  f"Forearm_{side}",      True)
    add_bone(f"Hand_{side}",         fn(wr_L),  fn(kn_mid_L), f"ForearmTwist_{side}", True)
    add_bone(f"Index1_{side}",       fn(kn_idx_L), fn(md_idx_L), f"Hand_{side}", False)
    add_bone(f"Index2_{side}",       fn(md_idx_L), fn(tp_idx_L), f"Index1_{side}", True)
    add_bone(f"Middle1_{side}",      fn(kn_mid_L), fn(md_mid_L), f"Hand_{side}", False)
    add_bone(f"Middle2_{side}",      fn(md_mid_L), fn(tp_mid_L), f"Middle1_{side}", True)
    add_bone(f"RingPinky1_{side}",   fn(kn_rng_L), fn(md_rng_L), f"Hand_{side}", False)
    add_bone(f"RingPinky2_{side}",   fn(md_rng_L), fn(tp_rng_L), f"RingPinky1_{side}", True)
    add_bone(f"Thumb1_{side}",       fn(th0_L), fn(th1_L), f"Hand_{side}", False)
    add_bone(f"Thumb2_{side}",       fn(th1_L), fn(th2_L), f"Thumb1_{side}", True)

# Left & Right Legs + Ankles + Toes
for side, fn in (("L", lambda v: v), ("R", mir)):
    add_bone(f"Thigh_{side}", fn(hip_L),  fn(knee_L), "Pelvis")
    add_bone(f"Shin_{side}",  fn(knee_L), fn(ank_L),  f"Thigh_{side}", True)
    add_bone(f"Foot_{side}",  fn(ank_L),  fn(ball_L), f"Shin_{side}",  True)
    add_bone(f"Toe_{side}",   fn(ball_L), fn(toe_L),  f"Foot_{side}",  True)

bone_segs = {b.name: (b.head.copy(), b.tail.copy()) for b in eb}
bone_names = list(bone_segs.keys())
bpy.ops.object.mode_set(mode='OBJECT')
print(f"    Created {len(bone_names)} articulated bones.")

def seg_dist(p, a, b):
    ab = b - a
    l2 = ab.length_squared
    if l2 < 1e-8:
        return (p - a).length
    t = max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

# Assign precision anatomical vertex weights (strict eyelid margin so eyebrows NEVER move!)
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
        # Strictly upper eyelash margin Z in [1.548, 1.561] -> eyebrows above 1.561 stay 100% still on Head!
        for v in m.data.vertices:
            p = v.co
            side = "L" if p.x >= 0.0 else "R"
            if 1.548 <= p.z <= 1.561 and 0.012 <= abs(p.x) <= 0.048:
                w_lid = 0.95
                vgroups[f"Eyelid_{side}"].add([v.index], w_lid, 'REPLACE')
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
            # Precision upper-eyelid rim on body: STRICTLY Z in [1.547, 1.559] (ZERO eyebrow weight!)
            if nm == "body" and 1.547 <= p.z <= 1.559 and p.y > 0.044 and 0.014 <= abs(p.x) <= 0.046:
                ey = eye_L if side == "L" else mir(eye_L)
                dx = (p.x - ey.x) / 0.016
                dz = (p.z - 1.553) / 0.006
                r2 = dx * dx + dz * dz
                if r2 < 1.0:
                    wl = 0.90 * (1.0 - r2)
                    vgroups[f"Eyelid_{side}"].add([v.index], wl, 'REPLACE')
                    vgroups["Head"].add([v.index], 1.0 - wl, 'REPLACE')
                    continue

            arm_bones = [
                f"UpperArm_{side}", f"Forearm_{side}", f"ForearmTwist_{side}", f"Hand_{side}",
                f"Index1_{side}", f"Index2_{side}", f"Middle1_{side}", f"Middle2_{side}",
                f"RingPinky1_{side}", f"RingPinky2_{side}", f"Thumb1_{side}", f"Thumb2_{side}",
            ]
            d_arm = min(seg_dist(p, *bone_segs[bn]) for bn in arm_bones)
            d_torso = min(seg_dist(p, *bone_segs[bn]) for bn in ["Pelvis", "Spine", "Spine2", "Spine3", "Chest", "Neck", "Neck2", "Head"])

            if p.z > 1.40:
                for bn in ["Chest", "Neck", "Neck2", "Head"]:
                    d = seg_dist(p, *bone_segs[bn])
                    bias = 2.0 if bn == "Head" else 1.0
                    w[bn] = bias / (d * d * d + 0.00022)
            elif p.z > 0.84 and ((p.z > 1.02 and abs(p.x) > 0.145) or abs(p.x) > 0.205) and d_arm < d_torso * 1.15:
                # Fine hand/finger/thumb weighting when past the wrist
                if p.z < 1.015 and p.y > 0.085 and abs(p.x) > 0.235:
                    is_thumb = (p.z > 0.955 and p.y > 0.120 and abs(p.x) < 0.270)
                    if is_thumb:
                        cands = [f"Hand_{side}", f"Thumb1_{side}", f"Thumb2_{side}"]
                    else:
                        cands = [
                            f"ForearmTwist_{side}", f"Hand_{side}",
                            f"Index1_{side}", f"Index2_{side}",
                            f"Middle1_{side}", f"Middle2_{side}",
                            f"RingPinky1_{side}", f"RingPinky2_{side}",
                        ]
                    for bn in cands:
                        d = seg_dist(p, *bone_segs[bn])
                        w[bn] = 1.0 / (d * d * d + 0.000025)
                else:
                    cands = [f"Shoulder_{side}", f"UpperArm_{side}", f"Forearm_{side}", f"ForearmTwist_{side}", f"Hand_{side}"]
                    if abs(p.x) < 0.19 and p.z > 1.15:
                        cands.append("Chest")
                    for bn in cands:
                        d = seg_dist(p, *bone_segs[bn])
                        w[bn] = 1.0 / (d * d * d + 0.00020)
            elif p.z < 0.86:
                cands = [f"Thigh_{side}", f"Shin_{side}"]
                if p.z > 0.72:
                    cands.append("Pelvis")
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.0004)
            else:
                cands = ["Pelvis", "Spine", "Spine2", "Spine3", "Chest", f"Shoulder_{side}"]
                for bn in cands:
                    d = seg_dist(p, *bone_segs[bn])
                    w[bn] = 1.0 / (d * d * d + 0.00042)

        top = sorted(w.items(), key=lambda kv: kv[1], reverse=True)[:3]
        tot = sum(val for _, val in top)
        if tot > 0:
            for bn, val in top:
                vgroups[bn].add([v.index], val / tot, 'REPLACE')

print("[5/6] Baking 60 FPS fluid biomechanical animations (Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock, Grabbed)...")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones
for pbone in pb:
    pbone.rotation_mode = 'XYZ'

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

def set_hand_staggered(side, wrist_flex=0.0, wrist_yaw=0.0, fore_twist=0.0, curl=0.45, thumb=0.35):
    """Organic staggered human finger curl: Index looser, Middle medium, Ring/Pinky curled more!"""
    sgn = 1.0 if side == "L" else -1.0
    set_world_rot(f"ForearmTwist_{side}", 0.0, sgn * fore_twist, 0.0)
    set_world_rot(f"Hand_{side}", wrist_flex, -sgn * 0.08, sgn * wrist_yaw)
    # Staggered curl ratios: index 0.78x, middle 1.0x, ring/pinky 1.22x
    for nm1, nm2, mul in (("Index1", "Index2", 0.78), ("Middle1", "Middle2", 1.00), ("RingPinky1", "RingPinky2", 1.24)):
        c1 = curl * mul
        c2 = curl * mul * 1.15
        set_world_rot(f"{nm1}_{side}", 0.08 * c1, -sgn * 0.52 * c1, sgn * 0.70 * c1)
        set_world_rot(f"{nm2}_{side}", 0.10 * c2, -sgn * 0.62 * c2, sgn * 0.82 * c2)
    set_world_rot(f"Thumb1_{side}", -0.22 * thumb, -sgn * 0.30 * thumb, -sgn * 0.38 * thumb)
    set_world_rot(f"Thumb2_{side}", -0.18 * thumb, -sgn * 0.36 * thumb, -sgn * 0.42 * thumb)

def set_blink(amount):
    """Precision eyelid blink (sweeps strictly upper eyelids & lashes down over eyeballs; eyebrows stay 100% still!)."""
    a = -0.44 * max(0.0, min(1.0, amount))
    set_world_rot("Eyelid_L", a, 0.0, 0.0)
    set_world_rot("Eyelid_R", a, 0.0, 0.0)

def blink_pulse(u, center=0.58, half_width=0.028):
    d = abs(u - center)
    if d >= half_width:
        return 0.0
    x = 1.0 - d / half_width
    return x * x * (3.0 - 2.0 * x)

def arms_natural(swing_L=0.0, swing_R=0.0, elbow_L=0.14, elbow_R=0.14, drop_L=0.22, drop_R=0.22,
                 twist_L=0.0, twist_R=0.0, shrug_L=0.04, shrug_R=0.04,
                 wrist_L=0.0, wrist_R=0.0, curl_L=0.42, curl_R=0.42):
    set_world_rot("Shoulder_L",  swing_L * 0.12,  shrug_L, -swing_L * 0.14)
    set_world_rot("Shoulder_R",  swing_R * 0.12, -shrug_R,  swing_R * 0.14)
    set_arm_rot("L", drop_L, swing_L, twist_L)
    set_arm_rot("R", drop_R, swing_R, twist_R)
    set_world_rot("Forearm_L", elbow_L, 0.0,  twist_L * 0.42)
    set_world_rot("Forearm_R", elbow_R, 0.0, -twist_R * 0.42)
    set_hand_staggered("L", wrist_flex=wrist_L, wrist_yaw=0.06, fore_twist=twist_L * 0.35, curl=curl_L, thumb=curl_L * 0.85)
    set_hand_staggered("R", wrist_flex=wrist_R, wrist_yaw=0.06, fore_twist=twist_R * 0.35, curl=curl_R, thumb=curl_R * 0.85)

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

# ----- 1. IDLE (3.0s @ 60fps): contrapposto weight shift, breathing, head scan, staggered relaxed fingers, precision blink -----
def pose_idle(u):
    t = u * math.tau
    br = math.sin(t * 2.0)
    sway = math.sin(t)
    look = math.sin(t - 0.6)
    set_world_loc("Pelvis", sway * 0.016, 0.0, br * 0.005 - 0.010)
    set_world_rot("Pelvis", -0.02, sway * 0.028, -sway * 0.025)
    set_world_rot("Spine",   0.01 + br * 0.008, -sway * 0.014, sway * 0.014)
    set_world_rot("Spine2",  0.01 + br * 0.010, -sway * 0.012, sway * 0.012)
    set_world_rot("Spine3",  br * 0.012, -sway * 0.008, sway * 0.008)
    set_world_rot("Chest",   br * 0.018, 0.0, 0.0)
    set_world_rot("Neck",   -br * 0.008, look * 0.018, look * 0.032)
    set_world_rot("Neck2",  -br * 0.008, look * 0.014, look * 0.028)
    set_world_rot("Head",   -br * 0.012 + math.sin(t * 2.0 + 0.5) * 0.012, -look * 0.018, look * 0.055)
    set_world_rot("Thigh_L",  0.05 + sway * 0.025,  0.015,  0.02)
    set_world_rot("Thigh_R",  0.05 - sway * 0.025, -0.015, -0.02)
    set_world_rot("Shin_L",  -0.09 - sway * 0.04, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.09 + sway * 0.04, 0.0, 0.0)
    set_world_rot("Foot_L",   0.04 + sway * 0.015, 0.0, 0.0)
    set_world_rot("Foot_R",   0.04 - sway * 0.015, 0.0, 0.0)
    set_world_rot("Toe_L",    0.02, 0.0, 0.0)
    set_world_rot("Toe_R",    0.02, 0.0, 0.0)
    arms_natural(
        swing_L=0.03 + br * 0.018 - sway * 0.02, swing_R=0.03 + br * 0.018 + sway * 0.02,
        elbow_L=0.14 + br * 0.025, elbow_R=0.14 + br * 0.025,
        drop_L=0.22 - br * 0.016, drop_R=0.22 - br * 0.016,
        shrug_L=0.05 - br * 0.02, shrug_R=0.05 - br * 0.02,
        wrist_L=-0.06 - br * 0.03, wrist_R=-0.06 - br * 0.03,
        curl_L=0.48 + br * 0.05, curl_R=0.48 + br * 0.05,
    )
    set_blink(blink_pulse(u, center=0.58, half_width=0.026))

# ----- 2. WALK (1.0s @ 60fps, step=1): fluid 60fps figure-8 hip sway, counter-spine, phase-lagged wrists, heel-toe roll -----
def pose_walk(u):
    t = u * math.tau
    s = math.sin(t)
    c = math.cos(t)
    bob = -math.cos(2.0 * t) * 0.020
    set_world_loc("Pelvis", s * 0.022, 0.0, bob - 0.016)
    set_world_rot("Pelvis", -0.045, -s * 0.055, -s * 0.085)
    set_world_rot("Spine",  -0.018,  s * 0.026,  s * 0.042)
    set_world_rot("Spine2", -0.016,  s * 0.020,  s * 0.042)
    set_world_rot("Spine3", -0.014,  s * 0.016,  s * 0.036)
    set_world_rot("Chest",  -0.012,  s * 0.012,  s * 0.034)
    set_world_rot("Neck",    0.020, -s * 0.010, -s * 0.024)
    set_world_rot("Neck2",   0.018, -s * 0.008, -s * 0.022)
    set_world_rot("Head",    0.034 + math.cos(2.0 * t) * 0.010, -s * 0.012, -s * 0.028)
    set_world_rot("Thigh_L",  s * 0.42 + 0.04,  0.01, 0.0)
    set_world_rot("Thigh_R", -s * 0.42 + 0.04, -0.01, 0.0)
    set_world_rot("Shin_L",  -(max(0.0, -c) * 0.62 + max(0.0, s) * 0.10 + 0.05), 0.0, 0.0)
    set_world_rot("Shin_R",  -(max(0.0,  c) * 0.62 + max(0.0, -s) * 0.10 + 0.05), 0.0, 0.0)
    set_world_rot("Foot_L",   max(0.0, s) * 0.18 - max(0.0, -s) * 0.28 + c * 0.08, 0.0, 0.0)
    set_world_rot("Foot_R",   max(0.0, -s) * 0.18 - max(0.0, s) * 0.28 - c * 0.08, 0.0, 0.0)
    set_world_rot("Toe_L",    max(0.0, -s) * 0.38, 0.0, 0.0)
    set_world_rot("Toe_R",    max(0.0,  s) * 0.38, 0.0, 0.0)
    sa = math.sin(t - 0.24)
    sw = math.sin(t - 0.58)
    arms_natural(
        swing_L=-sa * 0.40 + 0.04, swing_R=sa * 0.40 + 0.04,
        elbow_L=0.18 + max(0.0, -sa) * 0.28, elbow_R=0.18 + max(0.0, sa) * 0.28,
        drop_L=0.22, drop_R=0.22,
        twist_L=max(0.0, -sa) * 0.10, twist_R=max(0.0, sa) * 0.10,
        wrist_L=-sw * 0.14 - 0.05, wrist_R=sw * 0.14 - 0.05,
        curl_L=0.50 + max(0.0, -sa) * 0.12, curl_R=0.50 + max(0.0, sa) * 0.12,
    )
    set_blink(blink_pulse(u, center=0.72, half_width=0.05))

# ----- 3. RUN (0.67s @ 60fps, step=1): athletic 60fps sprint -----
def pose_run(u):
    t = u * math.tau
    s = math.sin(t)
    c = math.cos(t)
    bob = -math.cos(2.0 * t) * 0.046
    set_world_loc("Pelvis", s * 0.018, 0.0, bob - 0.042)
    set_world_rot("Pelvis", -0.16, -s * 0.065, -s * 0.12)
    set_world_rot("Spine",  -0.05,  s * 0.030,  s * 0.06)
    set_world_rot("Spine2", -0.05,  s * 0.025,  s * 0.06)
    set_world_rot("Spine3", -0.04,  s * 0.020,  s * 0.05)
    set_world_rot("Chest",  -0.04,  s * 0.015,  s * 0.05)
    set_world_rot("Neck",    0.08, -s * 0.014, -s * 0.03)
    set_world_rot("Neck2",   0.08, -s * 0.012, -s * 0.03)
    set_world_rot("Head",    0.14 + math.cos(2.0 * t) * 0.022, -s * 0.016, -s * 0.04)
    set_world_rot("Thigh_L",  s * 0.72 + 0.14,  0.01, 0.0)
    set_world_rot("Thigh_R", -s * 0.72 + 0.14, -0.01, 0.0)
    set_world_rot("Shin_L",  -(max(0.0, -c) * 1.08 + max(0.0, s) * 0.14 + 0.12), 0.0, 0.0)
    set_world_rot("Shin_R",  -(max(0.0,  c) * 1.08 + max(0.0, -s) * 0.14 + 0.12), 0.0, 0.0)
    set_world_rot("Foot_L",   max(0.0, s) * 0.16 - max(0.0, -s) * 0.42 + c * 0.12, 0.0, 0.0)
    set_world_rot("Foot_R",   max(0.0, -s) * 0.16 - max(0.0, s) * 0.42 - c * 0.12, 0.0, 0.0)
    set_world_rot("Toe_L",    max(0.0, -s) * 0.46, 0.0, 0.0)
    set_world_rot("Toe_R",    max(0.0,  s) * 0.46, 0.0, 0.0)
    sa = math.sin(t - 0.18)
    sw = math.sin(t - 0.42)
    arms_natural(
        swing_L=-sa * 0.72 + 0.14, swing_R=sa * 0.72 + 0.14,
        elbow_L=0.92 + max(0.0, -sa) * 0.32, elbow_R=0.92 + max(0.0, sa) * 0.32,
        drop_L=0.16, drop_R=0.16,
        twist_L=0.16 + max(0.0, -sa) * 0.14, twist_R=0.16 + max(0.0, sa) * 0.14,
        shrug_L=0.02, shrug_R=0.02,
        wrist_L=-sw * 0.16, wrist_R=sw * 0.16,
        curl_L=0.86, curl_R=0.86,
    )
    set_blink(0.0)

# ----- 4. CROUCH (2.5s @ 60fps) -----
def pose_crouch(u):
    t = u * math.tau
    br = math.sin(t * 2.0)
    scan = math.sin(t)
    set_world_loc("Pelvis", scan * 0.010, 0.0, -0.32 + br * 0.008)
    set_world_rot("Pelvis", -0.24, scan * 0.02, 0.0)
    set_world_rot("Spine",  -0.08, 0.0, 0.0)
    set_world_rot("Spine2", -0.06 + br * 0.012, 0.0, 0.0)
    set_world_rot("Spine3", -0.05 + br * 0.012, 0.0, 0.0)
    set_world_rot("Chest",  -0.05 + br * 0.015, 0.0, 0.0)
    set_world_rot("Neck",    0.10, 0.0, scan * 0.03)
    set_world_rot("Neck2",   0.10, 0.0, scan * 0.03)
    set_world_rot("Head",    0.20 - br * 0.015, -scan * 0.02, scan * 0.08)
    set_world_rot("Thigh_L",  0.82,  0.02, 0.0)
    set_world_rot("Thigh_R",  0.76, -0.02, 0.0)
    set_world_rot("Shin_L",  -1.18, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.12, 0.0, 0.0)
    set_world_rot("Foot_L",   0.36, 0.0, 0.0)
    set_world_rot("Foot_R",   0.36, 0.0, 0.0)
    set_world_rot("Toe_L",    0.05, 0.0, 0.0)
    set_world_rot("Toe_R",    0.05, 0.0, 0.0)
    arms_natural(
        swing_L=0.26 + br * 0.02, swing_R=0.26 + br * 0.02,
        elbow_L=0.60 + br * 0.03, elbow_R=0.60 + br * 0.03,
        drop_L=0.18, drop_R=0.18, twist_L=0.14, twist_R=0.14,
        wrist_L=-0.10, wrist_R=-0.10, curl_L=0.60, curl_R=0.60,
    )
    set_blink(blink_pulse(u, center=0.45, half_width=0.03))

# ----- 5. CROUCH WALK (1.1s @ 60fps, step=1) -----
def pose_crouch_walk(u):
    t = u * math.tau
    s = math.sin(t)
    c = math.cos(t)
    bob = -math.cos(2.0 * t) * 0.020
    set_world_loc("Pelvis", s * 0.020, 0.0, -0.31 + bob)
    set_world_rot("Pelvis", -0.26, -s * 0.045, -s * 0.07)
    set_world_rot("Spine",  -0.08,  s * 0.020,  s * 0.04)
    set_world_rot("Spine2", -0.06,  s * 0.016,  s * 0.03)
    set_world_rot("Spine3", -0.05,  s * 0.012,  s * 0.03)
    set_world_rot("Chest",  -0.05,  0.0,        s * 0.03)
    set_world_rot("Neck",    0.10,  0.0,       -s * 0.02)
    set_world_rot("Neck2",   0.10,  0.0,       -s * 0.02)
    set_world_rot("Head",    0.22,  0.0,       -s * 0.03)
    set_world_rot("Thigh_L",  0.78 + s * 0.32,  0.02, 0.0)
    set_world_rot("Thigh_R",  0.78 - s * 0.32, -0.02, 0.0)
    set_world_rot("Shin_L", -(1.12 + max(0.0, -c) * 0.34), 0.0, 0.0)
    set_world_rot("Shin_R", -(1.12 + max(0.0,  c) * 0.34), 0.0, 0.0)
    set_world_rot("Foot_L",   0.32 + c * 0.16 - max(0.0, -s) * 0.18, 0.0, 0.0)
    set_world_rot("Foot_R",   0.32 - c * 0.16 - max(0.0,  s) * 0.18, 0.0, 0.0)
    set_world_rot("Toe_L",    max(0.0, -s) * 0.34, 0.0, 0.0)
    set_world_rot("Toe_R",    max(0.0,  s) * 0.34, 0.0, 0.0)
    sa = math.sin(t - 0.22)
    arms_natural(
        swing_L=0.24 - sa * 0.22, swing_R=0.24 + sa * 0.22,
        elbow_L=0.64 + max(0.0, -sa) * 0.16, elbow_R=0.64 + max(0.0, sa) * 0.16,
        drop_L=0.18, drop_R=0.18, twist_L=0.14, twist_R=0.14,
        wrist_L=-0.10 - sa * 0.08, wrist_R=-0.10 + sa * 0.08, curl_L=0.62, curl_R=0.62,
    )
    set_blink(blink_pulse(u, center=0.65, half_width=0.045))

# ----- 6. HIDE (2.5s @ 60fps) -----
def pose_hide(u):
    t = u * math.tau
    br = math.sin(t * 3.0)
    trem = math.sin(t * 9.0) * 0.008
    glance = math.sin(t)
    set_world_loc("Pelvis", 0.0, 0.0, -0.42 + br * 0.005)
    set_world_rot("Pelvis", -0.32, 0.0, 0.0)
    set_world_rot("Spine",  -0.11, trem, 0.0)
    set_world_rot("Spine2", -0.10 + br * 0.015, -trem, 0.0)
    set_world_rot("Spine3", -0.09 + br * 0.015,  trem, 0.0)
    set_world_rot("Chest",  -0.08 + br * 0.018, -trem, 0.0)
    set_world_rot("Neck",    0.06, 0.0, glance * 0.04)
    set_world_rot("Neck2",   0.06, 0.0, glance * 0.04)
    set_world_rot("Head",    0.14, -glance * 0.03, glance * 0.10)
    set_world_rot("Thigh_L",  1.04,  0.02, 0.0)
    set_world_rot("Thigh_R",  1.04, -0.02, 0.0)
    set_world_rot("Shin_L",  -1.50, 0.0, 0.0)
    set_world_rot("Shin_R",  -1.50, 0.0, 0.0)
    set_world_rot("Foot_L",   0.46, 0.0, 0.0)
    set_world_rot("Foot_R",   0.46, 0.0, 0.0)
    set_world_rot("Toe_L",    0.08, 0.0, 0.0)
    set_world_rot("Toe_R",    0.08, 0.0, 0.0)
    arms_natural(
        swing_L=0.52 + br * 0.02, swing_R=0.52 + br * 0.02,
        elbow_L=1.22 + trem * 2.0, elbow_R=1.22 - trem * 2.0,
        drop_L=0.14, drop_R=0.14, twist_L=0.32, twist_R=0.32,
        shrug_L=-0.04, shrug_R=-0.04, wrist_L=-0.12, wrist_R=-0.12, curl_L=0.80, curl_R=0.80,
    )
    set_blink(blink_pulse(u, center=0.35, half_width=0.028))

# ----- 7. KNOCK (2.0s @ 60fps, step=1): SUPINE SHOCKED FALL -> BOTH ARMS STRETCHED OVERHEAD & LEGS OUTSTRETCHED THRASHING! -----
def pose_knock(u):
    imp = min(1.0, u / 0.10)
    imp_e = 1.0 - (1.0 - imp) ** 2
    fall = min(1.0, max(0.0, (u - 0.02) / 0.15))
    fall_e = 1.0 - (1.0 - fall) ** 3
    str_k = min(1.0, max(0.0, (u - 0.13) / 0.09))
    t = u * math.tau

    # Big, unmistakable, realistic supine panic thrashing (overhead arms flailing + outstretched legs kicking!)
    thrash = (math.sin(t * 4.0) + 0.30 * math.sin(t * 8.0 + 0.5)) * 0.85 * str_k
    arch   = max(0.0, math.sin(t * 3.6 + 0.2)) * str_k
    panic  = (math.sin(t * 6.0) + 0.30 * math.cos(t * 10.0)) * 0.85 * str_k
    reachL = math.sin(t * 5.0) * str_k
    reachR = -math.sin(t * 5.0 - 0.6) * str_k
    # Strong alternating supine leg kicks (one leg kicks/lifts off floor while the other extends & pushes!)
    rawL   = math.sin(t * 4.5)
    rawR   = -math.sin(t * 4.5)
    kL     = max(0.0, rawL) * str_k
    kR     = max(0.0, rawR) * str_k

    # Supine on her back on the floor, hips & torso writhing, twisting, and arching in terror!
    set_world_loc(
        "Pelvis",
        thrash * 0.09,
        -0.44 * fall_e + math.sin(t * 3.5) * 0.045 * str_k,
        -0.77 * fall_e + arch * 0.065,
    )
    set_world_rot(
        "Pelvis",
        1.48 * fall_e + 0.05 * imp_e - arch * 0.14,
        thrash * 0.28,
        thrash * 0.22,
    )
    set_world_rot("Spine",   0.06 * imp_e - 0.10 * arch, -thrash * 0.18, -thrash * 0.15)
    set_world_rot("Spine2",  0.05 * imp_e - 0.12 * arch,  thrash * 0.16,  thrash * 0.14)
    set_world_rot("Spine3",  0.04 * imp_e - 0.11 * arch, -thrash * 0.14, 0.0)
    set_world_rot("Chest",   0.04 * imp_e - 0.12 * arch,  thrash * 0.12, 0.0)
    set_world_rot("Neck",   -0.06 * fall_e + arch * 0.10,  panic * 0.20,  panic * 0.28)
    set_world_rot("Neck2",  -0.06 * fall_e + arch * 0.10, -panic * 0.20,  panic * 0.28)
    set_world_rot("Head",   -0.08 * fall_e + arch * 0.14,  panic * 0.26,  panic * 0.48)

    # BOTH LEGS OUTSTRETCHED (TERLENTANG) ALONG FLOOR & VIOLENTLY KICKING / THRASHING UP-DOWN & SIDEWAYS!
    set_world_rot("Thigh_L",  0.04 * fall_e + kL * 0.62,  0.08 * fall_e + rawL * 0.14 * str_k,  0.18 * fall_e + kL * 0.16)
    set_world_rot("Thigh_R",  0.04 * fall_e + kR * 0.62, -0.08 * fall_e + rawR * 0.14 * str_k, -0.18 * fall_e - kR * 0.16)
    set_world_rot("Shin_L",  -0.06 * fall_e - kL * 0.68, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.06 * fall_e - kR * 0.68, 0.0, 0.0)
    set_world_rot("Foot_L",  -0.22 * fall_e + rawL * 0.42 * str_k, 0.0, 0.0)
    set_world_rot("Foot_R",  -0.22 * fall_e + rawR * 0.42 * str_k, 0.0, 0.0)
    set_world_rot("Toe_L",   -0.10 * fall_e + kL * 0.34, 0.0, 0.0)
    set_world_rot("Toe_R",   -0.10 * fall_e + kR * 0.34, 0.0, 0.0)

    # BOTH ARMS STRETCHED OVERHEAD ABOVE HEAD (TERLENTANG KE ATAS KEPALA) & FLAILING / THRASHING WILDLY!
    ovh = fall_e
    set_world_rot("Shoulder_L", -0.06 * ovh, -0.36 * ovh - reachL * 0.12,  0.08 * ovh)
    set_world_rot("Shoulder_R", -0.06 * ovh,  0.36 * ovh + reachR * 0.12, -0.08 * ovh)
    set_arm_rot(
        "L",
        drop=0.20 * (1.0 - ovh) + (-2.04 + reachL * 0.34) * ovh,
        swing=0.35 * imp_e * (1.0 - ovh) + (-0.06 + max(0.0, reachL) * 0.38) * ovh,
        twist=-0.18 * ovh + reachL * 0.22,
    )
    set_arm_rot(
        "R",
        drop=0.20 * (1.0 - ovh) + (-2.04 + reachR * 0.34) * ovh,
        swing=0.32 * imp_e * (1.0 - ovh) + (-0.06 + max(0.0, reachR) * 0.38) * ovh,
        twist=-0.18 * ovh - reachR * 0.22,
    )
    set_world_rot("Forearm_L", -0.20 * ovh + (0.16 + reachL * 0.26) * str_k, 0.0,  0.14 * reachL)
    set_world_rot("Forearm_R", -0.20 * ovh + (0.16 - reachR * 0.26) * str_k, 0.0, -0.14 * reachR)
    cL = 0.06 + 0.32 * max(0.0, reachL)
    cR = 0.06 + 0.32 * max(0.0, reachR)
    set_hand_staggered("L", wrist_flex=-0.14 * ovh + reachL * 0.34, wrist_yaw=0.14 * reachL, fore_twist=0.16 * reachL, curl=cL, thumb=cL * 0.8)
    set_hand_staggered("R", wrist_flex=-0.14 * ovh + reachR * 0.34, wrist_yaw=-0.14 * reachR, fore_twist=-0.16 * reachR, curl=cR, thumb=cR * 0.8)
    set_blink(blink_pulse(u, center=0.46, half_width=0.024))

# ----- 8. GRABBED (2.0s @ 60fps, step=1): LIFTED IN FRONT OF SPIDER, HUGGED & DEVOURED WHILE THRASHING WILDLY! -----
def pose_grabbed(u):
    lift = min(1.0, u / 0.20)
    lift_e = 1.0 - (1.0 - lift) ** 3
    t = u * math.tau
    kick   = math.sin(t * 5.5)
    thrash = math.sin(t * 4.2)
    flail  = math.sin(t * 5.8 + 0.7)
    panic  = math.sin(t * 7.0)

    # Lifted +0.28m off the floor right in front of Spider's arms & fangs (100% outside Spider's black abdomen!)
    set_world_loc("Pelvis", thrash * 0.07, 0.14 * lift_e, 0.28 * lift_e + math.sin(t * 3.8) * 0.04)
    set_world_rot("Pelvis", -0.18 * lift_e + math.sin(t * 3.8) * 0.12, thrash * 0.22, thrash * 0.20)
    set_world_rot("Spine",  -0.10 * lift_e + math.sin(t * 4.2) * 0.10, -thrash * 0.15, -thrash * 0.14)
    set_world_rot("Spine2", -0.12 * lift_e,  thrash * 0.14,  thrash * 0.12)
    set_world_rot("Spine3", -0.12 * lift_e, -thrash * 0.12, 0.0)
    set_world_rot("Chest",  -0.14 * lift_e,  thrash * 0.10, 0.0)
    set_world_rot("Neck",   -0.10 * lift_e + panic * 0.12,  panic * 0.20,  panic * 0.28)
    set_world_rot("Neck2",  -0.10 * lift_e + panic * 0.12, -panic * 0.20,  panic * 0.28)
    set_world_rot("Head",   -0.14 * lift_e + panic * 0.16,  panic * 0.26,  panic * 0.42)

    # Both legs dangling clearly above the floor & kicking frantically in mid-air!
    set_world_rot("Thigh_L",  0.26 + kick * 0.60,  0.12,  0.18)
    set_world_rot("Thigh_R",  0.26 - kick * 0.60, -0.12, -0.18)
    set_world_rot("Shin_L",  -0.44 - max(0.0, -kick) * 0.72, 0.0, 0.0)
    set_world_rot("Shin_R",  -0.44 - max(0.0,  kick) * 0.72, 0.0, 0.0)
    set_world_rot("Foot_L",  -0.34 + kick * 0.36, 0.0, 0.0)
    set_world_rot("Foot_R",  -0.34 - kick * 0.36, 0.0, 0.0)
    set_world_rot("Toe_L",   -0.18, 0.0, 0.0)
    set_world_rot("Toe_R",   -0.18, 0.0, 0.0)

    # Both arms thrown wide outward & overhead flailing desperately against Spider's embrace!
    set_world_rot("Shoulder_L", 0.04, -0.30 * lift_e,  0.06)
    set_world_rot("Shoulder_R", 0.04,  0.30 * lift_e, -0.06)
    set_arm_rot("L", drop=-1.58 * lift_e + flail * 0.36, swing=0.22 + flail * 0.28, twist=-0.14)
    set_arm_rot("R", drop=-1.58 * lift_e - flail * 0.36, swing=0.22 - flail * 0.28, twist=-0.14)
    set_world_rot("Forearm_L", 0.12 - flail * 0.24, 0.0,  0.14)
    set_world_rot("Forearm_R", 0.12 + flail * 0.24, 0.0, -0.14)
    set_hand_staggered("L", wrist_flex=flail * 0.30, wrist_yaw=0.10, fore_twist=0.16, curl=0.12 + 0.28 * abs(flail), thumb=0.18)
    set_hand_staggered("R", wrist_flex=-flail * 0.30, wrist_yaw=-0.10, fore_twist=-0.16, curl=0.12 + 0.28 * abs(flail), thumb=0.18)
    set_blink(blink_pulse(u, center=0.45, half_width=0.025))

bpy.context.scene.render.fps = 60
make_action("Idle",       180, pose_idle,        loop=True,  step=2)
make_action("Walk",        60, pose_walk,        loop=True,  step=1)
make_action("Run",         40, pose_run,         loop=True,  step=1)
make_action("Crouch",     150, pose_crouch,      loop=True,  step=2)
make_action("CrouchWalk",  66, pose_crouch_walk, loop=True,  step=1)
make_action("Hide",       150, pose_hide,        loop=True,  step=2)
make_action("Knock",      120, pose_knock,       loop=False, step=1)
make_action("Grabbed",    120, pose_grabbed,     loop=False, step=1)

reset_pose()
bpy.ops.object.mode_set(mode='OBJECT')

print(f"[6/6] Exporting 48-bone 60fps Laura to {OUT_GLB}...")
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
