; =====================================================================
; TITANS OF WAR — over-the-shoulder cover duel (BANK_GAME at $8000)
;
; Varro holds one of 9 cover spots (3 rows x 3 columns), each a full
; pre-rendered ExGrafix screen. The champion fights from 6 cover spots at
; the far end: hiding, peeking out to fire bursts, flanking to new cover,
; or charging down the lane. Screen positions for every spot, from every
; camera, come from the renderer (gen/proj.bin at $A000).
;
; Controls: hold B = pop out and aim, D-pad = crosshair, A = fire / slash.
;           In cover: D-pad dashes between cover, A = blind fire.
;           SELECT = next weapon.
; =====================================================================
.segment "GAME"

; Player states
PS_COVER = 0
PS_AIM   = 1
PS_FIRE  = 2
PS_BLIND = 3
PS_MOVE  = 4
PS_KO    = 5
PS_WIN   = 6

; Enemy states
ES_HIDE   = 0
ES_ALERT  = 1
ES_EXPOSE = 2
ES_MOVE   = 3
ES_CHARGE = 4
ES_STRIKE = 5
ES_HIT    = 6
ES_KO     = 7

; Enemy poses (tools/fighters.py ENEMY_POSES)
EP_COVER = 0
EP_AIM   = 1
EP_FIRE  = 2
EP_HIT   = 3
EP_RUN0  = 4
EP_RUN1  = 5
EP_MELEE = 6
EP_KO    = 7

; Player frames (tools/build_sprites.py PLAYER_FRAMES)
PF_COVER0 = 0
PF_COVER1 = 1
PF_HIT    = 2
PF_RUN0   = 3
PF_RUN1   = 4
PF_WIN    = 5
PF_KO     = 6
PF_AIM    = 7       ; + weapon * 2 (fire = aim + 1)

W_SWORD   = 0
W_GATLING = 6

MUZZLE_X  = 96
SHUF_C    = 24              ; Varro shuffles along his cover: x offset p_pos - SHUF_C
SHUF_MAX  = 64              ;   from -24 px to +40 px
TAP_WINDOW = 16             ; frames to land the second tap of a double tap
MUZZLE_Y  = 150

fight_tick:
    lda sub_state
    asl a
    tax
    lda fs_tbl,x
    sta ptr2
    lda fs_tbl+1,x
    sta ptr2+1
    jmp (ptr2)

fs_tbl:
    .word fight_init, fight_play, fight_move, fight_out

; ---------------------------------------------------------------------
fight_init:
    jsr ppu_off
    jsr clear_oam
    jsr clear_screens
    ldx champ
    lda champ_arena,x
    sta arena
    sta chr_hi
    lda #$00
    sta view_row
    sta p_state
    sta result_win
    sta mv_t
    sta p_dx
    sta p_dy
    sta p_walk
    sta tap_t
    sta p_hurt
    sta p_cool
    sta p_pose_t
    sta e_pose_t
    sta e_flash
    sta fight_end
    sta fx_t
    sta scroll_x
    sta scroll_y
    ldx #NUM_SHOTS - 1
@cs:
    sta sh_t,x
    dex
    bpl @cs
    lda #$01
    sta view_col
    lda #SHUF_C
    sta p_pos
    lda #100
    sta p_hp
    ldx arena
    lda default_weapon,x
    sta weapon
    lda #160
    sta cross_x
    lda #116
    sta cross_y
    ; champion
    ldx champ
    lda ai_hp,x
    sta e_hp_lo
    sta e_max_lo
    lda #$00
    sta e_hp_hi
    sta e_max_hi
    lda champ
    cmp #8
    bcc @hp_ok
    ; the last two champions are tougher: +80 hp
    lda e_hp_lo
    clc
    adc #80
    sta e_hp_lo
    sta e_max_lo
    lda #$00
    adc #$00
    sta e_hp_hi
    sta e_max_hi
@hp_ok:
    ; e_unit = max / 20 (hp per half bar segment), at least 1
    lda e_max_lo
    sta tmp0
    lda e_max_hi
    sta tmp1
    lda #20
    sta tmp2
    jsr div16_8
    lda tmp0
    bne @u
    lda #$01
@u:
    sta e_unit
    lda #$01
    sta e_node
    lda #ES_HIDE
    sta e_state
    lda #90
    sta e_timer
    ; palettes: arena BG + sprites
    lda arena
    asl a
    asl a
    asl a
    asl a
    tax
    ldy #$00
@bp:
    lda arena_bg_pal,x
    sta pal_base,y
    inx
    iny
    cpy #16
    bne @bp
    ldx #$00
@sp:
    lda fight_spr_pal,x
    sta pal_base+16,x
    inx
    cpx #16
    bne @sp
    ldx champ
    lda champ_pal_ofs,x
    tax
    lda champ_pal,x
    sta pal_base+25
    lda champ_pal+1,x
    sta pal_base+26
    lda champ_pal+2,x
    sta pal_base+27
    lda #$04
    sta fade_lvl
    jsr apply_fade
    ; sprite CHR: FX in $1000-$1FFF
    ldx #$04
@fx:
    lda #<FX_KB
    sta spr_kb_lo,x
    lda #>FX_KB
    sta spr_kb_hi,x
    inx
    cpx #$08
    bne @fx
    jsr calc_view
    lda view_id
    jsr load_view
    jsr hud_build
    jsr hud_direct
    jsr ppu_on
    ldx arena
    lda arena_song,x
    jsr play_song
    lda #SFX_ALARM
    jsr play_sfx
    inc sub_state
    rts

default_weapon: .byte 3, 4, 7
arena_song:     .byte SONG_FIGHT0, SONG_FIGHT1, SONG_FIGHT2
fight_spr_pal:
    .byte $0F,$07,$17,$37, $0F,$0F,$16,$10, $0F,$00,$10,$30, $0F,$16,$27,$30
champ_pal_ofs:  .byte 0,3,6,9,12,15,18,21,24,27
; enemy projectile FX by champion weapon (sword throws knives)
enemy_fx:       .byte 2, 7, 6, 5, 3, 3, 3, 9
size_w:         .byte 16, 24, 32, 40
size_h:         .byte 32, 48, 64, 80
size_cells:     .byte 2, 3, 4, 5
size_tile:      .byte $80, $80+8, $80+26, $80

calc_view:
    lda arena
    asl a
    asl a
    asl a
    adc arena           ; arena * 9
    sta tmp0
    lda view_row
    asl a
    adc view_row
    adc view_col
    adc tmp0
    sta view_id
    rts

; ---------------------------------------------------------------------
fight_play:
    jsr fade_in_tick
    jsr player_update
    lda sub_state
    cmp #$01
    bne @skip_ai
    jsr enemy_update
    jsr shots_update
@skip_ai:
    jsr end_check
    jsr fight_draw
    lda hud_dirty
    beq @r
    jsr hud_build
    jsr hud_queue
@r:
    rts

