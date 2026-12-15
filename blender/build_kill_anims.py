"""Bake bespoke 60 FPS 3.0s 'Kill' finisher animations directly onto all 10 monster GLB rigs
in assets/models/entity_*.glb, preserving 100% of existing geometry, materials, vertex colors,
and existing animation clips (Idle, Walk, Run, Attack, Pose1..4, etc.).
Also renders 4 Blender verification previews of the Kill poses.
"""
import bpy, math, os, sys, json, struct
from mathutils import Vector, Euler, Quaternion

ROOT = "/Users/apple/Documents/CODING/The Hellroom"
MODELS = os.path.join(ROOT, "assets", "models")
PREVIEW_DIR = os.path.join(ROOT, "blender", "previews")
os.makedirs(PREVIEW_DIR, exist_ok=True)
NO_RENDER = "--no-render" in sys.argv

FPS = 60
DUR = 2.0
N_FRAMES = int(FPS * DUR)  # 120 frames @ 60fps = 2.0s
STEP = 2                   # 30 keyframes/sec -> 61 ultra-fluid samples per 2.0s clip
FRAMES = list(range(0, N_FRAMES, STEP)) + [N_FRAMES]
TIMES = [f / FPS for f in FRAMES]


def read_glb(path):
    with open(path, "rb") as f:
        data = f.read()
    assert data[:4] == b"glTF", f"Not a GLB: {path}"
    jlen = struct.unpack("<I", data[12:16])[0]
    js = json.loads(data[20:20 + jlen].decode("utf-8"))
    rest = data[20 + jlen:]
    return js, rest


def write_glb(path, js, rest):
    jb = json.dumps(js, separators=(",", ":")).encode("utf-8")
    while len(jb) % 4:
        jb += b" "
    total = 12 + 8 + len(jb) + len(rest)
    out = struct.pack("<III", 0x46546C67, 2, total)
    out += struct.pack("<II", len(jb), 0x4E4F534A) + jb + rest
    with open(path, "wb") as f:
        f.write(out)


def euler_xyz_to_gltf_quat(rx_deg, ry_deg, rz_deg, base_q=None):
    """Build glTF Y-up quaternion from degrees (rx=pitch forward +Z, ry=yaw, rz=roll),
    multiplied onto the node's rest quaternion `base_q` [x,y,z,w] if present."""
    e = Euler((math.radians(rx_deg), math.radians(ry_deg), math.radians(rz_deg)), "YXZ")
    dq = e.to_quaternion()  # (w, x, y, z)
    if base_q is not None:
        bq = Quaternion((base_q[3], base_q[0], base_q[1], base_q[2]))
        q = bq @ dq
    else:
        q = dq
    return [q.x, q.y, q.z, q.w]


