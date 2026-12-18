"""Render every fighter sprite frame (slow, cached in gen/sprites.pkl).

Player frames: 56x112 (7x7 cells of 8x16), two palettes.
Enemy frames: per champion x pose x size, one palette.
Portraits: RGB busts for the VS screens, encoded later as BG tiles.
"""
import os
import pickle
import sys
from multiprocessing import Pool

import numpy as np

sys.path.insert(0, os.path.dirname(__file__))
import fighters as F  # noqa: E402

PLAYER_FRAMES = [("cover", None, 0.0), ("cover", None, 1.0), ("hit", None, 0.0), ("run", None, 0.0),
                 ("run", None, 1.0), ("victory", None, 0.0), ("ko", None, 0.0)]
for w in F.PLAYER_WEAPONS:
    PLAYER_FRAMES.append(("aim", w, 0.0))
    PLAYER_FRAMES.append(("fire", w, 0.0))


def job_player(args):
    pose, weapon, t = args
    wpn = weapon or "handgun"
    rgb, a = F.render_player(pose, wpn, t)
    idx, cellpal = F.quantise(rgb, a, F.PLAYER_PALS)
    return idx, cellpal


def job_enemy(args):
    c, pose, s = args
    name, home, wpn, look, pal, arena, title = F.CHAMPIONS[c]
    w, h = F.ENEMY_SIZES[s]
    rgb, a = F.render_enemy(look, pose, wpn, w, h)
    idx, _ = F.quantise(rgb, a, [(2, pal)], dither=8.0)
    return idx


def job_portrait(c):
    if c < 0:
        look, wpn = F.VARRO, "sword"
        look = F.Look((214, 150, 108), (150, 40, 34), (150, 156, 170), (44, 30, 24), 1.08, "mohawk",
                      accent=(150, 40, 34), harness=True)
    else:
        _, _, wpn, look, _, _, _ = F.CHAMPIONS[c]
    rgb, a = F.render_portrait(look, wpn, 128, 128)
    return rgb, a


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "gen/sprites.pkl"
    with Pool() as pool:
        player = pool.map(job_player, PLAYER_FRAMES)
        jobs = [(c, p, s) for c in range(len(F.CHAMPIONS)) for p in F.ENEMY_POSES for s in range(4)]
        enemy = pool.map(job_enemy, jobs, chunksize=4)
        portraits = pool.map(job_portrait, list(range(len(F.CHAMPIONS))) + [-1])
    data = {
        "player_frames": [(p, w, t) for p, w, t in PLAYER_FRAMES],
        "player": player,
        "enemy": {j: e for j, e in zip(jobs, enemy)},
        "portraits": portraits,
    }
    with open(out, "wb") as f:
        pickle.dump(data, f)
    print(f"  Rendered {len(player)} player frames, {len(enemy)} enemy frames, {len(portraits)} portraits -> {out}")


if __name__ == "__main__":
    main()
