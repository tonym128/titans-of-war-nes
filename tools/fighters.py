"""TITANS OF WAR — 3D fighter sprites.

Every fighter is a posed skeleton dressed in signed-distance primitives
(capsules, ellipsoids, rounded boxes). A vectorised ray-marcher renders it
2x2 supersampled with an orthographic camera, then each 8x16 sprite cell is
quantised to the better of its allowed NES sprite palettes and outlined.

  * Varro (the player) is seen from behind his right shoulder: 56x112 px,
    7x7 sprites, one frame per pose x weapon.
  * Each of the ten champions faces the camera at four distance sizes
    (16x32 .. 40x80) in eight poses.
  * Portraits (busts) for the ladder and VS screens are rendered in RGB and
    encoded later as background tiles.
"""
import math
import numpy as np

# ---------------------------------------------------------------------------
# NES palette (same table as the C renderers)
# ---------------------------------------------------------------------------
NES_RGB = [
    (84, 84, 84), (0, 30, 116), (8, 16, 144), (48, 0, 136), (68, 0, 100), (92, 0, 48), (84, 4, 0), (60, 24, 0),
    (32, 42, 0), (8, 58, 0), (0, 64, 0), (0, 60, 0), (0, 50, 60), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (152, 150, 152), (8, 76, 196), (48, 50, 236), (92, 30, 228), (136, 20, 176), (160, 20, 100), (152, 34, 32), (120, 60, 0),
    (84, 90, 0), (40, 114, 0), (8, 124, 0), (0, 118, 40), (0, 102, 120), (0, 0, 0), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (76, 154, 236), (120, 124, 236), (176, 98, 236), (228, 84, 236), (236, 88, 180), (236, 106, 100), (212, 136, 32),
    (160, 170, 0), (116, 196, 0), (76, 208, 32), (56, 204, 108), (56, 180, 204), (60, 60, 60), (0, 0, 0), (0, 0, 0),
    (236, 238, 236), (168, 204, 236), (188, 188, 236), (212, 178, 236), (236, 174, 236), (236, 174, 212), (236, 180, 176), (228, 196, 144),
    (204, 210, 120), (180, 222, 120), (168, 226, 144), (152, 226, 180), (160, 214, 228), (160, 162, 160), (0, 0, 0), (0, 0, 0),
]

# ---------------------------------------------------------------------------
# SDF primitives (vectorised over points P: (N,3))
# ---------------------------------------------------------------------------
def sd_capsule(P, a, b, r):
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32)
    pa = P - a; ba = b - a
    h = np.clip((pa @ ba) / max(1e-9, float(ba @ ba)), 0.0, 1.0)
    return np.linalg.norm(pa - h[:, None] * ba, axis=1) - r


def sd_capsule_tapered(P, a, b, ra, rb):
    a = np.asarray(a, np.float32); b = np.asarray(b, np.float32)
    pa = P - a; ba = b - a
    h = np.clip((pa @ ba) / max(1e-9, float(ba @ ba)), 0.0, 1.0)
    return np.linalg.norm(pa - h[:, None] * ba, axis=1) - (ra + (rb - ra) * h)


def sd_ellipsoid(P, c, r):
    c = np.asarray(c, np.float32); r = np.asarray(r, np.float32)
    q = (P - c) / r
    k0 = np.linalg.norm(q, axis=1)
    k1 = np.linalg.norm(q / r, axis=1)
    return k0 * (k0 - 1.0) / np.maximum(k1, 1e-6)


def sd_box(P, c, half, rot=None, rad=0.0):
    """Rounded box centred at c with half extents; rot = 3x3 world->local."""
    q = P - np.asarray(c, np.float32)
    if rot is not None:
        q = q @ rot.T
    q = np.abs(q) - (np.asarray(half, np.float32) - rad)
    return np.linalg.norm(np.maximum(q, 0.0), axis=1) + np.minimum(np.max(q, axis=1), 0.0) - rad


def basis_from(fwd, up=(0, 0, 1)):
    """Rows: local x (side), y (along fwd), z (up)."""
    f = np.asarray(fwd, np.float32); f = f / np.linalg.norm(f)
    u = np.asarray(up, np.float32)
    s = np.cross(f, u)
    if np.linalg.norm(s) < 1e-5:
        s = np.array([1, 0, 0], np.float32)
    s = s / np.linalg.norm(s)
    u2 = np.cross(s, f)
    return np.stack([s, f, u2])


def smin(a, b, k):
    h = np.clip(0.5 + 0.5 * (b - a) / k, 0.0, 1.0)
    return b + (a - b) * h - k * h * (1.0 - h)


# ---------------------------------------------------------------------------
# Materials: base RGB, emissive flag
# ---------------------------------------------------------------------------
class Mat:
    def __init__(self, rgb, em=0.0, spec=0.0):
        self.rgb = np.array(rgb, np.float32)
        self.em = em
        self.spec = spec


# ---------------------------------------------------------------------------
# Skeleton + poses. Body frame: +x = fighter's right, +y = forward, +z = up.
# ---------------------------------------------------------------------------
def v(*a):
    return np.array(a, np.float32)


