"""TITANS OF WAR — story panels and title logo, painted procedurally.

Each painter returns an RGB float image; build.py encodes it as ExGrafix
background tiles with automatically chosen palettes.
"""
import math
import os
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
from font import FONT_5X7  # noqa: E402

W = H = 128


def grid(w=W, h=H):
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    return x, y


def hash2(x, y):
    h = (x.astype(np.int64) * 374761393 + y.astype(np.int64) * 668265263) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((h ^ (h >> 16)) & 0xFFFF) / 65535.0


def vnoise(x, y):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = hash2(ix, iy), hash2(ix + 1, iy)
    c, d = hash2(ix, iy + 1), hash2(ix + 1, iy + 1)
    return (a + (b - a) * ux) + ((c + (d - c) * ux) - (a + (b - a) * ux)) * uy


def fbm(x, y, oct=4):
    s, amp, tot = 0.0, 0.5, 0.0
    for i in range(oct):
        s = s + amp * vnoise(x * (2 ** i) + i * 17.3, y * (2 ** i) - i * 9.1)
        tot += amp
        amp *= 0.5
    return s / tot


def stars(img, density=0.012, seed=1):
    x, y = grid(img.shape[1], img.shape[0])
    r = hash2(x + seed * 101, y + seed * 57)
    m = r < density
    b = 120 + 135 * hash2(x * 3 + seed, y * 7)
    img[m] = np.stack([b, b, b + 20], -1)[m].clip(0, 255)
    return img


def sphere(img, cx, cy, r, base, light=(-0.6, -0.5), band=None, crack=False, seed=0, atmo=None):
    x, y = grid(img.shape[1], img.shape[0])
    dx, dy = (x - cx) / r, (y - cy) / r
    d2 = dx * dx + dy * dy
    m = d2 <= 1.0
    dz = np.sqrt(np.clip(1 - d2, 0, 1))
    lx, ly = light
    lz = math.sqrt(max(0.0, 1 - lx * lx - ly * ly))
    ndl = np.clip(dx * lx + dy * ly + dz * lz, 0, 1)
    col = np.array(base, np.float32)[None, None, :] * (0.15 + 0.95 * ndl[..., None])
    if band is not None:
        bnd = 0.5 + 0.5 * np.sin(dy * band[0] + 2.5 * fbm(dx * 3 + seed, dy * 3))
        col = col * (0.75 + 0.35 * bnd[..., None])
    else:
        n = fbm(dx * 4 + seed, dy * 4 - seed)
        col = col * (0.7 + 0.55 * n[..., None])
    if crack:
        n = fbm(dx * 5 + seed, dy * 5, 5)
        vein = np.abs(n - 0.5) < 0.035
        col[vein] = np.array([255, 150, 40], np.float32)
        glow = np.abs(n - 0.5) < 0.07
        col[glow & ~vein] = col[glow & ~vein] * 0.4 + np.array([200, 60, 20], np.float32) * 0.6
    img[m] = col[m]
    if atmo is not None:
        rim = (d2 > 1.0) & (d2 < 1.12)
        img[rim] = img[rim] * 0.4 + np.array(atmo, np.float32) * 0.6
    return img


def poly(img, pts, col):
    from PIL import ImageDraw
    mask = Image.new("L", (img.shape[1], img.shape[0]), 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in pts], fill=255)
    m = np.array(mask) > 127
    img[m] = np.array(col, np.float32)
    return img


def ship(img, x, y, s, col=(70, 70, 90), glow=(255, 120, 40)):
    pts = [(x, y), (x + 34 * s, y - 6 * s), (x + 40 * s, y), (x + 34 * s, y + 6 * s)]
    poly(img, pts, col)
    poly(img, [(x + 14 * s, y - 2 * s), (x + 30 * s, y - 10 * s), (x + 32 * s, y - 3 * s)], tuple(c * 1.3 for c in col))
    for k in (-3, 3):
        cy = int(y + k * s)
        cx = int(x + 39 * s)
        img[max(0, cy - 1):cy + 2, cx:min(img.shape[1], cx + 3)] = glow
    return img


