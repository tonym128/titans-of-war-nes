"""TITANS OF WAR — asset packer.

Inputs : gen/arena*_tiles.bin, gen/arena*_views.bin, gen/arenas.json (tools/render_arenas.c)
         gen/sprites.pkl (tools/build_sprites.py)
Outputs: gen/chr.bin        1 MiB CHR-ROM: 4 quarters of 256 KiB
         gen/views.bin      arena screens, 4 per 8 KiB PRG bank (NT + ExRAM bytes)
         gen/panels.bin     story panels, portraits and the title logo
         gen/proj.bin       enemy screen positions for every arena view
         gen/fixed_data.inc tables for the fixed bank
         gen/game_data.inc  sprite tables for the gameplay bank
         gen/sound_data.inc music
CHR quarter layout: arena q (0..2) = [font 4K][arena tiles][enemy sprite banks]
                    quarter 3      = [font 4K][panel tiles][player frames][FX]
"""
import json
import os
import pickle
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
from font import FONT_5X7  # noqa: E402
import fighters as F  # noqa: E402
import panels as PN  # noqa: E402
from music_gen import nes_period_table, build_songs  # noqa: E402

Q = 256 * 1024
TILE = 16
NES_RGB = np.array(F.NES_RGB, np.float32)

# Banks (8 KiB PRG). Keep in sync with src/constants.inc.
VIEWS_PER_BANK = 4
VIEW_BYTES = 1920
PANEL_BANKS = 2

WEAPONS = [
    # name, dmg, travel frames, cooldown, fx sprite, spread
    ("SWORD", 34, 0, 22, 0, 0),
    ("AXE", 24, 14, 30, 7, 2),
    ("CATTY", 7, 9, 12, 6, 3),
    ("BOW", 18, 11, 26, 5, 1),
    ("HANDGUN", 9, 4, 10, 2, 2),
    ("REVOLVER", 20, 4, 24, 2, 1),
    ("GATLING", 4, 3, 3, 2, 6),
    ("LASER", 13, 1, 14, 9, 0),
]
WEAPON_INDEX = {n.lower(): i for i, (n, *_r) in enumerate(WEAPONS)}
# Weapons Varro can carry in each arena (bit mask over WEAPONS)
ARENA_LOADOUT = [0b00001111, 0b00111111, 0b11111111]

# Champion AI: hp, hide frames, expose frames, shots per pop, frames between shots,
# shot damage, shot travel frames, charge chance (0..255), move chance (0..255), accuracy (0..255)
CHAMP_AI = [
    (90, 70, 60, 1, 30, 10, 18, 90, 60, 150),     # Korr Vex: throws axes, charges often
    (100, 90, 70, 1, 40, 12, 14, 10, 50, 200),    # Sila Thrae: patient archer
    (120, 60, 40, 1, 30, 9, 12, 160, 70, 140),    # Obran: blade charger
    (110, 50, 70, 4, 10, 4, 10, 20, 110, 170),    # Zahira: catty pebble storm
    (140, 60, 60, 6, 9, 7, 5, 40, 60, 160),       # Moghul Rust: six-shooter
    (140, 40, 50, 3, 12, 6, 5, 20, 150, 190),     # Voss: mobile gunslinger
    (200, 70, 90, 16, 3, 3, 5, 30, 40, 120),      # Grexx: gatling wall
    (170, 60, 50, 1, 30, 14, 2, 30, 120, 210),    # Nyxara: laser sniper
    (220, 50, 50, 1, 26, 12, 16, 150, 80, 160),   # Brutus Karg: axes + charges
    (240, 45, 60, 3, 16, 12, 2, 90, 110, 210),    # Khal-Zur: everything (+80 hp in fight.s)
]
CHAMP_QUOTE = [
    "YOUR BONES WILL LINE THIS TOMB.",
    "YOU WILL NEVER SEE THE ARROW.",
    "MY CHAINS BROKE. YOURS WILL TOO.",
    "THE SAND REMEMBERS EVERY FOOL.",
    "SIX SHOTS. ONE FOR EACH OF YOU.",
    "COLD STAR. COLD STEEL. COLD GRAVE.",
    "I AM THE MOUNTAIN. CLIMB ME.",
    "THE VOID HAS ALREADY TAKEN YOU.",
    "OSTRAKON BURNED FOR ME. SO WILL YOU.",
    "I WON THE LAST LADDER. KNEEL.",
]
STORY = [
    ("unbar", "FOR TEN THOUSAND YEARS THE UNBAR RULED THE STARS. THEIR FLEETS BLOTTED OUT WHOLE SUNS."),
    ("fall", "THEN THE LAST EMPEROR FELL, AND HIS CROWN WORLD UNABARII WAS CRUSHED TO DUST AND ASH."),
    ("worlds", "THE UNBAR DO NOT BREED KINGS. THEY TAKE THEM, FROM THE BARBARIAN WORLDS THEY CONQUERED."),
    ("champions", "TEN CHAMPIONS WERE TORN FROM TEN WORLDS AND CAST DOWN INTO THE RUINS OF UNABARII."),
    ("ladder", "THE LADDER OF TITANS: THE TOMB OF KINGS, THE GLASS DESERT, THE SPINE OF THE WORLD."),
    ("throne", "ONLY ONE CAN SURVIVE. ONLY ONE CAN RULE. THE THRONE WAITS IN THE DUST."),
    ("varro", "YOU ARE VARRO OF KESH. RISE FROM THE DUST, BARBARIAN, AND LEAD THE UNBAR INTO THE DARK."),
]
SCROLLER = ("      TITANS OF WAR  *  A SAGA OF THE UNBAR  *  TEN WORLDS  *  TEN CHAMPIONS  *  ONE THRONE  *  "
            "RISEN FROM THE DUST OF A CRUSHED CIVILISATION  *  ONLY ONE CAN SURVIVE  *  "
            "ENGINE: COLOSSUS ZERO 3D  *  3D LOOK INSPIRED BY BX3D  *      ")