def lerp(a, b, t):
    return a + (b - a) * t


def solve_limb(root, target, l1, l2, bend):
    """Two-bone IK: returns the middle joint. bend = preferred direction for the joint."""
    d = target - root
    dist = float(np.linalg.norm(d))
    dist = min(dist, (l1 + l2) * 0.999)
    dn = d / max(np.linalg.norm(d), 1e-6)
    a = (l1 * l1 - l2 * l2 + dist * dist) / (2 * dist)
    h = math.sqrt(max(0.0, l1 * l1 - a * a))
    b = np.asarray(bend, np.float32)
    b = b - dn * float(b @ dn)
    if np.linalg.norm(b) < 1e-6:
        b = v(0, 0, 1)
    b = b / np.linalg.norm(b)
    return root + dn * a + b * h, root + dn * dist


POSES = {}


def pose(name):
    def deco(fn):
        POSES[name] = fn
        return fn
    return deco


def base_skeleton(crouch=0.0, lean=0.0, twist=0.0):
    """Hips, spine, head and shoulder positions. crouch 0..1 lowers the hips."""
    hip_z = 0.98 - 0.42 * crouch
    hips = v(0, -0.08 * crouch, hip_z)
    chest = hips + v(math.sin(twist) * 0.02, 0.12 * crouch + lean, 0.46 - 0.06 * crouch)
    neck = chest + v(0, 0.03 + lean * 0.4, 0.2)
    head = neck + v(0, 0.03, 0.14)
    ct, st = math.cos(twist), math.sin(twist)
    sh_off = v(0.23 * ct, 0.23 * st, 0)
    return dict(hips=hips, chest=chest, neck=neck, head=head,
                sh_r=chest + v(0, 0, 0.12) + sh_off, sh_l=chest + v(0, 0, 0.12) - sh_off,
                hip_r=hips + v(0.11, 0, -0.04), hip_l=hips + v(-0.11, 0, -0.04))


def legs(sk, foot_r, foot_l, knee_dir=(0, 1, 0)):
    sk["knee_r"], sk["foot_r"] = solve_limb(sk["hip_r"], foot_r, 0.47, 0.47, knee_dir)
    sk["knee_l"], sk["foot_l"] = solve_limb(sk["hip_l"], foot_l, 0.47, 0.47, knee_dir)


def arms(sk, hand_r, hand_l, elbow_r=(0.5, -0.6, -0.4), elbow_l=(-0.5, -0.6, -0.4)):
    sk["elbow_r"], sk["hand_r"] = solve_limb(sk["sh_r"], hand_r, 0.31, 0.29, elbow_r)
    sk["elbow_l"], sk["hand_l"] = solve_limb(sk["sh_l"], hand_l, 0.31, 0.29, elbow_l)


def stand_legs(sk, spread=0.16, stride=0.0, crouch=0.0):
    if crouch > 0.5:
        legs(sk, v(spread + 0.06, 0.22 + stride, 0.06), v(-spread - 0.02, -0.25 - stride, 0.06), (0, 1, 0.2))
    else:
        legs(sk, v(spread, stride, 0.06), v(-spread, -stride, 0.06))


@pose("idle")
def p_idle(t=0.0, weapon="sword"):
    sk = base_skeleton(0.05 + 0.02 * t)
    stand_legs(sk)
    arms(sk, sk["hips"] + v(0.30, 0.10, 0.02 + 0.02 * t), sk["hips"] + v(-0.30, 0.08, 0.02))
    sk["grip"] = "low"
    return sk


@pose("cover")
def p_cover(t=0.0, weapon="sword"):
    sk = base_skeleton(0.95, lean=0.06 + 0.01 * t)
    stand_legs(sk, crouch=1.0)
    arms(sk, sk["chest"] + v(0.22, 0.30, -0.18 + 0.01 * t), sk["chest"] + v(-0.12, 0.34, -0.12))
    sk["grip"] = "cover"
    return sk


@pose("aim")
def p_aim(t=0.0, weapon="handgun"):
    two_hand = weapon in ("gatling", "laser", "bow", "catty")
    sk = base_skeleton(0.15, lean=0.05, twist=0.12 if weapon in ("bow",) else 0.0)
    stand_legs(sk, spread=0.2, stride=0.08)
    rec = 0.06 * t
    if weapon in ("sword", "axe"):
        arms(sk, sk["sh_r"] + v(0.10, 0.26, 0.20), sk["sh_l"] + v(0.22, 0.32, -0.05))
    elif weapon == "bow":
        arms(sk, sk["sh_r"] + v(-0.12, 0.10 - rec, 0.02), sk["sh_l"] + v(0.10, 0.56, 0.04))
    elif weapon in ("gatling", "laser"):
        arms(sk, sk["hips"] + v(0.24, 0.30 - rec, 0.28), sk["hips"] + v(0.0, 0.52 - rec, 0.36))
    elif weapon == "catty":
        arms(sk, sk["sh_r"] + v(-0.08, 0.12 - rec, 0.08), sk["sh_l"] + v(0.12, 0.52, 0.10))
    else:
        arms(sk, sk["sh_r"] + v(-0.05, 0.56 - rec, -0.02), sk["sh_l"] + v(0.24, 0.48 - rec, -0.04))
    sk["grip"] = "aim"
    sk["two_hand"] = two_hand
    return sk