def inject_kill_anim(glb_path, pose_fn):
    """Append (or replace) the 'Kill' animation clip in a GLB while preserving all existing clips."""
    js, rest = read_glb(glb_path)
    bin_len = struct.unpack("<I", rest[0:4])[0]
    binb = bytearray(rest[8:8 + bin_len])
    tail = rest[8 + bin_len:]

    nodes_by_name = {n.get("name"): (i, n) for i, n in enumerate(js["nodes"]) if n.get("name")}
    # Remove any old 'Kill' clip before appending the new one
    js["animations"] = [a for a in js.get("animations", []) if a.get("name") != "Kill"]

    # Collect which nodes are animated by sampling u=0 and u=0.5
    touched_rot = set()
    touched_loc = set()
    for test_u in (0.0, 0.25, 0.5, 0.75, 1.0):
        p = pose_fn(test_u, nodes_by_name)
        for nm, val in p.items():
            if nm not in nodes_by_name:
                continue
            if isinstance(val, dict):
                if "rot" in val: touched_rot.add(nm)
                if "loc" in val: touched_loc.add(nm)
            else:
                touched_rot.add(nm)

    tracks = {nm: {} for nm in (touched_rot | touched_loc)}
    for nm in touched_rot: tracks[nm]["rotation"] = []
    for nm in touched_loc: tracks[nm]["translation"] = []

    for f in FRAMES:
        u = f / N_FRAMES
        pose = pose_fn(u, nodes_by_name)
        for nm in tracks:
            _, nd = nodes_by_name[nm]
            v = pose.get(nm)
            drot = (0.0, 0.0, 0.0)
            dloc = (0.0, 0.0, 0.0)
            if isinstance(v, dict):
                drot = v.get("rot", (0.0, 0.0, 0.0))
                dloc = v.get("loc", (0.0, 0.0, 0.0))
            elif v is not None:
                drot = v

            if "rotation" in tracks[nm]:
                gq = euler_xyz_to_gltf_quat(drot[0], drot[1], drot[2], nd.get("rotation"))
                tr = tracks[nm]["rotation"]
                if tr and sum(a * b for a, b in zip(tr[-1], gq)) < 0:
                    gq = [-c for c in gq]
                tr.append(gq)
            if "translation" in tracks[nm]:
                t0 = nd.get("translation", [0.0, 0.0, 0.0])
                tracks[nm]["translation"].append([t0[0] + dloc[0], t0[1] + dloc[1], t0[2] + dloc[2]])

    def push(values, comps):
        while len(binb) % 4:
            binb.append(0)
        off = len(binb)
        flat = [float(c) for v in values for c in (v if comps > 1 else [v])]
        binb.extend(struct.pack("<%df" % len(flat), *flat))
        js["bufferViews"].append({"buffer": 0, "byteOffset": off, "byteLength": len(flat) * 4})
        acc = {"bufferView": len(js["bufferViews"]) - 1, "componentType": 5126,
               "count": len(values), "type": {1: "SCALAR", 3: "VEC3", 4: "VEC4"}[comps]}
        if comps == 1:
            acc["min"] = [min(values)]
            acc["max"] = [max(values)]
        js["accessors"].append(acc)
        return len(js["accessors"]) - 1

    tin = push(TIMES, 1)
    samplers, channels = [], []
    for nm, chans in tracks.items():
        nidx = nodes_by_name[nm][0]
        for path_, vals in chans.items():
            out = push(vals, 4 if path_ == "rotation" else 3)
            samplers.append({"input": tin, "output": out, "interpolation": "LINEAR"})
            channels.append({"sampler": len(samplers) - 1, "target": {"node": nidx, "path": path_}})

    js["animations"].append({"name": "Kill", "samplers": samplers, "channels": channels})
    while len(binb) % 4:
        binb.append(0)
    js["buffers"][0]["byteLength"] = len(binb)
    rest2 = struct.pack("<II", len(binb), 0x004E4942) + bytes(binb) + tail
    write_glb(glb_path, js, rest2)
    return len(tracks)


# ---------------------------------------------------------------------------
# 10 BESPOKE REALISTIC RIGGED KILL FINISHER ANIMATIONS (glTF Y-up, +Z Forward)
# +rx = pitch FORWARD/DOWN over fallen Laura; +ry = yaw left; +rz = roll
# ---------------------------------------------------------------------------

def kill_pale(u, _):
    # Murid Pucat: already hunched forward in rest pose; drops low over Laura's chest & frantically bites throat/face 4x
    drop = min(1.0, u / 0.14)
    bite = math.sin(u * math.tau * 4.2)
    lunge = max(0.0, bite)
    tear = math.sin(u * math.tau * 8.4)
    return {
        "Hips":      {"loc": (0.0, -0.30 * drop - lunge * 0.08, 0.28 * drop + lunge * 0.08),
                      "rot": (12 * drop + lunge * 8, tear * 5, tear * 4)},
        "Spine":     (10 * drop + lunge * 10, tear * 8, 0),
        "Chest":     (12 * drop + lunge * 14, -tear * 10, tear * 6),
        "Neck":      (10 * drop + lunge * 16, tear * 14, tear * 8),
        "Head":      (10 * drop + lunge * 22, tear * 20, tear * 12),
        "ShoulderL": (42 * drop + lunge * 18, -18, 22),
        "ElbowL":    (-58 * drop - lunge * 24, 0, 12),
        "HandL":     (35 * drop + lunge * 25, 0, 0),
        "ShoulderR": (42 * drop + lunge * 18,  18, -22),
        "ElbowR":    (-58 * drop - lunge * 24, 0, -12),
        "HandR":     (35 * drop + lunge * 25, 0, 0),
        "HipL":      (-42 * drop,  22 * drop, -18 * drop),
        "KneeL":     (72 * drop, 0, 0),
        "HipR":      (-42 * drop, -22 * drop,  18 * drop),
        "KneeR":     (72 * drop, 0, 0),
        "Tail0":     (-20 + tear * 18, tear * 25, 0),
        "Tail1":     (-15 - tear * 22, -tear * 30, 0),
        "Tail2":     (10 + tear * 26, tear * 35, 0),
    }


