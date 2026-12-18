"""TITANS OF WAR — automated playthrough checks (Mesen libretro).

  python3 tests/verify.py titans_of_war.nes [--shots DIR]

Checks: story pages advance, title -> ladder -> VS -> fight, every arena
loads, cover dashes swap screens, a bot can win a duel by aiming at the
champion, losing offers a retry, and the ladder reaches the ending.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))
from mesen_runner import MesenRunner  # noqa: E402

ROM = sys.argv[1] if len(sys.argv) > 1 else "titans_of_war.nes"
SHOTS = None
if "--shots" in sys.argv:
    SHOTS = sys.argv[sys.argv.index("--shots") + 1]
    os.makedirs(SHOTS, exist_ok=True)

ST_STORY, ST_TITLE, ST_LADDER, ST_VS, ST_FIGHT, ST_RESULT, ST_ENDING = range(7)
SIZE_H = [32, 48, 64, 80]
fails = []


def check(cond, msg):
    print(("  ok   " if cond else "  FAIL ") + msg)
    if not cond:
        fails.append(msg)


def shot(m, name):
    if SHOTS:
        m.save_shot(os.path.join(SHOTS, name + ".png"), 1)


def wait_state(m, st, limit=900, press=None):
    for i in range(limit):
        if m.ram("game_state") == st and m.ram("sub_state") >= 1:
            return True
        if press and i % 20 == 0:
            m.tap(press, 2, 2)
        else:
            m.step(1)
    return False


def dash(m, d, wait):
    """Change cover: up/down on one press, left/right on a double tap."""
    if d in ("LEFT", "RIGHT"):
        m.tap(d, 2, 3)
    m.tap(d, 2, wait)


def bot_fight(m, max_frames=60 * 120, aggressive=True):
    """Aim at the champion while it is exposed; duck when it isn't."""
    for f in range(max_frames):
        if m.ram("game_state") != ST_FIGHT:
            return
        es = m.ram("e_state")
        ex, ey, sz = m.ram("e_x"), m.ram("e_y"), m.ram("e_size")
        btn = []
        if es not in (0, 7) and aggressive:
            btn.append("B")
            tx, ty = ex - 7, ey - SIZE_H[sz] // 2 - 6
            cx, cy = m.ram("cross_x"), m.ram("cross_y")
            if cx < tx - 1:
                btn.append("RIGHT")
            elif cx > tx + 1:
                btn.append("LEFT")
            if cy < ty - 1:
                btn.append("DOWN")
            elif cy > ty + 1:
                btn.append("UP")
            if abs(cx - tx) < 6 and abs(cy - ty) < 8 and f % 2 == 0:
                btn.append("A")
        m.hold(btn)
        m.step(1)
    m.hold([])


