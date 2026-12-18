#!/usr/bin/env python3
"""
COLOSSUS ZERO — Dual-Genre NES 2A03 Soundtrack Compiler
Generates authentic 4-channel NES music data:
  - Track 0: OVERTURE OF ASH        (Orchestral Movement I  — Intro / Hub)
  - Track 1: MARCH OF IRON          (Orchestral Movement II — Overworld)
  - Track 2: IRON JAW OVERDRIVE     (Hard Rock              — Boss 1 Ferro-Maw)
  - Track 3: PRESSURE VALVE 303     (Acid Techno            — Boss 2 Hydro-Lith)
  - Track 4: RAZOR SILK RIOT        (Skate Punk             — Boss 4 Chitin-Veil)

Bytecode format per channel stream (compact & fast for 6502):
  $00       = Loop back to channel start
  $01..$5F  = Note index (1=C2 .. 60=B6), followed by 1-byte duration in ticks
  $60       = Rest, followed by 1-byte duration in ticks
  $61       = Set instrument ID (followed by 1-byte instrument 0..15)
  $62       = Noise drum hit: followed by 1-byte (period_flags), 1-byte duration
"""

# Note name -> MIDI-like index (1 = C2 .. 60 = B6)
NOTE_NAMES = {"C":0,"C#":1,"Db":1,"D":2,"D#":3,"Eb":3,"E":4,"F":5,"F#":6,"Gb":6,"G":7,"G#":8,"Ab":8,"A":9,"A#":10,"Bb":10,"B":11}

def note_id(s: str) -> int:
    if s in ("R", "-", "."):
        return 0x60
    if len(s) == 3:
        n, octv = s[:2], int(s[2])
    else:
        n, octv = s[0], int(s[1])
    idx = (octv - 2) * 12 + NOTE_NAMES[n] + 1
    assert 1 <= idx <= 60, f"Note out of range: {s} -> {idx}"
    return idx

def nes_period_table():
    """Return 61-entry (index 0 unused, 1..60 = C2..B6) NTSC 2A03 timer periods."""
    # NTSC CPU = 1789773 Hz; f = CPU / (16 * (P + 1)) -> P = round(CPU/(16*f) - 1)
    # Note: Triangle runs one octave lower than pulse for same timer, which is awesome for bass!
    periods = [0]
    for i in range(1, 61):
        midi = 36 + (i - 1)  # C2 = MIDI 36
        freq = 440.0 * (2.0 ** ((midi - 69) / 12.0))
        p = int(round(1789773.0 / (16.0 * freq) - 1.0))
        p = max(8, min(2047, p))
        periods.append(p)
    return periods

def encode_melody(events, inst=None):
    out = bytearray()
    if inst is not None:
        out.extend([0x61, inst])
    for ev in events:
        if ev[0] == "I":
            out.extend([0x61, ev[1]])
        else:
            n, dur = ev
            out.extend([note_id(n), dur])
    out.append(0x00)
    return bytes(out)

def encode_drums(events):
    """events: list of (drum_type, dur) where drum_type: 'R'=rest,'K'=kick,'S'=snare,'H'=hat,'T'=timpani,'C'=crash"""
    # Noise register $400E period + env tag packed in byte:
    # hi nibble = env preset (1=kick, 2=snare, 3=hat, 4=timpani, 5=crash), lo nibble = $400E period
    DRUM_MAP = {
        "K": 0x1E,  # low punchy kick
        "S": 0x26,  # crisp snare
        "H": 0x32,  # tight hi-hat
        "T": 0x4F,  # deep orchestral timpani
        "C": 0x54,  # bright crash cymbal
    }
    out = bytearray()
    for d, dur in events:
        if d in ("R", ".", "-"):
            out.extend([0x60, dur])
        else:
            out.extend([0x62, DRUM_MAP[d], dur])
    out.append(0x00)
    return bytes(out)

# Instruments:
# 0 = Oboe / Solo String (25% duty, smooth sustain)
# 1 = Orchestral Brass / Horn (50% duty, warm swell)
# 2 = Harp / Pluck (12.5% duty, fast decay)
# 3 = Triangle Cello / Bass (steady full tone)
# 4 = Hard Rock Distorted Guitar (25% duty, punchy sustain)
# 5 = Rock Lead Shred (50% duty, bright cut)
# 6 = Acid 303 Techno Bass (12.5% -> 25% duty sweep!)
# 7 = Rave Synth Stab (50% duty, snappy decay)
# 8 = Skate Punk Power Chord (12.5% raspy, fast punch)

