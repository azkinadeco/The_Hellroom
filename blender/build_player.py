"""Build rigged & animated player_girl.glb from Freya.blend for The Hellroom.
Uses Freya's native Unity_Rig (pro weight-painted deform skeleton) with 7 clean
animations (Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock), optimized textures
with intact alpha cutouts for Hair/Eyebrows/Eyelashes/Stockings, and exports to
assets/models/player_girl.glb facing Three.js -Z.
"""
import bpy, math, os, sys
from mathutils import Vector, Matrix

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
SRC_BLEND = os.path.join(ROOT, "Freya.blend")
OUT_GLB = os.path.join(ROOT, "assets", "models", "player_girl.glb")
PREVIEW_DIR = os.path.join(ROOT, "blender", "previews")
os.makedirs(os.path.dirname(OUT_GLB), exist_ok=True)
os.makedirs(PREVIEW_DIR, exist_ok=True)
NO_RENDER = "--no-render" in sys.argv

print("[1/5] Opening Freya.blend...")
bpy.ops.wm.open_mainfile(filepath=SRC_BLEND)

arm = bpy.data.objects.get("Unity_Rig")
assert arm and arm.type == 'ARMATURE', "Unity_Rig not found in Freya.blend!"

# Collect only Freya's character meshes parented to Unity_Rig
keep_meshes = [o for o in bpy.data.objects if o.type == 'MESH' and o.parent == arm and not o.hide_viewport]
print(f"    Found {len(keep_meshes)} character meshes on Unity_Rig.")

# Ensure arm and all keep_meshes are linked into the active scene collection & visible
sc_col = bpy.context.scene.collection
for o in [arm] + keep_meshes:
    if o.name not in sc_col.objects:
        sc_col.objects.link(o)
    o.hide_set(False)
    o.hide_viewport = False
    o.hide_render = False
for lc in bpy.context.view_layer.layer_collection.children:
    lc.exclude = False

# Delete unused armatures/objects (rig, metarig, cameras, lights, etc.) so export is ultra clean
keep_set = set(keep_meshes) | {arm}
for o in list(bpy.data.objects):
    if o not in keep_set:
        bpy.data.objects.remove(o, do_unlink=True)

# Fix modifiers on every mesh: ensure Armature points to Unity_Rig, drop Subsurf for 60fps
for m in keep_meshes:
    for mod in list(m.modifiers):
        if mod.type == 'ARMATURE':
            mod.object = arm
        elif mod.type == 'SUBSURF':
            m.modifiers.remove(mod)

# Clear any existing animation data/actions and leftover Rigify constraints on Unity_Rig
if arm.animation_data:
    arm.animation_data_clear()
for pbone in arm.pose.bones:
    for c in list(pbone.constraints):
        pbone.constraints.remove(c)
for act in list(bpy.data.actions):
    bpy.data.actions.remove(act, do_unlink=True)

print("[2/5] Optimizing materials & downscaling packed textures (preserving alpha)...")
# Remove Glass material faces on Eyes so cornea doesn't look milky under Lambert lighting
eyes_obj = bpy.data.objects.get("Eyes")
if eyes_obj and "Glass" in [m.name for m in eyes_obj.data.materials if m]:
    glass_idx = [i for i, m in enumerate(eyes_obj.data.materials) if m and m.name == "Glass"][0]
    bpy.context.view_layer.objects.active = eyes_obj
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.select_all(action='DESELECT')
    bpy.ops.object.mode_set(mode='OBJECT')
    for p in eyes_obj.data.polygons:
        if p.material_index == glass_idx:
            p.select = True
    bpy.ops.object.mode_set(mode='EDIT')
    bpy.ops.mesh.delete(type='FACE')
    bpy.ops.object.mode_set(mode='OBJECT')
    eyes_obj.data.materials.pop(index=glass_idx)

# Clean materials: remove normal/roughness heavy maps (not needed for Hellroom's Lambert bake shader),
# set crisp CLIP alpha on Hair/Cap/Eyebrows/Eyelashes so there are zero transparency sorting artifacts.
CLIP_MATS = {"Hair", "Cap", "Eyebrows", "Eyelashes"}
BLEND_MATS = {"Stockings"}

