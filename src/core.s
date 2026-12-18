; =====================================================================
; TITANS OF WAR — core (fixed bank $E000): reset, NMI, IRQ, PPU helpers
; NMI/IRQ structure follows Colossus Zero 3D's MMC5 core.
; =====================================================================
.segment "CODE"

reset:
    sei
    cld
    ldx #$40
    stx APU_FRAME
    ldx #$FF
    txs
    inx
    stx PPUCTRL
    stx PPUMASK
    stx $4010
    stx MMC5_IRQ_STAT
@vb1:
    bit PPUSTATUS
    bpl @vb1
@vb2:
    bit PPUSTATUS
    bpl @vb2

    lda #$03
    sta MMC5_PRG_MODE       ; 4 x 8 KiB PRG
    sta MMC5_CHR_MODE       ; 1 KiB CHR banks
    lda #$02
    sta MMC5_RAM_PRO1
    lda #$01
    sta MMC5_RAM_PRO2
    lda #$00
    sta MMC5_PRG_RAM
    lda #$44
    sta MMC5_NT_MAP         ; vertical mirroring: NT0 | NT1 side by side
    lda #($80 | BANK_FIXED_C000)
    sta MMC5_PRG_C000
    lda #($80 | BANK_FIXED_E000)
    sta MMC5_PRG_E000

    lda #$00
    tax
@clr:
    sta $0000,x
    sta $0100,x
    sta $0300,x
    sta $0400,x
    sta $0500,x
    sta $0600,x
    sta $0700,x
    inx
    bne @clr
    jsr clear_oam

    lda #$A7
    sta rng_lo
    lda #$3D
    sta rng_hi
    lda #BANK_PROJ
    jsr bank_a000
    lda #BANK_AUDIO
    jsr bank_8000
    jsr audio_init

    lda #$A0                ; NMI on, 8x16 sprites
    sta ppu_ctrl_val
    lda #$00
    sta ppu_mask_val
    lda #$A0
    sta PPUCTRL
    cli
    lda #ST_STORY
    jsr set_state

main_loop:
    jsr read_joypad
    jsr rng_next
    lda game_state
    cmp #ST_FIGHT
    bne @screens
    lda #BANK_GAME
    jsr bank_8000
    jsr fight_tick
    jmp @done
@screens:
    lda #BANK_SCREENS
    jsr bank_8000
    jsr screens_tick
@done:
    jsr wait_frame
    jmp main_loop

set_state:
    sta game_state
    lda #$00
    sta sub_state
    sta timer
    sta timer_hi
    rts

wait_frame:
    lda #$01
    sta nmi_ready
@w:
    lda nmi_ready
    bne @w
    rts

; ---------------------------------------------------------------------
; NMI: OAM, sprite CHR banks, palette, VRAM queue, scroll, IRQ, audio
; ---------------------------------------------------------------------
nmi:
    pha
    txa
    pha
    tya
    pha
    lda nmi_ready
    beq @no_ppu

    lda #$00
    sta OAMADDR
    lda #>oam_buf
    sta OAMDMA
    ldx #$00
@sb:
    lda spr_kb_hi,x
    sta MMC5_CHR_HI
    lda spr_kb_lo,x
    sta MMC5_CHR_SP0,x
    inx
    cpx #$08
    bne @sb

    lda pal_dirty
    beq @no_pal
    lda PPUSTATUS
    lda #$3F
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #$00
@pl:
    lda pal_buf,x
    sta PPUDATA
    inx
    cpx #32
    bne @pl
    lda #$00
    sta pal_dirty
@no_pal:
    lda vram_len
    beq @no_vq
    ldx #$00
@vq:
    lda vram_buf,x          ; packet: hi, lo, count, bytes...; hi = 0 ends
    beq @vq_done
    sta PPUADDR
    inx
    lda vram_buf,x
    sta PPUADDR
    inx
    ldy vram_buf,x
    inx
@vqc:
    lda vram_buf,x
    sta PPUDATA
    inx
    dey
    bne @vqc
    jmp @vq
@vq_done:
    lda #$00
    sta vram_len
    sta vram_buf
@no_vq:
    lda #$00
    sta nmi_ready
