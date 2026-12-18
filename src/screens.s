; =====================================================================
; TITANS OF WAR — story intro, title, ladder, VS, results, ending
; (BANK_SCREENS at $8000)
; Story pages pair a pre-rendered "side cinematic" panel with typed text,
; over a demoscene-style tall-letter scroller split off with the MMC5 IRQ.
; =====================================================================
.segment "SCREENS"

screens_tick:
    lda game_state
    asl a
    tax
    lda st_tbl,x
    sta ptr2
    lda st_tbl+1,x
    sta ptr2+1
    jmp (ptr2)

st_tbl:
    .word story_tick, title_tick, ladder_tick, vs_tick, story_tick, result_tick, ending_tick

; ---------------------------------------------------------------------
; Shared screen helpers
; ---------------------------------------------------------------------
screen_begin:
    jsr ppu_off
    jsr clear_oam
    jsr clear_screens
    lda #$03
    sta chr_hi
    lda #$00
    sta scroll_x
    sta scroll_y
    ldx #$1F
@p:
    lda default_pal,x
    sta pal_base,x
    dex
    bpl @p
    lda #$04
    sta fade_lvl
    jsr apply_fade
    lda #$02
    sta line_step
    ; sprites: none on these screens
    ldx #$07
@s:
    lda #$00
    sta spr_kb_lo,x
    sta spr_kb_hi,x
    dex
    bpl @s
    rts

default_pal:
    .byte $0F,$00,$10,$30, $0F,$06,$16,$27, $0F,$07,$17,$37, $0F,$01,$11,$21
    .byte $0F,$06,$16,$30, $0F,$06,$16,$30, $0F,$06,$16,$30, $0F,$06,$16,$30

screen_show:
    jsr apply_fade
    jmp ppu_on

; Print string (str_ptr) centered on row Y, PPU off
print_center:
    sty tmp6
    ldy #$00
@len:
    lda (str_ptr),y
    beq @got
    iny
    bne @len
@got:
    tya
    lsr a
    sta tmp0
    lda #16
    sec
    sbc tmp0
    tax
    ldy tmp6
    jmp print_direct

; ---------------------------------------------------------------------
; Typewriter: text (str_ptr) from column text_x0, row text_y0
; ---------------------------------------------------------------------
type_begin:
    lda #$00
    sta text_col
    sta text_row
    sta text_done
    rts

type_tick:
    lda text_done
    bne @r
    lda frame_lo
    and #$01
    bne @r
    jmp type_char
@r:
    rts

type_char:
    ldy #$00
    lda (str_ptr),y
    bne @ch
    lda #$01
    sta text_done
@r:
    rts
@ch:
    inc str_ptr
    bne @ni
    inc str_ptr+1
@ni:
    cmp #$0A
    bne @put
    lda #$00
    sta text_col
    lda text_row
    clc
    adc line_step
    sta text_row
    rts
@put:
    pha
    lda text_x0
    clc
    adc text_col
    tax
    lda text_y0
    clc
    adc text_row
    tay
    pla
    jsr vq_tile
    inc text_col
    lda text_col
    and #$03
    bne @q
    lda #SFX_BLIP
    jsr play_sfx
@q:
    rts

; Finish the text at once (several characters per frame)
type_rush:
    ldx #$06
@l:
    txa
    pha
    jsr type_char
    pla
    tax
    lda text_done
    bne @d
    dex
    bne @l
@d:
    rts

; ---------------------------------------------------------------------
; Demo scroller: tall letters on rows 24-25 across both nametables
; ---------------------------------------------------------------------
scroller_reset:
    lda #$00
    sta scroll_pos
    sta scroll_pos+1
    lda #64
    sta scroll_char
    rts

; Redraw all 64 columns for the current position (PPU off)
scroller_draw:
    lda scroll_pos+1
    lsr a
    lda scroll_pos
    ror a
    lsr a
    lsr a
    and #$3F
    sta tmp5                ; k = first visible column
    lda #$00
    sta tmp6                ; j
