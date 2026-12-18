"""Turn gen/capture/ recordings and gen/sprites.pkl into the docs/ site media:
videos with audio, stills, sprite GIFs. Removes media index.html no longer uses
and copies the current ROM into docs/rom/."""
import os, sys, pickle, subprocess
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
import numpy as np
from PIL import Image
P = ROOT
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import fighters as F
D = P + '/docs/'
RAW = os.path.join(ROOT, 'gen', 'capture') + '/'
NES = np.array(F.NES_RGB, np.uint8)
for d in ('img', 'video', 'anim', 'rom'):
    os.makedirs(D + d, exist_ok=True)


def enc(frames, out, scale=2, crf=22, audio=None, a0=0.0, fps=60.0988):
    c = ['ffmpeg', '-loglevel', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', '256x240', '-r', str(fps), '-i', '-']
    if audio:
        c += ['-ss', f'{a0:.3f}', '-i', audio]
    c += ['-vf', f'scale=iw*{scale}:ih*{scale}:flags=neighbor:out_color_matrix=bt709,format=yuv420p',
          '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
          '-c:v', 'libx264', '-profile:v', 'high', '-preset', 'slow', '-crf', str(crf), '-movflags', '+faststart']
    c += (['-c:a', 'aac', '-b:a', '128k', '-shortest'] if audio else ['-an'])
    p = subprocess.Popen(c + [D + out], stdin=subprocess.PIPE)
    for f in frames:
        p.stdin.write(np.ascontiguousarray(f).tobytes())
    p.stdin.close()
    assert p.wait() == 0
    print(out, os.path.getsize(D + out) // 1024, 'KB', flush=True)


def clip(name):
    return np.load(RAW + name + '.npy')


def action_end(a):
    """Last frame before the result screen (mostly black)."""
    dark = a[:, 24:216].reshape(len(a), -1).mean(1) < 6
    for i in range(60, len(a) - 60):
        if dark[i:i + 60].all():
            return max(0, i - 30)
    return len(a)


def still(a, i, out):
    Image.fromarray(a[i]).resize((512, 480), Image.NEAREST).save(D + 'img/' + out + '.png', optimize=True)


FPS = 60.0988
fights = {}
for n in ['tomb', 'desert', 'spine', 'spine2', 'tomb2']:
    a = clip(n)
    fights[n] = (a, action_end(a))
    print(n, 'action frames', fights[n][1])

# --- videos with sound ---
a = clip('intro'); enc(a, 'video/intro.mp4', 2, 22, RAW + 'intro.wav')
for n, (a, e) in fights.items():
    if n in ('tomb', 'desert', 'spine'):
        enc(a[:e], f'video/{n}.mp4', 2, 22, RAW + n + '.wav')

# --- trailer: story beats + every arena, with each clip's own audio ---
segs = [('intro', 0, 300), ('title', 0, 240), ('tomb', 60, 420), ('desert', 160, 520), ('spine', 200, 560),
        ('spine2', 60, 300), ('tomb2', 100, 300), ('ending', 0, 300)]
vids, auds = [], []
import wave
for n, s, e in segs:
    a = clip(n) if n not in fights else fights[n][0]
    e = min(e, len(a))
    vids.append(a[s:e])
    with wave.open(RAW + n + '.wav') as w:
        rate = w.getframerate(); pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16).reshape(-1, 2)
    a0, a1 = int(s / FPS * rate), int(e / FPS * rate)
    seg = pcm[a0:a1].astype(np.float32)
    f = min(len(seg), 2205)
    seg[:f] *= np.linspace(0, 1, f)[:, None]; seg[-f:] *= np.linspace(1, 0, f)[:, None]
    auds.append(seg.astype(np.int16))
with wave.open(RAW + 'trailer.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(44100); w.writeframes(np.concatenate(auds).tobytes())
enc(np.concatenate(vids), 'video/trailer.mp4', 3, 21, RAW + 'trailer.wav')

# --- silent hero loop: fast cuts of gameplay ---
loop = []
for n, s in [('tomb', 380), ('desert', 520), ('spine', 640), ('spine2', 120), ('tomb2', 160), ('desert', 860)]:
    a, e = fights[n]
    loop.append(a[s:min(s + 110, e)])
enc(np.concatenate(loop), 'video/loop.mp4', 2, 24)

# --- stills ---
picks = {'tomb': [225, 555, 885], 'desert': [390, 555, 720], 'spine': [60, 720, 885], 'spine2': [60, 225], 'tomb2': [390, 885]}
for n, idxs in picks.items():
    a, e = fights[n]
    for k, i in enumerate(idxs):
        still(a, min(i, e - 1), f'shot_{n}_{k}')
a = clip('intro')
lum = a[:, :180].reshape(len(a), -1).mean(1)
up = lum > 8
ends = [i for i in range(30, len(a)) if up[i - 1] and not up[i]]
for k, e in enumerate(ends[:7]):
    still(a, e - 24, f'story_{k}')
a = clip('ending'); still(a, len(a) - 1, 'ending')

# --- sprite showcases from the real game data ---
S = pickle.load(open(P + '/gen/sprites.pkl', 'rb'))
PLAYER_PALS = dict(F.PLAYER_PALS)


def player_img(f, bg=(0, 0, 0, 0)):
    idx, cellpal = S['player'][f]
    h, w = idx.shape
    out = np.zeros((h, w, 4), np.uint8)
    for y in range(h):
        for x in range(w):
            v = idx[y, x]
            if v:
                pal = PLAYER_PALS[cellpal.get((x // 8, y // 16), 0)]
                out[y, x, :3] = NES[pal[v - 1]]; out[y, x, 3] = 255
    return Image.fromarray(out, 'RGBA')


def enemy_img(c, pose, s):
    idx = S['enemy'][(c, pose, s)]
    pal = F.CHAMPIONS[c][4]
    h, w = idx.shape
    out = np.zeros((h, w, 4), np.uint8)
    for v in (1, 2, 3):
        m = idx == v
        out[m, :3] = NES[pal[v - 1]]; out[m, 3] = 255
    return Image.fromarray(out, 'RGBA')


def save_gif(frames, out, ms, scale):
    fr = [f.resize((f.width * scale, f.height * scale), Image.NEAREST) for f in frames]
    fr[0].save(D + out, save_all=True, append_images=fr[1:], duration=ms, loop=0, disposal=2, transparency=0, optimize=False)
    print(out, os.path.getsize(D + out) // 1024, 'KB')


def rgba_to_p(im):
    bg = Image.new('RGBA', im.size, (0, 0, 0, 0))
    q = Image.alpha_composite(bg, im)
    p = q.convert('RGB').quantize(colors=31, method=Image.Quantize.MEDIANCUT)
    pal = p.getpalette()[:93]
    a = np.array(q)[:, :, 3] > 0
    arr = np.array(p) + 1; arr[~a] = 0
    o = Image.fromarray(arr.astype(np.uint8), 'P'); o.putpalette([0, 0, 0] + pal)
    o.info['transparency'] = 0
    return o


# Varro: every weapon's aim and fire, plus cover/run/victory
order = [0, 1, 3, 4] + [x for w in range(8) for x in (7 + 2 * w, 7 + 2 * w, 8 + 2 * w)] + [5, 5, 2, 6]
save_gif([rgba_to_p(player_img(f)) for f in order], 'anim/varro.gif', 260, 4)
for f in range(23):
    player_img(f).resize((224, 448), Image.NEAREST).save(D + f'anim/varro_{f}.png')

# champions: pose cycle (cover, aim, fire, run0, run1, melee) at the largest size
for c in range(10):
    fr = [rgba_to_p(enemy_img(c, p, 3)) for p in ['cover', 'aim', 'fire', 'aim', 'run0', 'run1', 'melee', 'hit']]
    save_gif(fr, f'anim/champ{c}.gif', 300, 3)
# perspective scale strip
c = 0
row = Image.new('RGBA', (16 + 24 + 32 + 40 + 48, 80))
x = 0
for s in range(4):
    im = enemy_img(c, 'aim', s); row.paste(im, (x, 80 - im.height)); x += im.width + 12
row.resize((row.width * 4, row.height * 4), Image.NEAREST).save(D + 'img/sizes.png')

# portraits (as encoded in-game on the VS screens are tiles; show the renders)
for i, (rgb, al) in enumerate(S['portraits']):
    Image.fromarray(rgb.astype(np.uint8)).resize((256, 256), Image.NEAREST).save(D + f'img/portrait{i}.png')

# arena renders: all 27 views as a grid
for A in range(3):
    ims = [Image.open(f'{P}/gen/arena{A}_view{v}.ppm') for v in range(9)]
    g = Image.new('RGB', (256 * 3, 240 * 3))
    for v, im in enumerate(ims):
        g.paste(im, ((v % 3) * 256, (v // 3) * 240))
    g.save(D + f'img/arena{A}_grid.png', optimize=True)
    ims[4].resize((512, 480), Image.NEAREST).save(D + f'img/arena{A}.png', optimize=True)


# copy the ROM and drop media the page doesn't reference
import shutil, glob
shutil.copy(os.path.join(ROOT, 'titans_of_war.nes'), D + 'rom/titans_of_war.nes')
page = open(D + 'index.html').read() + open(D + 'site.js').read()
for f in glob.glob(D + 'img/*') + glob.glob(D + 'video/*') + glob.glob(D + 'anim/*'):
    rel = os.path.relpath(f, D)
    if rel in page or rel.startswith('anim/varro_') or rel.startswith('anim/champ'):
        continue
    os.remove(f)
print('docs/ media up to date')
