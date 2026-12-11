; NMOS 6502 RTI ($40, implied): P = mem[$0100+SP+1], then PC low and high
; bytes from SP+2 and SP+3, so SP = SP+3. Unlike RTS, the pulled address is
; NOT incremented. N V D I Z C come from bits 7 6 3 2 1 0 of the pulled P;
; B (bit 4) and bit 5 are ignored, and PHP always pushes them as 1.
; Cases 1-10 build the frame with STA and set SP with TXS (no BRK, PHA or JSR).
; The landing code starts with PHP, so an RTI that returns to the address + 1
; skips it and the SP check fails. PHP writes the restored P over the slot of
; the pulled high byte; the pulled P and low byte must not be written back.
; Every case seeds the OPPOSITE of the pulled flags where one LDA can (N/Z), so
; a flag RTI fails to restore is detected. Cases 1-4 pull $00, $FF, $A5 and $5A.
; Cases 5-6 return to $xx00 and $xxFF. Cases 7-9 wrap SP during the three pulls.
; Case 10 checks memory and SP without a following PHP. Cases 11-12 return from
; BRK (single and nested): RTI restores P and continues at BRK+2, A/X are not
; restored. A, X, Y, SP and the stack slots around the frame are checked.
.setcpu "6502"
.include "test_protocol.inc"
.export start, end, saved_a, saved_x, saved_y, saved_p, saved_sp, check_stage
.export brk_depth
.segment "CODE"
saved_a = $2010
saved_x = $2011
saved_y = $2012
saved_p = $2013
saved_sp = $2014
check_stage = $2015
brk_depth = $2016

.macro CHECK_A expected
    .local ok
    cmp #expected
    beq ok
    jmp fail
ok:
.endmacro

.macro CHECK_MEM location, expected
    lda location
    CHECK_A expected
.endmacro

; ADC establishes V in binary mode before the optional SED.
.macro SEED carry, overflow, decimal, interrupt
    cld
    clc
    lda #0
    adc #0
    .if overflow
        lda #$7F
        adc #1
    .endif
    .if carry
        sec
    .else
        clc
    .endif
    .if decimal
        sed
    .endif
    .if interrupt
        sei
    .else
        cli
    .endif
.endmacro

.macro SET_BRK_VECTOR handler
    lda #<handler
    sta $FFFE
    lda #>handler
    sta $FFFF
.endmacro

; Frame: P at SP+1, target low byte at SP+2, high byte at SP+3. The slots
; below (SP) and above (SP+4) the frame are guards. The last LDA seeds N/Z.
.macro SETUP_RTI sp, pulled, target, carry, overflow, decimal, interrupt, value_a
    lda #$C6
    sta $0100+(sp&$FF)
    sta $0100+((sp+4)&$FF)
    lda #pulled
    sta $0100+((sp+1)&$FF)
    lda #<(target)
    sta $0100+((sp+2)&$FF)
    lda #>(target)
    sta $0100+((sp+3)&$FF)
    ldx #sp
    txs
    SEED carry, overflow, decimal, interrupt
    ldx #$A5
    ldy #$5A
    lda #value_a
.endmacro

; Must be the first code at the return address.
.macro CAPTURE_STATE
    php
    sta saved_a
    stx saved_x
    sty saved_y
    tsx
    stx saved_sp
.endmacro

; expected_p = (pulled & $CF) | $30, the byte pushed by the checker PHP.
.macro CHECK_RTI sp, pulled, target, expected_p, value_a
    lda #1
    sta check_stage
    CHECK_MEM saved_sp, ((sp+2)&$FF) ; RTI: SP+3, then the checker PHP: SP-1
    CHECK_MEM $0100+((sp+3)&$FF), expected_p ; restored P
    lda #2
    sta check_stage
    CHECK_MEM $0100+((sp+1)&$FF), pulled ; not written back
    CHECK_MEM $0100+((sp+2)&$FF), <(target)
    CHECK_MEM $0100+(sp&$FF), $C6
    CHECK_MEM $0100+((sp+4)&$FF), $C6
    lda #3
    sta check_stage
    CHECK_MEM saved_a, value_a
    CHECK_MEM saved_x, $A5
    CHECK_MEM saved_y, $5A
    cli
    cld
    lda #0
    sta check_stage
.endmacro

.macro RTI_CASE sp, pulled, carry, overflow, decimal, interrupt, value_a, expected_p, probe, landing
    SETUP_RTI sp, pulled, landing, carry, overflow, decimal, interrupt, value_a
probe:
    rti
    jmp fail