assert len(SCROLLER) < 250, len(SCROLLER)
ENDING = ("THE LAST TITAN FALLS. THE UNBAR KNEEL. VARRO OF KESH TAKES THE DUST THRONE, "
          "AND THE FLEETS TURN TO THE DARK.")
TEXT_COLS = 14


# ---------------------------------------------------------------------------
# Tiles
# ---------------------------------------------------------------------------
def encode_tile(px):
    """px: 8x8 array of 0..3 -> 16-byte NES tile."""
    out = bytearray(16)
    for r in range(8):
        lo = hi = 0
        for c in range(8):
            v = int(px[r][c])
            lo = (lo << 1) | (v & 1)
            hi = (hi << 1) | ((v >> 1) & 1)
        out[r] = lo
        out[r + 8] = hi
    return bytes(out)


def glyph_px(ch):
    g = FONT_5X7.get(ch)
    px = np.zeros((8, 8), np.uint8)
    if not g:
        return px
    for ry in range(7):
        for rx in range(5):
            if g[ry][rx] == "1":
                px[ry + 1, rx + 2] = max(px[ry + 1, rx + 2], 1)     # drop shadow
    for ry in range(7):
        for rx in range(5):
            if g[ry][rx] == "1":
                px[ry, rx + 1] = 3
    return px


def build_font():
    """256 tiles. $00 blank, $01-$03 HP bar, $04 rule, $20-$5F text,
    $60-$9F tall glyph tops, $A0-$DF tall glyph bottoms (scroller)."""
    tiles = [bytes(16)] * 256
    pat = lambda rows: encode_tile([[{'.': 0, '1': 1, '2': 2, '3': 3}[c] for c in r] for r in rows])
    tiles[0x01] = pat(["........", "33333333", "32222223", "32222223", "32222223", "31111113", "11111111", "........"])
    tiles[0x02] = pat(["........", "11111111", "1......1", "1......1", "1......1", "1......1", "11111111", "........"])
    tiles[0x03] = pat(["........", "33331111", "32221..1", "32221..1", "32221..1", "31111..1", "11111111", "........"])
    tiles[0x04] = pat(["........", "........", "........", "33333333", "11111111", "........", "........", "........"])
    for code in range(0x20, 0x60):
        ch = chr(code)
        tiles[code] = encode_tile(glyph_px(ch))
        g = FONT_5X7.get(ch)
        tall = np.zeros((16, 8), np.uint8)
        if g:
            for ry in range(7):
                for rx in range(5):
                    if g[ry][rx] == "1":
                        for k in range(2):
                            y = 1 + ry * 2 + k
                            if y + 1 < 16:
                                tall[y + 1, rx + 2] = max(tall[y + 1, rx + 2], 1)
            for ry in range(7):
                for rx in range(5):
                    if g[ry][rx] == "1":
                        for k in range(2):
                            y = 1 + ry * 2 + k
                            tall[y, rx + 1] = 3 if y < 8 else 2
        tiles[0x40 + code] = encode_tile(tall[:8])
        tiles[0x80 + code] = encode_tile(tall[8:])
    return b"".join(tiles)