; ---------------------------------------------------------------------
; Cover dash: a camera whip instead of a fade.
; The old view pans away (sideways for left/right; for forward along the
; line from the lane's vanishing point through Varro, down-left, and the
; exact reverse for back) while
; Varro sprints, the new view loads during the one blank moment, then
; pans in and Varro slides into cover with a small landing shake.
; The pan is a mid-frame XY scroll split under the HUD; the MMC5 maps
; nametables 1-3 to fill mode (tile 0, blank in every CHR bank) so whatever
; scrolls into view around the picture is black.
; ---------------------------------------------------------------------
MV_LEFT  = 0
MV_RIGHT = 1
MV_FWD   = 2
MV_BACK  = 3
OUT_N    = 9                ; frames panning out
IN_N     = 11               ; frames panning in
SHAKE_N  = 6
PAN_LINE = 23               ; IRQ scanline for the split (HUD above)
PAN_ROW  = 23               ; nametable row shown under the split at rest

mv_out_tbl: .byte 4, 14, 30, 52, 80, 114, 154, 200, 240
mv_in_tbl:  .byte 200, 156, 118, 86, 60, 38, 22, 11, 4, 1, 0
mv_shake_x: .byte 3, <-3, 2, <-2, 1, 0
mv_shake_y: .byte 2, 0, <-1, 1, 0, 0

fight_move:
    lda mv_t
    bne @run
    ; ---- start ----
    lda #$FC                ; NT0 = CIRAM page 0, NT1-3 = fill
    sta MMC5_NT_MAP
    lda #$00
    sta MMC5_FILL_TILE
    sta MMC5_FILL_ATTR
    sta pan_x
    sta pan_x+1
    sta pan_y
    sta pan_y+1
    jsr pan_apply
    lda #PAN_LINE
    sta irq_line
    lda #$01
    sta split_mode
    sta irq_on
    lda mv_dir
    cmp #MV_FWD
    bne @run
    jsr hud_blank           ; the picture drops below the HUD: hide it
@run:
    inc mv_t
    lda mv_t
    cmp #OUT_N + 1
    bcs @after_out
    ; ---- pan out: offset = mv_out_tbl[t-1], away from the move ----
    tax
    lda mv_out_tbl-1,x
    jsr pan_set_out
    jmp @show
@after_out:
    bne @after_swap
    jsr mv_swap
    lda mv_t
@after_swap:
    sec
    sbc #OUT_N + 1
    cmp #IN_N
    bcs @shake
    ; ---- pan in: offset = mv_in_tbl[i], coming from the other side ----
    tax
    lda mv_in_tbl,x
    jsr pan_set_in
    lda mv_t
    cmp #OUT_N + 1 + IN_N - 3
    bcc @show
    lda #PS_COVER           ; last frames: slide into the crouch
    sta p_state
    jmp @show
@shake:
    sec
    sbc #IN_N
    cmp #SHAKE_N
    bcs @done
    tax
    lda mv_shake_x,x
    sta pan_x
    jsr sext_x
    lda mv_shake_y,x
    sta pan_y
    jsr sext_y
    lda #$00
    sta p_dx
    sta p_dy
@show:
    jsr pan_apply
    jmp fight_draw
@done:
    lda #$00
    sta irq_on
    sta split_mode
    sta mv_t
    sta p_dx
    sta p_dy
    lda #$44
    sta MMC5_NT_MAP
    lda #PS_COVER
    sta p_state
    lda mv_dir
    cmp #MV_BACK
    bne @hud_ok
    lda #$01                ; HUD was kept blank while the view rose
    sta hud_dirty
@hud_ok:
    lda #$01
    sta sub_state
    jmp fight_draw

; sign-extend pan_x / pan_y low bytes (X preserved)
sext_x:
    lda pan_x
    and #$80
    beq @p
    lda #$FF
@p:
    sta pan_x+1
    rts
sext_y:
    lda pan_y
    and #$80
    beq @p
    lda #$FF
@p:
    sta pan_y+1
    rts

; A = offset 0..240. Left/forward push the picture +, right/back push it -.
; Varro leads the camera a little and bobs as he runs.
pan_set_out:
    sta tmp0
    jsr pan_zero
    lda mv_dir
    cmp #MV_RIGHT
    beq @right
    cmp #MV_FWD
    beq @fwd
    cmp #MV_BACK
    beq @back
    ; left: picture slides right, Varro edges left
    lda tmp0
    sta pan_x
    lsr a
    lsr a
    lsr a
    eor #$FF
    clc
    adc #$01
    sta p_dx
    jmp run_bob
@right:
    lda tmp0
    jsr neg_to_x
    lda tmp0
    lsr a
    lsr a
    sta p_dx
    jmp run_bob
@fwd:                       ; picture streams down-left, away from the lane's
    lda tmp0                ; vanishing point; Varro holds his spot
    sta pan_y
    jsr persp_x
    jmp neg_to_x
@back:                      ; exact reverse: up-right
    lda tmp0
    jsr neg_to_y
    jsr persp_x
    sta pan_x
    rts

; A = tmp0 * slope >> 8: the sideways part of a forward/back pan, so the
; picture moves along the line from the focus of expansion through Varro
; (from tools/render_arenas.c's camera: dx/dy = 0.69 on the flat arenas,
; 0.60 up the mountain slope).
persp_slope: .byte 176, 176, 154
persp_x:
    lda tmp0
    sta MMC5_MUL_A
    ldx arena
    lda persp_slope,x
    sta MMC5_MUL_B
    lda MMC5_MUL_B          ; high byte of the product
    rts

; A = remaining offset 200..0; the new view arrives from the far side
pan_set_in:
    sta tmp0
    jsr pan_zero
    lda mv_dir
    cmp #MV_RIGHT
    beq @right
    cmp #MV_FWD
    beq @fwd
    cmp #MV_BACK
    beq @back
    ; left: new picture comes in from the left, Varro catches up from the right
    lda tmp0
    jsr neg_to_x
    lda tmp0
    lsr a
    lsr a
    lsr a
    sta p_dx
    jmp run_bob
@right:
    lda tmp0
    sta pan_x
    lda tmp0
    lsr a
    lsr a
    lsr a
    eor #$FF
    clc
    adc #$01
    sta p_dx
    jmp run_bob
@fwd:                       ; new picture arrives from the up-right
    lda tmp0
    jsr neg_to_y
    jsr persp_x
    sta pan_x
    rts
@back:                      ; new picture arrives from the down-left
    lda tmp0
    sta pan_y
    jsr persp_x
    jmp neg_to_x

run_bob:
    lda p_state
    cmp #PS_MOVE
    bne @r
    lda frame_lo
    and #$04
    beq @r
    lda p_dy
    clc
    adc #$02
    sta p_dy
@r:
    rts

pan_zero:
    lda #$00
    sta pan_x
    sta pan_x+1
    sta pan_y
    sta pan_y+1
    sta p_dx
    sta p_dy
    rts

