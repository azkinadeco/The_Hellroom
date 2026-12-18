"""v2.17 Sekar: the ghost student who helps Laura (assets/models/ghost_sekar.glb).

Source model: "Chill girl" by onurdk1 on Sketchfab, CC BY 4.0
(https://sketchfab.com/3d-models/chill-girl-c7110840ed40400d978af7e0283d61f2), the file
chill_girl.glb in the repo root (not committed). The credit is shown in the game's credits.

The source is a 1.5M-face sculpt, one welded shell (hair, clothes, hands and a coffee cup all
joined), posed with the right knee bent and the right heel raised. So:
  1. decimate to ~50k triangles and bake the original colours from the full sculpt onto fresh
     UVs (cached in blender/work/sekar_dec3.blend, a few min the first time): the source atlas has
     hundreds of tiny islands, plain decimation smears the face; the bake keeps the original face
  2. the cup becomes a glass candle holder with a lit candle (the hands stay clasped round it:
     the arms are welded to the torso and the cup, a forced T-pose would tear them)
  3. 20-bone rig, distance weights per region (legs / skirt / torso + arms / hair)
  4. the legs are straightened into a neutral standing rest pose (feet flat), which is
     applied as the rest pose, so every clip starts from a clean stance
  5. ghost look, still fully solid: only the skin is turned pale white; face, hair, clothes and
     shapes stay exactly as the original
  6. clips: Idle, Walk, LookBack ("follow me"), Turn (head jerk), Point (nods to a direction)
Faces -Y in Blender (three.js +Z), 1.62 m tall, origin between the feet.

Run:  Blender -b --factory-startup -P blender/build_sekar.py [-- --no-render]
"""
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC = os.path.join(ROOT, "chill_girl.glb")
WORK = os.path.join(ROOT, "blender", "work")
DEC = os.path.join(WORK, "sekar_dec3.blend")
OUT = os.path.join(ROOT, "assets", "models", "ghost_sekar.glb")
PREV = os.path.join(ROOT, "blender", "previews")
NO_RENDER = "--no-render" in sys.argv
os.makedirs(WORK, exist_ok=True)
os.makedirs(PREV, exist_ok=True)