landing:
    CAPTURE_STATE
    CHECK_RTI sp, pulled, landing, expected_p, value_a
.endmacro

start:
    lda #0
    sta final_result
    sta check_stage
    lda #<vector_trap ; NMI and RESET vectors must not be used
    sta $FFFA
    sta $FFFC
    lda #>vector_trap
    sta $FFFB
    sta $FFFD

; CASE 1: pull $00 over all-set C/V/D/I and N=1 -> every flag cleared, P=$30.
.export rti_probe_01, rti_landing_01, rti_passed_01
    TEST_CASE 1
    RTI_CASE $FC, $00, 1, 1, 1, 1, $80, $30, rti_probe_01, rti_landing_01
rti_passed_01:

; CASE 2: pull $FF over all-clear flags -> every flag set, including I=1.
.export rti_probe_02, rti_landing_02, rti_passed_02
    TEST_CASE 2
    RTI_CASE $FC, $FF, 0, 0, 0, 0, $01, $FF, rti_probe_02, rti_landing_02
rti_passed_02:

; CASE 3: alternating $A5 (N,bit5,I,C; B=0) over the complementary state.
.export rti_probe_03, rti_landing_03, rti_passed_03
    TEST_CASE 3
    RTI_CASE $FC, $A5, 0, 1, 1, 0, $00, $B5, rti_probe_03, rti_landing_03
rti_passed_03:

; CASE 4: alternating $5A (V,B,D,Z; bit5=0) over the complementary state.
.export rti_probe_04, rti_landing_04, rti_passed_04
    TEST_CASE 4
    RTI_CASE $FC, $5A, 1, 0, 0, 1, $80, $7A, rti_probe_04, rti_landing_04
rti_passed_04:

; CASE 5: return address $xx00 (low byte $00); pull I only.
.export rti_probe_05, rti_landing_05, rti_passed_05
    TEST_CASE 5
    SETUP_RTI $FC, $04, rti_landing_05, 1, 1, 1, 0, $80
rti_probe_05:
    rti
    jmp fail
    .align $100, $EA
rti_landing_05:
    .assert <rti_landing_05 = 0, lderror, "return address must be $xx00"
    CAPTURE_STATE
    CHECK_RTI $FC, $04, rti_landing_05, $34, $80
rti_passed_05:

; CASE 6: return address $xxFF, not incremented to $(xx+1)00; pull D only.
.export rti_probe_06, rti_landing_06, rti_passed_06
    TEST_CASE 6
    SETUP_RTI $FC, $08, rti_landing_06, 1, 1, 0, 1, $80
rti_probe_06:
    rti
    jmp fail
    .res (($FF-*)&$FF), $EA
rti_landing_06:
    .assert <rti_landing_06 = $FF, lderror, "return address must be $xxFF"
    CAPTURE_STATE
    CHECK_RTI $FC, $08, rti_landing_06, $38, $80
rti_passed_06:

; CASE 7: SP=$FD, the high byte is pulled from $0100 after the wrap.
.export rti_probe_07, rti_landing_07, rti_passed_07
    TEST_CASE 7
    RTI_CASE $FD, $C3, 0, 0, 1, 1, $01, $F3, rti_probe_07, rti_landing_07
rti_passed_07:

; CASE 8: SP=$FE, the low byte is pulled from $0100, the high byte from $0101.
.export rti_probe_08, rti_landing_08, rti_passed_08
    TEST_CASE 8
    RTI_CASE $FE, $3C, 1, 1, 0, 0, $80, $3C, rti_probe_08, rti_landing_08
rti_passed_08:

; CASE 9: SP=$FF, P is pulled from $0100, the address from $0101/$0102.
.export rti_probe_09, rti_landing_09, rti_passed_09
    TEST_CASE 9
    RTI_CASE $FF, $81, 0, 1, 1, 1, $00, $B1, rti_probe_09, rti_landing_09
rti_passed_09:

; CASE 10: no PHP after RTI. The three pulled bytes are not written back, the
; guards are unchanged and SP is exactly $FF. STA/STX/STY keep A/X/Y.
.export rti_probe_10, rti_landing_10, rti_passed_10
    TEST_CASE 10
    SETUP_RTI $FC, $96, rti_landing_10, 0, 1, 0, 1, $3C
rti_probe_10:
    rti
    jmp fail