def build_songs():
    songs = []

    # ------------------------------------------------------------------
    # TRACK 0: OVERTURE OF ASH (Orchestral Movement I — Intro / Hub)
    # Slow, haunting D-minor Shadow-of-the-Colossus style theme (speed=8)
    # ------------------------------------------------------------------
    t0_p1 = encode_melody([
        ("D4",6),("F4",2),("A4",8),  ("G4",4),("F4",4),("E4",8),
        ("D4",6),("E4",2),("F4",6),("G4",2), ("A4",12),("R",4),
        ("Bb4",6),("A4",2),("G4",4),("F4",4), ("E4",6),("F4",2),("G4",8),
        ("F4",4),("E4",4),("C#4",4),("E4",4), ("D4",12),("R",4),
    ], inst=0)
    t0_p2 = encode_melody([
        ("A3",8),("D4",8),  ("C4",8),("A3",8),
        ("A3",8),("A3",8),  ("C#4",8),("E4",8),
        ("D4",8),("Bb3",8), ("C4",8),("E4",8),
        ("D4",8),("A3",8),  ("F3",8),("A3",8),
    ], inst=1)
    t0_tri = encode_melody([
        ("D3",4),("R",4),("D3",4),("R",4), ("C3",4),("R",4),("C3",4),("R",4),
        ("Bb2",4),("R",4),("Bb2",4),("R",4), ("A2",4),("R",4),("A2",4),("R",4),
        ("G2",4),("R",4),("G2",4),("R",4), ("C3",4),("R",4),("C3",4),("R",4),
        ("D3",4),("R",4),("A2",4),("R",4), ("D3",8),("A2",8),
    ], inst=3)
    t0_noi = encode_drums([
        ("T",8),("R",8),("T",8),("R",8),
        ("T",8),("R",8),("T",4),("T",4),("T",8),
    ] * 2)
    songs.append(("OVERTURE OF ASH", "ORCHESTRAL", 8, t0_p1, t0_p2, t0_tri, t0_noi))

    # ------------------------------------------------------------------
    # TRACK 1: MARCH OF IRON (Orchestral Movement II — Overworld)
    # Heroic E-minor brass fanfare & marching cadence (speed=6)
    # ------------------------------------------------------------------
    t1_p1 = encode_melody([
        ("E4",4),("E4",2),("G4",2),("B4",8),  ("A4",4),("G4",4),("F#4",4),("G4",4),
        ("E4",4),("G4",4),("B4",4),("D5",4),  ("C5",6),("B4",2),("A4",8),
        ("B4",4),("B4",2),("D5",2),("E5",8),  ("D5",4),("C5",4),("B4",4),("A4",4),
        ("G4",4),("F#4",4),("G4",4),("F#4",4),("E4",12),("R",4),
    ], inst=1)
    t1_p2 = encode_melody([
        ("B3",4),("E4",4),("G4",4),("B3",4),  ("D4",4),("F#4",4),("A3",4),("D4",4),
        ("C4",4),("E4",4),("G4",4),("C4",4),  ("A3",4),("C4",4),("E4",4),("A3",4),
        ("G3",4),("B3",4),("D4",4),("G3",4),  ("A3",4),("C4",4),("F#4",4),("D4",4),
        ("B3",4),("D#4",4),("F#4",4),("B3",4),("E4",8),("B3",8),
    ], inst=2)
    t1_tri = encode_melody([
        ("E3",4),("B2",4),("E3",4),("B2",4),  ("D3",4),("A2",4),("D3",4),("A2",4),
        ("C3",4),("G2",4),("C3",4),("G2",4),  ("A2",4),("E2",4),("A2",4),("B2",4),
        ("G2",4),("D3",4),("G2",4),("D3",4),  ("A2",4),("E3",4),("D3",4),("A2",4),
        ("B2",4),("F#2",4),("B2",4),("F#2",4),("E3",8),("B2",8),
    ], inst=3)
    t1_noi = encode_drums([
        ("T",4),("S",2),("S",2),("T",4),("S",4),
        ("T",4),("S",2),("H",2),("T",4),("S",4),
    ] * 4)
    songs.append(("MARCH OF IRON", "ORCHESTRAL", 6, t1_p1, t1_p2, t1_tri, t1_noi))

    # ------------------------------------------------------------------
    # TRACK 2: IRON JAW OVERDRIVE (Hard Classic Rock — Boss 1 Ferro-Maw)
    # 152 BPM E-minor power-chord chug & blues shred! (speed=5)
    # ------------------------------------------------------------------
    t2_p1 = encode_melody([
        ("E4",2),("G4",2),("A4",2),("Bb4",2),("A4",2),("G4",2),("E4",4),
        ("E4",2),("G4",2),("A4",2),("B4",2), ("D5",4),("B4",4),
        ("E5",4),("D5",2),("B4",2),("A4",2),("G4",2),("A4",4),
        ("G4",2),("E4",2),("D4",2),("E4",2), ("E4",6),("R",2),
    ], inst=5)
    t2_p2 = encode_melody([
        ("E3",2),("E3",2),("G3",2),("E3",2),("A3",2),("E3",2),("G3",2),("E3",2),
        ("E3",2),("E3",2),("G3",2),("E3",2),("B3",4),("A3",4),
        ("C4",2),("C4",2),("C4",2),("B3",2),("A3",2),("A3",2),("G3",4),
        ("B3",2),("B3",2),("A3",2),("G3",2),("E3",6),("R",2),
    ], inst=4)
    t2_tri = encode_melody([
        ("E3",2),("E3",2),("E3",2),("E3",2),("G3",2),("G3",2),("A3",2),("A3",2),
        ("E3",2),("E3",2),("E3",2),("E3",2),("B3",4),("D4",4),
        ("C4",2),("C4",2),("C4",2),("B3",2),("A3",2),("A3",2),("G3",4),
        ("B3",2),("A3",2),("G3",2),("F#3",2),("E3",6),("R",2),
    ], inst=3)
    t2_noi = encode_drums([
        ("K",2),("H",2),("S",2),("H",2), ("K",2),("K",2),("S",2),("H",2),
        ("K",2),("H",2),("S",2),("H",2), ("K",2),("S",2),("C",4),
    ] * 2)
    songs.append(("IRON JAW OVERDRIVE", "HARD ROCK", 5, t2_p1, t2_p2, t2_tri, t2_noi))

    # ------------------------------------------------------------------
    # TRACK 3: PRESSURE VALVE 303 (Acid Techno — Boss 2 Hydro-Lith)
    # 140 BPM F-minor 303 squelchy acid line + 4-on-the-floor (speed=4)
    # ------------------------------------------------------------------
    t3_p1 = encode_melody([
        ("F4",2),("R",2),("Ab4",2),("C5",2),("R",2),("Eb5",2),("C5",2),("Ab4",2),
        ("G4",2),("R",2),("Bb4",2),("C5",2),("R",2),("Bb4",2),("Ab4",2),("G4",2),
        ("F4",2),("F5",2),("Eb5",2),("C5",2),("Ab4",2),("C5",2),("Eb5",2),("F5",2),
        ("Eb5",4),("C5",4),("Bb4",4),("Ab4",4),
    ], inst=7)
    t3_p2 = encode_melody([
        ("F3",2),("F3",2),("F4",2),("F3",2),("Ab3",2),("F3",2),("Eb4",2),("C4",2),
        ("F3",2),("F3",2),("F4",2),("F3",2),("G3",2),("Bb3",2),("C4",2),("G3",2),
        ("Db3",2),("Db4",2),("Db3",2),("F3",2),("Ab3",2),("Db4",2),("C4",2),("Ab3",2),
        ("Eb3",2),("Eb4",2),("Eb3",2),("G3",2),("Bb3",2),("C4",2),("Eb4",2),("C4",2),
    ], inst=6)
    t3_tri = encode_melody([
        ("F3",2),("F4",2),("F3",2),("F4",2),("F3",2),("F4",2),("F3",2),("F4",2),
        ("F3",2),("F4",2),("F3",2),("F4",2),("G3",2),("G4",2),("C3",2),("C4",2),
        ("Db3",2),("Db4",2),("Db3",2),("Db4",2),("Db3",2),("Db4",2),("Db3",2),("Db4",2),
        ("Eb3",2),("Eb4",2),("Eb3",2),("Eb4",2),("C3",2),("C4",2),("C3",2),("C4",2),
    ], inst=3)
    t3_noi = encode_drums([
        ("K",2),("H",1),("H",1),("K",2),("S",2), ("K",2),("H",1),("H",1),("K",2),("S",2),
    ] * 4)
    songs.append(("PRESSURE VALVE 303", "ACID TECHNO", 4, t3_p1, t3_p2, t3_tri, t3_noi))

    # ------------------------------------------------------------------
    # TRACK 4: RAZOR SILK RIOT (Skate Punk — Boss 4 Chitin-Veil)
    # 180 BPM A-minor blistering D-beat & frantic punk chorus! (speed=3)
    # ------------------------------------------------------------------
    t4_p1 = encode_melody([
        ("A4",2),("A4",2),("C5",2),("B4",2),("A4",2),("G4",2),("E4",4),
        ("F4",2),("F4",2),("A4",2),("G4",2),("F4",2),("E4",2),("D4",4),
        ("C5",2),("C5",2),("D5",2),("E5",2),("D5",2),("C5",2),("B4",4),
        ("E5",2),("D5",2),("C5",2),("B4",2),("A4",6),("R",2),
    ], inst=5)
    t4_p2 = encode_melody([
        ("A3",2),("A3",2),("A3",2),("A3",2),("A3",2),("A3",2),("G3",2),("E3",2),
        ("F3",2),("F3",2),("F3",2),("F3",2),("F3",2),("F3",2),("G3",2),("F3",2),
        ("C4",2),("C4",2),("C4",2),("C4",2),("G3",2),("G3",2),("G3",2),("G3",2),
        ("E3",2),("E3",2),("G#3",2),("B3",2),("A3",6),("R",2),
    ], inst=8)
    t4_tri = encode_melody([
        ("A3",2),("A3",2),("A3",2),("A3",2),("A3",2),("A3",2),("G3",2),("E3",2),
        ("F3",2),("F3",2),("F3",2),("F3",2),("F3",2),("F3",2),("G3",2),("F3",2),
        ("C4",2),("C4",2),("C4",2),("C4",2),("G3",2),("G3",2),("G3",2),("G3",2),
        ("E3",2),("F#3",2),("G#3",2),("B3",2),("A3",6),("R",2),
    ], inst=3)
    t4_noi = encode_drums([
        ("K",2),("S",2),("K",1),("K",1),("S",2), ("K",2),("S",2),("K",1),("K",1),("C",2),
    ] * 4)
    songs.append(("RAZOR SILK RIOT", "SKATE PUNK", 3, t4_p1, t4_p2, t4_tri, t4_noi))

    # ------------------------------------------------------------------
    # TRACK 5: SEAL BROKEN (Triumphant Orchestral Fanfare — Boss Victory)
    # Heroic D-major brass fanfare + shimmering harp (speed=6)
    # ------------------------------------------------------------------
    t5_p1 = encode_melody([
        ("D4",2),("F#4",2),("A4",4),("D5",8),  ("C#5",4),("B4",4),("A4",8),
        ("G4",4),("A4",4),("B4",4),("D5",4),   ("E5",6),("D5",2),("F#5",8),
        ("G5",4),("F#5",4),("E5",4),("D5",4),  ("A4",4),("B4",4),("C#5",8),
        ("D5",12),("R",4),
    ], inst=1)
    t5_p2 = encode_melody([
        ("A3",4),("D4",4),("F#4",4),("A4",4),  ("E4",4),("G4",4),("A4",4),("E4",4),
        ("B3",4),("D4",4),("G4",4),("B4",4),   ("A3",4),("D4",4),("F#4",4),("A4",4),
        ("G3",4),("B3",4),("D4",4),("G4",4),   ("E4",4),("A4",4),("C#5",4),("A4",4),
        ("F#4",12),("R",4),
    ], inst=2)
    t5_tri = encode_melody([
        ("D3",8),("D3",8),  ("A2",8),("A2",8),
        ("G2",8),("G2",8),  ("D3",8),("D3",8),
        ("G2",8),("G2",8),  ("A2",8),("A2",8),
        ("D3",12),("A2",4),
    ], inst=3)
    t5_noi = encode_drums([
        ("T",4),("S",2),("S",2),("T",8),
        ("T",4),("H",4),("T",4),("C",4),
    ] * 3)
    songs.append(("SEAL BROKEN", "FANFARE", 6, t5_p1, t5_p2, t5_tri, t5_noi))

    # ------------------------------------------------------------------
    # TRACK 6: PRISM-KILN RAVE (Hyper-Techno Rave — Boss 3 Monolith-K)
    # 100% original bouncy arcade puzzle-pop synth rave + four-on-the-floor! (speed=4)
    # ------------------------------------------------------------------
    t6_p1 = encode_melody([
        ("A4",2),("C5",2),("E5",2),("G5",2),("E5",2),("C5",2),("D5",4),
        ("F5",2),("E5",2),("D5",2),("C5",2),("B4",4),("G4",4),
        ("A4",2),("C5",2),("E5",2),("A5",2),("G5",2),("E5",2),("D5",2),("C5",2),
        ("B4",2),("D5",2),("E5",2),("G5",2),("A5",4),("R",4),
    ], inst=7)
    t6_p2 = encode_melody([
        ("E3",2),("E4",2),("E3",2),("E4",2),("G3",2),("G4",2),("E3",2),("E4",2),
        ("A3",2),("A4",2),("A3",2),("A4",2),("C4",2),("A3",2),("E3",2),("A3",2),
        ("G#3",2),("B3",2),("E4",2),("B3",2),("G#3",2),("B3",2),("E4",2),("B3",2),
        ("A3",2),("E3",2),("A3",2),("C4",2),("A3",4),("E3",4),
    ], inst=6)
    t6_tri = encode_melody([
        ("E3",2),("B2",2),("E3",2),("B2",2),("G#3",2),("E3",2),("G#3",2),("E3",2),
        ("A3",2),("E3",2),("A3",2),("E3",2),("A3",2),("E3",2),("A3",2),("E3",2),
        ("E3",2),("B2",2),("E3",2),("B2",2),("G#3",2),("E3",2),("B3",2),("E3",2),
        ("A3",2),("E3",2),("A3",2),("E3",2),("A3",4),("E3",4),
    ], inst=3)
    t6_noi = encode_drums([
        ("K",2),("H",2),("S",2),("H",2),("K",2),("H",2),("S",2),("H",2),
    ] * 4)
    songs.append(("PRISM-KILN RAVE", "HYPER TECH", 4, t6_p1, t6_p2, t6_tri, t6_noi))

    # ------------------------------------------------------------------
    # TRACK 7: MIRAGE 7 ANGLES (Desert Prog-Rock — Boss 5 Vex-Osiris)
    # Exotic E-Phrygian Dominant guitar riffs & laser staccato! (speed=5)
    # ------------------------------------------------------------------
    t7_p1 = encode_melody([
        ("E4",2),("F4",2),("G#4",4),("A4",2),("G#4",2),("F4",2),("E4",2),
        ("E4",2),("F4",2),("G#4",2),("B4",2),("C5",4),("B4",4),
        ("D5",2),("C5",2),("B4",2),("A4",2),("G#4",4),("F4",4),
        ("E4",2),("F4",2),("G#4",2),("F4",2),("E4",6),("R",2),
    ], inst=5)
    t7_p2 = encode_melody([
        ("E3",2),("E3",2),("F3",2),("E3",2),("G#3",2),("E3",2),("F3",2),("E3",2),
        ("E3",2),("E3",2),("F3",2),("G#3",2),("A3",4),("G#3",4),
        ("F3",2),("F3",2),("G3",2),("A3",2),("G#3",4),("F3",4),
        ("E3",2),("F3",2),("E3",2),("D3",2),("E3",6),("R",2),
    ], inst=4)
    t7_tri = encode_melody([
        ("E3",4),("F3",4),("E3",4),("F3",4), ("E3",4),("G#3",4),("A3",4),("G#3",4),
        ("F3",4),("D3",4),("E3",4),("F3",4), ("E3",4),("B2",4),("E3",6),("R",2),
    ], inst=3)
    t7_noi = encode_drums([
        ("K",2),("H",2),("S",2),("K",2),("H",2),("K",2),("S",2),("H",2),
    ] * 4)
    songs.append(("MIRAGE 7 ANGLES", "PROG ROCK", 5, t7_p1, t7_p2, t7_tri, t7_noi))

    # ------------------------------------------------------------------
    # TRACK 8: CELESTIAL 99 (Trance-Techno Danmaku Rave — Boss 6 Seraph)
    # Euphoric soaring Euro-Trance melodies + rolling 16th bass! (speed=3)
    # ------------------------------------------------------------------
    t8_p1 = encode_melody([
        ("C5",4),("G4",2),("C5",2),("D5",4),("Eb5",4), ("F5",4),("Eb5",2),("D5",2),("C5",4),("G4",4),
        ("Ab4",4),("Bb4",4),("C5",4),("D5",4),          ("Eb5",4),("D5",2),("C5",2),("B4",6),("R",2),
    ], inst=7)
    t8_p2 = encode_melody([
        ("C4",2),("G4",2),("C4",2),("G4",2),("Eb4",2),("G4",2),("Eb4",2),("G4",2),
        ("F4",2),("Ab4",2),("F4",2),("Ab4",2),("C4",2),("G4",2),("C4",2),("G4",2),
        ("Ab3",2),("Eb4",2),("Bb3",2),("F4",2),("C4",2),("G4",2),("D4",2),("F4",2),
        ("G3",2),("D4",2),("G3",2),("D4",2),("G3",2),("B3",2),("D4",2),("G4",2),
    ], inst=2)
    t8_tri = encode_melody([
        ("C3",2),("C4",2),("C3",2),("C4",2),("C3",2),("C4",2),("C3",2),("C4",2),
        ("F3",2),("F4",2),("F3",2),("F4",2),("C3",2),("C4",2),("C3",2),("C4",2),
        ("Ab2",2),("Ab3",2),("Bb2",2),("Bb3",2),("C3",2),("C4",2),("D3",2),("D4",2),
        ("G2",2),("G3",2),("G2",2),("G3",2),("G2",2),("G3",2),("B2",2),("G3",2),
    ], inst=3)
    t8_noi = encode_drums([
        ("K",2),("H",1),("H",1),("S",2),("H",2), ("K",2),("H",1),("H",1),("S",2),("C",2),
    ] * 4)
    songs.append(("CELESTIAL 99", "TRANCE", 3, t8_p1, t8_p2, t8_tri, t8_noi))

    # ------------------------------------------------------------------
    # TRACK 9: REQUIEM OVERDRIVE (Speed-Metal / Symphonic Rock Finale!)
    # Reprises the D-minor Overture motif at blistering 172 BPM shred! (speed=4)
    # ------------------------------------------------------------------
    t9_p1 = encode_melody([
        ("D5",2),("F5",2),("A5",4),("G5",2),("F5",2),("E5",4),
        ("D5",2),("E5",2),("F5",2),("G5",2),("A5",6),("R",2),
        ("Bb5",2),("A5",2),("G5",2),("F5",2),("E5",2),("F5",2),("G5",4),
        ("F5",2),("E5",2),("C#5",2),("E5",2),("D5",6),("R",2),
    ], inst=5)
    t9_p2 = encode_melody([
        ("D4",2),("D4",2),("F4",2),("D4",2),("C4",2),("C4",2),("E4",2),("C4",2),
        ("Bb3",2),("Bb3",2),("D4",2),("Bb3",2),("A3",2),("A3",2),("C#4",2),("E4",2),
        ("G3",2),("G3",2),("Bb3",2),("G3",2),("C4",2),("C4",2),("E4",2),("G4",2),
        ("D4",2),("A3",2),("A3",2),("C#4",2),("D4",6),("R",2),
    ], inst=8)
    t9_tri = encode_melody([
        ("D3",2),("D3",2),("D3",2),("D3",2),("C3",2),("C3",2),("C3",2),("C3",2),
        ("Bb2",2),("Bb2",2),("Bb2",2),("Bb2",2),("A2",2),("A2",2),("A2",2),("A2",2),
        ("G2",2),("G2",2),("G2",2),("G2",2),("C3",2),("C3",2),("C3",2),("C3",2),
        ("D3",2),("A2",2),("A2",2),("C#3",2),("D3",6),("R",2),
    ], inst=3)
    t9_noi = encode_drums([
        ("K",2),("S",2),("K",1),("K",1),("S",2), ("K",2),("S",2),("K",1),("K",1),("C",2),
    ] * 4)
    songs.append(("REQUIEM OVERDRIVE", "SPEED MTL", 4, t9_p1, t9_p2, t9_tri, t9_noi))

    return songs