# ---------------------------------------------------------------- 1. decimated source (cached)
def face_region(o):
    """face polygons (front half of the head, raw units): kept dense when decimating"""
    me_ = o.data
    hv = [v.co for v in me_.vertices if 1.02 < v.co.z < 1.10 and abs(v.co.x) < 0.06]
    cy = sorted(c.y for c in hv)[len(hv) // 2]
    return [p.index for p in me_.polygons
            if 0.985 < p.center.z < 1.15 and abs(p.center.x) < 0.072 and p.center.y < cy]

def decimate_split(o, ratio, factor):
    """collapse-decimate the whole mesh to `ratio`, but the face (vertex group weight 1, inverted for
    the modifier: low weight = kept) loses far fewer faces. (Edit-mode decimate crashes headless.)"""
    vg = o.vertex_groups.get("face") or o.vertex_groups.new(name="face")
    cy = FACE_CY[0]
    vg.add([v.index for v in o.data.vertices], 0.0, 'REPLACE')
    vg.add([v.index for v in o.data.vertices
            if 0.985 < v.co.z < 1.15 and abs(v.co.x) < 0.072 and v.co.y < cy], 1.0, 'REPLACE')
    md = o.modifiers.new("dec", 'DECIMATE'); md.ratio = ratio; md.use_collapse_triangulate = True
    md.vertex_group = "face"; md.invert_vertex_group = True; md.vertex_group_factor = factor
    bpy.ops.object.modifier_apply(modifier="dec")
    vg = o.vertex_groups.get("face")
    if vg: o.vertex_groups.remove(vg)
    print("    face polys", len(face_region(o)), "of", len(o.data.polygons))

FACE_CY = [0.0]
def set_face_cy(o):
    hv = [v.co for v in o.data.vertices if 1.02 < v.co.z < 1.10 and abs(v.co.x) < 0.06]
    FACE_CY[0] = sorted(c.y for c in hv)[len(hv) // 2]
    print("    head centre y", round(FACE_CY[0], 4))

HILO = os.path.join(WORK, "sekar_hilo.blend")
def in_face(c):
    return 0.95 < c.z < 1.17 and abs(c.x) < 0.075 and c.y < FACE_CY[0] + 0.005

if not os.path.exists(DEC):
    if not os.path.exists(HILO):
        print("[1] importing + decimating the source sculpt (one-time)")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=SRC)
        objs = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        for o in bpy.context.scene.objects:
            o.select_set(o.type == 'MESH')
        bpy.context.view_layer.objects.active = objs[0]
        bpy.ops.object.join()
        o = bpy.context.active_object
        bpy.ops.object.parent_clear(type='CLEAR_KEEP_TRANSFORM')
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        for e in [x for x in bpy.data.objects if x.type != 'MESH']:
            bpy.data.objects.remove(e)
        bm = bmesh.new(); bm.from_mesh(o.data)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bm.to_mesh(o.data); bm.free()
        # keep the full sculpt as the bake source; decimate a copy (uniformly: the shape stays the original)
        hi = o; hi.name = "SekarHi"
        lo = hi.copy(); lo.data = hi.data.copy(); lo.name = "Sekar"; bpy.context.scene.collection.objects.link(lo)
        md = lo.modifiers.new("dec", 'DECIMATE'); md.ratio = 56000 / len(lo.data.polygons); md.use_collapse_triangulate = True
        bpy.ops.object.select_all(action='DESELECT'); lo.select_set(True); bpy.context.view_layer.objects.active = lo
        bpy.ops.object.modifier_apply(modifier="dec")
        bpy.ops.wm.save_as_mainfile(filepath=HILO)
    bpy.ops.wm.open_mainfile(filepath=HILO)
    hi = bpy.data.objects["SekarHi"]; lo = bpy.data.objects["Sekar"]
    set_face_cy(lo)
    # The source texture is a photogrammetry-style atlas of hundreds of tiny islands: decimating
    # across their seams smears the face. So the low mesh gets fresh UVs (the body: smart project;
    # the face: one clean front projection at 3x the texel density) and the original colours are
    # baked onto them from the full sculpt -> the face is the original face.
    me_ = lo.data
    while me_.uv_layers:
        me_.uv_layers.remove(me_.uv_layers[0])
    me_.uv_layers.new(name="UVMap")
    bpy.ops.object.select_all(action='DESELECT'); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_mode(type='FACE')
    bm_ = bmesh.from_edit_mesh(me_)
    from mathutils.bvhtree import BVHTree
    bvh = BVHTree.FromBMesh(bm_)
    face = []
    for f in bm_.faces:
        c = f.calc_center_median()
        fs = in_face(c) and f.normal.y < -0.2
        if fs:
            # only the front-most surface takes the front projection (a lock of hair over the
            # cheek and the cheek under it would share UVs)
            hit = bvh.ray_cast(c + Vector((0, -0.0004, 0)), Vector((0, -1, 0)), 0.06)
            fs = hit[0] is None
        f.select_set(not fs)
        if fs: face.append(f)
    bmesh.update_edit_mesh(me_)
    bpy.ops.uv.smart_project(angle_limit=math.radians(72), island_margin=0.0)
    bm_ = bmesh.from_edit_mesh(me_); uvl_ = bm_.loops.layers.uv.active
    # texel scale of the smart islands (uv area per world area)
    def tri_area(pts):
        return sum(((pts[0] - pts[i]).cross(pts[0] - pts[i + 1])).length / 2 for i in range(1, len(pts) - 1))
    wa = ua = 0.0
    for f in bm_.faces:
        if f.select:
            wa += f.calc_area()
            ua += tri_area([l[uvl_].uv.to_3d() for l in f.loops])
    k = math.sqrt(ua / max(wa, 1e-9)) * 6.0
    print("    face polys", len(face), "uv/world", round(math.sqrt(ua / wa), 3))
    for f in face:
        for l in f.loops:
            l[uvl_].uv = Vector(((l.vert.co.x + 0.08) * k, (l.vert.co.z - 0.94) * k))
    # pack every island (UV-select all loops: pack_islands works on the UV selection)
    bpy.context.scene.tool_settings.use_uv_select_sync = False
    for f in bm_.faces:
        f.select_set(True)
        for l in f.loops:
            l[uvl_].select = True; l[uvl_].select_edge = True
    bmesh.update_edit_mesh(me_)
    bpy.ops.uv.pack_islands(rotate=True, margin=0.003)
    bm_ = bmesh.from_edit_mesh(me_); uvl_ = bm_.loops.layers.uv.active
    fu = [l[uvl_].uv for f in face for l in f.loops]
    print("    face island uv box", round(min(u.x for u in fu), 3), round(max(u.x for u in fu), 3), round(min(u.y for u in fu), 3), round(max(u.y for u in fu), 3))
    bpy.ops.object.mode_set(mode='OBJECT')
    # bake target
    img = bpy.data.images.new("SekarBake", 2048, 2048, alpha=False)
    bm_mat = bpy.data.materials.new("Bake"); bm_mat.use_nodes = True
    tn = bm_mat.node_tree.nodes.new("ShaderNodeTexImage"); tn.image = img
    bm_mat.node_tree.nodes.active = tn
    me_.materials.clear(); me_.materials.append(bm_mat)
    scn_ = bpy.context.scene
    scn_.render.engine = 'CYCLES'; scn_.cycles.device = 'CPU'; scn_.cycles.samples = 4
    scn_.render.bake.use_selected_to_active = True
    scn_.render.bake.cage_extrusion = 0.006; scn_.render.bake.max_ray_distance = 0.03
    scn_.render.bake.margin = 16
    bpy.ops.object.select_all(action='DESELECT')
    hi.select_set(True); lo.select_set(True); bpy.context.view_layer.objects.active = lo
    print("    baking diffuse colour from the full sculpt ...")
    bpy.ops.object.bake(type='DIFFUSE', pass_filter={'COLOR'})
    tex = os.path.join(WORK, "tex"); os.makedirs(tex, exist_ok=True)
    # fill the empty texels between islands with the colour around them (push-pull), so mip maps
    # never bleed black into small islands (the face read as a dark mask at a distance)
    import numpy as np
    W_ = img.size[0]
    a_ = np.empty(W_ * W_ * 4, dtype=np.float32); img.pixels.foreach_get(a_); a_ = a_.reshape(W_, W_, 4)
    rgb = a_[..., :3].copy(); m_ = (rgb.max(axis=2) > 0.004).astype(np.float32)
    levels = [(rgb * m_[..., None], m_)]
    while levels[-1][1].shape[0] > 1:
        c_, w_ = levels[-1]; h = c_.shape[0] // 2
        c2 = c_.reshape(h, 2, h, 2, 3).sum(axis=(1, 3)); w2 = w_.reshape(h, 2, h, 2).sum(axis=(1, 3))
        levels.append((c2, w2))
    fill = levels[-1][0] / np.maximum(levels[-1][1], 1e-6)[..., None]
    for c_, w_ in reversed(levels[:-1]):
        fill = np.repeat(np.repeat(fill, 2, axis=0), 2, axis=1)
        avg = c_ / np.maximum(w_, 1e-6)[..., None]
        fill = np.where((w_ > 0)[..., None], avg, fill)
    a_[..., :3] = np.where(m_[..., None] > 0, rgb, fill); a_[..., 3] = 1
    img.pixels.foreach_set(a_.ravel()); img.update()
    img.name = "Image_0"
    img.filepath_raw = os.path.join(tex, "Image_0_baked.png"); img.file_format = 'PNG'; img.save()
    bpy.data.objects.remove(hi)
    img.use_fake_user = True
    bpy.ops.wm.save_as_mainfile(filepath=DEC)

bpy.ops.wm.open_mainfile(filepath=DEC)
o = bpy.data.objects["Sekar"]
me = o.data
scn = bpy.context.scene
bpy.context.view_layer.objects.active = o
o.select_set(True)

# game budget: halve again (~44k triangles)
# (decimated to the game budget in stage 1, together with the bake)
print("    triangles:", len(me.polygons))

# All measurements below are in the source's units (1.1805 tall); everything is scaled at the end of
# the rig stage by S so she stands 1.62 m.
S = 1.62 / 1.1805
CUP = Vector((0.00616, -0.14485))           # cup axis (x, y)
CUP_Z = (0.815, 0.897)

# ---------------------------------------------------------------- 2. materials: body, wax holder, candle, flame
src_mat = me.materials[0]
base_img = bpy.data.images["Image_0"]
base_img.reload()

def new_mat(name, color, emit=None, rough=0.7, img=None):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Roughness"].default_value = rough
    if "Specular" in b.inputs:
        b.inputs["Specular"].default_value = 0.2
    b.inputs["Base Color"].default_value = (*color, 1)
    if img:
        t = nt.nodes.new("ShaderNodeTexImage"); t.image = img
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    if emit:
        b.inputs["Emission"].default_value = (*emit, 1)
        if "Emission Strength" in b.inputs:
            b.inputs["Emission Strength"].default_value = 3.0
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m

# ghost grade: ONLY the skin turns pale white (hair, eyes, lips' shape, clothes, shoes keep the
# original colours). Skin = the peach/pink texels: warm hue, lightish, moderate saturation; the
# brown hair is darker and more saturated, the clothes are grey/black/white (no saturation).
W0, H0 = base_img.size
if W0 > 2048:
    base_img.scale(2048, 2048)
import numpy as np
px = np.empty(base_img.size[0] * base_img.size[1] * 4, dtype=np.float32)
base_img.pixels.foreach_get(px)
px = px.reshape(-1, 4)
r, g, b = px[:, 0], px[:, 1], px[:, 2]
mx = np.maximum(np.maximum(r, g), b); mn = np.minimum(np.minimum(r, g), b)
sat = (mx - mn) / np.maximum(mx, 1e-4)
warm = (r >= g) & (g >= b * 0.92)
hue_ok = np.clip(((g - b) / np.maximum(r - b, 1e-4)), 0, 1)     # 0 = pink/red .. 1 = yellow
ramp = lambda x, a_, b_: np.clip((x - a_) / (b_ - a_), 0, 1)
skin = warm * ramp(mx, 0.42, 0.62) * ramp(sat, 0.10, 0.18) * (1 - ramp(sat, 0.52, 0.66)) * (1 - ramp(hue_ok, 0.62, 0.8))
lum = r * 0.299 + g * 0.587 + b * 0.114
for c, tint in enumerate((0.95, 0.965, 1.0)):
    pale = np.clip((0.26 + lum * 0.86) * tint, 0, 1)                 # keeps the painted shading / contrast
    px[:, c] = px[:, c] * (1 - skin) + pale * skin
print("    skin texels:", round(float((skin > 0.5).mean()) * 100, 1), "%")
base_img.pixels.foreach_set(px.ravel())
base_img.update()
base_img.pack()

body = new_mat("SekarBody", (1, 1, 1), rough=0.75, img=base_img)
wax = new_mat("SekarWax", (0.78, 0.74, 0.64), rough=0.45)
flame = new_mat("EmitSekarFlame", (1.0, 0.62, 0.22), emit=(1.0, 0.55, 0.18), rough=1.0)
me.materials.clear()
me.materials.append(body)
me.materials.append(wax)

# the cup's own faces become the wax-coloured glass holder
n_cup = 0
for p in me.polygons:
    c = p.center
    if CUP_Z[0] < c.z < CUP_Z[1] and (Vector((c.x, c.y)) - CUP).length < 0.0265:
        p.material_index = 1; n_cup += 1
print("    cup faces -> holder:", n_cup)

# candle + wick + flame, added to the same mesh (so one skinned mesh is exported)
bm = bmesh.new(); bm.from_mesh(me)
def add_cyl(r, z0, z1, mat_i, seg=12):
    ret = bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=z1 - z0)
    for v in ret["verts"]:
        v.co += Vector((CUP.x, CUP.y, (z0 + z1) / 2))
    faces = {f for v in ret["verts"] for f in v.link_faces}
    for f in faces:
        f.material_index = mat_i
    return ret["verts"]