def kill_spider(u, _):
    # Induk Laba-Laba: stands tall, scoops & LIFTS Laura high into the air in a tight hug with both arms,
    # then bites & devours her repeatedly with FangL/R & Head while holding her suspended!
    lift = min(1.0, u / 0.26)
    lift_e = 1.0 - (1.0 - lift) ** 3
    bite = max(0.0, math.sin(max(0.0, u - 0.22) * math.tau * 3.8)) * lift_e
    sway = math.sin(u * math.tau * 2.5) * lift_e
    d = {
        "Hips":      {"loc": (0.0, 0.22 * lift_e, 0.08 * lift_e),
                      "rot": (-14 * lift_e + 10 * bite, sway * 8, sway * 5)},
        "Abdomen":   (18 * lift_e - 8 * bite, sway * 10, sway * 8),
        "Spine":     (10 * lift_e + 12 * bite, -sway * 6, 0),
        "Chest":     (14 * lift_e + 18 * bite, sway * 8, 0),
        "Head":      (16 * lift_e + 32 * bite, sway * 12, sway * 10),
        # Fangs snap wide then clamp shut repeatedly onto lifted Laura!
        "FangL":     (12 * lift_e + 16 * bite, -34 * (1 - bite) + 28 * bite, -14),
        "FangR":     (12 * lift_e + 16 * bite,  34 * (1 - bite) - 28 * bite,  14),
        # Front arms scoop UP and wrap tightly around Laura in a deadly embrace!
        "ShoulderL": (42 * lift_e + 12 * bite,  34 * lift_e, -22 * lift_e),
        "ElbowL":    (-78 * lift_e - 14 * bite, 26 * lift_e,  24 * lift_e),
        "HandL":     (28 * lift_e,  22 * lift_e, 0),
        "ShoulderR": (42 * lift_e + 12 * bite, -34 * lift_e,  22 * lift_e),
        "ElbowR":    (-78 * lift_e - 14 * bite, -26 * lift_e, -24 * lift_e),
        "HandR":     (28 * lift_e, -22 * lift_e, 0),
    }
    for i in (0, 1):
        ph = math.sin(u * math.tau * 4.5 + i * 1.4)
        # 4 giant legs braced wide & tall holding her weight up off the ground
        d[f"HipL{i}"]  = (-16 * lift_e + ph * 5,  14, -10 * lift_e)
        d[f"KneeL{i}"] = (18 * lift_e, 0, 0)
        d[f"HipR{i}"]  = (-16 * lift_e - ph * 5, -14,  10 * lift_e)
        d[f"KneeR{i}"] = (18 * lift_e, 0, 0)
        d[f"SLegL{i}"] = (28 * lift_e + ph * 12,  24 * lift_e, -18)
        d[f"STibL{i}"] = (-45 * lift_e, 0, 0)
        d[f"SLegR{i}"] = (28 * lift_e - ph * 12, -24 * lift_e,  18)
        d[f"STibR{i}"] = (-45 * lift_e, 0, 0)
    return d