@pose("fire")
def p_fire(t=0.0, weapon="handgun"):
    if weapon in ("sword", "axe"):
        sk = base_skeleton(0.2, lean=0.12, twist=-0.35)
        stand_legs(sk, spread=0.22, stride=0.16)
        arms(sk, sk["chest"] + v(-0.30, 0.48, -0.25), sk["chest"] + v(-0.36, 0.10, -0.30))
        sk["grip"] = "slash"
        return sk
    sk = p_aim(1.0, weapon)
    sk["grip"] = "fire"
    return sk


@pose("hit")
def p_hit(t=0.0, weapon="sword"):
    sk = base_skeleton(0.25, lean=-0.12, twist=0.2)
    stand_legs(sk, spread=0.22, stride=-0.1)
    arms(sk, sk["chest"] + v(0.42, -0.05, 0.05), sk["chest"] + v(-0.40, 0.02, 0.12))
    sk["grip"] = "low"
    return sk


@pose("run")
def p_run(t=0.0, weapon="sword"):
    s = 1.0 if t < 0.5 else -1.0
    sk = base_skeleton(0.35, lean=0.16)
    legs(sk, sk["hips"] + v(0.14, 0.32 * s, -0.62 + (0.1 if s > 0 else 0)),
         sk["hips"] + v(-0.14, -0.32 * s, -0.62 + (0.1 if s < 0 else 0)))
    arms(sk, sk["chest"] + v(0.26, -0.20 * s, -0.25), sk["chest"] + v(-0.26, 0.20 * s, -0.25))
    sk["grip"] = "low"
    return sk


@pose("melee")
def p_melee(t=0.0, weapon="sword"):
    sk = base_skeleton(0.2, lean=0.1, twist=-0.4)
    stand_legs(sk, spread=0.24, stride=0.2)
    arms(sk, sk["sh_r"] + v(-0.1, 0.32, 0.42), sk["sh_l"] + v(0.05, 0.3, 0.3))
    sk["grip"] = "overhead"
    return sk


@pose("victory")
def p_victory(t=0.0, weapon="sword"):
    sk = base_skeleton(0.0)
    stand_legs(sk, spread=0.22)
    arms(sk, sk["sh_r"] + v(0.12, 0.02, 0.56), sk["hips"] + v(-0.32, 0.05, 0.05))
    sk["grip"] = "raised"
    return sk


@pose("ko")
def p_ko(t=0.0, weapon="sword"):
    sk = base_skeleton(1.15, lean=0.28)
    sk["hips"][2] = 0.42
    legs(sk, v(0.2, 0.3, 0.05), v(-0.2, -0.2, 0.05), (0, 1, 0))
    arms(sk, sk["hips"] + v(0.36, 0.30, -0.30), sk["hips"] + v(-0.34, 0.30, -0.30))
    sk["head"] = sk["neck"] + v(0, 0.12, 0.08)
    sk["grip"] = "none"
    return sk


# ---------------------------------------------------------------------------
# Fighter look
# ---------------------------------------------------------------------------
class Look:
    def __init__(self, skin, cloth, armor, hair, bulk=1.0, helm="none", cape=False,
                 accent=(220, 200, 60), beard=False, height=1.0, glow=None, harness=False):
        self.skin = Mat(skin)
        self.cloth = Mat(cloth)
        self.armor = Mat(armor, spec=0.6)
        self.hair = Mat(hair)
        self.accent = Mat(accent, spec=0.4)
        self.glow = Mat(glow if glow else accent, em=0.9)
        self.dark = Mat((40, 34, 30))
        self.wood = Mat((120, 80, 44))
        self.steel = Mat((190, 196, 210), spec=0.8)
        self.bulk = bulk
        self.helm = helm
        self.cape = cape
        self.harness = harness
        self.beard = beard
        self.height = height