add_cyl(0.0125, 0.86, 0.925, 1)
add_cyl(0.0012, 0.925, 0.934, 1, seg=6)
fl = bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=7, radius=0.006)
for v in fl["verts"]:
    v.co = Vector((v.co.x, v.co.y, v.co.z * 2.1 if v.co.z > 0 else v.co.z)) + Vector((CUP.x, CUP.y, 0.943))
flame_verts = set()
for f in {f for v in fl["verts"] for f in v.link_faces}:
    f.material_index = 2
me.materials.append(flame)
me.materials.append(new_mat("SekarShoe", (0.74, 0.76, 0.79), rough=0.6))
bm.to_mesh(me); bm.free()
flame_idx = {i for i, v in enumerate(me.vertices) if (Vector((v.co.x, v.co.y)) - CUP).length < 0.008 and v.co.z > 0.9345}
for v in me.vertices:          # to metres; every test below divides back to source units
    v.co = v.co * S
me.update()

# ---------------------------------------------------------------- 3. rig in the source pose
# legs measured by slicing the mesh: left (+X) straight with the foot flat; right (-X) knee forward, heel up
J = {
    "hipL": (0.062, 0.000, 0.615), "kneeL": (0.049, -0.006, 0.370), "ankL": (0.032, 0.004, 0.088),
    "ballL": (0.025, -0.075, 0.020), "toeL": (0.020, -0.135, 0.012),
    "hipR": (-0.060, 0.000, 0.615), "kneeR": (-0.052, -0.072, 0.392), "ankR": (-0.026, 0.078, 0.108),
    "ballR": (-0.030, 0.005, 0.022), "toeR": (-0.034, -0.088, 0.012),
}
J = {k: Vector(v) for k, v in J.items()}

