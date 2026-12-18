; =====================================================================
; TITANS OF WAR — NES (MMC5) entry point
; 256 KiB PRG-ROM + 1 MiB CHR-ROM. Engine derived from Colossus Zero 3D.
; =====================================================================
.macpack longbranch

.segment "HEADER"
    .byte "NES", $1A
    .byte 16            ; 16 x 16 KiB PRG
    .byte 128           ; 128 x 8 KiB CHR
    .byte $50           ; mapper 5 (MMC5), horizontal arrangement flag unused
    .byte $00
    .byte 0, 0, 0, 0, 0, 0, 0, 0

.include "src/constants.inc"
.include "src/core.s"

.segment "CODE2"
.include "gen/fixed_data.inc"

.include "src/fight.s"
.include "src/screens.s"
.include "src/audio.s"

.segment "PROJ"
    .incbin "gen/proj.bin"
.segment "PANELS"
    .incbin "gen/panels.bin"
.segment "VIEWS"
    .incbin "gen/views.bin"
.segment "CHRROM"
    .incbin "gen/chr.bin"