def panel_unbar():
    img = np.zeros((H, W, 3), np.float32)
    img[:] = (6, 4, 18)
    stars(img, 0.02)
    sphere(img, 86, 46, 38, (200, 140, 90), band=(9.0,), seed=3, atmo=(220, 170, 120))
    # Planetary ring
    x, y = grid()
    rx, ry = (x - 86) / 62, (y - 46) / 13
    ring = np.abs(np.sqrt(rx * rx + ry * ry) - 1.0) < 0.09
    front = y > 46
    img[ring & (front | ((x - 86) ** 2 / 38 ** 2 + (y - 46) ** 2 / 38 ** 2 > 1))] = (220, 200, 160)
    for i, (sx, sy, s) in enumerate([(4, 92, 1.4), (34, 108, 0.9), (60, 86, 0.7), (16, 70, 0.5), (84, 104, 0.55)]):
        ship(img, sx, sy, s)
    return img


def panel_fall():
    img = np.zeros((H, W, 3), np.float32)
    img[:] = (10, 2, 2)
    stars(img, 0.012, 2)
    sphere(img, 64, 70, 50, (110, 70, 50), crack=True, seed=7, atmo=(255, 100, 30))
    # Shattered chunks drifting away
    rng = np.random.default_rng(4)
    for i in range(14):
        a = rng.uniform(0, 2 * math.pi)
        d = rng.uniform(54, 70)
        cx, cy = 64 + math.cos(a) * d, 70 + math.sin(a) * d * 0.8
        r = rng.uniform(2, 5)
        sphere(img, cx, cy, r, (130, 80, 60), crack=True, seed=i)
    # Flare
    x, y = grid()
    d = np.sqrt((x - 40) ** 2 + (y - 40) ** 2)
    img += (np.clip(1 - d / 18, 0, 1) ** 2)[..., None] * np.array([255, 200, 120])
    return img.clip(0, 255)


def panel_worlds():
    img = np.zeros((H, W, 3), np.float32)
    img[:] = (4, 6, 20)
    stars(img, 0.018, 3)
    sphere(img, 26, 96, 20, (120, 180, 230), seed=1, atmo=(200, 230, 255))
    sphere(img, 66, 104, 17, (70, 160, 60), seed=2, atmo=(150, 230, 120))
    sphere(img, 104, 92, 19, (220, 110, 60), seed=5, atmo=(255, 170, 100))
    # Unbar dreadnought overhead with tractor beams
    poly(img, [(10, 22), (118, 14), (124, 24), (112, 34), (20, 34)], (60, 58, 76))
    poly(img, [(40, 14), (88, 8), (96, 16), (44, 20)], (80, 76, 100))
    for tx, px, py in ((34, 26, 80), (66, 66, 90), (98, 104, 76)):
        x, y = grid()
        t = np.clip((y - 34) / max(1, py - 34), 0, 1)
        cx = tx + (px - tx) * t
        beam = (np.abs(x - cx) < 1.5 + 5 * t) & (y > 34) & (y < py)
        img[beam] = img[beam] * 0.4 + np.array([255, 70, 60]) * 0.6
    for k in range(6):
        img[24 + (k % 2) * 4, 20 + k * 17:24 + k * 17] = (255, 200, 90)
    return img


def panel_ladder(arena_ppm):
    im = Image.open(arena_ppm).convert("RGB")
    # Centre crop of the tomb hall looking down the lane
    im = im.crop((32, 56, 224, 248 - 56)).resize((128, 128), Image.BILINEAR)
    return np.array(im, np.float32)