def kill_gaper(u, _):
    # Spesimen Tiga: eerie stop-motion statue snaps closer & bends sharply down onto Laura's face in 4 sudden jerks
    step = 0 if u < 0.22 else 1 if u < 0.48 else 2 if u < 0.72 else 3
    k = step / 3.0
    tw = (1 if step % 2 == 0 else -1)
    shud = math.sin(u * math.tau * 22) * (1.8 if step == 3 else 0.4)
    return {
        "Hips":      {"loc": (0.0, -0.34 * k, 0.34 * k), "rot": (22 * k, tw * 6 * k, tw * 5 * k)},
        "Spine":     (26 * k, tw * 8 * k, 0),
        "Chest":     (28 * k, -tw * 10 * k, tw * 6 * k),
        "Neck":      (22 * k, tw * 18 * k + shud, tw * 14 * k),
        "Head":      (26 * k + shud, -tw * 26 * k, tw * 22 * k),
        "ShoulderL": (58 * k, -26 * k, 18 * k),
        "ElbowL":    (-45 * k, 0, 14 * k),
        "HandL":     (35 * k, 0, 0),
        "ShoulderR": (58 * k,  26 * k, -18 * k),
        "ElbowR":    (-45 * k, 0, -14 * k),
        "HandR":     (35 * k, 0, 0),
        "HipL":      (-35 * k, 14 * k, -10 * k),
        "KneeL":     (68 * k, 0, 0),
        "HipR":      (-35 * k, -14 * k, 10 * k),
        "KneeR":     (68 * k, 0, 0),
    }


def kill_shade(u, _):
    # Bayang Padam: flares arms & 7 shadow wisps wide then plunges straight down wrapping Laura in darkness
    plunge = 0.0 if u < 0.22 else min(1.0, (u - 0.22) / 0.35)
    embrace = max(0.0, (u - 0.45) / 0.55)
    sway = math.sin(u * math.tau * 3.5)
    d = {
        "Hips":  {"loc": (sway * 0.14 * (1 - embrace), -0.58 * plunge, 0.26 * plunge),
                  "rot": (34 * plunge, sway * 16 * (1 - embrace), sway * 10)},
        "Chest": (32 * plunge + 14 * embrace, sway * 8, 0),
        "Head":  (28 * plunge + 18 * embrace, -sway * 14, sway * 12),
        "ArmL":  (55 * plunge + 25 * embrace, -42 * (1 - embrace) + 46 * embrace, 35 * (1 - embrace) - 28 * embrace),
        "ArmR":  (55 * plunge + 25 * embrace,  42 * (1 - embrace) - 46 * embrace, -35 * (1 - embrace) + 28 * embrace),
    }
    for i in range(7):
        ph = math.sin(u * math.tau * 4.5 + i * 0.9)
        d[f"Wisp{i}"] = (28 * plunge + ph * 22, ph * 28, ph * 18)
    return d


def kill_centipede(u, _):
    # Kelabang Murid: coils & slithers across Laura with all segments, 6 arms & head striking in waves
    sl = math.sin(u * math.tau * 3.0)
    bite = max(0.0, math.sin(u * math.tau * 4.5))
    d = {
        "Hips":  {"loc": (sl * 0.22, -0.26 - bite * 0.08, 0.24 + bite * 0.08),
                  "rot": (22 + bite * 14, sl * 20, sl * 12)},
        "Chest": (36 + bite * 28, -sl * 22, sl * 14),
        "Head":  (28 + bite * 36, sl * 26, -sl * 18),
    }
    for i in range(1, 5):
        ph = math.sin(u * math.tau * 3.0 - i * 0.85)
        d[f"Seg{i}"] = (-8 + ph * 14, ph * 28, ph * 12)
    for i in range(3):
        ph = math.sin(u * math.tau * 5.0 + i * 1.1)
        d[f"ArmL{i}"] = (52 + ph * 34, -22, 18 + ph * 14)
        d[f"ArmR{i}"] = (52 - ph * 34,  22, -18 - ph * 14)
    for i in range(5):
        ph = math.sin(u * math.tau * 6.0 + i * 0.9)
        d[f"LegL{i}"] = (ph * 26, 0, -18 + ph * 12)
        d[f"LegR{i}"] = (-ph * 26, 0, 18 - ph * 12)
    return d


def kill_eyes(u, _):
    # Dinding Bermata: hovers low & steadily descends over Laura while all 12 tendrils reach down to wrap her
    desc = min(1.0, u / 0.85)
    pulse = math.sin(u * math.tau * 5.0)
    d = {
        "Hips": {"loc": (0.0, -0.78 * desc, 0.24 * desc), "rot": (16 * desc, math.sin(u * math.tau * 1.5) * 14, 0)},
        "Head": (32 * desc + pulse * 8, pulse * 10, pulse * 12),
    }
    for i in range(12):
        ph = math.sin(u * math.tau * 4.0 + i * 0.65)
        ang = (i / 12.0) * math.tau
        d[f"Tendril{i}"] = (38 * desc + ph * 22, math.cos(ang) * 24 * desc, math.sin(ang) * 24 * desc + ph * 14)
    return d