def body_parts(sk, lk, weapon):
    """List of (sdf_fn, material, blend_group). Group 0 blends smoothly."""
    B = lk.bulk
    P = []
    add = lambda f, m, g=1: P.append((f, m, g))
    # Torso & hips
    ch, hp, nk, hd = sk["chest"], sk["hips"], sk["neck"], sk["head"]
    up = ch - hp
    add(lambda X, a=hp, b=ch: sd_capsule_tapered(X, a + v(0, 0, 0.05), b, 0.15 * B, 0.19 * B), lk.cloth, 0)
    add(lambda X, c=ch: sd_ellipsoid(X, c + v(0, 0.01, 0.02), v(0.25 * B, 0.15 * B, 0.18)), lk.skin, 0)
    add(lambda X, a=nk, b=hd: sd_capsule(X, a, b - v(0, 0, 0.05), 0.065 * B), lk.skin, 0)
    add(lambda X, c=hp: sd_ellipsoid(X, c, v(0.19 * B, 0.13 * B, 0.12)), lk.cloth, 0)
    # Belt
    add(lambda X, c=hp + v(0, 0, 0.1): sd_ellipsoid(X, c, v(0.2 * B, 0.145 * B, 0.045)), lk.dark, 1)
    add(lambda X, c=hp + v(0, 0.14 * B, 0.1): sd_box(X, c, v(0.05, 0.02, 0.04)), lk.accent, 1)
    # Head
    add(lambda X, c=hd: sd_ellipsoid(X, c, v(0.1, 0.11, 0.125)), lk.skin, 0)
    add(lambda X, c=hd + v(0, -0.02, 0.03): sd_ellipsoid(X, c, v(0.105, 0.11, 0.11)), lk.hair, 1)
    if lk.beard:
        add(lambda X, c=hd + v(0, 0.06, -0.08): sd_ellipsoid(X, c, v(0.08, 0.06, 0.07)), lk.hair, 1)
    # Eyes (glow for visibility at small sizes)
    add(lambda X, c=hd + v(0.04, 0.1, 0.01): sd_ellipsoid(X, c, v(0.022, 0.012, 0.014)), lk.glow, 1)
    add(lambda X, c=hd + v(-0.04, 0.1, 0.01): sd_ellipsoid(X, c, v(0.022, 0.012, 0.014)), lk.glow, 1)
    if lk.helm == "horns":
        add(lambda X, c=hd + v(0, 0, 0.04): sd_ellipsoid(X, c, v(0.12, 0.125, 0.11)), lk.armor, 1)
        for s in (1, -1):
            add(lambda X, a=hd + v(0.1 * s, 0, 0.06), b=hd + v(0.24 * s, 0.02, 0.22): sd_capsule_tapered(X, a, b, 0.035, 0.008), lk.accent, 1)
    elif lk.helm == "crest":
        add(lambda X, c=hd + v(0, 0, 0.04): sd_ellipsoid(X, c, v(0.12, 0.125, 0.11)), lk.armor, 1)
        add(lambda X, c=hd + v(0, -0.02, 0.17): sd_box(X, c, v(0.02, 0.13, 0.06), rad=0.015), lk.glow, 1)
    elif lk.helm == "hood":
        add(lambda X, c=hd + v(0, -0.03, 0.02): sd_ellipsoid(X, c, v(0.135, 0.14, 0.15)), lk.cloth, 1)
    elif lk.helm == "mask":
        add(lambda X, c=hd + v(0, 0.06, 0.0): sd_box(X, c, v(0.09, 0.05, 0.1), rad=0.03), lk.armor, 1)
    elif lk.helm == "crown":
        add(lambda X, c=hd + v(0, 0, 0.1): sd_capsule(X, c - v(0, 0, 0.0), c + v(0, 0, 0.05), 0.1), lk.accent, 1)
    elif lk.helm == "mohawk":
        add(lambda X, c=hd + v(0, -0.02, 0.13): sd_box(X, c, v(0.02, 0.12, 0.05), rad=0.015), lk.accent, 1)
    # Shoulders: pauldrons
    for side in ("r", "l"):
        s = sk["sh_" + side]
        add(lambda X, c=s + v(0, 0, 0.02): sd_ellipsoid(X, c, v(0.11 * B, 0.12 * B, 0.08 * B)), lk.armor, 1)
    # Arms
    for side in ("r", "l"):
        s, e, h = sk["sh_" + side], sk["elbow_" + side], sk["hand_" + side]
        add(lambda X, a=s, b=e: sd_capsule_tapered(X, a, b, 0.075 * B, 0.06 * B), lk.skin, 0)
        add(lambda X, a=e, b=h: sd_capsule_tapered(X, a, b, 0.06 * B, 0.045 * B), lk.skin, 0)
        add(lambda X, a=lerp(e, h, 0.35), b=lerp(e, h, 0.85): sd_capsule(X, a, b, 0.058 * B), lk.dark, 1)  # bracer
        add(lambda X, c=h: sd_ellipsoid(X, c, v(0.05, 0.05, 0.05)), lk.skin, 0)
    # Legs
    for side in ("r", "l"):
        hp_, kn, ft = sk["hip_" + side], sk["knee_" + side], sk["foot_" + side]
        add(lambda X, a=hp_, b=kn: sd_capsule_tapered(X, a, b, 0.095 * B, 0.07 * B), lk.cloth, 0)
        add(lambda X, a=kn, b=ft: sd_capsule_tapered(X, a, b, 0.07 * B, 0.055 * B), lk.dark, 1)
        add(lambda X, c=kn + v(0, 0.04, 0): sd_ellipsoid(X, c, v(0.07, 0.06, 0.07)), lk.armor, 1)
        add(lambda X, c=ft + v(0, 0.06, -0.02): sd_ellipsoid(X, c, v(0.06, 0.12, 0.05)), lk.dark, 1)
    # Leather harness crossing the back and chest
    if lk.harness:
        for a, b in ((sk["sh_r"] + v(-0.04, -0.06, 0.0), sk["hips"] + v(-0.16, -0.1, 0.12)),
                     (sk["sh_r"] + v(-0.04, 0.08, 0.0), sk["hips"] + v(-0.16, 0.12, 0.12))):
            add(lambda X, a=a, b=b: sd_capsule(X, a, b, 0.03), lk.dark, 1)
        add(lambda X, c=sk["sh_l"] + v(0, 0, 0.04): sd_ellipsoid(X, c, v(0.14 * B, 0.15 * B, 0.1 * B)), lk.hair, 1)
    # Cape (a slab hanging behind the shoulders)
    if lk.cape:
        top = (sk["sh_r"] + sk["sh_l"]) * 0.5 + v(0, -0.14, 0.0)
        bot = sk["hips"] + v(0, -0.22, -0.35)
        rot = basis_from(v(0, 1, 0))
        def cape(X, a=top, b=bot):
            d = sd_capsule(X, a, b, 0.0)
            return np.maximum(d - 0.17 * B, np.abs((X[:, 1] - lerp(a[1], b[1], 0.5))) - 0.025)
        add(cape, lk.cloth, 1)
    add_weapon(P, sk, lk, weapon)
    return P


