"""Record the game for the website: plays the intro, title and five duels with
a bot, saving raw frames (.npy) and audio (.wav) to gen/capture/.
Run `make site` (this, then tools/media/site_assets.py). Takes ~10 minutes."""
import sys, os, subprocess, ctypes, wave
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import numpy as np
sys.path.insert(0, os.path.join(ROOT, 'tests'))
import mesen_runner as MR
from PIL import Image

D = os.path.join(ROOT, 'docs') + '/'
RAW = os.path.join(ROOT, 'gen', 'capture') + '/'
os.makedirs(RAW, exist_ok=True)
SIZE_H = [32, 48, 64, 80]


class Rec(MR.MesenRunner):
    def __init__(self, rom):
        self.rec = None
        self.pcm = None
        super().__init__(rom)

    def _on_audio_batch(self, data, frames):
        if self.pcm is not None and frames > 0:
            buf = (ctypes.c_int16 * (frames * 2)).from_address(ctypes.cast(data, ctypes.c_void_p).value)
            self.pcm.append(bytes(buf))
        return frames

    def _on_video(self, *a):
        super()._on_video(*a)
        if self.rec is not None and self.last_frame is not None:
            self.rec.append(self.last_frame.copy())


m = Rec(os.path.join(ROOT, 'titans_of_war.nes'))


def start():
    m.rec, m.pcm = [], []


def stop(name):
    frames, pcm = m.rec, b''.join(m.pcm)
    m.rec = m.pcm = None
    n = len(frames)
    rate = int(round(len(pcm) / 4 / max(1, n) * 60.0988))
    with wave.open(RAW + name + '.wav', 'wb') as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm)
    np.save(RAW + name + '.npy', np.stack(frames))
    print(name, n, 'frames', rate, 'Hz', flush=True)


def shot(name):
    Image.fromarray(m.last_frame).resize((512, 480), Image.NEAREST).save(RAW + name + '.png')


def st():
    return m.ram('game_state'), m.ram('sub_state')


def until(state, press=None, limit=2000):
    for i in range(limit):
        if st()[0] == state and st()[1] >= 1:
            return
        if press and i % 30 == 0:
            m.tap(press, 2, 2)
        else:
            m.step(1)
    raise SystemExit(f'never reached state {state} (at state {st()}, champ {m.ram("champ")}, result_win {m.ram("result_win")}, p_hp {m.ram("p_hp")}, e_hp {m.ram("e_hp_lo")})')


def bot(frames, dash_every=0, swap_every=0, shots_prefix=None):
    t_dash = 0
    second = None
    for f in range(frames):
        if st()[0] != 4:
            m.hold([]); m.step(1); continue
        es = m.ram('e_state')
        btn = []
        incoming = any(m.ram('sh_t', k) for k in (3, 4, 5))
        if es not in (0, 7) and not (incoming and (f // 40) % 3 == 0):
            btn.append('B')
            ex, ey, sz = m.ram('e_x'), m.ram('e_y'), m.ram('e_size')
            tx, ty = ex - 7, ey - SIZE_H[sz] * 3 // 4 - 2
            cx, cy = m.ram('cross_x'), m.ram('cross_y')
            if cx < tx - 1: btn.append('RIGHT')
            elif cx > tx + 1: btn.append('LEFT')
            if cy < ty - 1: btn.append('DOWN')
            elif cy > ty + 1: btn.append('UP')
            if abs(cx - tx) < 6 and abs(cy - ty) < 8 and f % 3 == 0:
                btn.append('A')
        elif dash_every and f - t_dash > dash_every and m.ram('p_state') == 0:
            t_dash = f
            row, col = m.ram('view_row'), m.ram('view_col')
            opts = []
            if row < 2: opts.append('UP')
            if col > 0: opts.append('LEFT')
            if col < 2: opts.append('RIGHT')
            d = opts[(f // dash_every) % len(opts)]
            btn.append(d)
            if d in ('LEFT', 'RIGHT'):      # left/right change cover on a double tap
                second = (f + 4, d)
        elif dash_every and second and f == second[0]:
            btn.append(second[1])
        if swap_every and f % swap_every == swap_every - 1:
            btn = ['SELECT']
        m.hold(btn)
        m.step(1)
    m.hold([])


def win_duel():
    """Finish the current duel as a win, retrying if the clip ended in a loss."""
    for _ in range(200):
        s = st()[0]
        if s == 4:
            m.set_ram('e_hp_lo', 1); m.set_ram('e_hp_hi', 0); m.set_ram('p_hp', 100)
            bot(60)
        elif s == 5 and st()[1] >= 1 and m.ram('result_win') == 1:
            return
        else:
            m.tap('START', 2, 2)
            m.step(30)
    raise SystemExit('could not win the duel')


def to_fight(champ):
    until(2, press='START')
    m.set_ram('champ', champ)
    m.step(2)
    m.tap('START', 2, 2)
    until(3)
    m.step(60)
    shot(f'vs{champ}')
    m.tap('START', 2, 2)
    until(4)


# ---- Story intro ----
m.step(1)
start()
for page in range(7):
    m.step(30)
    while m.ram('text_done') == 0:
        m.step(1)
    m.step(40)
    shot(f'story{page}')
    while m.ram('page') == page and st()[0] == 0:
        m.step(1)
stop('intro')
until(1)
m.step(80)
shot('title')
start(); m.step(60 * 8); stop('title')
m.tap('START', 2, 2)
until(2)
m.step(60)
shot('ladder')

# ---- Fights ----
for champ, name, dash, swap in ((0, 'tomb', 150, 0), (4, 'desert', 200, 500), (9, 'spine', 180, 600), (7, 'spine2', 0, 0), (2, 'tomb2', 0, 0)):
    to_fight(champ)
    m.step(30)
    start()
    bot(60 * 22, dash, swap)
    shot(f'fight_{name}')
    stop(name)
    # finish the duel quickly
    # (win it: a loss correctly sends Varro back to retry the same duel)
    win_duel()
    m.step(80)
    shot(f'result_{name}')
    m.tap('START', 2, 2)

# Ending
until(2, press='START')
m.set_ram('champ', 9)
m.tap('START', 2, 2)
until(3); m.tap('START', 2, 2); until(4)
win_duel(); m.step(30)
until(6, press='START', limit=1500)
start(); m.step(60 * 14); stop('ending')
shot('ending')
