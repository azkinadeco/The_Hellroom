"""v2.19 Bu Freya, the 3-C art teacher (assets/models/npc_freya.glb), from Freya.blend (repo root,
not committed: the developer's own character file, Rigify rig + a Unity-style DEF skeleton).

  1. keep the meshes + the DEF skeleton (Unity_Rig); drop the Rigify control rig and widgets
  2. decimate for the game (~45k triangles), textures re-saved at game size (JPEG; hair RGBA PNG)
  3. clips (30 fps): Idle (arms folded, weight shifts), Walk, Talk (explaining with one hand),
     Beckon ("come here, quietly"), Scared (looks over her shoulder, hand at her mouth)
Faces -Y in Blender (three.js +Z), 1.72 m, origin between the feet.

Run:  Blender -b --factory-startup -P blender/build_freya.py [-- --no-render]
"""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Vector, Matrix

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC = os.path.join(ROOT, "Freya.blend")
OUT = os.path.join(ROOT, "assets", "models", "npc_freya.glb")
PREV = os.environ.get("FREYA_PREV", os.path.join(ROOT, "blender", "previews"))
TEX = os.path.join(ROOT, "blender", "work", "freya_tex")
NO_RENDER = "--no-render" in sys.argv
os.makedirs(TEX, exist_ok=True)

bpy.ops.wm.open_mainfile(filepath=SRC)
scn = bpy.context.scene
arm = bpy.data.objects["Unity_Rig"]
MESHES = ["Body", "Eyebrows", "Eyelashes", "Eyes", "Hair", "Mouth"]
for o in list(bpy.data.objects):
    if o is not arm and o.name not in MESHES:
        bpy.data.objects.remove(o, do_unlink=True)
for c in list(bpy.data.collections):
    for o in list(c.objects):
        pass
meshes = [bpy.data.objects[n] for n in MESHES]
for o in [arm] + meshes:
    o.hide_set(False); o.hide_viewport = False; o.hide_render = False
    if o.name not in scn.collection.objects:
        try: scn.collection.objects.link(o)
        except RuntimeError: pass

# ---------------------------------------------------------------- 1. skeleton: drop the bones a game has no use for
DROP = ("DEF-anus_ctrl", "DEF-vagina_center", "DEF-glute.L", "DEF-glute.R")
for o in meshes:
    sp = o.vertex_groups.get("DEF-spine")
    for n in DROP:
        vg = o.vertex_groups.get(n)
        if not vg: continue
        if sp is None: sp = o.vertex_groups.new(name="DEF-spine")
        for v in o.data.vertices:
            for g in v.groups:
                if g.group == vg.index and g.weight > 0:
                    sp.add([v.index], g.weight, 'ADD')
        o.vertex_groups.remove(vg)
bpy.ops.object.select_all(action='DESELECT')
bpy.context.view_layer.objects.active = arm; arm.select_set(True)
bpy.ops.object.mode_set(mode='EDIT')
for n in DROP:
    if n in arm.data.edit_bones: arm.data.edit_bones.remove(arm.data.edit_bones[n])
bpy.ops.object.mode_set(mode='OBJECT')
arm.data.pose_position = 'POSE'
for b in arm.pose.bones:
    b.rotation_mode = 'XYZ'
    for c in list(b.constraints): b.constraints.remove(c)
    b.location = (0, 0, 0); b.rotation_euler = (0, 0, 0); b.scale = (1, 1, 1)
if arm.animation_data:
    arm.animation_data_clear()

# ---------------------------------------------------------------- 1b. clothes: a khaki teacher's uniform
# The source is a bare base body. The outfit is extracted from the body itself: the faces under each
# garment are duplicated and pushed out along their normals, so every garment keeps the body's
# skin weights and moves with it perfectly; the skin left underneath is removed (no poke-through).
body = bpy.data.objects["Body"]
me = body.data
bm = bmesh.new(); bm.from_mesh(me)
dl = bm.verts.layers.deform.active
gname = {g.index: g.name for g in body.vertex_groups}
def dom(v):
    d = v[dl]
    if not d: return ""
    gi = max(d.keys(), key=lambda k: d[k]); return gname.get(gi, "")