def add_weapon(P, sk, lk, weapon):
    add = lambda f, m: P.append((f, m, 1))
    grip = sk.get("grip", "low")
    if grip == "none":
        return
    h = sk["hand_r"]
    hl = sk["hand_l"]
    fwd = v(0, 1, 0)
    if grip in ("low", "cover"):
        direction = v(0.1, 0.25, -1.0) if weapon in ("sword", "axe") else v(0, 1, -0.3)
    elif grip == "raised":
        direction = v(0.05, 0.1, 1.0)
    elif grip == "overhead":
        direction = v(-0.2, -0.3, 1.0)
    elif grip == "slash":
        direction = v(-1.0, 0.6, -0.1)
    else:
        direction = fwd
    direction = direction / np.linalg.norm(direction)
    if weapon == "sword":
        add(lambda X, a=h, b=h + direction * 0.82: sd_capsule_tapered(X, a + direction * 0.1, b, 0.032, 0.012), lk.steel)
        add(lambda X, c=h + direction * 0.09, rot=basis_from(direction): sd_box(X, c, v(0.1, 0.015, 0.02), rot), lk.accent)
    elif weapon == "axe":
        add(lambda X, a=h - direction * 0.08, b=h + direction * 0.62: sd_capsule(X, a, b, 0.022), lk.wood)
        add(lambda X, c=h + direction * 0.55 + v(0.0, 0.0, 0.0) + np.cross(direction, v(0, 0, 1)) * 0.0,
            rot=basis_from(direction): sd_box(X, c + rot[0] * 0.09, v(0.11, 0.09, 0.02), rot, 0.02), lk.steel)
    elif weapon == "bow":
        mid = hl
        for i in range(7):
            t0, t1 = (i - 3.5) / 3.5, (i - 2.5) / 3.5
            a = mid + v(0, 0.08 * (1 - t0 * t0), 0.55 * t0)
            b = mid + v(0, 0.08 * (1 - t1 * t1), 0.55 * t1)
            add(lambda X, a=a, b=b: sd_capsule(X, a, b, 0.018), lk.wood)
        add(lambda X, a=mid + v(0, -0.02, 0.55), b=h: sd_capsule(X, a, b, 0.006), lk.steel)
        add(lambda X, a=mid + v(0, -0.02, -0.55), b=h: sd_capsule(X, a, b, 0.006), lk.steel)
        if grip in ("aim",):
            add(lambda X, a=h, b=mid + v(0, 0.2, 0): sd_capsule(X, a, b, 0.008), lk.accent)
    elif weapon == "catty":
        add(lambda X, a=hl - v(0, 0, 0.1), b=hl + v(0, 0, 0.05): sd_capsule(X, a, b, 0.02), lk.wood)
        for s in (1, -1):
            add(lambda X, a=hl + v(0, 0, 0.05), b=hl + v(0.06 * s, 0.02, 0.15): sd_capsule(X, a, b, 0.015), lk.wood)
            add(lambda X, a=hl + v(0.06 * s, 0.02, 0.15), b=h: sd_capsule(X, a, b, 0.007), lk.accent)
    elif weapon in ("handgun", "revolver"):
        d = direction
        rot = basis_from(d)
        L = 0.17 if weapon == "handgun" else 0.24
        add(lambda X, c=h + d * (L * 0.5 + 0.03) + v(0, 0, 0.03), rot=rot: sd_box(X, c, v(0.025, L * 0.5, 0.035), rot, 0.008), lk.dark)
        if weapon == "revolver":
            add(lambda X, c=h + d * 0.06 + v(0, 0, 0.03): sd_ellipsoid(X, c, v(0.04, 0.04, 0.04)), lk.steel)
            add(lambda X, c=h + d * 0.18 + v(0, 0, 0.035), rot=rot: sd_box(X, c, v(0.015, 0.1, 0.015), rot, 0.005), lk.steel)
    elif weapon in ("gatling", "laser"):
        d = direction
        rot = basis_from(d)
        base = (h + hl) * 0.5
        if weapon == "gatling":
            add(lambda X, c=base + d * 0.12, rot=rot: sd_box(X, c, v(0.08, 0.18, 0.08), rot, 0.02), lk.dark)
            for k in range(4):
                ang = k * math.pi / 2
                off = rot[0] * math.cos(ang) * 0.04 + rot[2] * math.sin(ang) * 0.04
                add(lambda X, a=base + d * 0.25 + off, b=base + d * 0.68 + off: sd_capsule(X, a, b, 0.018), lk.steel)
        else:
            add(lambda X, c=base + d * 0.18, rot=rot: sd_box(X, c, v(0.06, 0.26, 0.07), rot, 0.03), lk.armor)
            add(lambda X, a=base + d * 0.4, b=base + d * 0.58: sd_capsule(X, a, b, 0.03), lk.steel)
            add(lambda X, c=base + d * 0.6: sd_ellipsoid(X, c, v(0.04, 0.04, 0.04)), lk.glow)


