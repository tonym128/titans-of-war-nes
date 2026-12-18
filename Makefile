# TITANS OF WAR — build: make | make run | make test
ROM      = titans_of_war.nes
CA65     = ca65
LD65     = ld65
PY       = python3
EMU     ?= mesen

ARENA_OUT  = gen/arenas.json
SPRITE_OUT = gen/sprites.pkl
ASSETS     = gen/chr.bin gen/views.bin gen/panels.bin gen/proj.bin gen/fixed_data.inc gen/game_data.inc gen/sound_data.inc
SRC        = $(wildcard src/*.s src/*.inc)

all: $(ROM)

gen/render_arenas: tools/render_arenas.c
	@mkdir -p gen
	gcc -O2 -o $@ $< -lm

$(ARENA_OUT): gen/render_arenas
	./gen/render_arenas

$(SPRITE_OUT): tools/fighters.py tools/build_sprites.py
	@mkdir -p gen
	$(PY) tools/build_sprites.py $@

$(ASSETS) &: $(ARENA_OUT) $(SPRITE_OUT) tools/build.py tools/panels.py tools/font.py tools/music_gen.py
	$(PY) tools/build.py

gen/main.o: $(SRC) $(ASSETS)
	$(CA65) -I . --bin-include-dir . -o $@ -g src/main.s

$(ROM): gen/main.o mmc5.cfg
	$(LD65) -C mmc5.cfg -o $@ --dbgfile gen/titans.dbg -m gen/titans.map -Ln titans_of_war.lbl gen/main.o

run: $(ROM)
	$(EMU) $(ROM)

test: $(ROM)
	$(PY) tests/verify.py $(ROM)

clean:
	rm -rf gen $(ROM)

.PHONY: all run test clean site

# Re-record gameplay and rebuild the website media in docs/ (slow, ~10 min)
site: $(ROM)
	python3 tools/media/capture.py
	python3 tools/media/site_assets.py