def kill_clock(u, _):
    # Jam Berlidah: straddles directly OVER fallen Laura on its two giant muscular legs,
    # repeatedly SQUATTING UP and SLAMMING the heavy wooden bottom of the clock cabinet straight DOWN onto her 3x!
    cyc = (u * 3.0) % 1.0
    # 0.00..0.48: rise up high preparing stomp; 0.48..0.68: fast heavy SLAM straight down; 0.68..1.00: crush bounce
    if cyc < 0.48:
        t = cyc / 0.48
        sq = 1.0 - t * t   # rises up from squat to tall
        slam = 0.0
    elif cyc < 0.68:
        t = (cyc - 0.48) / 0.20
        sq = t * t         # drops fast straight down!
        slam = t * t
    else:
        t = (cyc - 0.68) / 0.32
        sq = 1.0 - math.sin(t * math.pi) * 0.14   # heavy cabinet crush settle
        slam = 1.0
    rattle = math.sin(u * math.tau * 18.0) * slam
    return {
        # Hips drops straight DOWN (-0.68m) slamming the clock cabinet base directly onto Laura!
        "Hips":      {"loc": (0.0, 0.16 * (1.0 - sq) - 0.68 * sq, 0.0),
                      "rot": (6 * sq + rattle * 3, 0, rattle * 4)},
        "Head":      (8 * sq + rattle * 5, 0, rattle * 6),
        "HoodDoor":  (0, -75 - 35 * slam, 0),
        "TrunkDoor": (0,  75 + 35 * slam, 0),
        "ClockHour": (0, 0, u * 720.0),
        "ClockMin":  (0, 0, -u * 1800.0),
        "Pendulum":  (0, 0, math.sin(u * math.tau * 6.0) * 42),
        "Tongue0":   (25 + 45 * slam, rattle * 14, 0),
        "Tongue1":   (20 + 35 * slam, -rattle * 18, 0),
        "Tongue2":   (15 + 38 * slam, rattle * 22, 0),
        # Giant muscular legs bend deep outward like a heavy crushing squat!
        "HipL":      (-72 * sq,  26 * sq, -28 * sq),
        "KneeL":     (118 * sq, 0, 0),
        "FootL":     (-46 * sq, 0, 0),
        "HipR":      (-72 * sq, -26 * sq,  28 * sq),
        "KneeR":     (118 * sq, 0, 0),
        "FootR":     (-46 * sq, 0, 0),
    }


def kill_weaver(u, _):
    # Penenun Tulang: bends deep over Laura, whips CoilA/CoilB & 4 bone hands down to tear & shake violently
    drop = min(1.0, u / 0.16)
    shake = math.sin(u * math.tau * 7.5)
    bite = max(0.0, math.sin(u * math.tau * 4.0))
    return {
        "Hips":   {"loc": (shake * 0.08, -0.18 * drop, 0.26 * drop), "rot": (24 * drop, shake * 14, shake * 10)},
        "Spine":  (28 * drop + bite * 14, shake * 16, 0),
        "Chest":  (32 * drop + bite * 18, -shake * 18, shake * 12),
        "Neck":   (22 * drop + bite * 22, shake * 20, 0),
        "Head":   (26 * drop + bite * 28, -shake * 24, shake * 18),
        "Tongue": (45 * drop + bite * 35, shake * 22, 0),
        "Hair":   (-20 * drop, shake * 18, shake * 14),
        "CoilA0": (48 * drop + bite * 24, -20, 18 * shake),
        "CoilA1": (36 * drop + bite * 20, 18 * shake, 0),
        "CoilA2": (42 * drop + bite * 26, -22 * shake, 0),
        "CoilB0": (48 * drop + bite * 24,  20, -18 * shake),
        "CoilB1": (36 * drop + bite * 20, -18 * shake, 0),
        "CoilB2": (42 * drop + bite * 26,  22 * shake, 0),
        "SHand0": (55 * drop + shake * 28, 0, 15),
        "SHand1": (55 * drop - shake * 28, 0, -15),
        "SHand2": (50 * drop + shake * 24, 0, 15),
        "SHand3": (50 * drop - shake * 24, 0, -15),
        "Drag0":  (22 * drop + shake * 15, 0, 0),
        "Drag1":  (22 * drop - shake * 15, 0, 0),
        "Drag2":  (18 * drop + shake * 15, 0, 0),
        "Drag3":  (18 * drop - shake * 15, 0, 0),
    }


