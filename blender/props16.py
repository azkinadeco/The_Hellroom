"""v2.15 Maya: an original character (not from any other game).

Maya Anjani, 17, taken by Proyek Absen and pushed through the Hellroom on
purpose. She escaped half-way through becoming a resident: still a girl in a
torn school uniform and a hospital wristband, but her right arm is a long dark
limb with bone claws, and dark fur has crept over that shoulder.

maya_half - standing, slightly hunched, the claw hanging past her knee.
Origin floor centre, faces -Y (three.js +Z). One mesh.
"""
from mathutils import Vector
import hr_lib as L
from hr_lib import MB, mat


def _sym(d):
    out = dict(d)
    for k, v in d.items():
        if k.endswith("L"):
            out[k[:-1] + "R"] = (-v[0], v[1], v[2])
    return out


def maya_half():
    skin = mat("MayaSkin", "#c2a596", rough=0.6)
    blouse = mat("MayaBlouse", "#cdc8ba", rough=0.85)
    skirt = mat("MayaSkirt", "#3c404c", rough=0.85)
    hair = mat("MayaHair", "#0d0b0b", rough=0.65)
    hide = mat("MayaHide", "#3a2e33", rough=0.5)
    fur = mat("MayaFur", "#1d191b", rough=0.95)
    bone = mat("MayaClaw", "#d6c9ae", rough=0.4)
    band = mat("MayaBand", "#e6e6e2", rough=0.6)
    blood = mat("MayaBlood", "#4f120f", rough=0.5)
    mb = MB()
    V = {k: Vector(v) for k, v in _sym({
        "hips": (0, 0, 0.86), "chest": (0, -0.05, 1.17), "neck": (0, -0.08, 1.35), "head": (0, -0.1, 1.47),
        "shL": (0.16, -0.04, 1.27), "elL": (0.2, -0.02, 1.02), "haL": (0.21, -0.04, 0.79),
        "hpL": (0.08, 0, 0.82), "knL": (0.09, -0.03, 0.46), "ftL": (0.09, 0, 0.05)}).items()}
    # the monster arm (right, -X)
    V["shR"] = Vector((-0.2, -0.03, 1.28))
    V["elR"] = Vector((-0.33, -0.02, 0.97))
    V["haR"] = Vector((-0.37, -0.09, 0.64))
    # legs (bare) + skirt
    for s in "LR":
        mb.limb(V["hp" + s], V["kn" + s], 0.062, 0.048, skin, segs=8)
        mb.limb(V["kn" + s], V["ft" + s], 0.046, 0.034, skin, segs=8)
        mb.sphere((0.04, 0.1, 0.03), V["ft" + s] + Vector((0, -0.05, -0.02)), skin, segs=8, rings=4)
    mb.lathe([(0.0, 0.9), (0.15, 0.9), (0.17, 0.82), (0.22, 0.66), (0.26, 0.55), (0.0, 0.55)], skirt, segs=14, sx=1.0, sy=0.8)
    # blouse torso, hunched forward
    mb.limb(V["hips"] + Vector((0, 0, 0.04)), V["chest"], 0.13, 0.15, blouse, segs=10)
    mb.sphere((0.16, 0.1, 0.11), V["chest"], blouse, segs=10, rings=6)
    mb.sphere((0.07, 0.03, 0.08), V["chest"] + Vector((0.04, -0.1, -0.08)), blood, segs=6, rings=4)   # old stain
    mb.limb(V["chest"], V["neck"], 0.05, 0.04, skin, segs=8, caps=False)
    # head + long hair falling over the face on the monster side
    mb.sphere((0.075, 0.09, 0.105), V["head"], skin, rot=(12, 0, -6), segs=12, rings=8)
    mb.sphere((0.083, 0.095, 0.09), V["head"] + Vector((0, 0.01, 0.035)), hair, segs=12, rings=8)
    mb.box((0.17, 0.05, 0.42), V["head"] + Vector((0, 0.07, -0.2)), hair, bevel=0.02)            # down her back
    mb.box((0.05, 0.03, 0.3), V["head"] + Vector((-0.06, -0.085, -0.14)), hair, rot=(0, 0, -8), bevel=0.012)  # strand over the face
    # left arm: a girl's arm with the hospital wristband
    mb.sphere((0.05,) * 3, V["shL"], blouse, segs=8, rings=5)
    mid = V["shL"].lerp(V["elL"], 0.55)
    mb.limb(V["shL"], mid, 0.048, 0.042, blouse, segs=8)
    mb.limb(mid, V["elL"], 0.034, 0.03, skin, segs=8, caps=False)
    mb.limb(V["elL"], V["haL"], 0.03, 0.025, skin, segs=8)
    mb.cyl(0.031, 0.025, V["haL"] + (V["elL"] - V["haL"]) * 0.12, band, rot=(0, 0, 0), segs=10)
    mb.sphere((0.03, 0.018, 0.05), V["haL"] + Vector((0, 0, -0.04)), skin, segs=8, rings=4)
    # right side: fur over the shoulder, a long dark limb, a hand of bone claws
    for i, off in enumerate([(0, 0, 0.02), (0.05, -0.04, -0.03), (-0.05, 0.03, -0.05), (0.02, 0.05, 0.03), (-0.03, -0.05, -0.08)]):
        mb.sphere((0.08 - i * 0.008,) * 3, V["shR"] + Vector(off), fur, segs=8, rings=5)
    mb.limb(V["shR"], V["elR"], 0.085, 0.075, hide, segs=10, bulge=0.015)
    mb.sphere((0.08, 0.08, 0.08), V["elR"], hide, segs=8, rings=5)
    mb.limb(V["elR"], V["haR"], 0.08, 0.1, hide, segs=10, bulge=0.02)
    mb.sphere((0.11, 0.09, 0.09), V["haR"], hide, segs=10, rings=6)
    for i, (dx, dy) in enumerate([(-0.07, -0.05), (0.0, -0.08), (0.07, -0.05), (-0.09, 0.04)]):
        root = V["haR"] + Vector((dx, dy, -0.04))
        tip = root + Vector((dx * 1.2, dy * 1.5 - 0.03, -0.38 if i < 3 else -0.22))
        mb.limb(root, tip, 0.024, 0.004, bone, segs=6)
    for k in range(4):   # bony ridges along the forearm
        p = V["elR"].lerp(V["haR"], 0.2 + k * 0.2)
        mb.sphere((0.02, 0.02, 0.035), p + Vector((-0.07, 0.03, 0)), bone, segs=6, rings=4)
    mb.obj("maya_half")
    return L.finish("maya_half", budget=4500, view=(0.6, -1.9, 0.1), target_z=0.85)


ASSETS = {"maya_half": maya_half}