@no_ppu:
    lda chr_hi
    sta MMC5_CHR_HI
    lda ppu_ctrl_val
    beq @no_scroll          ; PPU off: leave the address registers alone
    lda PPUSTATUS
    lda scroll_x
    sta PPUSCROLL
    lda scroll_y
    sta PPUSCROLL
    lda ppu_ctrl_val
    sta PPUCTRL
    lda ppu_mask_val
    sta PPUMASK
@no_scroll:
    lda irq_on
    beq @no_irq
    lda split_mode
    beq @arm
    lda nx_x                ; latch the XY split the main loop prepared
    sta split_x
    lda nx_y
    sta sp_y
    lda nx_nt
    sta sp_nt
    lda nx_lo
    sta sp_lo
@arm:
    lda irq_line
    sta MMC5_IRQ_LINE
    lda #$80
    sta MMC5_IRQ_STAT
    jmp @aud
@no_irq:
    lda #$00
    sta MMC5_IRQ_STAT
@aud:
    inc frame_lo
    bne @fc
    inc frame_hi
@fc:
    lda cur_bank_8000
    pha
    lda #($80 | BANK_AUDIO)
    sta MMC5_PRG_8000
    jsr audio_tick
    pla
    sta cur_bank_8000
    ora #$80
    sta MMC5_PRG_8000
    pla
    tay
    pla
    tax
    pla
    rti

; ---------------------------------------------------------------------
; IRQ: horizontal scroll split for the demo scroller
; ---------------------------------------------------------------------
irq:
    pha
    lda MMC5_IRQ_STAT
    lda split_mode
    beq @x_only
    ; Full mid-frame scroll: $2006 (nt), $2005 y, $2005 x, $2006 (y, x)
    lda PPUSTATUS
    lda sp_nt
    sta PPUADDR
    lda sp_y
    sta PPUSCROLL
    lda split_x
    sta PPUSCROLL
    lda sp_lo
    sta PPUADDR
    pla
    rti
@x_only:
    lda PPUSTATUS
    lda split_x
    sta PPUSCROLL
    lda #$00
    sta PPUSCROLL
    lda split_ctrl
    sta PPUCTRL
    pla
    rti

; ---------------------------------------------------------------------
; Banking
; ---------------------------------------------------------------------
bank_8000:
    sta cur_bank_8000
    ora #$80
    sta MMC5_PRG_8000
    rts

bank_a000:
    sta cur_bank_a000
    ora #$80
    sta MMC5_PRG_A000
    rts

; ---------------------------------------------------------------------
; Input / RNG
; ---------------------------------------------------------------------
read_joypad:
    lda pad
    sta pad_old
    lda #$01
    sta JOY1
    lda #$00
    sta JOY1
    ldx #$08
@l:
    lda JOY1
    lsr a
    rol pad
    dex
    bne @l
    lda pad_old
    eor #$FF
    and pad
    sta pad_new
    rts

rng_next:
    lda rng_lo
    asl a
    rol rng_hi
    bcc @n
    eor #$2D
@n:
    sta rng_lo
    adc frame_lo
    rts

; ---------------------------------------------------------------------
; PPU on/off (rendering off also disables the NMI so loads are safe)
; ---------------------------------------------------------------------
ppu_off:
    jsr wait_frame
    lda #$00
    sta ppu_ctrl_val
    sta PPUCTRL
    sta PPUMASK
    sta irq_on
    sta split_mode
    sta MMC5_IRQ_STAT
    rts

ppu_on:
    lda #$01
    sta MMC5_EX_MODE        ; ExGrafix
    lda #$1E
    sta ppu_mask_val
    lda #$A0
    sta ppu_ctrl_val
    lda PPUSTATUS
@v:
    bit PPUSTATUS
    bpl @v
    lda #$A0
    sta PPUCTRL
    jmp wait_frame

; ---------------------------------------------------------------------
; OAM
; ---------------------------------------------------------------------
clear_oam:
    lda #$FF
    ldx #$00
@l:
    sta oam_buf,x
    inx
    bne @l
    stx oam_idx
    stx oam_full
    rts

