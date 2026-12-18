# TITANS OF WAR

An over-the-shoulder cover shooter for the NES (MMC5): a ladder of ten duels across
three pre-rendered 3D arenas to decide who rules the dust world of **Unabarii**.

> For ten thousand years the Unbar ruled the stars. Then the last emperor fell, and his
> crown world Unabarii was crushed to dust. The Unbar do not breed kings: they take them,
> from the barbarian worlds they conquered. Ten champions. One throne. Only one can survive.

Website: https://tonym128.github.io/titans-of-war-nes/ (built from `docs/`). You can play the ROM right on the site: `docs/play.html` runs it in [EmulatorJS](https://emulatorjs.org) (FCEUmm core).
Download the ROM from [Releases](https://github.com/tonym128/titans-of-war-nes/releases).

## Play

* **Hold B**: pop out of cover and aim. **D-pad** moves the crosshair, **A** fires.
* **In cover**: hold left/right to shuffle along the cover. **Double-tap** left/right to dash to the
  neighbouring cover; **up** advances and **down** falls back. **A** blind-fires (inaccurate, half damage).
* **SELECT**: next weapon. The **sword** cuts down a charging champion and parries shots mid-swing.
* Headshots do double damage. Champions hide, peek out to fire bursts, flank to new cover and charge.
  Dash sideways or back to dodge a charge; dashing forward runs straight into it.

| Arena | Champions | Weapons for Varro |
|---|---|---|
| Tomb of Kings | Korr Vex, Sila Thrae, Obran | sword, axe, catty, bow |
| Glass Desert | Zahira, Moghul Rust, Voss | + handgun, revolver |
| Spine of the World | Grexx, Nyxara, Brutus Karg, Khal-Zur | + gatling gun, laser |

## Build

Needs `cc65`, `gcc`, Python 3 with `numpy` and `Pillow`.

```
make          # renders arenas + fighters, packs assets, builds titans_of_war.nes
make test     # automated playthrough in Mesen libretro (tests/verify.py)
make run      # play it (EMU=mesen by default)
make site     # re-record gameplay and rebuild the docs/ website media (~10 min)
```

## How it works

* **Arenas** (`tools/render_arenas.c`): each arena is a lane of 3x3 player cover spots facing
  6 champion cover spots. Every player spot is rendered from a camera behind Varro's right
  shoulder, 2x2 supersampled with shadows, ambient occlusion and ink outlines, then encoded
  as a full-screen MMC5 **ExGrafix** picture: every 8x8 tile chooses its own 4 KB CHR bank
  and its own palette, so a screen can use 960 unique tiles. Material palette masks keep
  each surface in one colour family. The renderer also projects every champion spot (hiding,
  exposed, and an 8-step charge path) into every camera, so the 6502 never does 3D maths.
* **Fighters** (`tools/fighters.py`): posed skeletons dressed in signed-distance capsules,
  ellipsoids and rounded boxes, ray-marched with numpy and quantised per 8x16 sprite cell.
  Varro is a 56x112 sprite (49 cells) with 23 frames: cover, hit, dash, victory, KO, and an
  aim and fire pose for each of the 8 weapons. Each champion has 8 poses at 4 distance sizes.
* **Cover dashes** (`fight_move` in `src/fight.s`): a camera whip instead of a fade. A mid-frame
  XY scroll split under the HUD pans the old view away and the new one in, with MMC5 nametables 1-3
  in fill mode so everything around the picture is black. Forward/back pans follow the line from
  the lane's vanishing point through Varro, computed from the renderer's camera.
* **Story** (`tools/panels.py`, `src/screens.s`): side-cinematic panels with typewriter text
  over a tall-letter demo scroller split off with the MMC5 scanline IRQ.

## Credits

Engine derived from [Colossus Zero 3D](https://github.com/tonym128/colossus-zero-3d-nes)
(MMC5 core, audio driver, music, ExGrafix tile encoder). Its pre-rendered 3D look was
inspired by Benj Edwards' [BX3D](https://www.bxfoundry.com/bx3d/) at BX Foundry.