used_images = set()
for m in keep_meshes:
    for mat in m.data.materials:
        if not mat or not mat.use_nodes or not mat.node_tree:
            continue
        nt = mat.node_tree
        bsdf = next((n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'), None)
        if not bsdf:
            continue
        # Rebuild a clean Principled BSDF so no Blender 4.0 Subsurface/Transmission artifacts survive
        bc_img = None
        al_img = None
        if "Base Color" in bsdf.inputs and bsdf.inputs["Base Color"].is_linked:
            n = bsdf.inputs["Base Color"].links[0].from_node
            if n.type == 'TEX_IMAGE' and n.image:
                bc_img = n.image
        if "Alpha" in bsdf.inputs and bsdf.inputs["Alpha"].is_linked:
            n = bsdf.inputs["Alpha"].links[0].from_node
            if n.type == 'TEX_IMAGE' and n.image:
                al_img = n.image
        bc_val = tuple(bsdf.inputs["Base Color"].default_value)

        nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        new_bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        new_bsdf.inputs["Metallic"].default_value = 0.0
        new_bsdf.inputs["Roughness"].default_value = 0.72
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
            if al_img == bc_img:
                nt.links.new(tex.outputs["Alpha"], new_bsdf.inputs["Alpha"])
        else:
            new_bsdf.inputs["Base Color"].default_value = bc_val

        if al_img and al_img != bc_img:
            used_images.add(al_img)
            atex = nt.nodes.new("ShaderNodeTexImage")
            atex.image = al_img
            nt.links.new(atex.outputs["Color"], new_bsdf.inputs["Alpha"])

        if mat.name in CLIP_MATS:
            mat.blend_method = 'CLIP'
            mat.alpha_threshold = 0.42
            mat.use_backface_culling = False
        elif mat.name in BLEND_MATS:
            mat.blend_method = 'BLEND'
            mat.use_backface_culling = False
        else:
            mat.blend_method = 'OPAQUE'
            mat.use_backface_culling = True

# Downscale used images cleanly to keep GLB fast on mobile & desktop
for img in used_images:
    w, h = img.size[0], img.size[1]
    if w == 0 or h == 0:
        continue
    low_res = any(k in img.name.lower() for k in ("eye", "mouth", "under", "cap", "brow", "lash", "stocking"))
    cap = 512 if low_res else 1024
    if max(w, h) > cap:
        scale = cap / max(w, h)
        img.scale(max(1, int(w * scale)), max(1, int(h * scale)))
        img.pack()

# Remove unused images to keep file clean
for img in list(bpy.data.images):
    if img not in used_images and img.users == 0:
        bpy.data.images.remove(img)

print("[3/5] Baking Idle, Walk, Run, Crouch, CrouchWalk, Hide, Knock on Unity_Rig...")
bpy.context.view_layer.objects.active = arm
bpy.ops.object.mode_set(mode='POSE')

ANIM_BONES = [
    "DEF-spine", "DEF-spine.001", "DEF-spine.002", "DEF-spine.003",
    "DEF-spine.004", "DEF-spine.005", "DEF-spine.006",
    "DEF-shoulder.L", "DEF-upper_arm.L", "DEF-forearm.L", "DEF-hand.L",
    "DEF-shoulder.R", "DEF-upper_arm.R", "DEF-forearm.R", "DEF-hand.R",
    "DEF-thigh.L", "DEF-shin.L", "DEF-foot.L",
    "DEF-thigh.R", "DEF-shin.R", "DEF-foot.R",
]

pb = arm.pose.bones
for bn in ANIM_BONES:
    pb[bn].rotation_mode = 'XYZ'

# World-space delta rotation/location helpers in Freya's rest space:
# Freya faces -Y, +X is her Left, +Z is Up.
# Right-hand rule around +X: +Y -> +Z -> -Y -> -Z -> +Y.
# - Torso (+Z):  (+rx) leans FORWARD (-Y); (-rx) leans BACKWARD (+Y).
# - Legs (-Z):   (-rx) swings leg FORWARD (-Y); (+rx) swings leg / bends knee BACKWARD (+Y).
# - Arms (A-pose ~53° down): (+ry) drops Left arm further DOWN toward -Z; (-ry) drops Right arm DOWN;
#                then (-rx) swings hanging arm FORWARD (-Y); (+rx) swings BACKWARD (+Y).
# - Forearms:    (-rz) bends Left forearm FORWARD (-Y); (+rz) bends Right forearm FORWARD (-Y).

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
    bn = f"DEF-upper_arm.{side}"
    b = arm.data.bones[bn]
    m_rest = b.matrix_local.to_3x3()
    ry = drop if side == "L" else -drop
    # Drop toward -Z first, then swing forward (-swing around +X moves -Z toward -Y)
    m_world = Matrix.Rotation(-swing, 3, 'X') @ Matrix.Rotation(ry, 3, 'Y')
    m_local = m_rest.inverted() @ m_world @ m_rest
    pb[bn].rotation_euler = m_local.to_euler('XYZ')

def arms_relaxed(swing_L=0.0, swing_R=0.0, elbow_L=0.18, elbow_R=0.18, drop=0.48):
    set_world_rot("DEF-shoulder.L", 0.0,  0.06, 0.0)
    set_world_rot("DEF-shoulder.R", 0.0, -0.06, 0.0)
    set_arm_rot("L", drop, swing_L)
    set_arm_rot("R", drop, swing_R)
    set_world_rot("DEF-forearm.L", 0.0, 0.0, -elbow_L)
    set_world_rot("DEF-forearm.R", 0.0, 0.0,  elbow_R)

def reset_pose():
    for bn in ANIM_BONES:
        pb[bn].location = (0.0, 0.0, 0.0)
        pb[bn].rotation_euler = (0.0, 0.0, 0.0)

def key_pose(frame):
    for bn in ANIM_BONES:
        if bn == "DEF-spine":
            pb[bn].keyframe_insert(data_path="location", frame=frame)
        pb[bn].keyframe_insert(data_path="rotation_euler", frame=frame)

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
    set_world_loc("DEF-spine", 0.0, 0.0, s * 0.008)
    set_world_rot("DEF-spine.002", -s * 0.02, 0.0, 0.0)
    set_world_rot("DEF-spine.006",  s * 0.015, 0.0, math.sin(t * 0.5) * 0.04)
    arms_relaxed(swing_L=0.04 + s * 0.025, swing_R=0.04 - s * 0.025, elbow_L=0.18, elbow_R=0.18, drop=0.48 + s * 0.015)

def pose_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(s) * 0.028
    set_world_loc("DEF-spine", 0.0, 0.0, bob - 0.014)
    set_world_rot("DEF-spine",     0.05, s * 0.03, -s * 0.06)
    set_world_rot("DEF-spine.001", 0.02, 0.0, s * 0.05)
    set_world_rot("DEF-spine.002", 0.02, 0.0, s * 0.05)
    set_world_rot("DEF-spine.006",-0.05, 0.0, -s * 0.05)
    # Legs (-rx = forward, +rx = backward/knee bend)
    set_world_rot("DEF-thigh.L", -s * 0.42, 0.0, 0.0)
    set_world_rot("DEF-thigh.R",  s * 0.42, 0.0, 0.0)
    set_world_rot("DEF-shin.L",   max(0.0, -c) * 0.50 + 0.05, 0.0, 0.0)
    set_world_rot("DEF-shin.R",   max(0.0,  c) * 0.50 + 0.05, 0.0, 0.0)
    set_world_rot("DEF-foot.L",  -c * 0.14, 0.0, 0.0)
    set_world_rot("DEF-foot.R",   c * 0.14, 0.0, 0.0)
    arms_relaxed(swing_L=-s * 0.38 + 0.06, swing_R=s * 0.38 + 0.06, elbow_L=0.28 + max(0.0, -s) * 0.22, elbow_R=0.28 + max(0.0, s) * 0.22, drop=0.46)

def pose_run(t):
    s = math.sin(t)
    c = math.cos(t)
    bob = abs(s) * 0.058
    set_world_loc("DEF-spine", 0.0, 0.0, bob - 0.04)
    set_world_rot("DEF-spine",     0.18, s * 0.045, -s * 0.09)
    set_world_rot("DEF-spine.001", 0.08, 0.0, s * 0.09)
    set_world_rot("DEF-spine.002", 0.08, 0.0, s * 0.08)
    set_world_rot("DEF-spine.006",-0.22, 0.0, -s * 0.09)
    set_world_rot("DEF-thigh.L", -s * 0.70 - 0.12, 0.0, 0.0)
    set_world_rot("DEF-thigh.R",  s * 0.70 - 0.12, 0.0, 0.0)
    set_world_rot("DEF-shin.L",   max(0.0, -c) * 0.92 + 0.15, 0.0, 0.0)
    set_world_rot("DEF-shin.R",   max(0.0,  c) * 0.92 + 0.15, 0.0, 0.0)
    set_world_rot("DEF-foot.L",  -c * 0.22, 0.0, 0.0)
    set_world_rot("DEF-foot.R",   c * 0.22, 0.0, 0.0)
    arms_relaxed(swing_L=-s * 0.68 + 0.15, swing_R=s * 0.68 + 0.15, elbow_L=1.12, elbow_R=1.12, drop=0.38)

def pose_crouch(t):
    s = math.sin(t)
    set_world_loc("DEF-spine", 0.0, 0.0, -0.32 + s * 0.008)
    set_world_rot("DEF-spine",     0.25, 0.0, 0.0)
    set_world_rot("DEF-spine.001", 0.10, 0.0, 0.0)
    set_world_rot("DEF-spine.002", 0.08 - s * 0.02, 0.0, 0.0)
    set_world_rot("DEF-spine.006",-0.32, 0.0, 0.0)
    set_world_rot("DEF-thigh.L", -0.82, 0.0, 0.0)
    set_world_rot("DEF-thigh.R", -0.76, 0.0, 0.0)
    set_world_rot("DEF-shin.L",   1.18, 0.0, 0.0)
    set_world_rot("DEF-shin.R",   1.12, 0.0, 0.0)
    set_world_rot("DEF-foot.L",  -0.34, 0.0, 0.0)
    set_world_rot("DEF-foot.R",  -0.32, 0.0, 0.0)
    arms_relaxed(swing_L=0.32, swing_R=0.32, elbow_L=0.72, elbow_R=0.72, drop=0.38)

def pose_crouch_walk(t):
    s = math.sin(t)
    c = math.cos(t)
    set_world_loc("DEF-spine", 0.0, 0.0, -0.30 + abs(s) * 0.024)
    set_world_rot("DEF-spine",     0.26, s * 0.035, -s * 0.05)
    set_world_rot("DEF-spine.001", 0.10, 0.0, s * 0.05)
    set_world_rot("DEF-spine.002", 0.08, 0.0, s * 0.04)
    set_world_rot("DEF-spine.006",-0.34, 0.0, -s * 0.04)
    set_world_rot("DEF-thigh.L", -0.78 - s * 0.32, 0.0, 0.0)
    set_world_rot("DEF-thigh.R", -0.78 + s * 0.32, 0.0, 0.0)
    set_world_rot("DEF-shin.L",   1.12 + max(0.0, -c) * 0.32, 0.0, 0.0)
    set_world_rot("DEF-shin.R",   1.12 + max(0.0,  c) * 0.32, 0.0, 0.0)
    set_world_rot("DEF-foot.L",  -0.30 - c * 0.14, 0.0, 0.0)
    set_world_rot("DEF-foot.R",  -0.30 + c * 0.14, 0.0, 0.0)
    arms_relaxed(swing_L=0.32 - s * 0.24, swing_R=0.32 + s * 0.24, elbow_L=0.78, elbow_R=0.78, drop=0.38)

def pose_hide(t):
    s = math.sin(t)
    shiver = math.sin(t * 3.0) * 0.015
    set_world_loc("DEF-spine", 0.0, 0.0, -0.42 + s * 0.006)
    set_world_rot("DEF-spine",     0.32, 0.0, 0.0)
    set_world_rot("DEF-spine.001", 0.14, shiver, 0.0)
    set_world_rot("DEF-spine.002", 0.14 - s * 0.02, -shiver, 0.0)
    set_world_rot("DEF-spine.006",-0.18, 0.0, math.sin(t * 0.5) * 0.07)
    set_world_rot("DEF-thigh.L", -1.04, 0.0, 0.0)
    set_world_rot("DEF-thigh.R", -1.04, 0.0, 0.0)
    set_world_rot("DEF-shin.L",   1.50, 0.0, 0.0)
    set_world_rot("DEF-shin.R",   1.50, 0.0, 0.0)
    set_world_rot("DEF-foot.L",  -0.44, 0.0, 0.0)
    set_world_rot("DEF-foot.R",  -0.44, 0.0, 0.0)
    arms_relaxed(swing_L=0.68, swing_R=0.68, elbow_L=1.35, elbow_R=1.35, drop=0.32)

def pose_knock(u):
    k = min(1.0, u * 1.35)
    ease = 1.0 - (1.0 - k) ** 2
    fall = max(0.0, (u - 0.15) / 0.85)
    fall_e = 1.0 - (1.0 - fall) ** 3
    # Knocked backward (+Y) and down (-Z)
    set_world_loc("DEF-spine", 0.0, 0.42 * fall_e, -0.74 * fall_e)
    set_world_rot("DEF-spine",     -(1.38 * fall_e + 0.18 * ease), 0.10 * ease, 0.14 * fall_e)
    set_world_rot("DEF-spine.001", -0.15 * ease, 0.0, 0.0)
    set_world_rot("DEF-spine.002", -0.15 * ease, 0.0, 0.0)
    set_world_rot("DEF-spine.006", -0.22 * ease, -0.15 * fall_e, 0.12 * fall_e)
    set_world_rot("DEF-thigh.L", -0.35 * fall_e, 0.0,  0.12 * fall_e)
    set_world_rot("DEF-thigh.R", -0.18 * fall_e, 0.0, -0.14 * fall_e)
    set_world_rot("DEF-shin.L",   0.42 * fall_e, 0.0, 0.0)
    set_world_rot("DEF-shin.R",   0.22 * fall_e, 0.0, 0.0)
    arms_relaxed(swing_L=0.40 * (1.0 - fall_e) - 0.20 * fall_e, swing_R=0.30 * (1.0 - fall_e) - 0.30 * fall_e, elbow_L=0.40, elbow_R=0.32, drop=-0.10 + 0.35 * fall_e)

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

# Rotate Unity_Rig 180° around Z so Freya faces +Y in Blender (-Z in Three.js)
arm.rotation_euler = (0.0, 0.0, math.pi)
bpy.context.view_layer.update()

print(f"[4/5] Exporting Freya to {OUT_GLB}...")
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
    print("[5/5] Rendering verification previews...")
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

    # Note: arm is rotated 180° around Z, so Freya now faces +Y!
    reset_pose(); pose_idle(0.0); bpy.context.view_layer.update()
    cam.location = Vector((0.0, 2.5, 0.98))
    look_at(cam, Vector((0.0, 0.0, 0.88)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "freya_idle_front.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_run(math.pi * 0.5); bpy.context.view_layer.update()
    cam.location = Vector((1.9, 1.5, 0.98))
    look_at(cam, Vector((0.0, 0.0, 0.88)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "freya_run_pose.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_hide(0.0); bpy.context.view_layer.update()
    cam.location = Vector((1.7, 1.4, 0.78))
    look_at(cam, Vector((0.0, 0.0, 0.52)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "freya_hide_pose.png")
    bpy.ops.render.render(write_still=True)

    reset_pose(); pose_knock(1.0); bpy.context.view_layer.update()
    cam.location = Vector((2.2, 1.3, 1.1))
    look_at(cam, Vector((0.0, -0.35, 0.30)))
    scene.render.filepath = os.path.join(PREVIEW_DIR, "freya_knock_pose.png")
    bpy.ops.render.render(write_still=True)

    print("Previews saved to", PREVIEW_DIR)