; A = y, X = x, tmp0 = tile, tmp1 = attr. Clobbers Y. Drops sprites past 64.
oam_push:
    ldy oam_full
    bne @full
    ldy oam_idx
    sta oam_buf,y
    lda tmp0
    sta oam_buf+1,y
    lda tmp1
    sta oam_buf+2,y
    txa
    sta oam_buf+3,y
    iny
    iny
    iny
    iny
    sty oam_idx
    bne @full
    inc oam_full
@full:
    rts

; ---------------------------------------------------------------------
; Palette fade: pal_buf = pal_base darkened by fade_lvl (0 = full, 4 = black)
; ---------------------------------------------------------------------
apply_fade:
    ldx #$1F
@l:
    lda pal_base,x
    ldy fade_lvl
    beq @st
@dim:
    sec
    sbc #$10
    bcc @blk
    dey
    bne @dim
    jmp @st
@blk:
    lda #$0F
@st:
    cmp #$0D                ; avoid the "blacker than black" column
    bne @w
    lda #$0F
@w:
    sta pal_buf,x
    dex
    bpl @l
    lda #$01
    sta pal_dirty
    rts

; Returns C set when fully faded in
fade_in_tick:
    lda fade_lvl
    beq @done
    lda frame_lo
    and #$03
    bne @nc
    dec fade_lvl
    jsr apply_fade
@nc:
    clc
    rts
@done:
    sec
    rts

; Returns C set when fully black
fade_out_tick:
    lda fade_lvl
    cmp #$04
    bcs @done
    lda frame_lo
    and #$03
    bne @nc
    inc fade_lvl
    jsr apply_fade
@nc:
    clc
    rts
@done:
    sec
    rts

; ---------------------------------------------------------------------
; VRAM queue: write A bytes from (ptr0) to PPU address tmp2:tmp3 (hi:lo)
; ---------------------------------------------------------------------
vq_bytes:
    sta tmp4
    ldx vram_len
    lda tmp2
    sta vram_buf,x
    lda tmp3
    sta vram_buf+1,x
    lda tmp4
    sta vram_buf+2,x
    inx
    inx
    inx
    ldy #$00
@c:
    lda (ptr0),y
    sta vram_buf,x
    inx
    iny
    cpy tmp4
    bne @c
    lda #$00
    sta vram_buf,x
    stx vram_len
    rts

; One byte A at NT0 column X, row Y (via queue)
vq_tile:
    pha
    jsr nt_addr
    ldx vram_len
    lda tmp2
    sta vram_buf,x
    lda tmp3
    sta vram_buf+1,x
    lda #$01
    sta vram_buf+2,x
    pla
    sta vram_buf+3,x
    lda #$00
    sta vram_buf+4,x
    inx
    inx
    inx
    inx
    stx vram_len
    rts

; tmp2:tmp3 = $2000 + Y*32 + X  (clobbers A)
nt_addr:
    tya
    lsr a
    lsr a
    lsr a
    ora #$20
    sta tmp2
    tya
    asl a
    asl a
    asl a
    asl a
    asl a
    sta tmp3
    txa
    ora tmp3
    sta tmp3
    rts

; ---------------------------------------------------------------------
; Direct (PPU off) writes
; ---------------------------------------------------------------------
; Clear both nametables to tile 0 and ExRAM to font bank / palette 0
clear_screens:
    lda #$02
    sta MMC5_EX_MODE
    lda PPUSTATUS
    lda #$20
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldy #$08
    tax
@n:
    sta PPUDATA
    inx
    bne @n
    dey
    bne @n
    ldx #$00
@e:
    sta $5C00,x
    sta $5D00,x
    sta $5E00,x
    sta $5F00,x
    inx
    bne @e
    rts

; Print zero-terminated string (str_ptr) at column X, row Y, PPU off.
; $0A starts a new line two rows down at the same column.
print_direct:
    stx tmp5
    sty tmp6
@line:
    ldx tmp5
    ldy tmp6
    jsr nt_addr
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    ldy #$00
@c:
    lda (str_ptr),y
    beq @done
    iny
    cmp #$0A
    beq @nl
    sta PPUDATA
    jmp @c
@nl:
    tya
    clc
    adc str_ptr
    sta str_ptr
    bcc @nc
    inc str_ptr+1
@nc:
    inc tmp6
    inc tmp6
    jmp @line
@done:
    rts

