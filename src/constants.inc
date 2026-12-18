; =====================================================================
; TITANS OF WAR — hardware constants, bank map and RAM layout
; MMC5: 256 KiB PRG (32 x 8 KiB), 1 MiB CHR (4 quarters x 256 KiB), ExGrafix
; =====================================================================

PPUCTRL   = $2000
PPUMASK   = $2001
PPUSTATUS = $2002
OAMADDR   = $2003
PPUSCROLL = $2005
PPUADDR   = $2006
PPUDATA   = $2007
OAMDMA    = $4014

SQ1_VOL   = $4000
SQ1_SWEEP = $4001
SQ1_LO    = $4002
SQ1_HI    = $4003
SQ2_VOL   = $4004
SQ2_SWEEP = $4005
SQ2_LO    = $4006
SQ2_HI    = $4007
TRI_LIN   = $4008
TRI_LO    = $400A
TRI_HI    = $400B
NOI_VOL   = $400C
NOI_LO    = $400E
NOI_HI    = $400F
APU_STAT  = $4015
APU_FRAME = $4017
JOY1      = $4016

MMC5_PRG_MODE = $5100
MMC5_CHR_MODE = $5101
MMC5_RAM_PRO1 = $5102
MMC5_RAM_PRO2 = $5103
MMC5_EX_MODE  = $5104   ; 1 = ExGrafix, 2 = CPU RAM (only while the PPU is off)
MMC5_NT_MAP   = $5105
MMC5_FILL_TILE = $5106
MMC5_FILL_ATTR = $5107
MMC5_PRG_RAM  = $5113
MMC5_PRG_8000 = $5114
MMC5_PRG_A000 = $5115
MMC5_PRG_C000 = $5116
MMC5_PRG_E000 = $5117
MMC5_CHR_SP0  = $5120   ; 8 x 1 KiB sprite banks $5120..$5127
MMC5_CHR_HI   = $5130   ; upper CHR bits: latched into sprite banks on write, used live by ExGrafix
MMC5_IRQ_LINE = $5203
MMC5_IRQ_STAT = $5204
MMC5_MUL_A    = $5205
MMC5_MUL_B    = $5206
MMC5_EXRAM    = $5C00

BTN_A      = $80
BTN_B      = $40
BTN_SELECT = $20
BTN_START  = $10
BTN_UP     = $08
BTN_DOWN   = $04
BTN_LEFT   = $02
BTN_RIGHT  = $01

; ---- PRG banks (8 KiB) ----
BANK_GAME    = 0    ; $8000: fight code + sprite tables
BANK_SCREENS = 1    ; $8000: story, title, ladder, VS, results, ending
BANK_AUDIO   = 2    ; $8000: 2A03 driver + music (swapped in by the NMI)
BANK_PROJ    = 3    ; $A000: enemy screen positions per arena view
BANK_PANELS  = 4    ; $A000: panels (2 banks)
BANK_VIEWS   = 6    ; $A000: arena screens (4 per bank)
BANK_FIXED_C000 = 30
BANK_FIXED_E000 = 31

; ---- Game states ----
ST_STORY  = 0
ST_TITLE  = 1
ST_LADDER = 2
ST_VS     = 3
ST_FIGHT  = 4
ST_RESULT = 5
ST_ENDING = 6

; ---- Songs (tools/music_gen.py) & SFX (src/audio.s) ----
SONG_INTRO   = 0
SONG_TITLE   = 1
SONG_FIGHT0  = 2
SONG_FIGHT1  = 7
SONG_FIGHT2  = 9
SONG_VICTORY = 5
SONG_LADDER  = 4

SFX_NONE    = 0
SFX_BLIP    = 1
SFX_MOVE    = 2
SFX_SELECT  = 3
SFX_SHOT    = 4
SFX_DASH    = 5
SFX_EXPLODE = 6
SFX_COMPASS = 7
SFX_EJECT   = 8
SFX_LANCE   = 9
SFX_SHIELD  = 10
SFX_POWER   = 11
SFX_ALARM   = 12

; ---- Screen layout ----
PLAYER_X   = 36         ; Varro's 56x112 sprite block, bottom-left
PLAYER_Y   = 127        ; OAM y of the top row (sprites draw one line lower)
HIT_X      = 64         ; where enemy shots land on Varro
HIT_Y      = 168
SCROLL_ROW = 24         ; tall scroller rows 24-25 on the story screens

; =====================================================================
; ZERO PAGE
; =====================================================================
.segment "ZEROPAGE"
nmi_ready:      .res 1
frame_lo:       .res 1
frame_hi:       .res 1
pad:            .res 1
pad_old:        .res 1
pad_new:        .res 1
ptr0:           .res 2
ptr1:           .res 2
ptr2:           .res 2
tmp0:           .res 1
tmp1:           .res 1
tmp2:           .res 1
tmp3:           .res 1
tmp4:           .res 1
tmp5:           .res 1
tmp6:           .res 1
tmp7:           .res 1
oam_idx:        .res 1
oam_full:       .res 1
rng_lo:         .res 1
rng_hi:         .res 1
cur_bank_8000:  .res 1
cur_bank_a000:  .res 1
aud_ptr:        .res 2
aud_tmp:        .res 1
ppu_ctrl_val:   .res 1
ppu_mask_val:   .res 1
scroll_x:       .res 1
scroll_y:       .res 1
chr_hi:         .res 1      ; BG CHR quarter for ExGrafix
pal_dirty:      .res 1
vram_len:       .res 1
irq_on:         .res 1
irq_line:       .res 1
split_x:        .res 1
split_ctrl:     .res 1
game_state:     .res 1
sub_state:      .res 1
timer:          .res 1
timer_hi:       .res 1
fade_lvl:       .res 1
str_ptr:        .res 2