arm_data = bpy.data.armatures.new("SekarRig")
arm = bpy.data.objects.new("SekarRig", arm_data)
scn.collection.objects.link(arm)
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='EDIT')
eb = arm_data.edit_bones
def bone(n, h, t, parent=None, connect=False):
    b = eb.new(n); b.head = Vector(h) * S; b.tail = Vector(t) * S
    if parent:
        b.parent = eb[parent]; b.use_connect = connect
    return b
bone("Root", (0, 0, 0), (0, 0, 0.08))
bone("Pelvis", (0, 0.0, 0.600), (0, 0.0, 0.690), "Root")
bone("Spine", (0, 0.0, 0.690), (0, 0.004, 0.790), "Pelvis", True)
bone("Chest", (0, 0.004, 0.790), (0, -0.012, 0.950), "Spine", True)
bone("Neck", (0, -0.012, 0.950), (0, -0.030, 1.010), "Chest", True)
bone("Head", (0, -0.030, 1.010), (0, -0.026, 1.175), "Neck", True)
bone("HairBack", (0, 0.060, 0.990), (0, 0.085, 0.760), "Chest")
bone("Flame", (CUP.x, CUP.y, 0.936), (CUP.x, CUP.y, 0.960), "Chest")
for s in "LR":
    bone(f"Thigh_{s}", J["hip" + s], J["knee" + s], "Pelvis")
    bone(f"Shin_{s}", J["knee" + s], J["ank" + s], f"Thigh_{s}", True)
    bone(f"Foot_{s}", J["ank" + s], J["ball" + s], f"Shin_{s}", True)
    bone(f"Toe_{s}", J["ball" + s], J["toe" + s], f"Foot_{s}", True)
segs = {b.name: (b.head / S, b.tail / S) for b in eb}
bpy.ops.object.mode_set(mode='OBJECT')

def sd(p, a, b):
    ab = b - a; l2 = ab.length_squared
    t = 0.0 if l2 < 1e-10 else max(0.0, min(1.0, (p - a).dot(ab) / l2))
    return (p - (a + ab * t)).length

LEG = {s: [f"Thigh_{s}", f"Shin_{s}", f"Foot_{s}", f"Toe_{s}"] for s in "LR"}
TORSO = ["Pelvis", "Spine", "Chest", "Neck", "Head"]
groups = {n: o.vertex_groups.new(name=n) for n in segs}
leg_side = {}

# Shoes: the right shoe's toe cap lies flat against the left shoe. Pick the side by the nearest
# foot / toe axis (the shin chains cross above), then the seam faces are cut below.
foot_side = {}
for v in me.vertices:
    p = v.co / S
    if p.z < 0.17:
        dl = {s_: min(sd(p, *segs[f"{b_}_{s_}"]) for b_ in ("Foot", "Toe")) for s_ in "LR"}
        foot_side[v.index] = "L" if dl["L"] < dl["R"] else "R"
print("    shoe vertices:", len(foot_side))

def inv(d, k, eps):
    return k / (d * d * d + eps)

for v in me.vertices:
    p = v.co / S; w = {}
    arm_zone = p.z > 0.755 and (abs(p.x) > 0.092 or p.y < -0.08)
    if v.index in flame_idx:
        w = {"Flame": 1.0}
    elif arm_zone:
        w = {"Chest": 1.0}
    elif p.z < 0.80:
        # below the chest: legs, skirt, hips
        dl = {s: min(sd(p, *segs[b]) for b in LEG[s]) for s in "LR"}
        s = "L" if dl["L"] < dl["R"] else "R"
        if v.index in foot_side:  # the shoes: side found along the surface (see below)
            s = foot_side[v.index]
        if p.z < 0.50 or (p.z < 0.73 and dl[s] < 0.068 and not (p.z > 0.56 and dl[s] > 0.058)):
            leg_side[v.index] = s
            if p.z < 0.17:
                # a sneaker is stiff: the shoe follows the foot bone, the toe cap bends a little, the ankle blends into the shin
                a, b = segs[f"Foot_{s}"]
                tt = (p - a).dot(b - a) / (b - a).length_squared
                wt = max(0.0, min(1.0, (tt - 0.9) / 0.3))     # the sole bends at the ball
                ts = max(0.0, min(1.0, (p.z - 0.125) / 0.045))
                w = {f"Foot_{s}": (1 - wt) * (1 - ts), f"Toe_{s}": wt * (1 - ts), f"Shin_{s}": ts}
            else:
              for b in LEG[s]:
                d = sd(p, *segs[b])
                w[b] = inv(d, 1.0, 0.00006)
            if p.z > 0.55:   # top of the thigh blends into the hips
                t = min(1.0, (p.z - 0.55) / 0.08)
                tot = sum(w.values())
                w = {k: x / tot * (1 - 0.6 * t) for k, x in w.items()}
                w["Pelvis"] = 0.6 * t
        elif p.z < 0.77 and p.z > 0.50:
            # skirt: hips, with the near thigh pulling the hem a little
            hem = max(0.0, min(1.0, (0.66 - p.z) / 0.13))
            w = {"Pelvis": 1.0 - 0.42 * hem, f"Thigh_{s}": 0.42 * hem}
        else:
            for b in ["Pelvis", "Spine", "Chest"]:
                w[b] = inv(sd(p, *segs[b]), 1.0, 0.0004)
    else:
        # chest and up. Arms, hands and the holder stay with the chest (hands clasped round the candle).
        hair_back = p.y > 0.08 and p.z < 1.0
        if hair_back:
            t = max(0.0, min(1.0, (0.96 - p.z) / 0.14))
            w = {"Chest": 0.55 * (1 - t) + 0.25 * t, "HairBack": 0.75 * t, "Head": 0.45 * (1 - t)}
        elif p.z > 0.93:
            # neck up: a smooth ramp by height, so locks by the cheek turn with the head
            t = min(1.0, (p.z - 0.93) / 0.065)
            w = {"Chest": (1 - t) ** 2, "Neck": 2 * t * (1 - t), "Head": t * t}
        else:
            w = {"Chest": 1.0}
    top = sorted(w.items(), key=lambda kv: -kv[1])[:4]
    tot = sum(x for _, x in top) or 1.0
    for b, x in top:
        if x > 1e-4:
            groups[b].add([v.index], x / tot, 'REPLACE')