# ---------------------------------------------------------------------------
# Ray-marcher
# ---------------------------------------------------------------------------
def render(parts, view_dir, up, center, ppm, w, h, light=(-0.4, -0.55, 0.75), ss=2):
    """Orthographic render. Returns (rgb float HxWx3, alpha HxW bool, matidx)."""
    view_dir = np.asarray(view_dir, np.float32); view_dir /= np.linalg.norm(view_dir)
    right = np.cross(view_dir, np.asarray(up, np.float32)); right /= np.linalg.norm(right)
    upv = np.cross(right, view_dir)
    W, H = w * ss, h * ss
    xs = (np.arange(W, dtype=np.float32) + 0.5 - W / 2) / (ppm * ss)
    ys = (H / 2 - (np.arange(H, dtype=np.float32) + 0.5)) / (ppm * ss)
    gx, gy = np.meshgrid(xs, ys)
    origin = np.asarray(center, np.float32) - view_dir * 3.0
    O = origin + gx.reshape(-1, 1) * right + gy.reshape(-1, 1) * upv
    N = O.shape[0]
    t = np.zeros(N, np.float32)
    hit = np.zeros(N, bool)
    alive = np.ones(N, bool)

    def scene(X, want_mat=False):
        d0 = None
        dmin = None
        mat = None
        for i, (fn, m, g) in enumerate(parts):
            d = fn(X)
            if g == 0:
                d0 = d if d0 is None else smin(d0, d, 0.035)
            if dmin is None:
                dmin, mat = d.copy(), np.zeros(len(d), np.int32)
            else:
                better = d < dmin
                dmin = np.where(better, d, dmin)
                mat = np.where(better, i, mat)
        if d0 is not None:
            dtot = np.minimum(dmin, d0)
        else:
            dtot = dmin
        return (dtot, mat) if want_mat else dtot

    for _ in range(72):
        idx = np.nonzero(alive)[0]
        if len(idx) == 0:
            break
        X = O[idx] + t[idx, None] * view_dir
        d = scene(X)
        t[idx] += d * 0.9
        done = d < 0.0015
        hit[idx[done]] = True
        far = t[idx] > 6.0
        alive[idx[done | far]] = False

    rgb = np.zeros((N, 3), np.float32)
    mat_out = np.full(N, -1, np.int32)
    hi = np.nonzero(hit)[0]
    if len(hi):
        X = O[hi] + t[hi, None] * view_dir
        _, mat = scene(X, True)
        e = 0.002
        n = np.stack([scene(X + v(e, 0, 0)) - scene(X - v(e, 0, 0)),
                      scene(X + v(0, e, 0)) - scene(X - v(0, e, 0)),
                      scene(X + v(0, 0, e)) - scene(X - v(0, 0, e))], axis=1)
        n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
        L = np.asarray(light, np.float32); L /= np.linalg.norm(L)
        ndl = np.clip(n @ L, 0, 1)
        rim = np.clip(1.0 - np.abs(n @ (-view_dir)), 0, 1) ** 3
        hv = L - view_dir; hv /= np.linalg.norm(hv)
        base = np.stack([parts[m][1].rgb for m in mat])
        em = np.array([parts[m][1].em for m in mat], np.float32)
        spec = np.array([parts[m][1].spec for m in mat], np.float32)
        sp = spec * np.clip(n @ hv, 0, 1) ** 16
        shade = 0.32 + 0.78 * ndl + 0.35 * rim + sp
        shade = shade * (1 - em) + 1.15 * em
        rgb[hi] = np.clip(base * shade[:, None], 0, 255)
        mat_out[hi] = mat
    rgb = rgb.reshape(H, W, 3)
    a = hit.reshape(H, W)
    # Downsample: keep a pixel when at least 2 of 4 subsamples hit
    rgb = rgb.reshape(h, ss, w, ss, 3)
    a4 = a.reshape(h, ss, w, ss)
    cnt = a4.sum(axis=(1, 3))
    rgb = (rgb * a4[..., None]).sum(axis=(1, 3)) / np.maximum(cnt, 1)[..., None]
    return rgb, cnt >= 2