@col:
    ; text index = scroll_char - 64 + j (mod SCROLLER_LEN)
    lda scroll_char
    clc
    adc tmp6
    sta tmp0
    lda #$00
    adc #$00
    sta tmp1
    lda tmp0
    sec
    sbc #64
    sta tmp0
    lda tmp1
    sbc #$00
    sta tmp1
    bpl @pos
    lda tmp0
    clc
    adc #<SCROLLER_LEN
    sta tmp0
    jmp @idx
@pos:
    lda tmp1
    bne @sub
    lda tmp0
    cmp #<SCROLLER_LEN
    bcc @idx
@sub:
    lda tmp0
    sec
    sbc #<SCROLLER_LEN
    sta tmp0
@idx:
    ldy tmp0
    lda scroller_text,y
    sta tmp7
    lda tmp5
    clc
    adc tmp6
    and #$3F
    jsr scroll_col_addr
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    lda tmp7
    clc
    adc #$40
    sta PPUDATA
    lda tmp2
    sta tmp4
    lda tmp3
    clc
    adc #32
    sta tmp3
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    lda tmp7
    clc
    adc #$80
    sta PPUDATA
    inc tmp6
    lda tmp6
    cmp #64
    jne @col
    lda scroll_pos
    sta split_x
    lda scroll_pos+1
    and #$01
    ora #$A0
    sta split_ctrl
    lda #$01
    sta irq_on
    lda #(SCROLL_ROW * 8 - 3)
    sta irq_line
    rts

; A = column 0..63 -> tmp2:tmp3 = address of row SCROLL_ROW in NT0/NT1
scroll_col_addr:
    tax
    and #$1F
    ora #<(SCROLL_ROW * 32)
    sta tmp3
    lda #>($2000 + SCROLL_ROW * 32)
    cpx #32
    bcc @n0
    ora #$04
@n0:
    sta tmp2
    rts

scroller_tick:
    inc scroll_pos
    bne @n
    inc scroll_pos+1
@n:
    lda scroll_pos+1
    and #$01
    sta scroll_pos+1
    ora #$A0
    sta split_ctrl
    lda scroll_pos
    sta split_x
    and #$07
    bne @r
    ; column (k - 1) & 63 left the screen: give it the next character
    lda scroll_pos+1
    lsr a
    lda scroll_pos
    ror a
    lsr a
    lsr a
    sec
    sbc #$01
    and #$3F
    jsr scroll_col_addr
    ldy scroll_char
    lda scroller_text,y
    sta tmp7
    ldx vram_len
    lda tmp2
    sta vram_buf,x
    lda tmp3
    sta vram_buf+1,x
    lda #$01
    sta vram_buf+2,x
    lda tmp7
    clc
    adc #$40
    sta vram_buf+3,x
    lda tmp2
    sta vram_buf+4,x
    lda tmp3
    clc
    adc #32
    sta vram_buf+5,x
    lda #$01
    sta vram_buf+6,x
    lda tmp7
    clc
    adc #$80
    sta vram_buf+7,x
    lda #$00
    sta vram_buf+8,x
    txa
    clc
    adc #$08
    sta vram_len
    inc scroll_char
    lda scroll_char
    cmp #<SCROLLER_LEN
    bcc @r
    lda #$00
    sta scroll_char
@r:
    rts

; ---------------------------------------------------------------------
; STORY: seven pages of side cinematics
; ---------------------------------------------------------------------
story_tick:
    lda pad_new
    and #BTN_START
    beq @no_skip
    lda #$02
    sta sub_state
    lda #STORY_PAGES
    sta page
@no_skip:
    lda sub_state
    beq @init
    cmp #$01
    beq @run
    jmp @out
@init:
    lda page
    bne @not_first
    jsr scroller_reset
    lda #SONG_INTRO
    jsr play_song
@not_first:
    jsr screen_begin
    ldx page
    lda page
    and #$01
    beq @left
    ; panel on the right, text on the left
    lda #1
    sta text_x0
    lda story_panel,x
    ldx #15
    jmp @pan
@left:
    lda #18
    sta text_x0
    lda story_panel,x
    ldx #1