def kill_echo(u, _):
    # Gema Retak: shudders violently, raises all 8 multi-jointed arms high, then slams all 8 arms & torso down twice!
    if u < 0.30:
        sh = math.sin(u * math.tau * 18)
        raise_k, slam = u / 0.30, 0.0
    elif u < 0.55:
        sh = 0.0
        k = (u - 0.30) / 0.25
        raise_k, slam = 1.0 - k, k
    elif u < 0.72:
        sh = math.sin(u * math.tau * 18) * 0.5
        k = (u - 0.55) / 0.17
        raise_k, slam = 0.7 * k, 1.0 - 0.7 * k
    else:
        sh = 0.0
        k = min(1.0, (u - 0.72) / 0.16)
        raise_k, slam = 0.7 * (1.0 - k), 0.3 + 0.7 * k

    d = {
        "Hips":   {"loc": (sh * 0.04, -0.20 * slam, 0.26 * slam), "rot": (-14 * raise_k + 32 * slam, sh * 8, sh * 6)},
        "Spine":  (-16 * raise_k + 30 * slam, 0, sh * 6),
        "Chest":  (-14 * raise_k + 34 * slam, sh * 10, 0),
        "Neck":   (-10 * raise_k + 22 * slam, -sh * 14, 0),
        "Head":   (-12 * raise_k + 28 * slam, sh * 18, sh * 12),
        "FaceB":  (20 * slam, -18 * raise_k, sh * 15),
        "FaceC":  (20 * slam,  18 * raise_k, -sh * 15),
        "Tongue": (45 * slam, sh * 20, 0),
    }
    for i in range(4):
        spread = (i - 1.5) * 14
        d[f"ArmL{i}"]  = (-55 * raise_k + 68 * slam, -24 - spread * 0.4,  38 * raise_k - 18 * slam)
        d[f"ArmL{i}b"] = (-20 * raise_k + 38 * slam, 0, 12)
        d[f"ArmL{i}c"] = (32 * slam, 0, 0)
        d[f"ArmR{i}"]  = (-55 * raise_k + 68 * slam,  24 + spread * 0.4, -38 * raise_k + 18 * slam)
        d[f"ArmR{i}b"] = (-20 * raise_k + 38 * slam, 0, -12)
        d[f"ArmR{i}c"] = (32 * slam, 0, 0)
    return d


def kill_squid(u, _):
    # Sang Pembisik: sways hypnotically with 8 multi-segment tentacles wrapping Laura, then lunges face & arms down!
    sway = math.sin(u * math.tau * 2.5)
    lunge = 0.0 if u < 0.32 else min(1.0, (u - 0.32) / 0.38)
    bite = max(0.0, math.sin(max(0.0, u - 0.45) * math.tau * 5.0)) * lunge
    d = {
        "Hips":      {"loc": (sway * 0.12 * (1 - 0.5 * lunge), -0.16 * lunge, 0.24 * lunge),
                      "rot": (16 * lunge, sway * 16, sway * 8)},
        "Spine":     (22 * lunge + bite * 12, -sway * 10, sway * 8),
        "Chest":     (28 * lunge + bite * 18, sway * 12, 0),
        "Neck":      (24 * lunge + bite * 22, -sway * 16, sway * 10),
        "Head":      (26 * lunge + bite * 28, sway * 20, -sway * 14),
        "ShoulderL": (48 * lunge + bite * 18, -24, 24 * (1 - lunge)),
        "ElbowL":    (-52 * lunge - bite * 20, 0, 14),
        "HandL":     (35 * lunge, 0, 0),
        "ShoulderR": (48 * lunge + bite * 18,  24, -24 * (1 - lunge)),
        "ElbowR":    (-52 * lunge - bite * 20, 0, -14),
        "HandR":     (35 * lunge, 0, 0),
        "BodyTent0": (35 * lunge + sway * 24, sway * 20, 0),
        "BodyTent1": (35 * lunge - sway * 24, -sway * 20, 0),
        "HairB":     (-24 * lunge, sway * 14, 0),
        "HairL":     (18 * lunge, sway * 18, 12),
        "HairR":     (18 * lunge, -sway * 18, -12),
    }
    for i in range(8):
        ph = math.sin(u * math.tau * 3.5 + i * 0.8)
        d[f"Tent{i}"]  = (26 * lunge + ph * 18, ph * 16, 0)
        d[f"Tent{i}b"] = (32 * lunge + ph * 24, 0, ph * 16)
        d[f"Tent{i}c"] = (38 * lunge - ph * 28, ph * 20, 0)
    return d