# ---------------------------------------------------------------------------
# Quantise to NES sprite cells
# ---------------------------------------------------------------------------
def lum(c):
    c = np.asarray(c, np.float32)
    return 0.299 * c[..., 0] + 0.587 * c[..., 1] + 0.114 * c[..., 2]


def cdist(a, b):
    """Weighted RGB distance between arrays (...,3) and (3,)."""
    rm = (a[..., 0] + b[0]) * 0.5
    d = a - b
    return ((512 + rm) * d[..., 0] ** 2) / 256 + 4 * d[..., 1] ** 2 + ((767 - rm) * d[..., 2] ** 2) / 256


BAYER = np.array([[-0.47, 0.03, -0.34, 0.16], [0.28, -0.22, 0.41, -0.09],
                  [-0.28, 0.22, -0.41, 0.09], [0.47, -0.03, 0.34, -0.16]], np.float32)


def quantise(rgb, alpha, pals, cell_h=16, outline=True, dither=10.0):
    """pals: list of (palette_number, [c1,c2,c3] NES indices). Returns idx image (0..3) and
    per-cell palette number (cells are 8 x cell_h)."""
    h, w = alpha.shape
    out = np.zeros((h, w), np.uint8)
    cellpal = {}
    yy, xx = np.mgrid[0:h, 0:w]
    dith = BAYER[yy & 3, xx & 3] * dither
    rgb_d = np.clip(rgb + dith[..., None], 0, 255)
    for cy in range(0, h, cell_h):
        for cx in range(0, w, 8):
            a = alpha[cy:cy + cell_h, cx:cx + 8]
            if not a.any():
                continue
            src = rgb_d[cy:cy + cell_h, cx:cx + 8]
            orig = rgb[cy:cy + cell_h, cx:cx + 8]
            best = None
            for pn, cols in pals:
                cs = [np.array(NES_RGB[c], np.float32) for c in cols]
                ds = np.stack([cdist(src, c) for c in cs], axis=-1)
                k = np.argmin(ds, axis=-1)
                err = float((np.stack([cdist(orig, c) for c in cs], -1)[np.arange(k.shape[0])[:, None],
                            np.arange(k.shape[1])[None, :], k] * a).sum())
                if best is None or err < best[0]:
                    best = (err, pn, k)
            _, pn, k = best
            out[cy:cy + cell_h, cx:cx + 8] = np.where(a, k + 1, 0)
            cellpal[(cx // 8, cy // cell_h)] = pn
    if outline:
        # Darkest colour on silhouette edges facing down/right and on the far sides
        o = out.copy()
        pad = np.pad(out, 1)
        edge = (out > 0) & ((pad[1:-1, 2:] == 0) | (pad[2:, 1:-1] == 0) | (pad[1:-1, :-2] == 0) | (pad[:-2, 1:-1] == 0))
        o[edge] = 1
        out = o
    return out, cellpal


# ---------------------------------------------------------------------------
# Champions
# ---------------------------------------------------------------------------
VARRO = Look(skin=(214, 150, 108), cloth=(150, 40, 34), armor=(150, 156, 170), hair=(44, 30, 24),
             bulk=1.08, helm="mohawk", cape=False, accent=(150, 40, 34), beard=False, harness=True)

# name, homeworld, weapon, look, sprite palette (3 NES colours), arena, title
CHAMPIONS = [
    ("KORR VEX", "DURGAL", "axe", Look((196, 140, 100), (90, 70, 50), (130, 110, 90), (150, 60, 30), 1.2, "horns", beard=True,
                                         accent=(220, 210, 180)), (0x0F, 0x00, 0x30), 0, "GRAVE-BREAKER"),
    ("SILA THRAE", "MYRR", "bow", Look((220, 190, 160), (40, 110, 60), (70, 130, 80), (220, 220, 200), 0.9, "hood",
                                         accent=(200, 230, 120)), (0x0F, 0x1A, 0x3A), 0, "SILENT ARROW"),
    ("OBRAN", "KESH-TOR", "sword", Look((140, 96, 70), (110, 30, 30), (90, 90, 100), (20, 20, 20), 1.15, "mask",
                                         accent=(230, 60, 40)), (0x0F, 0x16, 0x36), 0, "BOUND BLADE"),
    ("ZAHIRA", "SARN DUNES", "catty", Look((200, 150, 100), (190, 150, 90), (200, 170, 100), (30, 20, 20), 0.92, "hood",
                                         accent=(240, 200, 80)), (0x0F, 0x13, 0x33), 1, "DUNE VIPER"),
    ("MOGHUL RUST", "FERAL MOON", "revolver", Look((150, 110, 80), (120, 70, 40), (140, 80, 40), (90, 50, 20), 1.2, "none",
                                         beard=True, accent=(220, 120, 40)), (0x0F, 0x06, 0x26), 1, "THE IRON GUT"),
    ("VOSS", "HALCYON", "handgun", Look((180, 170, 160), (40, 60, 110), (120, 140, 180), (200, 200, 210), 1.0, "crest",
                                         accent=(80, 180, 240)), (0x0F, 0x02, 0x22), 1, "THE COLD STAR"),
    ("GREXX", "BOR-MAAL", "gatling", Look((110, 130, 100), (80, 80, 70), (100, 100, 110), (40, 50, 30), 1.35, "horns",
                                         accent=(200, 190, 150)), (0x0F, 0x0A, 0x2A), 2, "THE MOUNTAIN"),
    ("NYXARA", "THE VOID REACH", "laser", Look((170, 150, 200), (50, 30, 90), (90, 60, 150), (230, 230, 255), 0.95, "crest",
                                         accent=(200, 120, 255), glow=(240, 160, 255)), (0x0F, 0x14, 0x34), 2, "THE STARLESS"),
    ("BRUTUS KARG", "OSTRAKON", "axe", Look((200, 120, 90), (140, 20, 20), (120, 120, 130), (30, 10, 10), 1.3, "mohawk",
                                         beard=True, accent=(240, 80, 40)), (0x0F, 0x16, 0x27), 2, "THE RED RUIN"),
    ("KHAL-ZUR", "UNABARII", "laser", Look((90, 80, 110), (30, 30, 40), (60, 60, 80), (10, 10, 10), 1.25, "crown",
                                         cape=True, accent=(250, 210, 60), glow=(255, 80, 60)), (0x0F, 0x05, 0x38), 2, "LAST SOVEREIGN"),
]

PLAYER_WEAPONS = ["sword", "axe", "catty", "bow", "handgun", "revolver", "gatling", "laser"]

ENEMY_POSES = ["cover", "aim", "fire", "hit", "run0", "run1", "melee", "ko"]
ENEMY_SIZES = [(16, 32), (24, 48), (32, 64), (40, 80)]

# Player sprite palettes: 0 = skin & leather, 1 = cloth & steel
PLAYER_PALS = [(0, (0x07, 0x17, 0x37)), (1, (0x0F, 0x16, 0x10))]


def skel_for(name, weapon):
    if name.startswith("run"):
        return POSES["run"](0.0 if name == "run0" else 1.0, weapon)
    return POSES[name](0.0, weapon)


def render_player(pose_name, weapon, t=0.0, w=56, h=112):
    sk = POSES[pose_name](t, weapon)
    parts = body_parts(sk, VARRO, weapon)
    # Behind the right shoulder, a little above, looking forward and down
    view = v(-0.42, 1.0, -0.24)
    rgb, a = render(parts, view, (0, 0, 1), center=v(0.08, 0.0, 1.12), ppm=70.0, w=w, h=h,
                    light=(-0.5, -0.4, 0.8))
    return rgb, a


def render_enemy(look, pose_name, weapon, w, h):
    sk = skel_for(pose_name, weapon)
    parts = body_parts(sk, look, weapon)
    total_h = 2.02 * look.height
    ppm = h / total_h
    view = v(0.12, -1.0, -0.12)     # in front, slightly to its left and above
    cz = total_h * 0.5
    rgb, a = render(parts, view, (0, 0, 1), center=v(0.0, 0.0, cz), ppm=ppm, w=w, h=h,
                    light=(0.45, 0.65, 0.6))
    return rgb, a


def render_portrait(look, weapon, w=128, h=128):
    sk = POSES["aim"](0.0, weapon) if weapon not in ("sword", "axe") else POSES["victory"](0.0, weapon)
    parts = body_parts(sk, look, weapon)
    view = v(0.35, -1.0, -0.05)
    return render(parts, view, (0, 0, 1), center=v(0.0, 0.0, 1.42 * look.height), ppm=118.0 / look.height, w=w, h=h,
                  light=(0.55, 0.6, 0.6), ss=2)


if __name__ == "__main__":
    import sys
    from PIL import Image
    out = sys.argv[1] if len(sys.argv) > 1 else "fighters_preview.png"
    sheet = Image.new("RGB", (64 * 6, 120 * 2), (40, 40, 60))
    for i, (pn, wpn) in enumerate([("cover", "handgun"), ("aim", "handgun"), ("aim", "bow"), ("fire", "sword"),
                                   ("aim", "gatling"), ("victory", "sword"), ("run", "sword"), ("hit", "axe"),
                                   ("aim", "laser"), ("aim", "catty"), ("ko", "sword"), ("idle", "axe")]):
        rgb, a = render_player(pn, wpn)
        idx, cp = quantise(rgb, a, PLAYER_PALS)
        img = np.zeros((112, 56, 3), np.uint8)
        img[:] = (40, 40, 60)
        for (cx, cy), p in cp.items():
            cols = PLAYER_PALS[p][1]
            for y in range(cy * 16, cy * 16 + 16):
                for x in range(cx * 8, cx * 8 + 8):
                    if idx[y, x]:
                        img[y, x] = NES_RGB[cols[idx[y, x] - 1]]
        sheet.paste(Image.fromarray(img), ((i % 6) * 64, (i // 6) * 120))
    sheet = sheet.resize((sheet.width * 2, sheet.height * 2), Image.NEAREST)
    sheet.save(out)
    print("wrote", out)