; =====================================================================
; RAM
; =====================================================================
.segment "OAMBUF"
oam_buf:        .res 256

.segment "BSS"
pal_buf:        .res 32
pal_base:       .res 32
vram_buf:       .res 160
spr_kb_lo:      .res 8
spr_kb_hi:      .res 8
; audio driver
aud_playing:    .res 1
aud_song:       .res 1
aud_speed:      .res 1
aud_tick_cnt:   .res 1
aud_ch_lo:      .res 4
aud_ch_hi:      .res 4
aud_ch_start_l: .res 4
aud_ch_start_h: .res 4
aud_ch_dur:     .res 4
aud_ch_inst:    .res 4
aud_ch_age:     .res 4
aud_ch_note:    .res 4
aud_ch_meter:   .res 4
sfx_id:         .res 1
sfx_tmr:        .res 1
; story / screens
page:           .res 1
text_col:       .res 1
text_row:       .res 1
text_x0:        .res 1
text_y0:        .res 1
text_done:      .res 1
scroll_pos:     .res 2      ; scroller position in pixels
scroll_char:    .res 2      ; next text character to stream in
blink:          .res 1
line_step:      .res 1
; ladder
champ:          .res 1      ; current opponent 0..9
continues:      .res 1
result_win:     .res 1
; fight
arena:          .res 1
view_row:       .res 1
view_col:       .res 1
view_id:        .res 1
p_hp:           .res 1
p_state:        .res 1
p_timer:        .res 1
p_hurt:         .res 1
p_frame:        .res 1
p_cool:         .res 1
weapon:         .res 1
cross_x:        .res 1
cross_y:        .res 1
move_dir:       .res 1
e_hp_lo:        .res 1
e_hp_hi:        .res 1
e_max_lo:       .res 1
e_max_hi:       .res 1
e_state:        .res 1
e_timer:        .res 1
e_node:         .res 1
e_shots:        .res 1
e_pose:         .res 1
e_x:            .res 1
e_y:            .res 1
e_size:         .res 1
e_step:         .res 1
e_flash:        .res 1
e_tx:           .res 1      ; run target (screen)
e_ty:           .res 1
e_ox:           .res 1      ; run origin
e_oy:           .res 1
e_occ:          .res 1      ; screen row below which scenery hides him (255 none)
e_cover_y:      .res 1
e_vis:          .res 1
fight_end:      .res 1
hud_dirty:      .res 1
shake:          .res 1
fx_kind:        .res 1      ; one-shot effect (spark, hit, parry)
fx_x:           .res 1
fx_y:           .res 1
fx_t:           .res 1
; projectiles: 0..2 player shots, 3..5 enemy shots
NUM_SHOTS = 6
sh_t:           .res NUM_SHOTS  ; frames left (0 = free)
sh_tot:         .res NUM_SHOTS
sh_x:           .res NUM_SHOTS  ; 8.8 fixed position
sh_xl:          .res NUM_SHOTS
sh_y:           .res NUM_SHOTS
sh_yl:          .res NUM_SHOTS
sh_dx:          .res NUM_SHOTS  ; 8.8 signed step
sh_dxl:         .res NUM_SHOTS
sh_dy:          .res NUM_SHOTS
sh_dyl:         .res NUM_SHOTS
sh_fx:          .res NUM_SHOTS
sh_dmg:         .res NUM_SHOTS
p_pose_t:       .res 1
e_pose_t:       .res 1
e_unit:         .res 1
new_row:        .res 1
; cover dash camera pan (see fight_move)
mv_dir:         .res 1      ; 0 left, 1 right, 2 forward, 3 back
mv_t:           .res 1
pan_x:          .res 2      ; signed: picture shift right
pan_y:          .res 2      ; signed: picture shift down
p_dx:           .res 1      ; signed offsets for Varro's sprite block
p_dy:           .res 1
p_pos:          .res 1      ; shuffle along the cover, 0..SHUF_MAX (centre SHUF_C)
p_walk:         .res 1      ; 1 while shuffling this frame
tap_dir:        .res 1      ; last left/right press, for double taps
tap_t:          .res 1      ; frames left to complete a double tap
split_mode:     .res 1      ; 0 = X-only scroller split, 1 = full XY split
nx_x:           .res 1      ; next frame's XY split, copied by the NMI
nx_y:           .res 1
nx_nt:          .res 1
nx_lo:          .res 1
sp_y:           .res 1      ; live XY split (read by the IRQ)
sp_nt:          .res 1
sp_lo:          .res 1
new_col:        .res 1
mask_buf:       .res 4
tile_base:      .res 1
cells_n:        .res 1
cell_k:         .res 1
cell_r:         .res 1
cell_c:         .res 1
cell_x:         .res 1
cell_xh:        .res 1
st_from:        .res 1
st_to:          .res 1
st_from2:       .res 1
st_to2:         .res 1
st_frames:      .res 1
st_neg:         .res 1
hud1:           .res 32
hud2:           .res 32