# the sculpt welded the two shoes together where they touched: cut every face that joins the legs
bm = bmesh.new(); bm.from_mesh(me)
cut = [f for f in bm.faces if len({leg_side.get(v.index) for v in f.verts} - {None}) > 1]
bmesh.ops.delete(bm, geom=cut, context='FACES_ONLY')
bm.to_mesh(me); bm.free()
print("    faces joining the legs, cut:", len(cut))

o.parent = arm
mod = o.modifiers.new("Armature", 'ARMATURE'); mod.object = arm

# ---------------------------------------------------------------- 4. straighten the legs, apply as rest pose
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones
for b in pb:
    b.rotation_mode = 'QUATERNION'

def aim(name, target_dir):
    """rotate a pose bone so its (posed) direction becomes target_dir, in armature space"""
    bpy.context.view_layer.update()
    b = pb[name]
    cur = (b.tail - b.head).normalized()
    q = cur.rotation_difference(target_dir.normalized())
    # express the world-space delta in the bone's local frame
    m = b.matrix.to_3x3().normalized()
    ql = (m.inverted() @ q.to_matrix() @ m).to_quaternion()
    b.rotation_quaternion = b.rotation_quaternion @ ql

ANK_Z = 0.088
for s in "LR":
    hip = J["hip" + s]
    lt = (J["knee" + s] - hip).length; ls_ = (J["ank" + s] - J["knee" + s]).length
    # ankle straight under the hip, at the standing leg's height; a slight knee bend absorbs any extra length
    ank = Vector((hip.x * 0.6, 0.004, ANK_Z))
    d = (ank - hip).length
    if d > lt + ls_ - 1e-4:
        ank = hip + (ank - hip).normalized() * (lt + ls_ - 1e-4); d = lt + ls_ - 1e-4
    a = math.acos(max(-1, min(1, (lt * lt + d * d - ls_ * ls_) / (2 * lt * d))))
    down = (ank - hip).normalized()
    fwd = Vector((0, -1, 0))
    side = down.cross(fwd).normalized()
    knee_dir = Matrix.Rotation(-a, 3, side) @ down      # knee slightly forward
    if knee_dir.y > down.y:
        knee_dir = Matrix.Rotation(a, 3, side) @ down
    aim(f"Thigh_{s}", knee_dir)
    knee = hip + knee_dir * lt
    aim(f"Shin_{s}", ank - knee)
    aim(f"Foot_{s}", Vector((0, -0.079, -0.068)))   # the flat (left) foot's own angles
    aim(f"Toe_{s}", Vector((0, -0.060, -0.008)))
bpy.context.view_layer.update()
bpy.ops.object.mode_set(mode='OBJECT')

bpy.context.view_layer.objects.active = o
bpy.ops.object.modifier_apply(modifier="Armature")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
bpy.ops.pose.armature_apply(selected=False)
bpy.ops.object.mode_set(mode='OBJECT')

# The right leg (bent knee, raised heel, toe pushed into the left shoe) never straightens cleanly:
# the sculpt merged its toe into the left shoe, and the merge kept only its sole
# plate. In the (now symmetric) rest pose, replace the right shoe with a mirror copy of the whole left one.
gi = {g.name: g.index for g in o.vertex_groups}
bm = bmesh.new(); bm.from_mesh(me)
dl_ = bm.verts.layers.deform.verify()
def footw(v, s_):
    d = v[dl_]; return d.get(gi[f"Foot_{s_}"], 0.0) + d.get(gi[f"Toe_{s_}"], 0.0)
# shoe = everything below the ankle (Z1) plus whatever stands off the stocking up to Z2 (collar, tongue);
# the seam with the stocking stays inside the collar
Z1, Z2, RAD = 0.10 * S, 0.215 * S, 0.0245 * S
shin = {s_: (arm.data.bones[f"Shin_{s_}"].head_local.copy(), arm.data.bones[f"Shin_{s_}"].tail_local.copy()) for s_ in "LR"}
side_of = lambda v: leg_side.get(v.index)
# white shoe vs black stocking, read from the texture under each face
uvl = bm.loops.layers.uv.active
TW = base_img.size[0]
pxa = px.reshape(TW, TW, 4)
def bright(f):
    if f.material_index != 0:
        return 1.0
    u = sum(l[uvl].uv.x for l in f.loops) / len(f.loops); w_ = sum(l[uvl].uv.y for l in f.loops) / len(f.loops)
    c = pxa[int((w_ % 1) * TW) % TW, int((u % 1) * TW) % TW]
    return float(c[0] * 0.3 + c[1] * 0.59 + c[2] * 0.11)
