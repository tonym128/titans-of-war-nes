; =====================================================================
; TITANS OF WAR — 2A03 audio driver from Colossus Zero (BANK_AUDIO @ $8000)
; Orchestral Overworld Movements + Hard Rock / Acid Techno / Skate Punk
; =====================================================================

.segment "AUDIO"

.include "gen/sound_data.inc"

; ---------------------------------------------------------------------
; AUDIO INIT
; ---------------------------------------------------------------------
audio_init:
    lda #$0F            ; Enable SQ1, SQ2, TRI, NOI
    sta APU_STAT
    lda #$30
    sta SQ1_VOL
    sta SQ2_VOL
    sta NOI_VOL
    lda #$08            ; Disable hardware sweep units
    sta SQ1_SWEEP
    sta SQ2_SWEEP
    lda #$00
    sta TRI_LIN
    sta aud_playing
    sta sfx_id
    sta sfx_tmr
    sta aud_ch_meter+0
    sta aud_ch_meter+1
    sta aud_ch_meter+2
    sta aud_ch_meter+3
    rts

; ---------------------------------------------------------------------
; PLAY SONG (A = song index 0..SONG_COUNT-1)
; ---------------------------------------------------------------------
audio_play_song:
    cmp #SONG_COUNT
    bcc @valid
    lda #$00
@valid:
    sta aud_song
    tax
    lda song_speed_tbl,x
    sta aud_speed
    lda #$01
    sta aud_tick_cnt
    sta aud_playing

    ; Init 4 channel stream pointers
    lda song_p1_lo,x
    sta aud_ch_lo+0
    sta aud_ch_start_l+0
    lda song_p1_hi,x
    sta aud_ch_hi+0
    sta aud_ch_start_h+0

    lda song_p2_lo,x
    sta aud_ch_lo+1
    sta aud_ch_start_l+1
    lda song_p2_hi,x
    sta aud_ch_hi+1
    sta aud_ch_start_h+1

    lda song_tri_lo,x
    sta aud_ch_lo+2
    sta aud_ch_start_l+2
    lda song_tri_hi,x
    sta aud_ch_hi+2
    sta aud_ch_start_h+2

    lda song_noi_lo,x
    sta aud_ch_lo+3
    sta aud_ch_start_l+3
    lda song_noi_hi,x
    sta aud_ch_hi+3
    sta aud_ch_start_h+3

    ldx #$03
@clr_ch:
    lda #$01
    sta aud_ch_dur,x
    lda #$00
    sta aud_ch_age,x
    sta aud_ch_note,x
    sta aud_ch_meter,x
    dex
    bpl @clr_ch

    ; Silence channels cleanly until first tick
    lda #$30
    sta SQ1_VOL
    sta SQ2_VOL
    sta NOI_VOL
    lda #$00
    sta TRI_LIN
    rts

; ---------------------------------------------------------------------
; PLAY SFX (A = SFX ID 1..8)
; ---------------------------------------------------------------------
audio_play_sfx:
    sta sfx_id
    tax
    lda sfx_len_tbl,x
    sta sfx_tmr
    rts

sfx_len_tbl:
    .byte 0, 3, 4, 8, 6, 10, 14, 16, 12
    .byte 12, 10, 20, 24                ; Star Duel: lance, shield, power-up, alarm

; ---------------------------------------------------------------------
; AUDIO TICK (called once per frame from NMI)
; ---------------------------------------------------------------------
audio_tick:
    ; Always tick SFX first
    jsr @tick_sfx

    lda aud_playing
    bne @do_music
    rts

@do_music:
    ; Update per-frame envelopes for active notes
    jsr @update_envelopes

    ; Decrement tempo sub-counter
    dec aud_tick_cnt
    beq @step_row
    rts

@step_row:
    lda aud_speed
    sta aud_tick_cnt

    ; Advance each of the 4 channels
    ldx #$00
@ch_loop:
    dec aud_ch_dur,x
    bne @ch_next
    jsr @fetch_event
@ch_next:
    inx
    cpx #$04
    bne @ch_loop
    rts