def build_fx():
    """32 8x16 FX sprites (palette: 1 red, 2 orange, 3 white)."""
    S = {}
    S[0] = ["................", "......33........", "......33........", "......33........", "................",
            "33333.....33333.", "................", "......33........", "......33........", "......33........",
            "................", "................", "................", "................", "................", "................"]
    # Crosshair drawn as two 8x16 halves from one 16x16 pattern
    # (drawn with sprite palette 1: 1 = black border, 3 = light grey reticle)
    cross = ["......111.......",
             "......131.......",
             ".....11311......",
             "....1333331.....",
             "...131.3.131....",
             ".1131..3..1311..",
             "1333333.3333331.",
             ".1131..3..1311..",
             "...131.3.131....",
             "....1333331.....",
             ".....11311......",
             "......131.......",
             "......111.......",
             "................",
             "................",
             "................"]
    S[0] = [r[:8] for r in cross]
    S[1] = [r[8:] for r in cross]
    blank = ["........"] * 16
    S[2] = blank[:6] + ["...33...", "..3333..", "..3333..", "...33..."] + blank[:6]                  # bullet
    S[3] = blank[:6] + ["...22...", "..2332..", "..2332..", "...22..."] + blank[:6]                  # shot far
    S[4] = blank[:4] + ["..1111..", ".122221.", "12233221", "12333321", "12333321", "12233221",
                        ".122221.", "..1111.."] + blank[:4]                                          # shot near
    S[5] = ["...3....", "..333...", "...3....", "...2....", "...2....", "...2....", "...2....", "...2....",
            "...2....", "...2....", "...2....", "..121...", ".1.2.1..", "...2....", "........", "........"]  # arrow
    S[6] = blank[:6] + ["...11...", "..1221..", "..1221..", "...11..."] + blank[:6]                  # stone
    S[7] = ["........", ".3333...", "333332..", "3333.2..", ".33..2..", ".....2..", ".....2..", ".....2..",
            ".....2..", ".....2..", ".....2..", "........", "........", "........", "........", "........"]  # axe 0
    S[8] = ["........", "........", "........", "........", "22222333", "....3333", "....3333", ".....33.",
            "........", "........", "........", "........", "........", "........", "........", "........"]  # axe 1
    S[9] = ["...11...", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..",
            "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "...11..."]  # laser
    S[10] = blank[:4] + ["..3..3..", "3.2332.3", ".233332.", "33333333", ".233332.", "3.2332.3", "..3..3..",
                         "........"] + blank[:4]                                                    # muzzle
    S[11] = blank[:5] + ["3..3..3.", ".3.3.3..", "..333...", "333.333.", "..333...", ".3.3.3..", "3..3..3."] + blank[:4]
    S[12] = blank[:4] + ["1..1..1.", ".1121...", "..1211..", "1121211.", ".11211..", "..121...", ".1..1.1.",
                         "........"] + blank[:4]                                                    # hit
    S[13] = ["...11...", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "..1331..", "...11...",
             "........", "...11...", "..1331..", "...11...", "........", "........", "........", "........"]  # alert !
    S[14] = ["3.......", ".3......", "..3.....", "...3....", "....3...", ".....3..", "......3.", ".......3",
             "......3.", ".....3..", "....3...", "...3....", "..3.....", ".3......", "3.......", "........"]  # parry
    out = bytearray(1024)
    for k, rows in S.items():
        px = np.array([[{'.': 0, '1': 1, '2': 2, '3': 3}[c] for c in r] for r in rows], np.uint8)
        out[k * 32:k * 32 + 16] = encode_tile(px[:8])
        out[k * 32 + 16:k * 32 + 32] = encode_tile(px[8:])
    return bytes(out)


def cells_8x16(idx, cols, rows):
    """Split an index image into 8x16 cells; returns list of (tile pair bytes, nonempty)."""
    out = []
    for r in range(rows):
        for c in range(cols):
            cell = idx[r * 16:(r + 1) * 16, c * 8:(c + 1) * 8]
            out.append((encode_tile(cell[:8]) + encode_tile(cell[8:]), bool(cell.any())))
    return out


# ---------------------------------------------------------------------------
# Background panel encoder with automatic palettes
# ---------------------------------------------------------------------------
USABLE = [c for c in range(64) if (c & 0x0F) not in (0x0D, 0x0E, 0x0F) or c == 0x0F]


def cdist(a, b):
    rm = (a[..., 0] + b[..., 0]) * 0.5
    d = a - b
    return ((512 + rm) * d[..., 0] ** 2) / 256 + 4 * d[..., 1] ** 2 + ((767 - rm) * d[..., 2] ** 2) / 256


def nearest_nes(rgb, cand):
    cols = NES_RGB[cand]
    d = np.stack([cdist(rgb, np.broadcast_to(c, rgb.shape)) for c in cols], -1)
    return np.array(cand)[np.argmin(d, -1)]


BAYER = np.array([[-0.47, 0.03, -0.34, 0.16], [0.28, -0.22, 0.41, -0.09],
                  [-0.28, 0.22, -0.41, 0.09], [0.47, -0.03, 0.34, -0.16]], np.float32)


def tile_err(tile_rgb, pal):
    """Error of quantising an (8,8,3) tile to palette pal (4 NES indices)."""
    cols = NES_RGB[list(pal)]
    d = np.stack([cdist(tile_rgb, np.broadcast_to(c, tile_rgb.shape)) for c in cols], -1)
    return float(d.min(-1).sum())


def choose_palettes(img, fixed0=(0x0F, 0x00, 0x10, 0x30)):
    """Pick BG palettes 1..3 (colour 0 = $0F) for an image; palette 0 is the font's."""
    h, w, _ = img.shape
    tiles = [img[y:y + 8, x:x + 8] for y in range(0, h, 8) for x in range(0, w, 8)]
    cand_set = {}
    for t in tiles:
        q = nearest_nes(t.reshape(-1, 3), USABLE).ravel()
        vals, cnt = np.unique(q[q != 0x0F], return_counts=True)
        top = tuple(sorted(int(v) for v in vals[np.argsort(-cnt)][:3]))
        while len(top) < 3:
            top = top + (0x0F,)
        cand_set[top] = cand_set.get(top, 0) + 1
    cands = sorted(cand_set, key=lambda k: -cand_set[k])[:60]
    cands = [(0x0F,) + c for c in cands]
    errs = np.array([[tile_err(t, c) for t in tiles] for c in cands])
    base = np.array([tile_err(t, fixed0) for t in tiles])
    chosen = []
    cur = base.copy()
    for _ in range(3):
        gains = [(cur - np.minimum(cur, errs[i])).sum() if i not in chosen else -1 for i in range(len(cands))]
        i = int(np.argmax(gains))
        chosen.append(i)
        cur = np.minimum(cur, errs[i])
    pals = [list(fixed0)] + [list(cands[i]) for i in chosen]
    return pals


class TilePool:
    def __init__(self, base_tile, limit):
        self.tiles = []
        self.index = {}
        self.base = base_tile
        self.limit = limit
        self.add(bytes(16))

    def add(self, t):
        if t in self.index:
            return self.index[t]
        if len(self.tiles) >= self.limit:
            raise SystemExit("tile pool overflow")
        self.index[t] = self.base + len(self.tiles)
        self.tiles.append(t)
        return self.index[t]


def encode_panel(img, pool, pals=None, dither=10.0):
    h, w, _ = img.shape
    if pals is None:
        pals = choose_palettes(img)
    yy, xx = np.mgrid[0:h, 0:w]
    dimg = np.clip(img + (BAYER[yy & 3, xx & 3] * dither)[..., None], 0, 255)
    nt, ex = [], []
    for ty in range(h // 8):
        for tx in range(w // 8):
            t = img[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8]
            td = dimg[ty * 8:ty * 8 + 8, tx * 8:tx * 8 + 8]
            best = None
            for p, pal in enumerate(pals):
                e = tile_err(t, pal)
                if best is None or e < best[0]:
                    best = (e, p)
            p = best[1]
            cols = NES_RGB[pals[p]]
            d = np.stack([cdist(td, np.broadcast_to(c, td.shape)) for c in cols], -1)
            k = np.argmin(d, -1)
            gid = pool.add(encode_tile(k))
            nt.append(gid & 0xFF)
            ex.append((p << 6) | ((gid >> 8) & 0x3F))
    return bytes(nt), bytes(ex), pals


def wrap(text, cols):
    lines, cur = [], ""
    for word in text.split():
        if len(cur) + len(word) + (1 if cur else 0) > cols:
            lines.append(cur)
            cur = word
        else:
            cur = (cur + " " + word) if cur else word
    if cur:
        lines.append(cur)
    return lines


def fmt_bytes(data, label=None, per=16):
    s = f"{label}:\n" if label else ""
    data = bytes(data)
    for i in range(0, len(data), per):
        s += "    .byte " + ",".join(f"${b:02X}" for b in data[i:i + per]) + "\n"
    return s


def asciiz(text):
    return bytes(ord(c) for c in text) + b"\x00"


# ---------------------------------------------------------------------------
def main():
    chr_rom = bytearray(4 * Q)
    font = build_font()
    for q in range(4):
        chr_rom[q * Q:q * Q + 4096] = font

    arenas = json.load(open("gen/arenas.json"))["arenas"]
    sprites = pickle.load(open("gen/sprites.pkl", "rb"))
    fixed = []
    game = []

    # ---- Arena screens ----
    views = bytearray()
    view_dir = []
    tile_end = []
    for a, ar in enumerate(arenas):
        tiles = open(f"gen/arena{a}_tiles.bin", "rb").read()
        n = len(tiles) // 16
        # Slot 0 of every 4 KiB bank stays blank: the cover-dash camera pan uses
        # MMC5 fill nametables (tile 0), and ExGrafix takes the bank per position.
        remap = np.array([256 + (k // 255) * 256 + 1 + (k % 255) for k in range(n)], np.int32)
        for k in range(n):
            g0 = a * Q + int(remap[k]) * 16
            chr_rom[g0:g0 + 16] = tiles[k * 16:(k + 1) * 16]
        tile_end.append(int(remap[-1]) + 1)
        n = tile_end[-1] - 256
        raw = open(f"gen/arena{a}_views.bin", "rb").read()
        for vi in range(9):
            off = vi * (960 * 3)
            tid = np.frombuffer(raw[off:off + 1920], np.uint16)
            tpal = raw[off + 1920:off + 2880]
            g = remap[tid.astype(np.int32)]
            nt = bytearray(int(x) & 0xFF for x in g)
            ex = bytearray(((tpal[i] & 3) << 6) | ((int(g[i]) >> 8) & 0x3F) for i in range(960))
            for i in range(32 * 3):          # HUD rows 0..2: blank font tiles
                nt[i] = 0x00
                ex[i] = 0x00
            gv = a * 9 + vi
            bank = gv // VIEWS_PER_BANK
            addr = 0xA000 + (gv % VIEWS_PER_BANK) * VIEW_BYTES
            view_dir.append((bank, addr))
            pad_to = bank * 8192 + (gv % VIEWS_PER_BANK) * VIEW_BYTES
            views.extend(b"\x00" * (pad_to - len(views)))
            views.extend(nt + ex)
        print(f"  Arena {a} {ar['name']}: {n} tiles ({(256 + n) * 16 // 1024} KiB of quarter {a})")
    views.extend(b"\x00" * (-len(views) % 8192))
    open("gen/views.bin", "wb").write(views)
    n_view_banks = len(views) // 8192

    fixed.append("; ---- arena screens ----\n")
    fixed.append(f"VIEW_BANKS = {n_view_banks}\n")
    fixed.append("view_bank:\n    .byte " + ",".join(str(b) for b, _ in view_dir) + "\n")
    fixed.append("view_lo:\n    .byte " + ",".join(f"<${a:04X}" for _, a in view_dir) + "\n")
    fixed.append("view_hi:\n    .byte " + ",".join(f">${a:04X}" for _, a in view_dir) + "\n")
    pal_bytes = bytearray()
    for ar in arenas:
        pal_bytes.extend(ar["pal"])
    fixed.append(fmt_bytes(pal_bytes, "arena_bg_pal"))

    # ---- Enemy sprite banks (1 KiB each), in their arena's quarter ----
    champ_base = []
    masks = bytearray()
    for c, ch in enumerate(F.CHAMPIONS):
        a = ch[5]
        start_tile = (tile_end[a] + 63) // 64 * 64
        base_kb = a * 256 + start_tile // 64
        champ_base.append(base_kb)
        for p, pose in enumerate(F.ENEMY_POSES):
            bank_a = bytearray(1024)
            bank_b = bytearray(1024)
            for s in range(4):
                w, h = F.ENEMY_SIZES[s]
                idx = sprites["enemy"][(c, pose, s)]
                cells = cells_8x16(idx, w // 8, h // 16)
                bits = 0
                tile_off = (0, 8, 26, 0)[s]
                dst = bank_b if s == 3 else bank_a
                for k, (data, used) in enumerate(cells):
                    dst[(tile_off + k * 2) * 16:(tile_off + k * 2) * 16 + 32] = data
                    if used:
                        bits |= 1 << k
                masks.extend(bits.to_bytes(4, "little"))
            kb = base_kb + p * 2
            chr_rom[kb * 1024:kb * 1024 + 1024] = bank_a
            chr_rom[(kb + 1) * 1024:(kb + 1) * 1024 + 1024] = bank_b
        tile_end[a] = start_tile + len(F.ENEMY_POSES) * 2 * 64
        if tile_end[a] > 16384:
            raise SystemExit(f"quarter {a} overflow")
    for a in range(3):
        print(f"  Quarter {a}: {tile_end[a] * 16 // 1024} KiB used")

    # ---- Quarter 3: panels, player frames, FX ----
    pool = TilePool(3 * 16384 + 256, 16384 - 256 - 64 * 30)
    panel_bin = bytearray()
    panel_dir = []

    def add_panel(name, img, pals=None):
        nt, ex, pals = encode_panel(img, pool, pals)
        h, w = img.shape[0] // 8, img.shape[1] // 8
        blob = nt + ex + bytes(sum(pals, []))
        bank = len(panel_bin) // 8192
        if (len(panel_bin) % 8192) + len(blob) > 8192:
            panel_bin.extend(b"\x00" * (-len(panel_bin) % 8192))
            bank = len(panel_bin) // 8192
        addr = 0xA000 + len(panel_bin) % 8192
        panel_bin.extend(blob)
        panel_dir.append((name, bank, addr, w, h))
        return len(panel_dir) - 1

    portraits = sprites["portraits"]
    panel_ids = {}
    panel_ids["title"] = add_panel("title", PN.title_logo(),
                                   [[0x0F, 0x00, 0x10, 0x30], [0x0F, 0x07, 0x17, 0x27], [0x0F, 0x17, 0x27, 0x37],
                                    [0x0F, 0x06, 0x27, 0x38]])
    painters = {
        "unbar": PN.panel_unbar, "fall": PN.panel_fall, "worlds": PN.panel_worlds,
        "ladder": lambda: PN.panel_ladder("gen/arena0_view4.ppm"), "throne": PN.panel_throne,
        "champions": lambda: PN.panel_champions(portraits),
        "varro": lambda: PN.panel_portrait(portraits[10], (40, 20, 10)),
    }
    for key, _ in STORY:
        panel_ids[key] = add_panel(key, painters[key]())
    for c in range(len(F.CHAMPIONS)):
        panel_ids[f"champ{c}"] = add_panel(f"champ{c}", PN.panel_portrait(portraits[c]))
    print(f"  Panels: {len(panel_dir)} using {len(pool.tiles)} tiles, {len(panel_bin)} bytes")
    if len(panel_bin) > PANEL_BANKS * 8192:
        raise SystemExit("panel data overflow")
    panel_bin.extend(b"\x00" * (PANEL_BANKS * 8192 - len(panel_bin)))
    open("gen/panels.bin", "wb").write(panel_bin)
    for i, t in enumerate(pool.tiles):
        chr_rom[(pool.base + i) * 16:(pool.base + i) * 16 + 16] = t
    q3_tile = pool.base + len(pool.tiles)

    # Player frames: 2 KiB each, 7x7 cells of 8x16
    q3_tile = (q3_tile + 127) // 128 * 128
    player_kb = q3_tile // 64
    pf_attr = bytearray()
    for f, (idx, cellpal) in enumerate(sprites["player"]):
        cells = cells_8x16(idx, 7, 7)
        blk = bytearray(2048)
        for k, (data, used) in enumerate(cells):
            blk[k * 32:k * 32 + 32] = data
            pf_attr.append(cellpal.get((k % 7, k // 7), 0) if used else 0xFF)
        kb = player_kb + f * 2
        chr_rom[kb * 1024:kb * 1024 + 2048] = blk
    q3_tile += len(sprites["player"]) * 128
    fx_kb = q3_tile // 64
    chr_rom[fx_kb * 1024:fx_kb * 1024 + 1024] = build_fx()
    q3_tile += 64
    print(f"  Quarter 3: {q3_tile * 16 // 1024 - 3 * 256} KiB used (player frames at 1K bank {player_kb}, FX at {fx_kb})")
    if q3_tile > 4 * 16384:
        raise SystemExit("quarter 3 overflow")
    open("gen/chr.bin", "wb").write(chr_rom)

    # ---- Projections ----
    PROJ_REC = 48               # bytes per champion spot per view (6 per view)
    proj = bytearray()

    def sz(h):
        return int(max(0, min(3, round((h - 32) / 16))))

    for a, ar in enumerate(arenas):
        for vw in ar["views"]:
            for nd in vw["nodes"]:
                ex_, ey, eh = nd["ex"], nd["ey"], nd["eh"]
                nx, ny, nh = nd["nx"], nd["ny"], nd["nh"]
                vis = (1 if 12 <= ex_ <= 244 else 0) | (2 if 12 <= nx <= 244 else 0)
                rec = [int(max(0, min(255, round(ex_)))), int(max(0, min(239, round(ey)))), sz(eh),
                       int(max(0, min(255, round(nx)))), int(max(0, min(239, round(ny)))), sz(nh),
                       int(max(0, min(239, round(nd["cy"])))), vis]
                for (px, py, ph, _) in nd["path"]:
                    rec += [int(max(0, min(255, round(px)))), int(max(0, min(239, round(py)))), sz(ph)]
                # occlusion lines (screen row below which nearer scenery hides
                # the champion; 255 = none): exposed spot, then each charge step
                rec += [nd["eo"]] + [st[3] for st in nd["path"]]
                rec += [0] * (PROJ_REC - len(rec))
                assert len(rec) == PROJ_REC
                proj.extend(rec)
    assert len(proj) <= 8192, len(proj)
    proj.extend(b"\x00" * (8192 - len(proj)))
    open("gen/proj.bin", "wb").write(proj)

    # ---- Fixed-bank tables ----
    fixed.append("; ---- panels: bank, address, width, height ----\n")
    fixed.append(f"PANEL_COUNT = {len(panel_dir)}\n")
    for k, v in panel_ids.items():
        fixed.append(f"PANEL_{k.upper()} = {v}\n")
    fixed.append("panel_bank:\n    .byte " + ",".join(str(p[1]) for p in panel_dir) + "\n")
    fixed.append("panel_lo:\n    .byte " + ",".join(f"<${p[2]:04X}" for p in panel_dir) + "\n")
    fixed.append("panel_hi:\n    .byte " + ",".join(f">${p[2]:04X}" for p in panel_dir) + "\n")
    fixed.append("panel_w:\n    .byte " + ",".join(str(p[3]) for p in panel_dir) + "\n")
    fixed.append("panel_h:\n    .byte " + ",".join(str(p[4]) for p in panel_dir) + "\n")

    fixed.append("; ---- sprite CHR (1 KiB bank numbers) ----\n")
    fixed.append(f"PLAYER_KB = {player_kb}\nFX_KB = {fx_kb}\n")
    fixed.append(f"PLAYER_FRAMES = {len(sprites['player'])}\n")
    fixed.append("champ_kb_lo:\n    .byte " + ",".join(f"<{b}" for b in champ_base) + "\n")
    fixed.append("champ_kb_hi:\n    .byte " + ",".join(f">{b}" for b in champ_base) + "\n")

    fixed.append("; ---- champions ----\n")
    fixed.append(f"NUM_CHAMPS = {len(F.CHAMPIONS)}\n")
    fixed.append("champ_arena:\n    .byte " + ",".join(str(c[5]) for c in F.CHAMPIONS) + "\n")
    fixed.append("champ_weapon:\n    .byte " + ",".join(str(WEAPON_INDEX[c[2]]) for c in F.CHAMPIONS) + "\n")
    fixed.append("champ_pal:\n    .byte " + ",".join(",".join(f"${x:02X}" for x in c[4]) for c in F.CHAMPIONS) + "\n")
    for k, field in enumerate(["hp", "hide", "expose", "burst", "gap", "dmg", "travel", "charge", "move", "acc"]):
        fixed.append(f"ai_{field}:\n    .byte " + ",".join(str(ai[k]) for ai in CHAMP_AI) + "\n")
    for k, lab in ((0, "name"), (6, "title"), (1, "home")):
        for c, ch in enumerate(F.CHAMPIONS):
            fixed.append(fmt_bytes(asciiz(ch[k]), f"champ_{lab}_{c}"))
        fixed.append(f"champ_{lab}_lo:\n    .byte " + ",".join(f"<champ_{lab}_{c}" for c in range(len(F.CHAMPIONS))) + "\n")
        fixed.append(f"champ_{lab}_hi:\n    .byte " + ",".join(f">champ_{lab}_{c}" for c in range(len(F.CHAMPIONS))) + "\n")
    for c, qte in enumerate(CHAMP_QUOTE):
        fixed.append(fmt_bytes(asciiz("\n".join(wrap('"' + qte + '"', TEXT_COLS))).replace(b"\n", b"\x0A"), f"champ_quote_{c}"))
    fixed.append("champ_quote_lo:\n    .byte " + ",".join(f"<champ_quote_{c}" for c in range(len(F.CHAMPIONS))) + "\n")
    fixed.append("champ_quote_hi:\n    .byte " + ",".join(f">champ_quote_{c}" for c in range(len(F.CHAMPIONS))) + "\n")

    fixed.append("; ---- weapons ----\n")
    for i, w in enumerate(WEAPONS):
        fixed.append(fmt_bytes(asciiz(w[0]), f"weapon_name_{i}"))
    fixed.append("weapon_name_lo:\n    .byte " + ",".join(f"<weapon_name_{i}" for i in range(len(WEAPONS))) + "\n")
    fixed.append("weapon_name_hi:\n    .byte " + ",".join(f">weapon_name_{i}" for i in range(len(WEAPONS))) + "\n")
    for k, field in enumerate(["dmg", "travel", "cool", "fx", "spread"]):
        fixed.append(f"weapon_{field}:\n    .byte " + ",".join(str(w[k + 1]) for w in WEAPONS) + "\n")
    fixed.append("arena_loadout:\n    .byte " + ",".join(f"%{m:08b}" for m in ARENA_LOADOUT) + "\n")
    for a, ar in enumerate(arenas):
        fixed.append(fmt_bytes(asciiz(ar["name"]), f"arena_name_{a}"))
    fixed.append("arena_name_lo:\n    .byte " + ",".join(f"<arena_name_{a}" for a in range(3)) + "\n")
    fixed.append("arena_name_hi:\n    .byte " + ",".join(f">arena_name_{a}" for a in range(3)) + "\n")

    fixed.append("; ---- story ----\n")
    fixed.append(f"STORY_PAGES = {len(STORY)}\n")
    for i, (key, text) in enumerate(STORY):
        fixed.append(fmt_bytes(asciiz("\n".join(wrap(text, TEXT_COLS))).replace(b"\n", b"\x0A"), f"story_text_{i}"))
    fixed.append("story_text_lo:\n    .byte " + ",".join(f"<story_text_{i}" for i in range(len(STORY))) + "\n")
    fixed.append("story_text_hi:\n    .byte " + ",".join(f">story_text_{i}" for i in range(len(STORY))) + "\n")
    fixed.append("story_panel:\n    .byte " + ",".join(str(panel_ids[k]) for k, _ in STORY) + "\n")
    fixed.append(fmt_bytes(asciiz("\n".join(wrap(ENDING, TEXT_COLS))).replace(b"\n", b"\x0A"), "ending_text"))
    fixed.append(fmt_bytes(asciiz(SCROLLER), "scroller_text"))
    fixed.append(f"SCROLLER_LEN = {len(SCROLLER)}\n")
    open("gen/fixed_data.inc", "w").write("".join(fixed))

    # ---- Gameplay bank tables ----
    game.append("; Player frame cell palettes: 49 per frame, $FF = empty cell\n")
    game.append(fmt_bytes(pf_attr, "player_cell_attr", 49))
    game.append("; Enemy cell masks: champion x pose x size, 4 bytes (bit k = 8x16 cell k used)\n")
    game.append(fmt_bytes(masks, "enemy_mask", 16))
    open("gen/game_data.inc", "w").write("".join(game))

    # ---- Music ----
    periods = nes_period_table()
    songs = build_songs()
    with open("gen/sound_data.inc", "w") as f:
        f.write(fmt_bytes(bytes(p & 0xFF for p in periods), "nes_period_lo"))
        f.write(fmt_bytes(bytes((p >> 8) & 0x07 for p in periods), "nes_period_hi"))
        f.write(f"SONG_COUNT = {len(songs)}\n")
        f.write("song_speed_tbl:\n    .byte " + ",".join(str(s[2]) for s in songs) + "\n")
        for ch in ("p1", "p2", "tri", "noi"):
            f.write(f"song_{ch}_lo:\n    .byte " + ",".join(f"<song{i}_{ch}" for i in range(len(songs))) + "\n")
            f.write(f"song_{ch}_hi:\n    .byte " + ",".join(f">song{i}_{ch}" for i in range(len(songs))) + "\n")
        for i, (title, genre, spd, p1, p2, tri, noi) in enumerate(songs):
            f.write(f"; Track {i}: {title} ({genre})\n")
            f.write(fmt_bytes(p1, f"song{i}_p1"))
            f.write(fmt_bytes(p2, f"song{i}_p2"))
            f.write(fmt_bytes(tri, f"song{i}_tri"))
            f.write(fmt_bytes(noi, f"song{i}_noi"))
    print(f"  Music: {len(songs)} tracks")


if __name__ == "__main__":
    main()