def main():
    m = MesenRunner(ROM)
    print("Story")
    m.step(60)
    check(m.ram("game_state") == ST_STORY, "boots into the story")
    shot(m, "story0")
    m.step(400)
    check(m.ram("page") >= 1, "story pages advance on their own")
    shot(m, "story1")
    m.tap("START")
    check(wait_state(m, ST_TITLE), "START skips to the title")
    m.step(90)
    shot(m, "title")
    m.tap("START")
    check(wait_state(m, ST_LADDER), "title -> ladder")
    m.step(40)
    shot(m, "ladder")
    m.tap("START")
    check(wait_state(m, ST_VS), "ladder -> VS")
    m.step(40)
    shot(m, "vs")
    m.tap("START")
    check(wait_state(m, ST_FIGHT), "VS -> fight")
    m.step(40)
    shot(m, "fight_cover")
    check(m.ram("p_hp") == 100, "Varro starts at full health")

    print("Cover dashes")
    v0 = m.ram("view_id")
    dash(m, "UP", 40)
    check(m.ram("view_id") == v0 + 3, f"UP advances a cover row ({v0} -> {m.ram('view_id')})")
    print("Shuffle along cover")
    v, p0 = m.ram("view_id"), m.ram("p_pos")
    m.hold(["RIGHT"])
    m.step(20)
    m.hold([])
    m.step(20)
    check(m.ram("view_id") == v and m.ram("p_pos") > p0,
          f"holding RIGHT shuffles along the cover ({p0} -> {m.ram('p_pos')}), no dash")
    m.tap("LEFT", 2, 30)
    check(m.ram("view_id") == v and m.ram("sub_state") == 1, "a single LEFT tap does not change cover")
    dash(m, "LEFT", 40)
    check(m.ram("view_col") == 0, "LEFT dashes to the left column")
    print("Dash camera pan")
    for d in ("RIGHT", "DOWN", "UP", "LEFT"):
        dash(m, d, 50)
        hud = (m.last_frame[8:23].sum(-1) > 0).sum()
        check(m.ram("sub_state") == 1 and m.ram("irq_on") == 0 and m.ram("split_mode") == 0
              and m.ram("p_dx") == 0 and m.ram("p_dy") == 0,
              f"{d} dash finishes and releases the scroll split")
        check(hud > 200, f"HUD is back after the {d} dash ({hud} lit pixels)")
    shot(m, "fight_dash")
    m.tap("SELECT", 2, 4)
    check(m.ram("weapon") != 3, "SELECT changes weapon")
    m.tap("SELECT", 2, 4)
    m.tap("SELECT", 2, 4)
    m.tap("SELECT", 2, 4)
    check(m.ram("weapon") == 3, "weapons cycle through the arena loadout")
    m.hold(["B"])
    m.step(20)
    check(m.ram("p_state") == 1, "holding B pops out to aim")
    shot(m, "fight_aim")
    m.hold([])
    m.step(10)

    print("Standing in the open")
    hp_before = m.ram("p_hp")
    m.hold(["B"])
    for _ in range(60 * 30):
        m.step(1)
        if m.ram("p_hp") < hp_before:
            break
    m.hold([])
    check(m.ram("p_hp") < hp_before, f"the champion hurts an exposed Varro ({hp_before} -> {m.ram('p_hp')})")
    m.set_ram("p_hp", 100)
    m.step(5)

    print("Charge evasion vs running into a charge")
    # Sideways dash dodges a charge
    m.set_ram("e_state", 4)   # ES_CHARGE
    m.set_ram("e_step", 3)
    m.set_ram("e_timer", 7)
    dash(m, "RIGHT", 50)
    check(m.ram("e_state") != 4 and m.ram("e_state") != 5 and m.ram("p_hp") == 100,
          f"dashing RIGHT stops an enemy charge (e_state={m.ram('e_state')}, hp={m.ram('p_hp')})")
    # Falling back dodges a charge
    m.set_ram("e_state", 4)   # ES_CHARGE
    m.set_ram("e_step", 3)
    m.set_ram("e_timer", 7)
    dash(m, "DOWN", 50)
    check(m.ram("e_state") != 4 and m.ram("e_state") != 5 and m.ram("p_hp") == 100,
          f"dashing DOWN stops an enemy charge (e_state={m.ram('e_state')}, hp={m.ram('p_hp')})")
    # Running forward into a charge still gets hit
    m.set_ram("e_state", 4)   # ES_CHARGE
    m.set_ram("e_step", 2)
    m.set_ram("e_timer", 7)
    dash(m, "UP", 50)
    check(m.ram("p_hp") < 100, f"dashing UP into a charge still hits Varro (hp={m.ram('p_hp')})")
    m.set_ram("p_hp", 100)
    m.step(5)

    print("Duel 1 (bot)")
    hp0 = m.ram("e_hp_lo") + 256 * m.ram("e_hp_hi")
    bot_fight(m, 60 * 90)
    hp1 = m.ram("e_hp_lo") + 256 * m.ram("e_hp_hi")
    shot(m, "fight_end")
    check(hp1 < hp0, f"the bot damages the champion ({hp0} -> {hp1})")
    check(m.ram("p_hp") < 100 or m.ram("result_win") == 1, f"the champion fights back (Varro hp {m.ram('p_hp')})")
    ok = wait_state(m, ST_RESULT, 600)
    check(ok, "fight ends in a result screen")
    win = m.ram("result_win")
    print(f"  bot {'won' if win else 'lost'} duel 1")
    shot(m, "result")

    print("Ladder to the end (champions weakened)")
    arenas = set()
    tested_loss = False
    for c in range(12):
        if m.ram("game_state") == ST_RESULT:
            m.tap("START")
        if not wait_state(m, ST_FIGHT, 1500, press="START"):
            check(False, f"reach fight {c}")
            break
        champ = m.ram("champ")
        arenas.add(m.ram("arena"))
        m.step(30)
        if not tested_loss and champ >= 1:
            tested_loss = True
            print("Losing after a win")
            cont0 = m.ram("continues")
            m.set_ram("p_hp", 1)
            m.hold(["B"])
            for _ in range(60 * 30):
                m.step(1)
                if m.ram("game_state") == ST_RESULT:
                    break
            m.hold([])
            check(m.ram("game_state") == ST_RESULT, "KO reaches the result screen")
            check(m.ram("result_win") == 0, "losing after a win sets result_win = 0")
            m.step(45)
            m.tap("START")
            check(wait_state(m, ST_VS, 300), "loss retries via VS screen")
            check(m.ram("champ") == champ and m.ram("continues") == cont0 + 1,
                  f"loss stays on champion {champ} and increments continues")
            if not wait_state(m, ST_FIGHT, 900, press="START"):
                check(False, f"retry fight {champ}")
                break
            m.step(30)
        shot(m, f"champ{champ}")
        m.set_ram("e_hp_lo", 8)
        m.set_ram("e_hp_hi", 0)
        bot_fight(m, 60 * 60)
        if not wait_state(m, ST_RESULT, 600):
            check(False, f"champion {champ} duel resolves")
            break
        if m.ram("result_win") == 0:
            # retry once with full patience
            m.tap("START")
            continue
        if champ == 9:
            break
    check(arenas == {0, 1, 2}, f"all three arenas fought in ({sorted(arenas)})")
    m.tap("START")
    check(wait_state(m, ST_ENDING, 900, press="START"), "beating Khal-Zur reaches the ending")
    m.step(300)
    shot(m, "ending")
    print()
    if fails:
        print(f"{len(fails)} FAILED")
        sys.exit(1)
    print("ALL CHECKS PASSED")


if __name__ == "__main__":
    main()