; ---------------------------------------------------------------------
; FETCH NEXT BYTECODE EVENT FOR CHANNEL X (0=SQ1,1=SQ2,2=TRI,3=NOI)
; ---------------------------------------------------------------------
@fetch_event:
    lda aud_ch_lo,x
    sta aud_ptr
    lda aud_ch_hi,x
    sta aud_ptr+1

@parse:
    ldy #$00
    lda (aud_ptr),y
    bne @not_loop
    ; $00 -> Loop back to channel start!
    lda aud_ch_start_l,x
    sta aud_ptr
    lda aud_ch_start_h,x
    sta aud_ptr+1
    jmp @parse

@not_loop:
    cmp #$61
    bne @not_inst
    ; $61 <inst>: Set instrument
    iny
    lda (aud_ptr),y
    sta aud_ch_inst,x
    lda #$02
    jsr @adv_ptr
    jmp @parse

@not_inst:
    cmp #$60
    bne @not_rest
    ; $60 <dur>: Rest
    iny
    lda (aud_ptr),y
    sta aud_ch_dur,x
    lda #$00
    sta aud_ch_note,x
    sta aud_ch_meter,x
    cpx #$02
    bne @rest_done
    sta TRI_LIN
@rest_done:
    lda #$02
    jsr @adv_ptr
    jmp @save_ptr