neg_to_x:                   ; pan_x = -A (pan_zero has cleared it, so A = 0 is a no-op)
    beq @r
    eor #$FF
    clc
    adc #$01
    sta pan_x
    lda #$FF
    sta pan_x+1
@r:
    rts
neg_to_y:
    beq @r
    eor #$FF
    clc
    adc #$01
    sta pan_y
    lda #$FF
    sta pan_y+1
@r:
    rts

; Turn pan_x/pan_y into next frame's split registers (nx_*).
; X scroll = -pan_x, starting in fill NT1 when the picture moved right.
; Y = PAN_ROW - pan_y, starting in fill NT2 when that leaves 0..239.
pan_apply:
    lda #$00
    sta tmp0                ; nametable index
    sec
    sbc pan_x
    sta nx_x
    lda pan_x+1
    bmi @yv
    ora pan_x
    beq @yv
    lda #$01
    sta tmp0
@yv:
    lda #PAN_ROW
    sec
    sbc pan_y
    sta tmp1
    lda #$00
    sbc pan_y+1
    bmi @neg
    bne @big
    lda tmp1
    cmp #240
    bcc @ok
@big:
    lda tmp1
    sec
    sbc #240
    sta tmp1
    jmp @fill
@neg:
    lda tmp1
    clc
    adc #240
    sta tmp1
@fill:
    lda tmp0
    ora #$02
    sta tmp0
@ok:
    lda tmp1
    sta nx_y
    lda tmp0
    asl a
    asl a
    sta nx_nt
    lda tmp1
    and #$F8
    asl a
    asl a
    sta tmp2
    lda nx_x
    lsr a
    lsr a
    lsr a
    ora tmp2
    sta nx_lo
    rts

; Load the destination cover view (the screen is all fill by now)
mv_swap:
    jsr ppu_off
    lda #SHUF_C             ; arrive in the middle of the new cover
    sta p_pos
    lda #$00
    sta p_walk
    lda new_row
    sta view_row
    lda new_col
    sta view_col
    jsr calc_view
    lda view_id
    jsr load_view
    lda mv_dir
    cmp #MV_BACK
    beq @nohud              ; the view rises under the HUD row: add it later
    jsr hud_build
    jsr hud_direct
@nohud:
    ; a flank in progress snaps to its new cover
    lda e_state
    cmp #ES_MOVE
    bne @chk_charge
    lda e_tx
    sta e_node
    lda #ES_HIDE
    sta e_state
    lda #30
    sta e_timer
    jmp @nm
@chk_charge:
    ; a charge/strike misses if Varro moves away, but hits if he runs into it
    cmp #ES_CHARGE
    beq @charging
    cmp #ES_STRIKE
    bne @nm
    lda e_timer
    cmp #$09                ; blow already landed (follow-through): just reset
    bcc @evade
@charging:
    lda mv_dir
    cmp #MV_FWD
    bne @evade
    lda #ES_STRIKE
    sta e_state
    lda #$07
    sta e_step
    lda #$09
    sta e_timer
    jmp @nm
@evade:
    jsr go_hide
@nm:
    ldx #NUM_SHOTS - 1
    lda #$00
@cs:
    sta sh_t,x
    dex
    bpl @cs
    lda mv_in_tbl
    jsr pan_set_in
    jsr pan_apply
    ; ppu_off dropped the split: re-arm it before the first frame is shown
    lda #$01
    sta split_mode
    sta irq_on
    lda #PAN_LINE
    sta irq_line
    jmp ppu_on

; Blank the two HUD rows (queued)
hud_blank:
    ldx vram_len
    lda #$20
    sta vram_buf,x
    lda #$20
    sta vram_buf+1,x
    lda #64
    sta vram_buf+2,x
    ldy #64
    lda #$00
@b:
    sta vram_buf+3,x
    inx
    dey
    bne @b
    sta vram_buf+3,x
    txa
    clc
    adc #$03
    sta vram_len
    rts

fight_out:
    jsr fight_draw
    jsr fade_out_tick
    bcc @r
    lda #ST_RESULT
    jmp set_state
@r:
    rts

end_check:
    lda p_state
    cmp #PS_KO
    beq @tick
    cmp #PS_WIN
    bne @r
@tick:
    inc fight_end
    lda fight_end
    cmp #150
    bcc @r
    lda #$03
    sta sub_state
@r:
    rts

; ---------------------------------------------------------------------
; PLAYER
; ---------------------------------------------------------------------
player_update:
    lda p_cool
    beq @c0
    dec p_cool
@c0:
    lda p_hurt
    beq @h0
    dec p_hurt
@h0:
    lda p_pose_t
    beq @p0
    dec p_pose_t
@p0:
    lda p_state
    cmp #PS_KO
    bcc @alive
    rts
@alive:
    ; SELECT: next weapon this arena allows
    lda pad_new
    and #BTN_SELECT
    beq @nosel
    ldx arena
    lda arena_loadout,x
    sta tmp0
    ldy #$08
@nw:
    inc weapon
    lda weapon
    and #$07
    sta weapon
    tax
    lda bit_tbl,x
    and tmp0
    bne @got
    dey
    bne @nw
@got:
    lda #$01
    sta hud_dirty
    lda #SFX_MOVE
    jsr play_sfx
@nosel:
    lda pad
    and #BTN_B
    jne @aiming
    ; ---- in cover ----
    lda p_state
    cmp #PS_BLIND
    bne @cov
    lda p_pose_t
    bne @cov_in
@cov:
    lda #PS_COVER
    sta p_state
@cov_in:
    lda tap_t
    beq @tt
    dec tap_t
@tt:
    ; up/down: dash forward/back on one press
    lda pad_new
    and #(BTN_UP | BTN_DOWN)
    beq @lr
    jmp try_move
@lr:
    ; left/right: a double tap dashes to the next cover...
    lda pad_new
    and #(BTN_LEFT | BTN_RIGHT)
    beq @hold
    cmp tap_dir
    bne @first
    ldx tap_t
    beq @first
    lda #$00
    sta tap_t
    jmp try_move
@first:
    sta tap_dir
    lda #TAP_WINDOW
    sta tap_t
@hold:
    ; ...and holding shuffles Varro along the cover he's behind
    lda #$00
    sta p_walk
    lda pad
    and #BTN_LEFT
    beq @nleft
    lda p_pos
    beq @nodash
    dec p_pos
    inc p_walk
    jmp @nodash
@nleft:
    lda pad
    and #BTN_RIGHT
    beq @nodash
    lda p_pos
    cmp #SHUF_MAX
    bcs @nodash
    inc p_pos
    inc p_walk
@nodash:
    lda pad_new
    and #BTN_A
    beq @r
    lda weapon
    beq @r              ; no blind sword swings
    lda p_cool
    bne @r
    lda #PS_BLIND
    sta p_state
    lda #$01
    sta tmp7            ; blind
    jmp player_fire
@r:
    rts
@aiming:
    lda p_state
    cmp #PS_FIRE
    bne @setaim
    lda p_pose_t
    bne @aimed