def side_free(n):
    return n.replace(".L", "").replace(".R", "")
TOP = {"DEF-spine.001", "DEF-spine.002", "DEF-spine.003", "DEF-shoulder", "DEF-upper_arm", "DEF-upper_arm.001",
       "DEF-forearm", "DEF-forearm.001", "DEF-breast"}
LEGS = {"DEF-pelvis", "DEF-thigh", "DEF-thigh.001", "DEF-shin", "DEF-shin.001"}
FEET = {"DEF-foot", "DEF-toe"}
cls = {}
for v in bm.verts:
    n = side_free(dom(v)); z = v.co.z; c = set()
    if n in FEET or (n == "DEF-shin.001" and z < 0.115): c.add("shoe")
    else:
        if n in TOP or (n in ("DEF-spine", "DEF-pelvis") and z > 0.905) or (n == "DEF-spine.004" and z < 1.445): c.add("top")
        if n in LEGS or n == "DEF-spine" or (n == "DEF-spine.001" and z < 1.03): c.add("pants")
    cls[v.index] = c
# the sleeve ends at the wrist
for v in bm.verts:
    if "top" in cls[v.index] and "forearm" in dom(v) and v.co.z < 1.035 and abs(v.co.x) > 0.45: cls[v.index].discard("top")
faces0 = list(bm.faces)
grp = {"top": [], "pants": [], "shoe": []}
inner = set()
for f in faces0:
    c = [cls[v.index] for v in f.verts]
    for k in grp:
        if any(k in x for x in c): grp[k].append(f)            # grown by a ring: garments overlap at seams
    if all(x for x in c): inner.add(f)                          # fully under clothes
OFF = {"pants": 0.008, "top": 0.011, "shoe": 0.011}
MAT = {"top": 1, "pants": 2, "shoe": 3}
bm.normal_update()
from mathutils.bvhtree import BVHTree
skin_bvh = BVHTree.FromBMesh(bm)
# bust line per x column: how far forward the chest reaches (a shirt hangs straight down from it)
bust = {}
for v in bm.verts:
    if 1.12 < v.co.z < 1.32 and v.co.y < 0:
        k = round(v.co.x / 0.02); bust[k] = min(bust.get(k, 0.0), v.co.y)
new_verts = {}
for k in ("pants", "top", "shoe"):
    vn = {}
    for f in grp[k]:
        for v in f.verts: vn[v.index] = v.normal.copy()
    res = bmesh.ops.duplicate(bm, geom=grp[k])
    vmap = res["vert_map"]
    nv_list = []
    for ov, nv in vmap.items():
        if isinstance(ov, bmesh.types.BMVert) and ov.index in vn:
            nv.co = ov.co + vn[ov.index] * OFF[k]; nv_list.append(nv)
    for g in res["geom"]:
        if isinstance(g, bmesh.types.BMFace): g.material_index = MAT[k]
    new_verts[k] = nv_list
# cloth, not skin: the shirt falls from the bust, then every garment is smoothed (no anatomy shows
# through) and pushed back outside the body wherever smoothing sank it in
for v in new_verts["top"]:
    if v.co.y < 0 and 0.95 < v.co.z < 1.26 and abs(v.co.x) < 0.17:
        yb = bust.get(round(v.co.x / 0.02))
        if yb is None: continue
        t = min(1.0, max(0.0, (v.co.z - 0.95) / (1.24 - 0.95))) ** 0.6
        v.co.y = min(v.co.y, v.co.y * (1 - t) + (yb - 0.012) * t)