rti_landing_10:
    sta saved_a
    stx saved_x
    sty saved_y
    tsx
    stx saved_sp
    lda #1
    sta check_stage
    CHECK_MEM saved_sp, $FF
    CHECK_MEM $01FD, $96
    CHECK_MEM $01FE, <rti_landing_10
    CHECK_MEM $01FF, >rti_landing_10
    CHECK_MEM $01FC, $C6
    CHECK_MEM $0100, $C6
    lda #2
    sta check_stage
    CHECK_MEM saved_a, $3C
    CHECK_MEM saved_x, $A5
    CHECK_MEM saved_y, $5A
    cli
    lda #0
    sta check_stage
rti_passed_10:

; CASE 11: BRK -> handler -> RTI. The handler changes N/Z/C/D/V (I=1 from BRK),
; A and X. RTI restores P ($C1, I=0) and continues at BRK+2: the padding byte
; ($C8, INY) is skipped. A and X keep the handler values.
.export rti_probe_11, rti_handler_11, rti_landing_11, rti_passed_11
    TEST_CASE 11
    jmp rti_setup_11
rti_handler_11:
    lda #$00
    clc
    sed
    clv
    ldx #$33
    rti
rti_setup_11:
    SET_BRK_VECTOR rti_handler_11
    lda #$C6
    sta $01FC
    sta $0100
    ldx #$FF
    txs
    SEED 1, 1, 0, 0
    ldx #$A5
    ldy #$5A
    lda #$80
rti_probe_11:
    brk
    .byte $C8 ; padding byte (INY if executed)
rti_landing_11:
    .assert rti_landing_11 = rti_probe_11+2, lderror, "RTI must return to BRK+2"
    CAPTURE_STATE
    lda #1
    sta check_stage
    CHECK_MEM saved_sp, $FE
    CHECK_MEM $01FF, $F1 ; P restored by RTI, written by the checker PHP
    CHECK_MEM $01FD, $F1 ; P pushed by BRK, not written back
    CHECK_MEM $01FE, <rti_landing_11
    CHECK_MEM $01FC, $C6
    CHECK_MEM $0100, $C6
    lda #2
    sta check_stage
    CHECK_MEM saved_a, $00
    CHECK_MEM saved_x, $33
    CHECK_MEM saved_y, $5A
    cli
    cld
    lda #0
    sta check_stage
rti_passed_11:

; CASE 12: nested BRK. The handler runs BRK again (I=1 is pushed); the inner
; RTI restores the handler P ($C4: N V I), then the outer RTI restores $C0 (I=0)
; and returns to the first BRK+2. The inner frame is at $01FC..$01FA.
.export rti_probe_12, rti_handler_12, rti_inner_probe_12, rti_landing_12
.export rti_passed_12
    TEST_CASE 12
    jmp rti_setup_12
rti_handler_12:
    inc brk_depth
    lda brk_depth
    cmp #2 ; depth 1: N=1, Z=0, C=0
    beq rti_inner_12
rti_inner_probe_12:
    brk
    .byte $C8
    php ; the inner RTI continues here
    lda $01FC
    sta saved_p
    ldx #$FC
    txs
    rti
rti_inner_12:
    sec ; the inner RTI must restore C=0
    rti
rti_setup_12:
    SET_BRK_VECTOR rti_handler_12
    lda #0
    sta brk_depth
    lda #$C6
    sta $01F9
    sta $0100
    ldx #$FF
    txs
    SEED 0, 1, 0, 0
    ldx #$A5
    ldy #$5A
    lda #$80
rti_probe_12:
    brk
    .byte $C8
rti_landing_12:
    .assert rti_landing_12 = rti_probe_12+2, lderror, "RTI must return to BRK+2"
    CAPTURE_STATE
    lda #1
    sta check_stage
    CHECK_MEM saved_sp, $FE
    CHECK_MEM $01FF, $F0 ; outer P restored, I=0
    CHECK_MEM saved_p, $F4 ; handler P restored by the inner RTI, I=1
    CHECK_MEM brk_depth, 2
    lda #2
    sta check_stage
    CHECK_MEM $01FD, $F0 ; outer frame
    CHECK_MEM $01FE, <rti_landing_12
    CHECK_MEM $01FA, $F4 ; inner frame
    CHECK_MEM $01FB, <(rti_inner_probe_12+2)
    CHECK_MEM $01F9, $C6
    CHECK_MEM $0100, $C6
    lda #3
    sta check_stage
    CHECK_MEM saved_y, $5A
    cli
    cld
    lda #0
    sta check_stage
rti_passed_12:

success:
    lda #1
    sta final_result
    jmp end
vector_trap:
fail:
    lda #255
    sta final_result
    jmp end
end:
    jmp end
    .assert * <= $0FFF, lderror, "program must not overlap memory data guards"