# below ZC the right foot is replaced; the copy reaches a little higher than the cut, so the two
# stockings overlap by a band instead of leaving a gap
ZC = 0.505 * S      # the top of the stocking lace: below it the right leg becomes the mirrored left one
r_faces = [f for f in bm.faces if all(side_of(v) == "R" and v.co.z < ZC for v in f.verts)]
l_faces = [f for f in bm.faces if all(side_of(v) == "L" for v in f.verts) and any(v.co.z < ZC + 0.012 for v in f.verts)]
# close the holes the seam cut left in the left shoe (plain shoe-white faces), so the copy is whole too
holes = [e for f in l_faces for e in f.edges if e.is_boundary]
filled = bmesh.ops.holes_fill(bm, edges=list(set(holes)), sides=400)["faces"]
for f in filled:
    f.material_index = 3
l_faces += filled
print("    shoe holes filled:", len(filled))
dup = bmesh.ops.duplicate(bm, geom=l_faces)
new_verts = [g for g in dup["geom"] if isinstance(g, bmesh.types.BMVert)]
new_faces = [g for g in dup["geom"] if isinstance(g, bmesh.types.BMFace)]
swap = {gi[n]: gi[n[:-1] + "R"] for n in gi if n.endswith("_L")}
ha, hb = (arm.data.bones["Thigh_R"].head_local.copy(), arm.data.bones["Thigh_R"].tail_local.copy())
for v in new_verts:
    v.co.x = -v.co.x
    if v.co.z > ZC - 0.03:     # tuck the overlap band just under the right stocking
        ab = hb - ha; t = max(0.0, min(1.0, (v.co - ha).dot(ab) / ab.length_squared)); c = ha + ab * t
        k = min(1.0, (v.co.z - (ZC - 0.03)) / 0.02)
        v.co = c + (v.co - c) * (1.0 - 0.07 * k)
    d = v[dl_]; items = list(d.items()); d.clear()
    for k, w_ in items:
        d[swap.get(k, k)] = w_
bmesh.ops.reverse_faces(bm, faces=new_faces)
bmesh.ops.delete(bm, geom=r_faces, context='FACES')
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context='VERTS')

# rebuild both outsoles as convex hulls: the left heel was damaged where the right toe pressed into it
SOLE = 0.042 * S
for s_, test in (("L", lambda v: v.co.x > 0.0), ("R", lambda v: v.co.x < 0.0)):
    sole_f = [f for f in bm.faces if all(v.co.z < SOLE and test(v) for v in f.verts)]
    sv = list({v for f in sole_f for v in f.verts})
    if len(sv) < 8:
        continue
    d2 = bmesh.ops.duplicate(bm, geom=sv)
    dv = [g for g in d2["geom"] if isinstance(g, bmesh.types.BMVert)]
    # a rounded heel cup (the sculpt's heel came out as a wedge): half a ring of points behind the heel
    ymax = max(v.co.y for v in sv)
    back = [v for v in sv if v.co.y > ymax - 0.05 * S]
    x0, x1 = min(v.co.x for v in back), max(v.co.x for v in back)
    r = (x1 - x0) / 2 * 0.97; cx = (x0 + x1) / 2; yc = ymax - r
    for k in range(11):
        a = math.pi * k / 10
        for z in (0.004 * S, 0.03 * S):
            rr = r * 0.92
            nv = bm.verts.new((cx + rr * math.cos(a), yc + rr * math.sin(a), z))
            nv[dl_][gi[f"Foot_{s_}"]] = 1.0
            dv.append(nv)
    hull = bmesh.ops.convex_hull(bm, input=dv)
    junk = list({g for g in hull["geom_interior"] + hull["geom_unused"] if isinstance(g, bmesh.types.BMVert)})
    bmesh.ops.delete(bm, geom=junk, context='VERTS')
    hf = [g for g in hull["geom"] if isinstance(g, bmesh.types.BMFace)]
    for f in hf:
        f.material_index = 3
    bmesh.ops.delete(bm, geom=sole_f, context='FACES')
    print("    outsole", s_, "hull faces", len(hf))
loose = [v for v in bm.verts if not v.link_faces]
bmesh.ops.delete(bm, geom=loose, context='VERTS')
bm.to_mesh(me); bm.free()
print("    right shoe replaced: removed", len(r_faces), "faces, mirrored", len(new_faces))

mod = o.modifiers.new("Armature", 'ARMATURE'); mod.object = arm

# feet on the floor
mz = min(v.co.z for v in me.vertices)
print("    min z after rest:", round(mz, 4))