# trousers, not leggings: straight legs from mid-thigh down, and a flat front at the crotch
LEGAX = {1: (Vector((0.096, 0.027, 0.914)), Vector((0.151, 0.051, 0.097))), -1: (Vector((-0.096, 0.027, 0.914)), Vector((-0.151, 0.051, 0.097)))}
for v in new_verts["pants"]:
    z = v.co.z
    if z < 0.74:
        a_, b_ = LEGAX[1 if v.co.x > 0 else -1]
        ab = b_ - a_; t = max(0.0, min(1.0, (v.co - a_).dot(ab) / ab.length_squared))
        c_ = a_ + ab * t; r = v.co - c_; r.z = 0
        want = 0.074 if z < 0.62 else 0.074 * (0.74 - z) / 0.12 + r.length * (1 - (0.74 - z) / 0.12)
        if r.length < want and r.length > 1e-5:
            # never past the middle between the legs
            nv_ = c_ + r.normalized() * want
            if (v.co.x > 0) == (nv_.x > 0.006 if v.co.x > 0 else nv_.x < -0.006) or abs(nv_.x) > 0.006:
                v.co.x, v.co.y = nv_.x, nv_.y
crotch = [v for v in new_verts["pants"] if abs(v.co.x) < 0.075 and 0.66 < v.co.z < 0.9]
for _ in range(30):
    bmesh.ops.smooth_vert(bm, verts=crotch, factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
for k, it in (("top", 14), ("pants", 12), ("shoe", 6)):
    for _ in range(it):
        bmesh.ops.smooth_vert(bm, verts=new_verts[k], factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    for v in new_verts[k]:
        hit = skin_bvh.find_nearest(v.co)
        if hit[0] is None: continue
        p_, n_ = hit[0], hit[1]
        d = (v.co - p_).dot(n_)
        if d < OFF[k] * 0.8:
            v.co = v.co + n_ * (OFF[k] * 0.8 - d)
# the skin under the clothes (shrunk by a ring so no gap can open at a seam)
edge_v = set()
for f in faces0:
    if f in inner: continue
    for v in f.verts: edge_v.add(v)
kill = [f for f in inner if not any(v in edge_v for v in f.verts)]
bmesh.ops.delete(bm, geom=kill, context='FACES')
bm.to_mesh(me); bm.free()
def cloth(name, col, rough):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b_ = m.node_tree.nodes.get("Principled BSDF")
    b_.inputs["Base Color"].default_value = (*col, 1); b_.inputs["Roughness"].default_value = rough
    if "Specular" in b_.inputs: b_.inputs["Specular"].default_value = 0.2
    return m
while len(me.materials) < 4: me.materials.append(None)
me.materials[1] = cloth("FreyaKhaki", (0.30, 0.245, 0.15), 0.85)     # seragam guru: khaki shirt
me.materials[2] = cloth("FreyaSlacks", (0.075, 0.065, 0.06), 0.8)   # dark trousers
me.materials[3] = cloth("FreyaShoe", (0.03, 0.028, 0.026), 0.4)     # black pantofel
print("    clothes: top", len(grp["top"]), "pants", len(grp["pants"]), "shoes", len(grp["shoe"]), "skin removed", len(kill))

# ---------------------------------------------------------------- 2. game budget
RATIO = {"Body": 0.42, "Hair": 0.38, "Mouth": 0.35, "Eyebrows": 0.6, "Eyelashes": 1.0, "Eyes": 0.6}
for o in meshes:
    bpy.ops.object.select_all(action='DESELECT'); o.select_set(True); bpy.context.view_layer.objects.active = o
    for m in list(o.modifiers):
        if m.type != 'ARMATURE': o.modifiers.remove(m)
    r = RATIO[o.name]
    if r < 1:
        md = o.modifiers.new("dec", 'DECIMATE'); md.ratio = r; md.use_collapse_triangulate = True
        while o.modifiers[0] != md:
            bpy.ops.object.modifier_move_up(modifier="dec")
        bpy.ops.object.modifier_apply(modifier="dec")
    print("   ", o.name, len(o.data.polygons), "tris")

# textures: game size, JPEG where there is no alpha (AUTO export keeps the file type)
def resave(img, size, alpha_from=None):
    if img is None: return None
    img.reload() if img.source == 'FILE' and not img.has_data else None
    w = img.size[0]
    if w > size: img.scale(size, size)
    base = os.path.splitext(img.name)[0].replace(' ', '_').replace('+', '_').replace('.', '_')
    if alpha_from is not None:
        if alpha_from.size[0] != img.size[0]: alpha_from.scale(img.size[0], img.size[1])
        a = np.empty(len(img.pixels), np.float32); img.pixels.foreach_get(a); a = a.reshape(-1, 4)
        b = np.empty(len(alpha_from.pixels), np.float32); alpha_from.pixels.foreach_get(b); b = b.reshape(-1, 4)
        a[:, 3] = b[:, 0]
        img.pixels.foreach_set(a.ravel())
        path = os.path.join(TEX, base + ".png"); img.filepath_raw = path; img.file_format = 'PNG'
    else:
        path = os.path.join(TEX, base + ".jpg"); img.filepath_raw = path; img.file_format = 'JPEG'
    scn.render.image_settings.quality = 86
    img.save()
    new = bpy.data.images.load(path, check_existing=False); new.name = base + "_g"
    return new

def principled(m):
    return next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None) if m and m.use_nodes else None

def tex_into(m, socket):
    b = principled(m)
    if not b or not b.inputs[socket].is_linked: return None
    n = b.inputs[socket].links[0].from_node
    while n and n.type != 'TEX_IMAGE':
        ins = [i for i in n.inputs if i.is_linked]
        n = ins[0].links[0].from_node if ins else None
    return n.image if n else None

def normal_img(m):
    b = principled(m)
    if not b or not b.inputs["Normal"].is_linked: return None
    nm = b.inputs["Normal"].links[0].from_node
    if nm.type == 'NORMAL_MAP' and nm.inputs["Color"].is_linked:
        t = nm.inputs["Color"].links[0].from_node
        return t.image if t.type == 'TEX_IMAGE' else None
    return None

def game_mat(name, col, nrm=None, alpha=False, rough=0.6, double=False):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial"); b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = rough
    if "Specular" in b.inputs: b.inputs["Specular"].default_value = 0.25
    if col:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = col
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
        if alpha:
            nt.links.new(t.outputs["Alpha"], b.inputs["Alpha"])
            m.blend_method = 'CLIP'; m.alpha_threshold = 0.4
    if nrm:
        nrm.colorspace_settings.name = 'Non-Color'
        t2 = nt.nodes.new("ShaderNodeTexImage"); t2.image = nrm
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nt.links.new(t2.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    m.use_backface_culling = not double
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m

done = {}
for o in meshes:
    for i, m in enumerate(o.data.materials):
        if m is None: continue
        if m.name in done:
            o.data.materials[i] = done[m.name]; continue
        if m.name.startswith("Freya"):
            continue
        col = tex_into(m, "Base Color"); alp = tex_into(m, "Alpha"); nrm = normal_img(m)
        is_alpha = alp is not None or m.name in ("Hair", "Cap", "Eyebrows", "Eyelashes")
        size = 2048 if m.name == "Body" else 1024
        if m.name == "Glass":
            g = game_mat("FreyaGlass", None, rough=0.1); principled(g).inputs["Base Color"].default_value = (0.02, 0.02, 0.025, 1)
            done[m.name] = g; o.data.materials[i] = g; continue
        c2 = resave(col, size, alp if (alp is not None and alp != col) else None) if col else None
        if is_alpha and alp is not None and alp == col and c2 is not None:
            # alpha already in the base colour image: keep a PNG
            pass
        n2 = resave(nrm, 1024 if m.name == "Body" else 512) if (nrm and m.name in ("Body", "Hair")) else None
        g = game_mat("Freya" + m.name, c2, n2, alpha=is_alpha and (alp is not None), rough=0.55 if m.name != "Hair" else 0.7,
                     double=m.name in ("Hair", "Cap", "Eyelashes", "Eyebrows"))
        done[m.name] = g; o.data.materials[i] = g
        print("    mat", m.name, "col", col and col.name, "alpha", alp and alp.name, "nrm", nrm and nrm.name)

# ---------------------------------------------------------------- 3. animation
pb = arm.pose.bones
def rot(name, rx=0.0, ry=0.0, rz=0.0):
    """rotation in armature (world) axes, relative to the parent's posed frame"""
    if name not in arm.data.bones: return
    b = arm.data.bones[name]
    mr = b.matrix_local.to_3x3()
    mw = Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rx, 3, 'X')
    pb[name].rotation_euler = (mr.inverted() @ mw @ mr).to_euler('XYZ')

def loc(name, x=0.0, y=0.0, z=0.0):
    b = arm.data.bones[name]
    pb[name].location = b.matrix_local.to_3x3().inverted() @ Vector((x, y, z))

BODY = [b.name for b in arm.data.bones if not any(k in b.name for k in ("lid", "lip", "brow", "ear.", "nose", "cheek", "jaw", "chin", "tongue", "teeth", "eye", "forehead", "temple", "breast"))]
def reset():
    for b in pb:
        b.location = (0, 0, 0); b.rotation_euler = (0, 0, 0); b.scale = (1, 1, 1)
def key(f):
    for n in BODY:
        pb[n].keyframe_insert("rotation_euler", frame=f)
    pb["DEF-spine"].keyframe_insert("location", frame=f)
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
# Rest pose is an A-pose: arms ~50 deg down and out to the sides. "down" for the left arm is a
# rotation about +Y (world), for the right arm about -Y. Forward swing is about X.
def aim(name, d):
    """turn a pose bone so its posed direction becomes d (armature space)"""
    if name not in pb: return
    bpy.context.view_layer.update()
    b = pb[name]
    cur = (b.tail - b.head).normalized()
    q = cur.rotation_difference(Vector(d).normalized())
    m = b.matrix.to_3x3().normalized()
    ql = (m.inverted() @ q.to_matrix() @ m).to_quaternion()
    b.rotation_euler = (b.rotation_euler.to_quaternion() @ ql).to_euler('XYZ')

def limb(side, up, fore):
    sg = 1 if side == "L" else -1
    aim(f"DEF-upper_arm.{side}", (sg * up[0], up[1], up[2]))
    aim(f"DEF-forearm.{side}", (sg * fore[0], fore[1], fore[2]))

def clasped(side):
    """hands together in front of the waist"""
    limb(side, (0.22, -0.28, -1.0), (-0.62, -0.72, -0.2))

def arms_down(sw_l=0.0, sw_r=0.0, bend_l=0.25, bend_r=0.25):
    rot("DEF-shoulder.L", 0, 0, 0); rot("DEF-shoulder.R", 0, 0, 0)
    rot("DEF-upper_arm.L", -sw_l, 0.62, 0); rot("DEF-upper_arm.R", -sw_r, -0.62, 0)
    rot("DEF-forearm.L", -bend_l, 0.05, 0); rot("DEF-forearm.R", -bend_r, -0.05, 0)

def fingers(curl_l=0.3, curl_r=0.3):
    for s, c in (("L", curl_l), ("R", curl_r)):
        sg = 1 if s == "L" else -1
        for f in ("f_index", "f_middle", "f_ring", "f_pinky"):
            for j in ("01", "02", "03"):
                rot(f"DEF-{f}.{j}.{s}", -c, 0, 0)
        rot(f"DEF-thumb.02.{s}", 0, 0, -0.2 * sg * c)

def stance(u, sway=1.0):
    s = math.sin(u * TAU)
    loc("DEF-spine", 0.012 * s * sway, 0, -0.004 + 0.003 * math.sin(u * TAU * 2))
    rot("DEF-spine", 0, 0.025 * s * sway, 0)
    rot("DEF-spine.001", 0.01, 0, 0)
    rot("DEF-spine.002", 0.01 + 0.012 * math.sin(u * TAU * 2), 0, 0)     # breathing
    rot("DEF-spine.003", 0.01, -0.02 * s * sway, 0)
    rot("DEF-spine.005", 0.04, 0, 0)
    rot("DEF-spine.006", 0.05 + 0.015 * math.sin(u * TAU + 1), 0, 0.03 * s)
    for side, sg in (("L", 1), ("R", -1)):
        w = 0.5 + 0.5 * s * sg
        rot(f"DEF-thigh.{side}", -0.02 * w, -0.03 * s * sway * sg * 0, 0)
        rot(f"DEF-shin.{side}", 0.05 * (1 - w), 0, 0)
        rot(f"DEF-foot.{side}", -0.03 * (1 - w), 0, 0)

def folded():
    """hands clasped in front of her, a teacher waiting for the class to settle"""
    clasped("L"); clasped("R")
    fingers(0.55, 0.55)

def pose_idle(u):
    stance(u); folded()

def pose_walk(u):
    ph = u * TAU
    s = math.sin(ph); c = math.cos(ph)
    loc("DEF-spine", 0, 0, -0.012 + 0.014 * abs(math.cos(ph)))
    rot("DEF-spine", 0.03, 0.06 * s, 0)
    rot("DEF-spine.002", 0.02, -0.04 * s, 0)
    rot("DEF-spine.003", 0, -0.05 * s, 0)
    rot("DEF-spine.006", 0.04, 0.03 * s, 0)
    for side, sg in (("L", 1), ("R", -1)):
        p = ph if side == "L" else ph + math.pi
        sw = math.sin(p)
        lift = max(0.0, -math.cos(p))
        rot(f"DEF-thigh.{side}", -0.42 * sw, 0, 0)
        rot(f"DEF-shin.{side}", 0.15 + 0.75 * lift * (1 if sw < 0.3 else 0.6), 0, 0)
        rot(f"DEF-foot.{side}", -0.15 * sw + 0.1 * lift, 0, 0)
    limb("L", (0.16, 0.32 * s, -1.0), (0.1, 0.32 * s - 0.25 - 0.2 * max(0, -s), -1.0))
    limb("R", (0.16, -0.32 * s, -1.0), (0.1, -0.32 * s - 0.25 - 0.2 * max(0, s), -1.0))
    fingers(0.3, 0.3)

def pose_talk(u):
    stance(u, 0.6)
    e = 0.5 - 0.5 * math.cos(u * TAU)
    # left arm folded across, right hand explains
    clasped("L")
    limb("R", (0.3, -0.45 - 0.1 * e, -0.85), (0.15, -1.0, 0.15 + 0.25 * math.sin(u * TAU * 2)))
    rot("DEF-hand.R", 0.2 * math.sin(u * TAU * 2 + 0.5), 0, 0)
    rot("DEF-spine.006", 0.02 + 0.05 * math.sin(u * TAU * 2), 0.06 * math.sin(u * TAU), 0)
    fingers(0.45, 0.12)

def pose_beckon(u):
    stance(u, 0.4)
    k = math.sin(u * TAU * 3)
    limb("L", (0.16, 0.0, -1.0), (0.1, -0.2, -1.0))
    limb("R", (0.35, -0.55, -0.6), (0.05, -0.45, 0.9))
    rot("DEF-hand.R", -0.4 - 0.45 * k, 0, 0)
    fingers(0.25, 0.2 + 0.6 * max(0, k))
    rot("DEF-spine.006", 0.1, 0, 0.08)
    rot("DEF-spine.003", 0.06, 0, 0)

def pose_scared(u):
    e = min(1.0, u * 3)
    stance(u, 0.2)
    rot("DEF-spine.003", 0.1 * e, 0.15 * e, 0)
    rot("DEF-spine.006", 0.05, 0.55 * e * (0.9 + 0.1 * math.sin(u * TAU * 4)), 0)
    limb("R", (0.2, -0.3 - 0.35 * e, -1.0 + 0.3 * e), (0.1 - 0.55 * e, -0.3 - 0.1 * e, -1.0 + 1.9 * e))
    clasped("L")
    fingers(0.5, 0.35)
    for side in "LR":
        rot(f"DEF-thigh.{side}", -0.05 * e, 0, 0); rot(f"DEF-shin.{side}", 0.12 * e, 0, 0); rot(f"DEF-foot.{side}", -0.07 * e, 0, 0)
    loc("DEF-spine", 0, 0, -0.03 * e)

action("Idle", 150, pose_idle)
action("Walk", 36, pose_walk)
action("Talk", 120, pose_talk)
action("Beckon", 60, pose_beckon)
action("Scared", 90, pose_scared, step=3)

if os.environ.get("FREYA_POSE"):
    pass

# ---------------------------------------------------------------- 4. export
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True)
for o in meshes: o.select_set(True)
bpy.context.view_layer.objects.active = arm
for tr in arm.animation_data.nla_tracks: tr.mute = False
bpy.ops.export_scene.gltf(
    filepath=OUT, export_format='GLB', export_yup=True, use_selection=True,
    export_normals=True, export_skins=True, export_animations=True, export_nla_strips=True,
    export_bake_animation=False, export_image_format='AUTO', export_jpeg_quality=86,
    export_colors=False, export_tangents=False, export_texcoords=True, export_morph=False,
    export_def_bones=False,
)
print("    exported", OUT, round(os.path.getsize(OUT) / 1048576, 2), "MB")