@setaim:
    lda #PS_AIM
    sta p_state
@aimed:
    ; crosshair
    lda pad
    and #BTN_LEFT
    beq @nl
    lda cross_x
    cmp #12
    bcc @nl
    sbc #$02
    sta cross_x
@nl:
    lda pad
    and #BTN_RIGHT
    beq @nr
    lda cross_x
    cmp #240
    bcs @nr
    adc #$02
    sta cross_x
@nr:
    lda pad
    and #BTN_UP
    beq @nu
    lda cross_y
    cmp #36
    bcc @nu
    sbc #$02
    sta cross_y
@nu:
    lda pad
    and #BTN_DOWN
    beq @nd
    lda cross_y
    cmp #206
    bcs @nd
    adc #$02
    sta cross_y
@nd:
    lda p_cool
    bne @r2
    lda weapon
    cmp #W_GATLING
    bne @semi
    lda pad
    and #BTN_A
    bne @fire
    rts
@semi:
    lda pad_new
    and #BTN_A
    beq @r2
@fire:
    lda #PS_FIRE
    sta p_state
    lda #$00
    sta tmp7
    jmp player_fire
@r2:
    rts

bit_tbl: .byte $01,$02,$04,$08,$10,$20,$40,$80

; D-pad in cover: dash to the neighbouring cover spot
try_move:
    lda view_row
    sta new_row
    lda view_col
    sta new_col
    lda pad_new
    and #BTN_LEFT
    beq @a
    lda view_col
    beq @no
    dec new_col
    lda #MV_LEFT
    jmp @go
@a:
    lda pad_new
    and #BTN_RIGHT
    beq @b
    lda view_col
    cmp #$02
    bcs @no
    inc new_col
    lda #MV_RIGHT
    jmp @go
@b:
    lda pad_new
    and #BTN_UP
    beq @c
    lda view_row
    cmp #$02
    bcs @no
    inc new_row
    lda #MV_FWD
    jmp @go
@c:
    lda view_row
    beq @no
    dec new_row
    lda #MV_BACK
@go:
    sta mv_dir
    lda #$00
    sta mv_t
    lda #PS_MOVE
    sta p_state
    lda #$02
    sta sub_state
    lda #SFX_DASH
    jmp play_sfx
@no:
    rts

; Fire the current weapon. tmp7 = 1 for blind fire from cover.
player_fire:
    ldx weapon
    lda weapon_cool,x
    sta p_cool
    lda #$08
    sta p_pose_t
    cpx #W_SWORD
    bne @ranged
    ; ---- sword slash: hits a charging champion in reach, parries shots ----
    lda #$0C
    sta p_pose_t
    lda #SFX_LANCE
    jsr play_sfx
    lda #14
    sta fx_kind
    lda cross_x
    sta fx_x
    lda cross_y
    sta fx_y
    lda #$08
    sta fx_t
    lda e_state
    cmp #ES_STRIKE
    beq @slash_hit
    cmp #ES_CHARGE
    bne @r
    lda e_step
    cmp #$05
    bcc @r
@slash_hit:
    ldx #W_SWORD
    lda weapon_dmg,x
    jsr enemy_damage
    lda e_hp_hi
    bmi @r
    ora e_hp_lo
    beq @r
    lda #ES_HIT
    sta e_state
    lda #24
    sta e_timer
@r:
    rts
@ranged:
    ; free player shot slot 0..2
    ldy #$00
@slot:
    lda sh_t,y
    beq @free
    iny
    cpy #$03
    bne @slot
    rts