@not_rest:
    cmp #$62
    bne @is_note
    ; $62 <drum_byte> <dur>: Noise percussion hit
    iny
    lda (aud_ptr),y
    sta aud_ch_note,x       ; packed drum code
    iny
    lda (aud_ptr),y
    sta aud_ch_dur,x
    lda #$00
    sta aud_ch_age,x
    lda #$07
    sta aud_ch_meter,x
    ; Trigger noise register immediately (if SFX isn't using noise)
    lda sfx_tmr
    bne @noi_skip
    lda aud_ch_note,x
    and #$0F
    sta NOI_LO
    lda #$08
    sta NOI_HI
@noi_skip:
    lda #$03
    jsr @adv_ptr
    jmp @save_ptr

@is_note:
    ; $01..$5F <dur>: Musical note!
    sta aud_ch_note,x
    iny
    lda (aud_ptr),y
    sta aud_ch_dur,x
    lda #$00
    sta aud_ch_age,x
    lda #$07
    sta aud_ch_meter,x

    ; Write period to hardware channel X
    lda aud_ch_note,x
    tay
    cpx #$00
    bne @try_sq2
    lda nes_period_lo,y
    sta SQ1_LO
    lda nes_period_hi,y
    ora #$08
    sta SQ1_HI
    jmp @note_adv
@try_sq2:
    cpx #$01
    bne @try_tri
    lda sfx_tmr
    bne @note_adv       ; don't overwrite SQ2 while SFX plays
    lda nes_period_lo,y
    sta SQ2_LO
    lda nes_period_hi,y
    ora #$08
    sta SQ2_HI
    jmp @note_adv
@try_tri:
    lda nes_period_lo,y
    sta TRI_LO
    lda nes_period_hi,y
    ora #$08
    sta TRI_HI
    lda #$81
    sta TRI_LIN

@note_adv:
    lda #$02
    jsr @adv_ptr

@save_ptr:
    lda aud_ptr
    sta aud_ch_lo,x
    lda aud_ptr+1
    sta aud_ch_hi,x
    rts

@adv_ptr:
    clc
    adc aud_ptr
    sta aud_ptr
    bcc @ap_ok
    inc aud_ptr+1
@ap_ok:
    rts

; ---------------------------------------------------------------------
; PER-FRAME ENVELOPES & INSTRUMENT COLOR (Orchestral / Rock / Techno / Punk)
; ---------------------------------------------------------------------
@update_envelopes:
    ; --- Channel 0 (SQ1) ---
    lda aud_ch_note+0
    bne @sq1_on
    lda #$30
    sta SQ1_VOL
    jmp @do_sq2
@sq1_on:
    ldx #$00
    jsr @calc_pulse_vol
    sta SQ1_VOL
    inc aud_ch_age+0

    ; --- Channel 1 (SQ2) ---
@do_sq2:
    lda sfx_tmr
    bne @do_tri         ; SFX owns SQ2 right now
    lda aud_ch_note+1
    bne @sq2_on
    lda #$30
    sta SQ2_VOL
    jmp @do_tri
@sq2_on:
    ldx #$01
    jsr @calc_pulse_vol
    sta SQ2_VOL
    inc aud_ch_age+1

    ; --- Channel 2 (TRI) ---
@do_tri:
    lda aud_ch_note+2
    beq @tri_off
    lda #$FF
    sta TRI_LIN
    inc aud_ch_age+2
    lda aud_ch_age+2
    and #$03
    bne @do_noi
    lda aud_ch_meter+2
    cmp #$02
    bcc @do_noi
    dec aud_ch_meter+2
    jmp @do_noi
@tri_off:
    lda #$00
    sta TRI_LIN

    ; --- Channel 3 (NOI) ---
@do_noi:
    lda sfx_tmr
    bne @env_done
    lda aud_ch_note+3
    beq @noi_off
    lda aud_ch_age+3
    cmp #12
    bcs @noi_off
    lsr a
    eor #$07            ; quick punchy decay 7..1
    ora #$30
    sta NOI_VOL
    inc aud_ch_age+3
    lda aud_ch_meter+3
    beq @env_done
    dec aud_ch_meter+3
    rts
@noi_off:
    lda #$30
    sta NOI_VOL
@env_done:
    rts

; Compute duty + volume byte in A for Pulse channel X (0 or 1)
@calc_pulse_vol:
    lda aud_ch_inst,x
    cmp #$06
    beq @inst_acid303
    cmp #$02
    beq @inst_harp
    cmp #$07
    beq @inst_rave
    cmp #$08
    beq @inst_punk
    cmp #$04
    beq @inst_rock
    cmp #$05
    beq @inst_lead
    cmp #$01
    beq @inst_brass

    ; Inst 0: Orchestral Oboe (25% duty $70, gentle swell & sustain vol 8)
    lda aud_ch_age,x
    cmp #$04
    bcc @oboe_att
    lda #$78
    jmp @set_meter
@oboe_att:
    clc
    adc #$05
    ora #$70
    jmp @set_meter

@inst_brass:
    ; Inst 1: Orchestral Brass Horn (50% duty $B0, rich sustain vol 7)
    lda #$B7
    jmp @set_meter

@inst_harp:
    ; Inst 2: Orchestral Harp Pluck (12.5% duty $30, sparkling decay)
    lda aud_ch_age,x
    lsr a
    cmp #$09
    bcc @harp_ok
    lda #$30
    jmp @set_meter
@harp_ok:
    eor #$0F
    and #$09
    ora #$30
    jmp @set_meter

@inst_rock:
    ; Inst 4: Hard Rock Rhythm Chug (25% duty $70, strong vol 9 -> 5)
    lda aud_ch_age,x
    cmp #$08
    bcc @rk_hi
    lda #$75
    jmp @set_meter
@rk_hi:
    lda #$79
    jmp @set_meter

@inst_lead:
    ; Inst 5: Shred Lead (50% duty $B0, bright vol 10)
    lda #$BA
    jmp @set_meter

@inst_acid303:
    ; Inst 6: Acid Techno 303 Squelch! Sweeps duty 12.5% -> 25% -> 50% per note!
    lda aud_ch_age,x
    cmp #$03
    bcc @a303_a
    cmp #$06
    bcc @a303_b
    lda #$74
    jmp @set_meter
@a303_a:
    lda #$3B            ; bright resonant 12.5% attack!
    jmp @set_meter
@a303_b:
    lda #$B8            ; squelchy 50% body!
    jmp @set_meter

@inst_rave:
    ; Inst 7: Rave Synth Stab (50% duty, crisp punch)
    lda aud_ch_age,x
    cmp #$05
    bcc @rv_hi
    lda #$B3
    jmp @set_meter
@rv_hi:
    lda #$BA
    jmp @set_meter

@inst_punk:
    ; Inst 8: Skate Punk Raspy Power Chord (12.5% duty, raw fast bite)
    lda aud_ch_age,x
    cmp #$06
    bcc @pk_hi
    lda #$34
    jmp @set_meter
@pk_hi:
    lda #$39

@set_meter:
    pha
    and #$0F
    lsr a               ; 0..7 equalizer height
    sta aud_ch_meter,x
    pla
    rts

; ---------------------------------------------------------------------
; SFX GENERATOR (uses SQ2 + Noise without disrupting songs)
; ---------------------------------------------------------------------
@tick_sfx:
    lda sfx_tmr
    bne @sfx_run
    rts
@sfx_run:
    dec sfx_tmr
    bne @sfx_play
    ; SFX finished -> silence SQ2/NOI cleanly
    lda #$30
    sta SQ2_VOL
    sta NOI_VOL
    lda #$00
    sta sfx_id
    rts

@sfx_play:
    lda sfx_id
    cmp #SFX_BLIP
    bne @s2
    ; Crisp manga typewriter blip
    lda #$76
    sta SQ2_VOL
    lda #$55
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s2:
    cmp #SFX_MOVE
    bne @s3
    lda #$B7
    sta SQ2_VOL
    lda #$90
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s3:
    cmp #SFX_SELECT
    bne @s4
    lda #$BA
    sta SQ2_VOL
    lda sfx_tmr
    asl a
    asl a
    asl a
    clc
    adc #$40
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s4:
    cmp #SFX_SHOT
    bne @s5
    ; Twin autocannon laser sweep
    lda #$3A
    sta SQ2_VOL
    lda sfx_tmr
    eor #$0F
    asl a
    asl a
    asl a
    clc
    adc #$30
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s5:
    cmp #SFX_DASH
    bne @s6
    lda #$39
    sta NOI_VOL
    lda #$06
    sta NOI_LO
    lda #$08
    sta NOI_HI
    rts
@s6:
    cmp #SFX_EXPLODE
    bne @s7
    lda sfx_tmr
    ora #$30
    sta NOI_VOL
    lda #$0D
    sta NOI_LO
    lda #$08
    sta NOI_HI
    rts
@s7:
    cmp #SFX_COMPASS
    bne @s8
    ; Shadow-of-the-Colossus shimmering golden harmonic ping!
    lda #$B9
    sta SQ2_VOL
    lda sfx_tmr
    and #$03
    asl a
    asl a
    clc
    adc #$38
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s8:
    cmp #SFX_LANCE
    bne @s9
    ; Piercing lance: steep falling zap
    lda #$7C
    sta SQ2_VOL
    lda sfx_tmr
    eor #$0F
    asl a
    asl a
    asl a
    asl a
    ora #$0C
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s9:
    cmp #SFX_SHIELD
    bne @s10
    ; Metallic deflector shimmer
    lda #$37
    sta SQ2_VOL
    lda sfx_tmr
    and #$01
    beq @s9a
    lda #$28
@s9a:
    clc
    adc #$60
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s10:
    cmp #SFX_POWER
    bne @s11
    ; Rising power-up arpeggio
    lda #$B9
    sta SQ2_VOL
    lda sfx_tmr
    and #$1C
    asl a
    asl a
    clc
    adc #$38
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s11:
    cmp #SFX_ALARM
    bne @s12
    ; Two-tone attack klaxon
    lda #$B8
    sta SQ2_VOL
    lda sfx_tmr
    and #$04
    asl a
    asl a
    asl a
    clc
    adc #$C0
    sta SQ2_LO
    lda #$08
    sta SQ2_HI
    rts
@s12:
    ; SFX_EJECT: mechanical hydraulic clunk + chime
    lda #$7A
    sta SQ2_VOL
    lda sfx_tmr
    asl a
    asl a
    clc
    adc #$80
    sta SQ2_LO
    lda #$09
    sta SQ2_HI
    rts