def panel_throne():
    img = np.zeros((H, W, 3), np.float32)
    x, y = grid()
    t = y / H
    img[:] = np.stack([150 + 80 * t, 30 + 40 * t, 20 + 10 * t], -1)
    sphere(img, 30, 26, 12, (230, 220, 200), seed=9)
    sphere(img, 96, 16, 6, (200, 140, 120), seed=4)
    # Dunes of dust and rubble
    ground = 92 + 6 * np.sin(x * 0.07) + 4 * fbm(x * 0.05, 0.0)
    m = y > ground
    img[m] = np.stack([110 + 40 * fbm(x * 0.2, y * 0.2), 70 + 20 * fbm(x * 0.2, y * 0.2), 40 + 0 * x], -1)[m]
    # Broken columns
    for cx, h in ((12, 40), (112, 30), (100, 18)):
        poly(img, [(cx - 5, 100), (cx + 5, 100), (cx + 4, 100 - h), (cx - 4, 100 - h + 4)], (150, 120, 90))
    # Stepped dais and throne silhouette
    poly(img, [(30, 104), (98, 104), (92, 96), (36, 96)], (60, 40, 30))
    poly(img, [(40, 96), (88, 96), (84, 90), (44, 90)], (70, 46, 34))
    poly(img, [(50, 90), (78, 90), (76, 74), (52, 74)], (40, 26, 22))
    poly(img, [(52, 76), (76, 76), (74, 40), (64, 32), (54, 40)], (30, 20, 18))
    poly(img, [(58, 44), (70, 44), (64, 36)], (220, 170, 60))
    return img.clip(0, 255)


def panel_champions(portraits):
    """Three champion busts against a burning sky."""
    img = np.zeros((H, W, 3), np.float32)
    x, y = grid()
    img[:] = np.stack([60 + 120 * (y / H), 20 + 30 * (y / H), 30 + 0 * x], -1)
    for (rgb, a), ox, oy, sc in ((portraits[6], -34, 16, 1.0), (portraits[2], 34, 16, 1.0), (portraits[9], 0, 0, 1.0)):
        im = np.where(a[..., None], rgb, 0)
        m = a
        sh = im.shape
        for yy in range(sh[0]):
            ty = yy + oy
            if ty >= H:
                break
            for_x = np.arange(sh[1]) + ox
            ok = (for_x >= 0) & (for_x < W) & m[yy]
            img[ty, for_x[ok]] = im[yy, ok]
    return img


def panel_portrait(portrait, bg=(30, 24, 40)):
    rgb, a = portrait
    img = np.zeros((H, W, 3), np.float32)
    x, y = grid()
    img[:] = np.stack([bg[0] + 30 * (y / H), bg[1] + 10 * (y / H), bg[2] + 0 * x], -1)
    img[a] = rgb[a]
    return img


def title_logo():
    """'TITANS' over 'OF WAR' in chiselled bronze capitals: 256 x 96."""
    w, h = 256, 96
    img = np.zeros((h, w, 3), np.float32)

    def blit(text, x0, y0, sc):
        for i, ch in enumerate(text):
            g = FONT_5X7.get(ch)
            if not g:
                continue
            for ry in range(7):
                for rx in range(5):
                    if g[ry][rx] == "1":
                        X0, Y0 = x0 + i * 6 * sc + rx * sc, y0 + ry * sc
                        for yy in range(sc):
                            for xx in range(sc):
                                t = (ry * sc + yy) / (7 * sc)
                                edge = xx == 0 or yy == 0
                                low = xx == sc - 1 or yy == sc - 1
                                c = np.array([255, 210, 120]) * (1.15 - 0.6 * t)
                                if edge:
                                    c = np.array([255, 240, 200])
                                if low:
                                    c = c * 0.45
                                img[Y0 + yy, X0 + xx] = c

    blit("TITANS", 20, 2, 6)
    blit("OF WAR", 74, 50, 5)
    # Dark outline
    a = img.sum(-1) > 0
    pad = np.pad(a, 1)
    ring = (~a) & (pad[:-2, 1:-1] | pad[2:, 1:-1] | pad[1:-1, :-2] | pad[1:-1, 2:])
    img[ring] = (60, 20, 10)
    return img.clip(0, 255)
