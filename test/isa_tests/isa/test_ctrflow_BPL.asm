; NMOS 6502 BPL: N=0 takes signed relative branch, preserving all flags/state.
; Structure follows test_ctrflow_BMI.asm; offsets are 6502 byte offsets.
; N comes from bit 7 of the final LDA in SETUP. C, V, D and Z are varied
; independently so a branch on the wrong flag (or an unimplemented BPL that
; simply falls through) is detected. Cases 5 and 8 use bit 6 set with N=0.
.setcpu "6502"
.include "test_protocol.inc"
.export start, end, saved_a, saved_x, saved_y, saved_p, saved_sp, check_stage, path_marker
.segment "CODE"
saved_a = $2010
saved_x = $2011
saved_y = $2012
saved_p = $2013
saved_sp = $2014
check_stage = $2015
path_marker = $2020

.macro CHECK_A expected
    .local ok
    cmp #expected
    beq ok
    jmp fail
ok:
.endmacro
.macro SETUP value, carry, overflow, decimal
    ldx #$FF
    txs
    lda #$11
    sta path_marker ; neither correct ($AA) nor wrong ($55) path marker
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
    ldx #$AA
    ldy #$55
    lda #value
.endmacro
.macro CHECK_BRANCH value, flags
    ; Path stores use STX/STY: flags and unrelated registers stay unchanged.
    sta saved_a
    php
    stx saved_x
    sty saved_y
    tsx
    stx saved_sp
    lda $01FF
    sta saved_p
    lda #1
    sta check_stage
    lda path_marker
    CHECK_A $AA ; reaching end alone is not a valid branch assertion
    lda #2
    sta check_stage
    lda saved_p
    CHECK_A flags
    lda #3
    sta check_stage
    lda saved_a
    CHECK_A value
    lda saved_x
    CHECK_A $AA
    lda saved_y
    CHECK_A $55
    lda saved_sp
    CHECK_A $FE
    lda #0
    sta check_stage
.endmacro
start:
    lda #0
    sta final_result
    sta check_stage

; CASE 1: Forward taken with N=0; C/V/D clear.
.export bpl_probe_01, bpl_good_01, bpl_bad_01, bpl_passed_01
    TEST_CASE 1
    SETUP $01, 0, 0, 0
bpl_probe_01:
    bpl bpl_good_01
bpl_bad_01:
    sty path_marker
    jmp check_01
bpl_good_01:
    stx path_marker
check_01:
    CHECK_BRANCH $01, $30
bpl_passed_01:

; CASE 2: Forward not taken N=1 (A=$80) with D set and C/V clear (a
; BCC/BVC-like test would branch); the encoded target crosses a page.
.export bpl_probe_02, bpl_good_02, bpl_bad_02, bpl_passed_02
    TEST_CASE 2
    SETUP $80, 0, 0, 1
    jmp bpl_probe_02
    .align $100, $00
    .res $FA, $00
bpl_probe_02:
    bpl bpl_bad_02
bpl_good_02:
    stx path_marker
    jmp check_02
bpl_bad_02:
    sty path_marker
check_02:
    .assert (>bpl_bad_02) <> (>(bpl_probe_02+2)), lderror, "case2 encoded target must cross page"
    CHECK_BRANCH $80, $B8
bpl_passed_02:

; CASE 3: Backward taken N=0 with Z=1 and C/V/D set.
.export bpl_probe_03, bpl_good_03, bpl_bad_03, bpl_passed_03
    TEST_CASE 3
    SETUP $00, 1, 1, 1
    jmp bpl_probe_03
bpl_good_03:
    stx path_marker
    jmp check_03
bpl_probe_03:
    bpl bpl_good_03
bpl_bad_03:
    sty path_marker
check_03:
    CHECK_BRANCH $00, $7B
bpl_passed_03:

; CASE 4: Backward not taken N=1 (A=$FF) with C/V set (BCS/BVS-like tests
; would branch); fallthrough is the only good path.
.export bpl_probe_04, bpl_good_04, bpl_bad_04, bpl_passed_04
    TEST_CASE 4
    SETUP $FF, 1, 1, 0
    jmp bpl_probe_04
bpl_bad_04:
    sty path_marker
    jmp check_04
bpl_probe_04:
    bpl bpl_bad_04
bpl_good_04:
    stx path_marker
check_04:
    CHECK_BRANCH $FF, $F1
bpl_passed_04:

; CASE 5: Forward taken across a page with N=0 (A=$7F, bit 6 set); V
; remains set.
.export bpl_probe_05, bpl_good_05, bpl_bad_05, bpl_passed_05
    TEST_CASE 5
    SETUP $7F, 0, 1, 0
    jmp bpl_probe_05
    .align $100, $00
    .res $FA, $00
bpl_probe_05:
    bpl bpl_good_05
bpl_bad_05:
    sty path_marker
    jmp check_05
bpl_good_05:
    .assert (>bpl_good_05) <> (>(bpl_probe_05+2)), lderror, "case5 must cross forward"
    stx path_marker
check_05:
    CHECK_BRANCH $7F, $70
bpl_passed_05:

; CASE 6: Backward taken across a page with N=0; C and D remain set.
.export bpl_probe_06, bpl_good_06, bpl_bad_06, bpl_passed_06
    TEST_CASE 6
    SETUP $01, 1, 0, 1
    jmp bpl_probe_06
    .align $100, $00
    .res $F8, $00
bpl_good_06:
    stx path_marker
    jmp check_06
    .res 2, $00
bpl_probe_06:
    bpl bpl_good_06
bpl_bad_06:
    sty path_marker
check_06:
    .assert (>bpl_good_06) <> (>(bpl_probe_06+2)), lderror, "case6 must cross backward"
    CHECK_BRANCH $01, $39
bpl_passed_06:

; CASE 7: Maximum positive displacement +127 bytes from PC after operand.
.export bpl_probe_07, bpl_good_07, bpl_bad_07, bpl_passed_07
    TEST_CASE 7
    SETUP $00, 0, 0, 0
bpl_probe_07:
    bpl bpl_good_07
bpl_bad_07:
    sty path_marker
    jmp check_07
    .res 121, $00
bpl_good_07:
    .assert bpl_good_07-(bpl_probe_07+2) = 127, lderror, "case7 must be +127"
    stx path_marker
check_07:
    CHECK_BRANCH $00, $32
bpl_passed_07:

; CASE 8: Minimum negative displacement -128 bytes with N=0 (A=$40, bit 6
; set); preserve V/C.
.export bpl_probe_08, bpl_good_08, bpl_bad_08, bpl_passed_08
    TEST_CASE 8
    SETUP $40, 1, 1, 0
    jmp bpl_probe_08
bpl_good_08:
    stx path_marker
    jmp check_08
    .res 120, $00
bpl_probe_08:
    bpl bpl_good_08
bpl_bad_08:
    sty path_marker
check_08:
    .assert bpl_good_08-(bpl_probe_08+2) = -128, lderror, "case8 must be -128"
    CHECK_BRANCH $40, $71
bpl_passed_08:

success:
    lda #1
    sta final_result
    jmp end
fail:
    lda #255
    sta final_result
    jmp end
end:
    jmp end