; Arena screen A (0..26) -> NT0 + ExRAM, PPU off
load_view:
    tax
    lda view_bank,x
    clc
    adc #BANK_VIEWS
    jsr bank_a000
    lda view_lo,x
    sta ptr0
    lda view_hi,x
    sta ptr0+1
    lda PPUSTATUS
    lda #$20
    sta PPUADDR
    lda #$00
    sta PPUADDR
    ldx #$04
    ldy #$00
@nt:
    lda (ptr0),y
    sta PPUDATA
    iny
    cpx #$01
    bne @nt_go
    cpy #$C0                ; last chunk: 960 - 768 = 192 bytes
    beq @nt_end
@nt_go:
    cpy #$00
    bne @nt
    inc ptr0+1
    dex
    bne @nt
@nt_end:
    ; ptr0 + 192 = start of the ExRAM bytes
    tya
    clc
    adc ptr0
    sta ptr0
    bcc @ok
    inc ptr0+1
@ok:
    lda #$02
    sta MMC5_EX_MODE
    lda #<MMC5_EXRAM
    sta ptr1
    lda #>MMC5_EXRAM
    sta ptr1+1
    ldx #$04
    ldy #$00
@ex:
    lda (ptr0),y
    sta (ptr1),y
    iny
    cpx #$01
    bne @ex_go
    cpy #$C0
    beq @ex_end
@ex_go:
    cpy #$00
    bne @ex
    inc ptr0+1
    inc ptr1+1
    dex
    bne @ex
@ex_end:
    lda #BANK_PROJ
    jmp bank_a000

; Panel A at tile column X, row Y, PPU off. Its palettes go to pal_base 0..15.
load_panel:
    stx tmp5
    sty tmp6
    tax
    lda panel_w,x
    sta tmp0
    lda panel_h,x
    sta tmp1
    lda panel_bank,x
    clc
    adc #BANK_PANELS
    jsr bank_a000
    lda panel_lo,x
    sta ptr0
    lda panel_hi,x
    sta ptr0+1
    ; ptr2 = ptr0 + w*h (ExRAM bytes), palette after that
    lda tmp0
    sta MMC5_MUL_A
    lda tmp1
    sta MMC5_MUL_B
    lda MMC5_MUL_A
    clc
    adc ptr0
    sta ptr2
    lda MMC5_MUL_B
    adc ptr0+1
    sta ptr2+1
    lda tmp1
    sta tmp7
@row:
    ldx tmp5
    ldy tmp6
    jsr nt_addr
    lda PPUSTATUS
    lda tmp2
    sta PPUADDR
    lda tmp3
    sta PPUADDR
    ldy #$00
@n:
    lda (ptr0),y
    sta PPUDATA
    iny
    cpy tmp0
    bne @n
    ; ExRAM row: $5C00 + same offset
    lda tmp3
    sta ptr1
    lda tmp2
    and #$03
    ora #>MMC5_EXRAM
    sta ptr1+1
    lda #$02
    sta MMC5_EX_MODE
    ldy #$00
@e:
    lda (ptr2),y
    sta (ptr1),y
    iny
    cpy tmp0
    bne @e
    lda tmp0
    clc
    adc ptr0
    sta ptr0
    bcc @c1
    inc ptr0+1
@c1:
    lda tmp0
    clc
    adc ptr2
    sta ptr2
    bcc @c2
    inc ptr2+1
@c2:
    inc tmp6
    dec tmp7
    bne @row
    ; palette (16 bytes) follows the ExRAM bytes
    ldy #$0F
@p:
    lda (ptr2),y
    sta pal_base,y
    dey
    bpl @p
    lda #BANK_PROJ
    jmp bank_a000

; ---------------------------------------------------------------------
; Audio trampolines
; ---------------------------------------------------------------------
play_song:
    tax
    lda cur_bank_8000
    pha
    lda #BANK_AUDIO
    jsr bank_8000
    txa
    jsr audio_play_song
    pla
    jmp bank_8000

play_sfx:
    tax
    lda cur_bank_8000
    pha
    lda #BANK_AUDIO
    jsr bank_8000
    txa
    jsr audio_play_sfx
    pla
    jmp bank_8000

.segment "VECTORS"
    .word nmi, reset, irq