@pan:
    ldy #4
    jsr load_panel
    lda #6
    sta text_y0
    ldx page
    lda story_text_lo,x
    sta str_ptr
    lda story_text_hi,x
    sta str_ptr+1
    jsr type_begin
    jsr scroller_draw
    jsr screen_show
    lda #$00
    sta timer
    inc sub_state
    rts
@run:
    jsr scroller_tick
    jsr fade_in_tick
    jsr type_tick
    lda pad_new
    and #(BTN_A | BTN_B)
    beq @wait
    lda text_done
    bne @next
    jsr type_rush
    rts
@wait:
    lda text_done
    beq @r
    inc timer
    lda timer
    cmp #150
    bcc @r
@next:
    lda #$02
    sta sub_state
@r:
    rts
@out:
    jsr scroller_tick
    jsr fade_out_tick
    bcc @r
    inc page
    lda page
    cmp #STORY_PAGES
    bcs @title
    lda #$00
    sta sub_state
    rts
@title:
    lda #ST_TITLE
    jmp set_state

; ---------------------------------------------------------------------
; TITLE
; ---------------------------------------------------------------------
title_tick:
    lda sub_state
    beq @init
    cmp #$01
    beq @run
    jmp @out
@init:
    jsr screen_begin
    lda #PANEL_TITLE
    ldx #0
    ldy #4
    jsr load_panel
    lda #<str_saga
    sta str_ptr
    lda #>str_saga
    sta str_ptr+1
    ldy #17
    jsr print_center
    lda #<str_rule
    sta str_ptr
    lda #>str_rule
    sta str_ptr+1
    ldy #19
    jsr print_center
    jsr scroller_draw
    jsr screen_show
    lda #SONG_TITLE
    jsr play_song
    inc sub_state
    rts
@run:
    jsr scroller_tick
    jsr fade_in_tick
    ; blink PRESS START on row 22
    lda frame_lo
    and #$1F
    bne @nb
    lda frame_lo
    and #$20
    beq @show
    lda #<str_blank11
    sta ptr0
    lda #>str_blank11
    sta ptr0+1
    jmp @q
@show:
    lda #<str_press
    sta ptr0
    lda #>str_press
    sta ptr0+1
@q:
    lda #$22
    sta tmp2
    lda #$CB                ; row 22, column 11
    sta tmp3
    lda #11
    jsr vq_bytes
@nb:
    lda pad_new
    and #(BTN_START | BTN_A)
    beq @r
    lda #SFX_SELECT
    jsr play_sfx
    lda #$02
    sta sub_state
@r:
    rts
@out:
    jsr scroller_tick
    jsr fade_out_tick
    bcc @r
    lda #$00
    sta champ
    sta continues
    lda #ST_LADDER
    jmp set_state

str_saga:   .byte "A SAGA OF THE UNBAR", 0
str_rule:   .byte "ONLY ONE CAN RULE", 0
str_press:  .byte "PRESS START"
str_blank11: .byte "           "

; ---------------------------------------------------------------------
; LADDER of Titans
; ---------------------------------------------------------------------
ladder_tick:
    lda sub_state
    beq @init
    cmp #$01
    jeq @run
    jmp @out
@init:
    jsr screen_begin
    lda #<str_ladder
    sta str_ptr
    lda #>str_ladder
    sta str_ptr+1
    ldy #3
    jsr print_center
    lda #$00
    sta tmp7
@row:
    ; row = 6 + i*2, champion name at column 7
    lda tmp7
    asl a
    clc
    adc #6
    sta tmp6
    ldx tmp7
    lda champ_name_lo,x
    sta str_ptr
    lda champ_name_hi,x
    sta str_ptr+1
    ldy tmp6
    ldx #7
    jsr print_direct
    ldx tmp7
    lda champ_arena,x
    tax
    lda arena_short_lo,x
    sta str_ptr
    lda arena_short_hi,x
    sta str_ptr+1
    ldy tmp6
    ldx #21
    jsr print_direct
    ; marker
    ldx #4
    ldy tmp6
    jsr nt_addr
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    lda tmp7
    cmp champ
    beq @cur
    bcs @later
    lda #'X'
    bne @mk
@cur:
    lda #'>'
    bne @mk
@later:
    lda #'-'
