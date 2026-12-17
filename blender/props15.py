"""v2.14 finale cast: Dimas (the boy every tape belongs to) and his handycam.

boy_seated  - sits at a student_desk (same origin as the desk: put both at one
              spot), head down on his folded arms. Faces -Y (three.js +Z).
boy_stand   - standing, one hand held out towards the viewer.
item_handycam - 1996 shoulder-less handycam, lens towards -Y, red REC lamp
              node `Rec` (emissive) so the game can blink it.
Origin: floor centre. One mesh per asset (Rec is a child).
"""
from mathutils import Vector
import hr_lib as L
from hr_lib import MB, mat


def _mats():
    return dict(
        shirt=mat("BoyShirt", "#cfcabd", rough=0.8),
        pants=mat("BoyPants", "#4b4c52", rough=0.85),
        skin=mat("BoySkin", "#b39682", rough=0.6),
        hair=mat("BoyHair", "#141110", rough=0.7),
        shoe=mat("BoyShoe", "#141414", rough=0.4),
        belt=mat("BoyBelt", "#1c1a18", rough=0.5),
    )


def _boy(name, P, head_rot=(0, 0, 0), view=(0.9, -1.8, 0.2), target_z=0.8):
    """P: joint positions in Blender coords (faces -Y)."""
    m = _mats()
    mb = MB()
    V = {k: Vector(v) for k, v in P.items()}
    # trousers: pelvis + thighs + shins
    mb.sphere((0.15, 0.1, 0.1), V["hips"], m["pants"], segs=10, rings=6)
    mb.limb(V["hips"] + Vector((0, 0, 0.06)), V["hips"] + Vector((0, 0, 0.1)), 0.145, 0.14, m["belt"], segs=10, caps=False)
    # shirt torso
    mb.limb(V["hips"] + Vector((0, 0, 0.08)), V["chest"], 0.14, 0.165, m["shirt"], segs=10)
    mb.sphere((0.18, 0.11, 0.12), V["chest"], m["shirt"], segs=10, rings=6)
    # collar + neck
    mb.limb(V["chest"], V["neck"], 0.055, 0.045, m["skin"], segs=8, caps=False)
    mb.sphere((0.07, 0.06, 0.03), V["neck"] + (V["chest"] - V["neck"]) * 0.35, m["shirt"], segs=8, rings=4)
    # head + hair cap (slightly larger, pushed back and up)
    mb.sphere((0.08, 0.095, 0.11), V["head"], m["skin"], rot=head_rot, segs=12, rings=8)
    up = (V["head"] - V["neck"]).normalized()
    mb.sphere((0.087, 0.1, 0.09), V["head"] + up * 0.035, m["hair"], rot=head_rot, segs=12, rings=8)
    for s in "LR":
        mb.sphere((0.06,) * 3, V["sh" + s], m["shirt"], segs=8, rings=5)
        # short sleeve to just above the elbow, then bare forearm
        mid = V["sh" + s].lerp(V["el" + s], 0.7)
        mb.limb(V["sh" + s], mid, 0.055, 0.05, m["shirt"], segs=8)
        mb.limb(mid, V["el" + s], 0.038, 0.035, m["skin"], segs=8, caps=False)
        mb.limb(V["el" + s], V["ha" + s], 0.034, 0.028, m["skin"], segs=8)
        d = (V["ha" + s] - V["el" + s]).normalized()
        mb.sphere((0.033, 0.02, 0.055), V["ha" + s] + d * 0.045, m["skin"], segs=8, rings=4)
        mb.limb(V["hp" + s], V["kn" + s], 0.072, 0.056, m["pants"], segs=8)
        mb.limb(V["kn" + s], V["ft" + s], 0.054, 0.042, m["pants"], segs=8)
        fwd = V.get("fd" + s, Vector((0, -1, 0)))
        mb.box((0.085, 0.21, 0.06), V["ft" + s] + fwd * 0.06 + Vector((0, 0, -0.025)), m["shoe"], bevel=0.02, segs=1)
    mb.obj(name)
    return L.finish(name, budget=4000, view=view, target_z=target_z)