MONSTERS = {
    "pale":      kill_pale,
    "spider":    kill_spider,
    "gaper":     kill_gaper,
    "shade":     kill_shade,
    "centipede": kill_centipede,
    "eyes":      kill_eyes,
    "clock":     kill_clock,
    "weaver":    kill_weaver,
    "echo":      kill_echo,
    "squid":     kill_squid,
}

print("[1/2] Injecting 60 FPS 3.0s 'Kill' finisher clips into all 10 entity GLBs...")
for kind, fn in MONSTERS.items():
    path = os.path.join(MODELS, f"entity_{kind}.glb")
    if not os.path.exists(path):
        print(f"    SKIP missing {path}")
        continue
    ntracks = inject_kill_anim(path, fn)
    sz = os.path.getsize(path) / 1024.0
    print(f"    entity_{kind}.glb -> Kill clip baked ({ntracks} animated joints, {sz:.0f} KB)")

if not NO_RENDER:
    print("[2/2] Rendering Blender verification previews of Kill poses (pale, spider, clock, squid)...")
    for kind, frame_at in (("pale", 90), ("spider", 84), ("clock", 108), ("squid", 120)):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        path = os.path.join(MODELS, f"entity_{kind}.glb")
        bpy.ops.import_scene.gltf(filepath=path)
        scene = bpy.context.scene
        scene.render.fps = FPS
        # Activate 'Kill' NLA strip on all imported objects
        for o in bpy.data.objects:
            if o.animation_data:
                o.animation_data.use_nla = False
                for act in bpy.data.actions:
                    if act.name == "Kill" or act.name.startswith("Kill."):
                        # match action if fcurves target this object or default
                        pass
                # Find NLA track named 'Kill'
                for tr in o.animation_data.nla_tracks:
                    if tr.name == "Kill" and tr.strips:
                        o.animation_data.action = tr.strips[0].action
                        break
        scene.frame_set(frame_at)
        bpy.context.view_layer.update()

        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = 8
        scene.cycles.use_denoising = False
        scene.render.resolution_x = 400
        scene.render.resolution_y = 400
        scene.world = bpy.data.worlds.new("W")
        scene.world.use_nodes = True
        bg = scene.world.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.12, 0.13, 0.16, 1.0)
            bg.inputs[1].default_value = 1.6
        ldata = bpy.data.lights.new("Sun", 'SUN')
        ldata.energy = 3.5
        lobj = bpy.data.objects.new("Sun", ldata)
        lobj.rotation_euler = (0.7, 0.3, 2.5)
        scene.collection.objects.link(lobj)

        cam_data = bpy.data.cameras.new("Cam")
        cam = bpy.data.objects.new("Cam", cam_data)
        scene.collection.objects.link(cam)
        scene.camera = cam
        cam.location = Vector((2.2, -2.0, 1.35))
        cam.rotation_euler = (Vector((0.0, -0.15, 0.65)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
        scene.render.filepath = os.path.join(PREVIEW_DIR, f"kill_{kind}.png")
        bpy.ops.render.render(write_still=True)
    print("Verification previews saved to", PREVIEW_DIR)