@mk:
    sta PPUDATA
    inc tmp7
    lda tmp7
    cmp #NUM_CHAMPS
    bne @row
    lda #<str_fight
    sta str_ptr
    lda #>str_fight
    sta str_ptr+1
    ldy #27
    jsr print_center
    jsr screen_show
    lda #SONG_LADDER
    jsr play_song
    inc sub_state
    rts
@run:
    jsr fade_in_tick
    ; blink the marker beside the current champion
    lda frame_lo
    and #$0F
    bne @nb
    lda champ
    asl a
    clc
    adc #6
    tay
    ldx #4
    lda frame_lo
    and #$10
    beq @on
    lda #' '
    jmp @put
@on:
    lda #'>'
@put:
    jsr vq_tile
@nb:
    lda pad_new
    and #(BTN_START | BTN_A)
    beq @r
    lda #SFX_SELECT
    jsr play_sfx
    lda #$02
    sta sub_state
@r:
    rts
@out:
    jsr fade_out_tick
    bcc @r
    lda #ST_VS
    jmp set_state

str_ladder: .byte "THE LADDER OF TITANS", 0
str_fight:  .byte "PRESS START TO FIGHT", 0
str_tomb:   .byte "TOMB", 0
str_desert: .byte "DESERT", 0
str_spine:  .byte "SPINE", 0
arena_short_lo: .byte <str_tomb, <str_desert, <str_spine
arena_short_hi: .byte >str_tomb, >str_desert, >str_spine

; ---------------------------------------------------------------------
; VS: the opponent's portrait and creed
; ---------------------------------------------------------------------
vs_tick:
    lda sub_state
    beq @init
    cmp #$01
    jeq @run
    jmp @out
@init:
    jsr screen_begin
    lda champ
    clc
    adc #PANEL_CHAMP0
    ldx #1
    ldy #5
    jsr load_panel
    ldx champ
    lda champ_name_lo,x
    sta str_ptr
    lda champ_name_hi,x
    sta str_ptr+1
    ldx #18
    ldy #5
    jsr print_direct
    ldx champ
    lda champ_title_lo,x
    sta str_ptr
    lda champ_title_hi,x
    sta str_ptr+1
    ldx #18
    ldy #7
    jsr print_direct
    lda #<str_of
    sta str_ptr
    lda #>str_of
    sta str_ptr+1
    ldx #18
    ldy #9
    jsr print_direct
    ldx champ
    lda champ_home_lo,x
    sta str_ptr
    lda champ_home_hi,x
    sta str_ptr+1
    ldx #18
    ldy #10
    jsr print_direct
    ldx champ
    lda champ_weapon,x
    tax
    lda weapon_name_lo,x
    sta str_ptr
    lda weapon_name_hi,x
    sta str_ptr+1
    ldx #18
    ldy #12
    jsr print_direct
    ldx champ
    lda champ_quote_lo,x
    sta str_ptr
    lda champ_quote_hi,x
    sta str_ptr+1
    ldx #18
    ldy #15
    jsr print_direct
    ; "ROUND n OF 10" and "VARRO  VS" banner
    lda #<str_vs
    sta str_ptr
    lda #>str_vs
    sta str_ptr+1
    ldy #2
    jsr print_center
    lda #<str_round
    sta str_ptr
    lda #>str_round
    sta str_ptr+1
    ldx #10
    ldy #23
    jsr print_direct
    lda champ
    clc
    adc #1
    cmp #10
    bne @one
    ; "10"
    ldx #16
    ldy #23
    jsr nt_addr
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    lda #'1'
    sta PPUDATA
    lda #'0'
    sta PPUDATA
    jmp @arena
@one:
    pha
    ldx #16
    ldy #23
    jsr nt_addr
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    pla
    ora #'0'
    sta PPUDATA
@arena:
    ldx champ
    lda champ_arena,x
    tax
    lda arena_name_lo,x
    sta str_ptr
    lda arena_name_hi,x
    sta str_ptr+1
    ldy #25
    jsr print_center
    jsr screen_show
    lda #SFX_ALARM
    jsr play_sfx
    inc sub_state
    rts
@run:
    jsr fade_in_tick
    inc timer
    bne @nt
    inc timer_hi