# soft face shading like the original: the sculpt's eye sockets and nose read as dark holes under a
# top light at game density, so the front of the face gets smoothed custom normals (shape untouched)
from mathutils import kdtree
hi_ = o.vertex_groups["Head"].index
headv = [v for v in me.vertices if any(g.group == hi_ and g.weight > 0.6 for g in v.groups)]
cyh = sorted(v.co.y for v in headv)[len(headv) // 2]
kd = kdtree.KDTree(len(headv))
for i, v in enumerate(headv):
    kd.insert(v.co, i)
kd.balance()
R = 0.03 * S
new_n = {}
for v in headv:
    if v.co.y > cyh or v.normal.y > -0.15 or abs(v.co.x) > 0.08 * S:
        continue
    acc = Vector()
    for co, j, d in kd.find_range(v.co, R):
        w = 1 - d / R
        n_ = headv[j].normal
        if n_.y < 0.2:
            acc += n_ * w
    if acc.length > 1e-6:
        sm = acc.normalized()
        # ease out toward the edge of the face so there is no shading step
        edge = min(1.0, max(0.0, (0.08 * S - abs(v.co.x)) / (0.025 * S))) * min(1.0, (-v.normal.y - 0.15) / 0.25)
        new_n[v.index] = (v.normal.lerp(sm, edge)).normalized()
print("    smoothed face normals:", len(new_n))
me.use_auto_smooth = True; me.auto_smooth_angle = math.pi
me.calc_normals_split()
ln = []
for l in me.loops:
    ln.append(new_n.get(l.vertex_index, me.vertices[l.vertex_index].normal))
me.normals_split_custom_set(ln)

# ---------------------------------------------------------------- 5. animation
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')
pb = arm.pose.bones
for b in pb:
    b.rotation_mode = 'XYZ'

def rot(name, rx=0.0, ry=0.0, rz=0.0):
    """rotation in armature (world) axes, relative to the parent's posed frame"""
    b = arm.data.bones[name]
    mr = b.matrix_local.to_3x3()
    mw = Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rx, 3, 'X')
    pb[name].rotation_euler = (mr.inverted() @ mw @ mr).to_euler('XYZ')

def loc(name, x=0.0, y=0.0, z=0.0):
    b = arm.data.bones[name]
    pb[name].location = b.matrix_local.to_3x3().inverted() @ Vector((x, y, z))

def flick(u, k=1.0):
    """candle flame: never twice the same in a loop, but loops cleanly"""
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
    """the ghost's still stance: a slow sway that is a little too slow, head raised a little (the sculpt looks down at the cup)"""
    s = math.sin(u * TAU)
    loc("Pelvis", 0.008 * s * sway, 0, -0.004 + 0.003 * math.sin(u * TAU * 2))
    rot("Pelvis", 0, 0, 0.02 * s * sway)
    rot("Spine", 0.03, 0, -0.01 * s)
    rot("Chest", 0.02 + 0.012 * math.sin(u * TAU * 2), 0, -0.012 * s)
    rot("Neck", -0.04, 0, 0)
    rot("Head", -0.04 + 0.02 * math.sin(u * TAU + 1), 0.05 * s, 0)
    rot("HairBack", -0.03 * s, 0.02 * s, 0)
    for side, sg in (("L", 1), ("R", -1)):
        rot(f"Thigh_{side}", 0, -0.02 * s * sg, 0)
        rot(f"Shin_{side}", 0.02, 0, 0)
        rot(f"Foot_{side}", -0.02, 0, 0)

def pose_idle(u):
    stand(u); flick(u)

def pose_walk(u):
    """slow, heavy ghost walk; the candle held steady, the head never lifts"""
    ph = u * TAU
    s, c = math.sin(ph), math.cos(ph)
    A = 0.34
    loc("Pelvis", 0.014 * s, 0, -0.012 + 0.010 * math.cos(2 * ph))
    rot("Pelvis", 0, 0.03 * s, 0.05 * s)
    rot("Spine", 0.05, -0.02 * s, -0.04 * s)
    rot("Chest", 0.03, -0.015 * s, -0.03 * s)
    rot("Neck", -0.02, 0, 0.02 * s)
    rot("Head", -0.04, 0, 0.03 * s)
    rot("HairBack", 0.04 + 0.04 * math.cos(2 * ph), 0.03 * s, 0)
    for side, sg in (("L", 1), ("R", -1)):
        ls = sg * s; lc = sg * c
        th = -A * ls                                    # negative = forward
        swing = max(0.0, lc)                            # this leg is swinging through
        knee = 0.06 + 0.62 * swing ** 1.4 + 0.08 * max(0.0, ls)
        rot(f"Thigh_{side}", th - 0.10 * swing, 0, 0)
        rot(f"Shin_{side}", knee, 0, 0)
        # foot: flat in stance, rolls off the toe behind, lifts the toe in swing
        roll = 0.35 * max(0.0, -lc) * max(0.0, -ls)
        rot(f"Foot_{side}", -(th - 0.10 * swing + knee) * 0.85 + roll - 0.12 * swing, 0, 0)
    flick(u, 1.6)

def pose_lookback(u):
    """stops, turns the head and shoulders back over the right shoulder: follow me"""
    e = math.sin(min(1.0, u / 0.35) * math.pi / 2) if u < 0.75 else math.cos((u - 0.75) / 0.25 * math.pi / 2)
    stand(u, 0.4)
    rot("Pelvis", 0, 0, -0.05 * e)
    rot("Spine", 0.03, 0, -0.04 * e)
    rot("Chest", 0.02, 0, -0.07 * e)
    rot("Neck", 0.06 * (1 - e) - 0.12, 0, -0.26 * e)
    rot("Head", 0.04 * (1 - e) - 0.02 * e - 0.12, 0.06 * e, -0.34 * e)
    flick(u)

def pose_turn(u):
    """the scare: still, then the head snaps up and tilts, holds, settles"""
    stand(u, 0.2)
    if u < 0.3:
        e = 0.0
    elif u < 0.36:
        e = (u - 0.3) / 0.06
    elif u < 0.8:
        e = 1.0 + 0.04 * math.sin((u - 0.36) * 60)
    else:
        e = 1.0 - (u - 0.8) / 0.2
    rot("Neck", -0.04 - 0.16 * e, 0, 0)
    rot("Head", -0.04 - 0.30 * e, 0.32 * e, 0)
    flick(u, 1 + e)