def _sym(d):
    out = dict(d)
    for k, v in d.items():
        if k.endswith("L"):
            out[k[:-1] + "R"] = (-v[0], v[1], v[2])
    return out


def boy_seated():
    """Head down on folded arms at the desk in front of the chair (desk origin)."""
    P = _sym({"hips": (0, 0.30, 0.52), "chest": (0, 0.12, 0.82), "neck": (0, 0.0, 0.9), "head": (0, -0.1, 0.9),
              "shL": (0.18, 0.06, 0.86), "elL": (0.24, -0.26, 0.78), "haL": (0.04, -0.34, 0.79),
              "hpL": (0.1, 0.26, 0.5), "knL": (0.11, -0.12, 0.5), "ftL": (0.11, -0.14, 0.07)})
    return _boy("boy_seated", P, head_rot=(70, 0, 8), view=(1.2, -1.4, 0.5), target_z=0.6)


def boy_stand():
    """Standing, the right hand held out a little towards the viewer."""
    P = _sym({"hips": (0, 0, 0.9), "chest": (0, -0.01, 1.24), "neck": (0, -0.02, 1.42), "head": (0, -0.03, 1.55),
              "shL": (0.18, 0, 1.34), "elL": (0.22, 0.02, 1.08), "haL": (0.23, 0, 0.83),
              "hpL": (0.09, 0, 0.86), "knL": (0.1, -0.02, 0.47), "ftL": (0.1, 0, 0.07)})
    P["elR"] = (-0.2, -0.2, 1.12)
    P["haR"] = (-0.17, -0.45, 1.06)
    return _boy("boy_stand", P, head_rot=(-6, 0, 0), view=(0.6, -1.9, 0.1), target_z=0.85)


def item_handycam():
    mb = MB()
    body = mat("CamBody", "#232325", rough=0.45)
    trim = mat("CamTrim", "#5c5c60", rough=0.35, metal=0.6)
    glass = mat("CamLens", "#0b0f14", rough=0.08, metal=0.2)
    strap = mat("CamStrap", "#1a1a1a", rough=0.9)
    mb.box((0.085, 0.2, 0.1), (0, 0.0, 0.055), body, bevel=0.012, segs=2)
    mb.cyl(0.038, 0.07, (0, -0.125, 0.06), body, rot=(90, 0, 0), segs=16)
    mb.cyl(0.034, 0.012, (0, -0.164, 0.06), trim, rot=(90, 0, 0), segs=16)
    mb.cyl(0.028, 0.006, (0, -0.171, 0.06), glass, rot=(90, 0, 0), segs=16)
    # viewfinder tube on top, eyepiece at the back
    mb.cyl(0.016, 0.11, (0.0, 0.03, 0.125), body, rot=(90, 0, 0), segs=10)
    mb.cyl(0.021, 0.025, (0.0, 0.09, 0.125), strap, rot=(90, 0, 0), segs=10)
    # hand strap on the right side
    mb.box((0.012, 0.15, 0.035), (0.05, 0.0, 0.06), strap, bevel=0.005)
    # tape door lines + buttons
    mb.box((0.004, 0.09, 0.05), (-0.044, 0.02, 0.06), trim)
    for i in range(3):
        mb.box((0.012, 0.012, 0.006), (0.02 - i * 0.02, 0.07, 0.106), trim)
    o = mb.obj("Handycam")
    rec = MB()
    rec.sphere((0.007,) * 3, (0.025, -0.08, 0.108), mat("CamRec", "#ff2010", emit="#ff2010", strength=6.0), segs=8, rings=5)
    rec.obj("Rec", parent=o)
    return L.finish("item_handycam", budget=1500, view=(0.35, -0.45, 0.25), target_z=0.06)


ASSETS = {
    "boy_seated": boy_seated,
    "boy_stand": boy_stand,
    "item_handycam": item_handycam,
}