@nt:
    lda pad_new
    and #(BTN_START | BTN_A)
    bne @go
    lda timer_hi
    cmp #$02
    bcc @r
@go:
    lda #$02
    sta sub_state
@r:
    rts
@out:
    jsr fade_out_tick
    bcc @r
    lda #ST_FIGHT
    jmp set_state

str_of:    .byte "HOMEWORLD:", 0
str_vs:    .byte "VARRO  VS", 0
str_round: .byte "ROUND    OF 10", 0

; ---------------------------------------------------------------------
; RESULT: win or lose
; ---------------------------------------------------------------------
result_tick:
    lda sub_state
    beq @init
    cmp #$01
    beq @run
    jmp @out
@init:
    jsr screen_begin
    lda result_win
    beq @lose
    ldx champ
    lda champ_name_lo,x
    sta str_ptr
    lda champ_name_hi,x
    sta str_ptr+1
    ldy #10
    jsr print_center
    lda #<str_fallen
    sta str_ptr
    lda #>str_fallen
    sta str_ptr+1
    ldy #12
    jsr print_center
    lda #<str_climbs
    sta str_ptr
    lda #>str_climbs
    sta str_ptr+1
    ldy #17
    jsr print_center
    lda #SONG_VICTORY
    jsr play_song
    jmp @show
@lose:
    lda #<str_vfallen
    sta str_ptr
    lda #>str_vfallen
    sta str_ptr+1
    ldy #10
    jsr print_center
    lda #<str_dust
    sta str_ptr
    lda #>str_dust
    sta str_ptr+1
    ldy #12
    jsr print_center
    lda #<str_rise
    sta str_ptr
    lda #>str_rise
    sta str_ptr+1
    ldy #17
    jsr print_center
    lda #SONG_INTRO
    jsr play_song
@show:
    jsr screen_show
    inc sub_state
    rts
@run:
    jsr fade_in_tick
    inc timer
    lda timer
    cmp #40
    bcc @r
    lda pad_new
    and #(BTN_START | BTN_A)
    beq @r
    lda #$02
    sta sub_state
@r:
    rts
@out:
    jsr fade_out_tick
    bcc @r
    lda result_win
    beq @retry
    inc champ
    lda champ
    cmp #NUM_CHAMPS
    bcs @end
    lda #ST_LADDER
    jmp set_state
@end:
    lda #ST_ENDING
    jmp set_state
@retry:
    inc continues
    lda #ST_VS
    jmp set_state

str_fallen:  .byte "HAS FALLEN", 0
str_climbs:  .byte "VARRO CLIMBS THE LADDER", 0
str_vfallen: .byte "VARRO HAS FALLEN", 0
str_dust:    .byte "THE DUST CLAIMS ANOTHER", 0
str_rise:    .byte "PRESS START TO RISE AGAIN", 0

; ---------------------------------------------------------------------
; ENDING
; ---------------------------------------------------------------------
ending_tick:
    lda sub_state
    beq @init
    jmp @run
@init:
    jsr screen_begin
    jsr scroller_reset
    lda #PANEL_VARRO
    ldx #1
    ldy #4
    jsr load_panel
    lda #18
    sta text_x0
    lda #3
    sta text_y0
    lda #$02
    sta line_step
    lda #<ending_text
    sta str_ptr
    lda #>ending_text
    sta str_ptr+1
    jsr type_begin
    jsr scroller_draw
    jsr screen_show
    lda #SONG_VICTORY
    jsr play_song
    inc sub_state
    rts
@run:
    jsr scroller_tick
    jsr fade_in_tick
    jsr type_tick
    lda text_done
    beq @r
    lda sub_state
    cmp #$02
    beq @wait
    inc sub_state
    lda #<str_end
    sta ptr0
    lda #>str_end
    sta ptr0+1
    lda #$22
    sta tmp2
    lda #$CC                ; row 22, column 12
    sta tmp3
    lda #7
    jsr vq_bytes
@wait:
    lda pad_new
    and #BTN_START
    beq @r
    lda #$00
    sta page
    lda #ST_STORY
    jmp set_state
@r:
    rts

str_end: .byte "THE END"