def pose_point(u):
    """no free hand (both hold the candle): she looks hard to her left, leans that way, and nods"""
    e = math.sin(min(1.0, u / 0.3) * math.pi / 2) if u < 0.8 else math.cos((u - 0.8) / 0.2 * math.pi / 2)
    nod = math.sin(max(0.0, u - 0.4) / 0.3 * math.pi) if 0.4 < u < 0.7 else 0.0
    stand(u, 0.3)
    loc("Pelvis", 0.012 * e, 0, -0.004)
    rot("Pelvis", 0, 0, 0.05 * e)
    rot("Spine", 0.03, 0, 0.03 * e)
    rot("Chest", 0.04 + 0.03 * nod, 0, 0.06 * e)
    rot("Neck", -0.08 + 0.10 * nod, 0, 0.22 * e)
    rot("Head", -0.10 + 0.16 * nod, -0.05 * e, 0.30 * e)
    flick(u)

scn.render.fps = 30
action("Idle", 150, pose_idle, 2)
action("Walk", 48, pose_walk, 1)
action("LookBack", 90, pose_lookback, 2)
action("Turn", 75, pose_turn, 1)
action("Point", 75, pose_point, 2)
reset()
bpy.ops.object.mode_set(mode='OBJECT')


if os.environ.get("SEKAR_DEBUG"):
    # shoe / leg close-ups (rest + walk) for checking, then stop
    scn.render.engine = 'BLENDER_WORKBENCH'; scn.display.shading.color_type = 'TEXTURE'
    scn.render.resolution_x = 800; scn.render.resolution_y = 600
    cam = bpy.data.objects.new("dcam", bpy.data.cameras.new("dcam")); scn.collection.objects.link(cam); scn.camera = cam
    cam.data.type = 'ORTHO'; cam.data.ortho_scale = float(os.environ.get("DBG_SCALE", "0.55"))
    cz = float(os.environ.get("DBG_Z", "0.15"))
    for clip, fr in (("REST", 1), ("Walk", 13), ("Walk", 37)):
        for tr in arm.animation_data.nla_tracks:
            tr.mute = tr.name != clip
        scn.frame_set(fr)
        for nm, d in (("back", (0.2, 1, 0.3)), ("front", (0.3, -1, 0.25)), ("rside", (-1, 0.1, 0.1))):
            c = Vector((0, 0, cz)); cam.location = c + Vector(d).normalized() * 2
            cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
            scn.render.filepath = f"/private/tmp/claude-501/s/533638718094/scratchpad/chill/dbg_{clip}{fr}_{nm}.png"
            bpy.ops.render.render(write_still=True)
    sys.exit(0)

# ---------------------------------------------------------------- 6. export
bpy.ops.object.select_all(action='DESELECT')
arm.select_set(True); o.select_set(True)
bpy.context.view_layer.objects.active = arm
bpy.ops.export_scene.gltf(
    filepath=OUT, export_format='GLB', export_yup=True, use_selection=True,
    export_normals=True, export_skins=True, export_animations=True, export_nla_strips=True,
    export_bake_animation=True, export_image_format='JPEG', export_jpeg_quality=86,
    export_colors=False, export_tangents=False, export_texcoords=True,
)
print("    exported", OUT, round(os.path.getsize(OUT) / 1048576, 2), "MB")

# ---------------------------------------------------------------- 7. previews
if not NO_RENDER:
    scn.render.engine = 'BLENDER_EEVEE'
    scn.eevee.taa_render_samples = 32
    scn.render.resolution_x = 720; scn.render.resolution_y = 1080
    scn.render.film_transparent = False
    world = bpy.data.worlds.new("w"); scn.world = world; world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.012, 0.013, 0.016, 1)
    def light(n, t, loc_, e, col=(1, 1, 1), size=1.0):
        L = bpy.data.lights.new(n, t); L.energy = e; L.color = col
        if t == 'AREA':
            L.size = size
        ob = bpy.data.objects.new(n, L); ob.location = loc_; scn.collection.objects.link(ob)
        ob.rotation_euler = (Vector((0, 0, 1.0)) - Vector(loc_)).to_track_quat('-Z', 'Y').to_euler()
        return ob
    light("key", 'AREA', (1.4, -2.2, 2.4), 170, (0.85, 0.9, 1.0), 1.5)
    light("rim", 'AREA', (-1.6, 1.8, 2.0), 180, (0.55, 0.65, 1.0), 1.0)
    light("candle", 'POINT', (0.0, -0.3, 1.25), 6, (1.0, 0.6, 0.25))
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); scn.collection.objects.link(cam); scn.camera = cam
    cam.data.lens = 55
    shots = [("sekar_idle_front", "Idle", 40, (0.0, -3.6, 1.05)), ("sekar_idle_34", "Idle", 80, (2.2, -2.8, 1.2)),
             ("sekar_walk_side", "Walk", 12, (3.6, 0.0, 1.0)), ("sekar_walk_34", "Walk", 36, (2.4, -2.6, 1.1)),
             ("sekar_lookback", "LookBack", 45, (-1.6, -3.2, 1.2)), ("sekar_turn", "Turn", 45, (0.0, -2.2, 1.45)),
             ("sekar_back", "Idle", 10, (0.4, 3.4, 1.1)), ("sekar_point", "Point", 40, (0.6, -3.0, 1.2)),
             ("sekar_walk_front", "Walk", 20, (0.3, -3.4, 1.0)), ("sekar_portrait", "Idle", 40, (0.25, -1.25, 1.36))]
    for name, clip, frame, cp in shots:
        for tr in arm.animation_data.nla_tracks:
            tr.mute = tr.name != clip
        scn.frame_set(frame + 1)
        cam.location = cp
        tgt = Vector((0, 0, 1.3)) if clip == "Turn" else Vector((0, -0.05, 1.33)) if name == "sekar_portrait" else Vector((0, 0, 0.95))
        cam.rotation_euler = (tgt - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scn.render.filepath = os.path.join(PREV, name + ".png")
        bpy.ops.render.render(write_still=True)
print("done")