@free:
    sty tmp6
    ; target = crosshair (+8, the reticle's centre) + spread
    lda weapon_spread,x
    ldy tmp7
    beq @sp
    lda #12
@sp:
    jsr jitter
    clc
    adc cross_x
    adc #$07
    sta tmp4
    lda weapon_spread,x
    ldy tmp7
    beq @sp2
    lda #10
@sp2:
    jsr jitter
    clc
    adc cross_y
    adc #$06
    sta tmp5
    ldx weapon
    lda weapon_travel,x
    bne @tv
    lda #$01
@tv:
    sta tmp3
    lda #MUZZLE_X - SHUF_C
    clc
    adc p_pos
    sta tmp0
    lda #MUZZLE_Y
    sta tmp1
    lda weapon_fx,x
    sta tmp2
    lda weapon_dmg,x
    ldy tmp7
    beq @dm
    lsr a               ; blind fire hits for half
@dm:
    ldx tmp6
    sta sh_dmg,x
    jsr spawn_shot
    lda #10
    sta fx_kind
    lda #MUZZLE_X - 4 - SHUF_C
    clc
    adc p_pos
    sta fx_x
    lda #MUZZLE_Y - 8
    sta fx_y
    lda #$03
    sta fx_t
    lda #SFX_SHOT
    jmp play_sfx

; A = spread s -> A = random in [-2s, 2s] (signed)
jitter:
    sta tmp2
    asl a
    asl a
    clc
    adc #$01
    sta MMC5_MUL_A
    jsr rng_next
    sta MMC5_MUL_B
    lda MMC5_MUL_B      ; (rand * (4s+1)) >> 8
    sec
    sbc tmp2
    sbc tmp2
    rts

; ---------------------------------------------------------------------
; Shots: X = slot, tmp0/tmp1 = from, tmp4/tmp5 = to, tmp3 = frames, tmp2 = fx
; ---------------------------------------------------------------------
spawn_shot:
    stx tmp6
    lda tmp3
    sta sh_t,x
    sta sh_tot,x
    sta st_frames
    lda tmp2
    sta sh_fx,x
    lda tmp0
    sta sh_x,x
    sta st_from
    lda tmp1
    sta sh_y,x
    sta st_from2
    lda #$80
    sta sh_xl,x
    sta sh_yl,x
    lda tmp4
    sta st_to
    lda tmp5
    sta st_to2
    jsr calc_step
    ldx tmp6
    lda tmp1
    sta sh_dx,x
    lda tmp0
    sta sh_dxl,x
    lda st_from2
    sta st_from
    lda st_to2
    sta st_to
    jsr calc_step
    ldx tmp6
    lda tmp1
    sta sh_dy,x
    lda tmp0
    sta sh_dyl,x
    rts

; (st_to - st_from) * 256 / st_frames -> tmp1:tmp0 signed 8.8
calc_step:
    lda #$00
    sta st_neg
    lda st_to
    sec
    sbc st_from
    bcs @pos
    eor #$FF
    adc #$01
    inc st_neg
@pos:
    sta tmp1
    lda #$00
    sta tmp0
    lda st_frames
    sta tmp2
    jsr div16_8
    lda st_neg
    beq @r
    lda tmp0
    eor #$FF
    clc
    adc #$01
    sta tmp0
    lda tmp1
    eor #$FF
    adc #$00
    sta tmp1
@r:
    rts

; tmp1:tmp0 / tmp2 -> tmp1:tmp0 quotient, A = remainder (clobbers X)
div16_8:
    lda #$00
    ldx #16
@l:
    asl tmp0
    rol tmp1
    rol a
    bcs @sub
    cmp tmp2
    bcc @n
@sub:
    sbc tmp2
    inc tmp0
@n:
    dex
    bne @l
    rts

shots_update:
    ldx #$00
@l:
    lda sh_t,x
    beq @next
    lda sh_xl,x
    clc
    adc sh_dxl,x
    sta sh_xl,x
    lda sh_x,x
    adc sh_dx,x
    sta sh_x,x
    lda sh_yl,x
    clc
    adc sh_dyl,x
    sta sh_yl,x
    lda sh_y,x
    adc sh_dy,x
    sta sh_y,x
    dec sh_t,x
    bne @next
    stx tmp6
    cpx #$03
    bcs @enemy
    jsr player_shot_lands
    jmp @done
@enemy:
    jsr enemy_shot_lands
@done:
    ldx tmp6
@next:
    inx
    cpx #NUM_SHOTS
    bne @l
    rts

; Player shot X arrives at (sh_x, sh_y)
player_shot_lands:
    lda sh_x,x
    sta tmp4
    lda sh_y,x
    sta tmp5
    lda sh_dmg,x
    sta tmp3
    lda e_state
    cmp #ES_KO
    jeq @miss
    jsr enemy_place     ; e_x, e_y, e_size, e_cover_y
    ldx e_size
    ; |x - e_x| < w/2
    lda size_w,x
    lsr a
    sta tmp0
    lda tmp4
    sec
    sbc e_x
    bcs @ax
    eor #$FF
    adc #$01
@ax:
    cmp tmp0
    jcs @miss
    lda e_state
    bne @standing
    ; crouched behind cover: only the head above the cover line, half damage
    lda tmp5
    cmp e_cover_y
    jcs @blocked
    lda size_h,x
    lsr a
    lsr a
    sta tmp0
    lda e_cover_y
    sec
    sbc tmp0
    sta tmp0
    lda tmp5
    cmp tmp0
    jcc @miss
    lsr tmp3
    jmp @hit
@standing:
    ; e_y - h <= y < e_y
    lda tmp5
    cmp e_y
    bcs @miss
    lda e_y
    sec
    sbc size_h,x
    bcc @top0
    sta tmp0
    lda tmp5
    cmp tmp0
    bcc @miss
    ; headshot: top quarter
    lda size_h,x
    lsr a
    lsr a
    adc tmp0
    sta tmp0
    lda tmp5
    cmp tmp0
    bcs @hit
    asl tmp3
    lda #13
    sta fx_kind
    lda tmp4
    sta fx_x
    lda tmp0
    sec
    sbc #24
    sta fx_y
    lda #20
    sta fx_t
    jmp @hit2
@top0:
@hit:
    lda #12
    sta fx_kind
    lda tmp4
    sec
    sbc #$04
    sta fx_x
    lda tmp5
    sbc #$08
    sta fx_y
    lda #$08
    sta fx_t
@hit2:
    lda tmp3
    jsr enemy_damage
    lda #SFX_EXPLODE
    jmp play_sfx
@blocked:
    lda #11
    sta fx_kind
    lda tmp4
    sec
    sbc #$04
    sta fx_x
    lda e_cover_y
    sbc #$08
    sta fx_y
    lda #$06
    sta fx_t
@miss:
    rts

; A = damage to the champion
enemy_damage:
    sta tmp0
    lda e_hp_lo
    sec
    sbc tmp0
    sta e_hp_lo
    lda e_hp_hi
    sbc #$00
    sta e_hp_hi
    lda #$01
    sta hud_dirty
    lda #$0C
    sta e_flash
    lda e_hp_hi
    bmi @dead
    ora e_hp_lo
    beq @dead
    ; big hits stagger an exposed champion
    lda tmp0
    cmp #15
    bcc @r
    lda e_state
    cmp #ES_ALERT
    bcc @r
    cmp #ES_MOVE
    bcs @r
    lda #ES_HIT
    sta e_state
    lda #14
    sta e_timer
@r:
    rts
@dead:
    lda #$00
    sta e_hp_lo
    sta e_hp_hi
    lda #ES_KO
    sta e_state
    lda #50
    sta e_timer
    lda #SFX_EXPLODE
    jmp play_sfx

; Enemy shot arrives at Varro
enemy_shot_lands:
    lda sh_x,x
    sta fx_x
    lda sh_y,x
    sta fx_y
    lda p_state
    cmp #PS_KO
    bcs @r
    cmp #PS_AIM
    beq @exposed
    cmp #PS_FIRE
    beq @exposed
    ; behind cover: spark
@spark:
    lda #11
    sta fx_kind
    lda #$06
    sta fx_t
    lda #SFX_SHIELD
    jmp play_sfx
@exposed:
    ; sword slash in progress parries it
    lda weapon
    bne @roll
    lda p_pose_t
    beq @roll
    lda #14
    sta fx_kind
    lda #$0A
    sta fx_t
    lda #SFX_SHIELD
    jmp play_sfx
@roll:
    jsr rng_next
    ldx champ
    cmp ai_acc,x
    bcs @spark
    lda ai_dmg,x
    jmp player_damage
@r:
    rts

; A = damage to Varro
player_damage:
    sta tmp0
    lda p_hp
    sec
    sbc tmp0
    bcs @ok
    lda #$00
@ok:
    sta p_hp
    lda #$01
    sta hud_dirty
    lda #$0E
    sta p_hurt
    lda #12
    sta fx_kind
    lda #HIT_X
    sta fx_x
    lda #HIT_Y - 16
    sta fx_y
    lda #$08
    sta fx_t
    lda p_hp
    bne @alive
    lda #PS_KO
    sta p_state
    lda #$00
    sta result_win
    lda #SFX_EJECT
    jmp play_sfx
@alive:
    lda #SFX_ALARM
    jmp play_sfx

; ---------------------------------------------------------------------
; CHAMPION AI
; ---------------------------------------------------------------------
enemy_update:
    lda e_flash
    beq @f0
    dec e_flash
@f0:
    lda e_pose_t
    beq @p0
    dec e_pose_t
@p0:
    lda p_state
    cmp #PS_KO
    bne @go
    rts
@go:
    lda e_state
    asl a
    tax
    lda es_tbl,x
    sta ptr2
    lda es_tbl+1,x
    sta ptr2+1
    jmp (ptr2)

es_tbl:
    .word e_hide, e_alert, e_expose, e_move, e_charge, e_strike, e_hit, e_ko

; Pointer to the projection record for node A in the current view -> ptr1
; ptr1 = $A000 + view_id * 288 + node * 48 (6 records of 48 bytes per view)
NREC_OCC = 32               ; record offset: occlusion row, exposed spot
NREC_POCC = 33              ;   ...then one per charge-path step
node_rec:
    asl a
    asl a
    asl a
    asl a
    sta tmp0                ; node * 16
    asl a
    clc
    adc tmp0
    sta tmp0                ; node * 48
    lda view_id
    sta MMC5_MUL_A
    lda #32
    sta MMC5_MUL_B
    lda MMC5_MUL_A          ; view * 32
    clc
    adc tmp0
    sta ptr1
    lda MMC5_MUL_B
    adc view_id             ; + view * 256
    adc #$A0
    sta ptr1+1
    rts

e_hide:
    ; never hide where Varro can't see
    lda e_node
    jsr node_rec
    ldy #$07
    lda (ptr1),y
    and #$01
    bne @vis
    jmp start_move
@vis:
    dec e_timer
    bne @r
    ldx champ
    jsr rng_next
    cmp ai_move,x
    bcs @nomove
    jmp start_move
@nomove:
    jsr rng_next
    cmp ai_charge,x
    bcs @peek
    lda #ES_CHARGE
    sta e_state
    lda #$00
    sta e_step
    lda #$08
    sta e_timer
    lda #SFX_ALARM
    jmp play_sfx
@peek:
    lda #ES_ALERT
    sta e_state
    lda #18
    sta e_timer
@r:
    rts

e_alert:
    dec e_timer
    bne @r
    ldx champ
    lda #ES_EXPOSE
    sta e_state
    lda ai_expose,x
    sta e_timer
    lda ai_burst,x
    sta e_shots
    lda #$06
    sta e_step
@r:
    rts

e_expose:
    dec e_step
    bne @nofire
    ldx champ
    lda ai_gap,x
    sta e_step
    lda e_shots
    beq @nofire
    dec e_shots
    jsr enemy_fire
@nofire:
    dec e_timer
    bne @r
    jmp go_hide
@r:
    rts

go_hide:
    lda #ES_HIDE
    sta e_state
    ldx champ
    jsr rng_next
    and #$1F
    clc
    adc ai_hide,x
    sta e_timer
    rts

; Pick another visible cover spot and run to it
start_move:
    lda #$0C
    sta tmp4
@try:
    jsr rng_next
    and #$07
    cmp #$06
    bcs @again
    cmp e_node
    beq @again
    sta tmp5
    jsr node_rec
    ldy #$07
    lda (ptr1),y
    and #$01
    bne @found
@again:
    dec tmp4
    bne @try
    ; nowhere better: stay hidden a little longer
    lda #40
    sta e_timer
    rts
@found:
    jsr enemy_place
    lda e_x
    sta e_ox
    lda e_y
    sta e_oy
    lda tmp5
    sta e_tx            ; target node
    lda #ES_MOVE
    sta e_state
    rts

e_move:
    ; run from the old spot to the new spot's exposed position
    lda e_tx
    jsr node_rec
    ldy #$00
    lda (ptr1),y
    sta tmp0
    lda e_ox
    jsr approach3
    sta e_ox
    ldy #$01
    lda (ptr1),y
    sta tmp0
    lda e_oy
    jsr approach3
    sta e_oy
    ldy #$00
    lda (ptr1),y
    cmp e_ox
    bne @r
    iny
    lda (ptr1),y
    cmp e_oy
    bne @r
    lda e_tx
    sta e_node
    lda #ES_ALERT
    sta e_state
    lda #12
    sta e_timer
@r:
    rts

; A = current, tmp0 = target -> A moved up to 3 toward target
approach3:
    cmp tmp0
    beq @r
    bcs @down
    adc #$03
    cmp tmp0
    bcc @r
    lda tmp0
    rts
@down:
    sbc #$03
    bcc @clamp
    cmp tmp0
    bcs @r
@clamp:
    lda tmp0
@r:
    rts

e_charge:
    dec e_timer
    bne @r
    lda #$07
    sta e_timer
    inc e_step
    lda e_step
    cmp #$08
    bcc @r
    lda #ES_STRIKE
    sta e_state
    lda #18
    sta e_timer
    lda #$07
    sta e_step
@r:
    rts

e_strike:
    dec e_timer
    lda e_timer
    cmp #$08
    bne @nd
    ; the blow lands unless the sword is up
    lda weapon
    bne @dmg
    lda p_pose_t
    beq @dmg
    lda #14
    sta fx_kind
    lda #110
    sta fx_x
    lda #150
    sta fx_y
    lda #$0C
    sta fx_t
    lda #20
    jsr enemy_damage
    lda e_state
    cmp #ES_KO
    beq @pk
    lda #ES_HIT
    sta e_state
    lda #24
    sta e_timer
@pk:
    lda #SFX_SHIELD
    jmp play_sfx
@dmg:
    ldx champ
    lda ai_dmg,x
    asl a
    jmp player_damage
@nd:
    lda e_timer
    bne @r
    jmp go_hide
@r:
    rts

e_hit:
    dec e_timer
    bne @r
    jmp go_hide
@r:
    rts

e_ko:
    lda e_timer
    beq @win
    dec e_timer
    rts
@win:
    lda p_state
    cmp #PS_KO
    bcs @r
    lda #PS_WIN
    sta p_state
    lda #$01
    sta result_win
    lda #SONG_VICTORY
    jsr play_song
@r:
    rts

; Champion fires at Varro from its current position
enemy_fire:
    ldy #$03
@slot:
    lda sh_t,y
    beq @free
    iny
    cpy #NUM_SHOTS
    bne @slot
    rts
@free:
    sty tmp6
    jsr enemy_place
    lda #$06
    sta e_pose_t
    ldx e_size
    lda e_x
    sta tmp0
    lda size_h,x
    lsr a
    clc
    adc size_h,x
    lsr a               ; 3/4 h
    sta tmp1
    lda e_y
    sec
    sbc tmp1
    sta tmp1
    lda #$04
    jsr jitter
    clc
    adc #HIT_X
    sta tmp4
    lda #$04
    jsr jitter
    clc
    adc #HIT_Y
    sta tmp5
    ldx champ
    lda ai_travel,x
    sta tmp3
    lda champ_weapon,x
    tax
    lda enemy_fx,x
    sta tmp2
    ldx tmp6
    jsr spawn_shot
    lda #SFX_SHOT
    jmp play_sfx

; Screen position of the champion for its state -> e_x, e_y, e_size, e_cover_y, e_pose
enemy_place:
    lda e_state
    cmp #ES_CHARGE
    beq @path
    cmp #ES_STRIKE
    beq @path
    lda e_node
    jsr node_rec
    ldy #$06
    lda (ptr1),y
    sta e_cover_y
    lda #$FF
    sta e_occ
    lda e_state
    cmp #ES_MOVE
    beq @moving
    cmp #ES_HIDE
    bne @exposed
    ldy #$03                ; crouched: his own cover line does the hiding
    jmp @read
@exposed:
    ldy #NREC_OCC
    lda (ptr1),y
    sta e_occ
    ldy #$00
@read:
    lda (ptr1),y
    sta e_x
    iny
    lda (ptr1),y
    sta e_y
    iny
    lda (ptr1),y
    sta e_size
    rts
@moving:
    lda e_ox
    sta e_x
    lda e_oy
    sta e_y
    ldy #$02
    lda (ptr1),y
    sta e_size
    rts
@path:
    lda e_node
    jsr node_rec
    lda e_step
    clc
    adc #NREC_POCC
    tay
    lda (ptr1),y
    sta e_occ
    lda e_step
    asl a
    adc e_step
    adc #$08
    tay
    jmp @read

; ---------------------------------------------------------------------
; DRAWING
; ---------------------------------------------------------------------
fight_draw:
    jsr clear_oam
    lda sub_state
    cmp #$02
    bne @play
    jmp draw_player         ; mid-dash: just Varro, the champion is off-camera
@play:
    jsr draw_cross
    jsr draw_shots
    jsr draw_fx
    lda frame_lo
    and #$01
    bne @pfirst
    jsr draw_enemy
    jmp draw_player
@pfirst:
    jsr draw_player
    jmp draw_enemy

draw_cross:
    lda p_state
    cmp #PS_AIM
    beq @d
    cmp #PS_FIRE
    bne @r
@d:
    lda #$01
    sta tmp0
    lda #$01                ; sprite palette 1: black border + light grey reticle
    sta tmp1
    ldx cross_x
    lda cross_y
    jsr oam_push
    lda #$03
    sta tmp0
    lda cross_x
    clc
    adc #$08
    tax
    lda cross_y
    jmp oam_push
@r:
    rts

draw_shots:
    ldx #$00
@l:
    lda sh_t,x
    beq @n
    stx tmp6
    lda sh_fx,x
    cmp #$03
    bne @k
    ; enemy bullets grow as they close in
    lda sh_t,x
    asl a
    cmp sh_tot,x
    bcs @k3
    lda #$04
    jmp @k
@k3:
    lda #$03
@k:
    cmp #$07
    bne @k7
    lda frame_lo        ; spinning axe
    and #$04
    beq @ax
    lda #$08
    jmp @k
@ax:
    lda #$07
@k7:
    asl a
    ora #$01
    sta tmp0
    lda #$03
    sta tmp1
    lda sh_x,x
    sec
    sbc #$04
    tay
    lda sh_y,x
    sbc #$08
    pha
    tya
    tax
    pla
    jsr oam_push
    ldx tmp6
@n:
    inx
    cpx #NUM_SHOTS
    bne @l
    rts

draw_fx:
    lda fx_t
    beq @r
    dec fx_t
    lda fx_kind
    asl a
    ora #$01
    sta tmp0
    lda #$03
    sta tmp1
    ldx fx_x
    lda fx_y
    jsr oam_push
@r:
    rts

; Varro: 7x7 cells of 8x16 at (PLAYER_X, PLAYER_Y)
draw_player:
    lda p_state
    cmp #PS_KO
    bne @n1
    lda #PF_KO
    jmp @frame
@n1:
    cmp #PS_WIN
    bne @n2
    lda #PF_WIN
    jmp @frame
@n2:
    lda p_hurt
    beq @n3
    lda #PF_HIT
    jmp @frame
@n3:
    lda p_state
    cmp #PS_MOVE
    bne @n4
    lda frame_lo
    lsr a
    lsr a
    and #$01
    clc
    adc #PF_RUN0
    jmp @frame
@n4:
    cmp #PS_AIM
    beq @aim
    cmp #PS_FIRE
    beq @fire
    cmp #PS_BLIND
    beq @fire
    lda p_walk              ; shuffling: quick crouch-step between the cover poses
    beq @idle
    lda frame_lo
    lsr a
    lsr a
    lsr a
    and #$01
    jmp @frame
@idle:
    lda frame_lo
    lsr a
    lsr a
    lsr a
    lsr a
    lsr a
    and #$01
    jmp @frame
@fire:
    lda p_pose_t
    beq @aim
    lda weapon
    asl a
    adc #PF_AIM + 1
    jmp @frame
@aim:
    lda weapon
    asl a
    adc #PF_AIM
@frame:
    sta p_frame
    ; sprite banks 0/1 = PLAYER_KB + frame*2
    asl a
    clc
    adc #<PLAYER_KB
    sta spr_kb_lo
    lda #>PLAYER_KB
    adc #$00
    sta spr_kb_hi
    lda spr_kb_lo
    clc
    adc #$01
    sta spr_kb_lo+1
    lda spr_kb_hi
    adc #$00
    sta spr_kb_hi+1
    ; ptr1 = player_cell_attr + frame * 49
    lda p_frame
    sta MMC5_MUL_A
    lda #49
    sta MMC5_MUL_B
    lda MMC5_MUL_A
    clc
    adc #<player_cell_attr
    sta ptr1
    lda MMC5_MUL_B
    adc #>player_cell_attr
    sta ptr1+1
    ; hurt: blink
    lda p_hurt
    and #$02
    bne @r
    ldy #$00
    lda #PLAYER_Y
    clc
    adc p_dy
    sta tmp4
@row:
    lda #PLAYER_X - SHUF_C
    clc
    adc p_pos
    sta tmp5
    lda #$00
    sta cell_xh
    lda p_dx                ; signed
    bpl @dxp
    dec cell_xh
@dxp:
    clc
    adc tmp5
    sta tmp5
    lda cell_xh
    adc #$00
    sta cell_xh
    lda #$07
    sta tmp3
@cell:
    lda cell_xh
    bne @skip               ; off the left or right edge
    lda (ptr1),y
    cmp #$FF
    beq @skip
    sta tmp1
    tya
    asl a
    sta tmp0
    sty tmp2
    ldx tmp5
    lda tmp4
    jsr oam_push
    ldy tmp2
@skip:
    iny
    lda tmp5
    clc
    adc #$08
    sta tmp5
    lda cell_xh
    adc #$00
    sta cell_xh
    dec tmp3
    bne @cell
    lda tmp4
    clc
    adc #16
    sta tmp4
    cpy #49
    bne @row
@r:
    rts

; The champion: (e_x, e_y) = feet, size 0..3
draw_enemy:
    jsr enemy_place
    ; pose
    lda e_state
    cmp #ES_KO
    bne @a
    lda #EP_KO
    jmp @pose
@a:
    cmp #ES_HIT
    bne @b
    lda #EP_HIT
    jmp @pose
@b:
    cmp #ES_STRIKE
    bne @c
    lda #EP_MELEE
    jmp @pose
@c:
    cmp #ES_HIDE
    bne @d
    lda #EP_COVER
    jmp @pose
@d:
    cmp #ES_MOVE
    beq @run
    cmp #ES_CHARGE
    bne @e
@run:
    lda frame_lo
    lsr a
    lsr a
    lsr a
    and #$01
    clc
    adc #EP_RUN0
    jmp @pose
@e:
    lda e_pose_t
    beq @aim
    lda #EP_FIRE
    jmp @pose
@aim:
    lda #EP_AIM
@pose:
    sta e_pose
    ; flash when hit
    lda e_flash
    and #$02
    beq @vis
    rts
@vis:
    ; alert "!" over the champion's head
    lda e_state
    cmp #ES_ALERT
    bne @na
    lda #(13 * 2 + 1)
    sta tmp0
    lda #$03
    sta tmp1
    ldx e_size
    lda e_y
    sec
    sbc size_h,x
    sbc #20
    bcc @na
    pha
    lda e_x
    sec
    sbc #$04
    tax
    pla
    jsr oam_push
@na:
    ; CHR bank: champion base + pose*2 (+1 for the largest size)
    ldx champ
    lda e_pose
    asl a
    ldy e_size
    cpy #$03
    bne @s3
    ora #$01
@s3:
    clc
    adc champ_kb_lo,x
    sta spr_kb_lo+2
    lda champ_kb_hi,x
    adc #$00
    sta spr_kb_hi+2
    ; mask: enemy_mask + ((champ*8 + pose)*4 + size)*4
    lda champ
    asl a
    asl a
    asl a
    ora e_pose
    asl a
    asl a
    ora e_size
    sta MMC5_MUL_A
    lda #$04
    sta MMC5_MUL_B
    lda MMC5_MUL_A
    clc
    adc #<enemy_mask
    sta ptr1
    lda MMC5_MUL_B
    adc #>enemy_mask
    sta ptr1+1
    ldy #$03
@m:
    lda (ptr1),y
    sta mask_buf,y
    dey
    bpl @m
    ; top-left: x = e_x - w/2 (16-bit), y = e_y - h
    ldx e_size
    lda size_w,x
    lsr a
    sta tmp0
    lda e_x
    sec
    sbc tmp0
    sta tmp4            ; left x lo
    lda #$00
    sbc #$00
    sta tmp5            ; left x hi
    lda e_y
    sec
    sbc size_h,x
    sta tmp6            ; top y lo
    lda #$00
    sbc #$00
    sta tmp7            ; top y hi
    lda size_tile,x
    sta tile_base
    lda size_cells,x
    sta cells_n
    lda #$00
    sta cell_k
    sta cell_r
@rowl:
    ; crouching: rows reaching below the cover line stay hidden
    lda e_pose
    cmp #EP_COVER
    bne @rowok
    lda tmp7
    bne @rowok
    lda tmp6
    clc
    adc #10
    cmp e_cover_y
    jcs @done
@rowok:
    ; nearer scenery: rows mostly below the occlusion line stay hidden
    lda tmp7
    bne @rowvis
    lda e_occ
    cmp #$FF
    beq @rowvis
    lda tmp6
    clc
    adc #$08
    jcs @done
    cmp e_occ
    jcs @done
@rowvis:
    lda tmp4
    sta cell_x
    lda tmp5
    sta cell_xh
    lda #$00
    sta cell_c
@coll:
    ; mask bit cell_k
    lda cell_k
    lsr a
    lsr a
    lsr a
    tay
    lda cell_k
    and #$07
    tax
    lda mask_buf,y
    and bit_tbl,x
    beq @skipc
    lda cell_xh
    bne @skipc
    lda tmp7
    bne @skipc
    lda tmp6
    cmp #232
    bcs @skipc
    lda cell_k
    asl a
    clc
    adc tile_base
    sta tmp0
    lda #$02
    sta tmp1
    ldx cell_x
    lda tmp6
    jsr oam_push
@skipc:
    inc cell_k
    lda cell_x
    clc
    adc #$08
    sta cell_x
    lda cell_xh
    adc #$00
    sta cell_xh
    inc cell_c
    lda cell_c
    cmp cells_n
    bne @coll
    lda tmp6
    clc
    adc #16
    sta tmp6
    lda tmp7
    adc #$00
    sta tmp7
    inc cell_r
    lda cell_r
    cmp cells_n
    jne @rowl
@done:
    rts

; ---------------------------------------------------------------------
; HUD: rows 1-2
;   VARRO [##########]      CHAMPION NAME
;   WEAPON                  [##########]
; ---------------------------------------------------------------------
hud_build:
    ldx #31
    lda #$00
@clr:
    sta hud1,x
    sta hud2,x
    dex
    bpl @clr
    ldx #$00
@v:
    lda str_varro,x
    beq @vd
    sta hud1+1,x
    inx
    bne @v
@vd:
    ; Varro's bar: 10 segments of 10 hp
    lda p_hp
    sta tmp0
    ldx #$00
@pb:
    lda tmp0
    cmp #10
    bcs @full
    cmp #5
    bcs @half
    lda #$02
    jmp @put
@half:
    lda #$03
    jmp @put
@full:
    lda #$01
@put:
    sta hud1+7,x
    lda tmp0
    sec
    sbc #10
    bcs @nn
    lda #$00
@nn:
    sta tmp0
    inx
    cpx #10
    bne @pb
    ; champion name at column 19
    ldx champ
    lda champ_name_lo,x
    sta ptr0
    lda champ_name_hi,x
    sta ptr0+1
    ldy #$00
@cn:
    lda (ptr0),y
    beq @cd
    sta hud1+19,y
    iny
    bne @cn
@cd:
    ; weapon name
    ldx weapon
    lda weapon_name_lo,x
    sta ptr0
    lda weapon_name_hi,x
    sta ptr0+1
    ldy #$00
@wn:
    lda (ptr0),y
    beq @wd
    sta hud2+1,y
    iny
    bne @wn
@wd:
    ; champion bar: halves = hp / unit
    lda e_hp_lo
    sta tmp0
    lda e_hp_hi
    sta tmp1
    lda e_unit
    sta tmp2
    jsr div16_8
    lda tmp0
    sta tmp3
    ldx #$00
@eb:
    lda tmp3
    cmp #$02
    bcs @efull
    cmp #$01
    beq @ehalf
    lda #$02
    jmp @eput
@ehalf:
    lda #$03
    jmp @eput
@efull:
    lda #$01
@eput:
    sta hud2+19,x
    lda tmp3
    sec
    sbc #$02
    bcs @en
    lda #$00
@en:
    sta tmp3
    inx
    cpx #10
    bne @eb
    lda #$00
    sta hud_dirty
    rts

str_varro: .byte "VARRO", 0

hud_queue:
    lda #<hud1
    sta ptr0
    lda #>hud1
    sta ptr0+1
    lda #$20
    sta tmp2
    lda #$20
    sta tmp3
    lda #32
    jsr vq_bytes
    lda #<hud2
    sta ptr0
    lda #>hud2
    sta ptr0+1
    lda #$20
    sta tmp2
    lda #$40
    sta tmp3
    lda #32
    jmp vq_bytes

hud_direct:
    lda PPUSTATUS
    lda #$20
    sta PPUADDR
    lda #$20
    sta PPUADDR
    ldx #$00
@a:
    lda hud1,x
    sta PPUDATA
    inx
    cpx #32
    bne @a
    ldx #$00
@b:
    lda hud2,x
    sta PPUDATA
    inx
    cpx #32
    bne @b
    rts

.include "gen/game_data.inc"