# ---------------------------------------------------------------- 5. previews
if not NO_RENDER:
    scn.render.engine = 'BLENDER_EEVEE'
    scn.eevee.taa_render_samples = 24
    scn.render.resolution_x = 600; scn.render.resolution_y = 900
    scn.render.film_transparent = False
    world = bpy.data.worlds.new("w"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.35, 0.36, 0.4, 1)
    for l in [o for o in bpy.data.objects if o.type == 'LIGHT']: bpy.data.objects.remove(l)
    def light(n, loc_, e):
        L = bpy.data.lights.new(n, 'AREA'); L.energy = e; L.size = 2
        ob = bpy.data.objects.new(n, L); ob.location = loc_; scn.collection.objects.link(ob)
        ob.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc_)).to_track_quat('-Z', 'Y').to_euler()
    light("key", (1.5, -2.5, 2.6), 300); light("rim", (-1.8, 2.0, 2.2), 150)
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scn.collection.objects.link(cam); scn.camera = cam
    cam.data.lens = 50
    shots = [("freya_v2_idle", "Idle", 40, (0.6, -3.6, 1.1), 0.9), ("freya_v2_walk", "Walk", 9, (3.4, -1.2, 1.0), 0.9),
             ("freya_v2_talk", "Talk", 30, (1.2, -3.2, 1.2), 0.95), ("freya_v2_beckon", "Beckon", 15, (0.9, -3.3, 1.2), 0.95),
             ("freya_v2_scared", "Scared", 60, (-1.0, -3.3, 1.2), 0.95), ("freya_v2_face", "Idle", 40, (0.25, -1.2, 1.6), 1.58)]
    for name, clip, fr, cl, tz in shots:
        for tr in arm.animation_data.nla_tracks: tr.mute = tr.name != clip
        scn.frame_set(fr + 1)
        tgt = Vector((0, 0, tz)); cam.location = Vector(cl)
        cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scn.render.filepath = os.path.join(PREV, name + ".png")
        bpy.ops.render.render(write_still=True)
    print("    previews done")
