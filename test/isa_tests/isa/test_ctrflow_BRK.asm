; NMOS 6502 BRK ($00, implied): the return address BRK+2 is pushed (high byte
; first), then P with B (bit 4) and bit 5 set, so SP = SP-3. Then I = 1 and
; PC = mem[$FFFE] + 256*mem[$FFFF]. The pushed P holds the OLD I. On the NMOS
; 6502, BRK does not clear D, and it is taken even when I = 1.
; BRK is checked independently of RTI: each handler reads the frame and jumps on.
; The byte after BRK (padding) is skipped. A NOP padding followed by JMP fail
; catches a BRK that does not vector. $FFFA-$FFFD (NMI, RESET) point to a trap.
; The first instruction of each handler is PHP, so the stack also holds the
; P seen by the handler (I = 1, other flags unchanged). Six stack slots, from
; SP+1 down to SP-4, are filled with $C6 first; the outer two must stay $C6.
; Cases 3-4 wrap SP during the pushes; cases 5-6 put BRK at $xxFE and $xxFF,
; so BRK+2 carries into the next page. A, X and Y are checked in every case.
.setcpu "6502"
.include "test_protocol.inc"
.export start, end, saved_a, saved_x, saved_y, saved_sp, check_stage
.segment "CODE"
saved_a = $2010
saved_x = $2011
saved_y = $2012
saved_sp = $2014
check_stage = $2015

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

; SP is set with TXS; the last LDA seeds N/Z.
.macro SETUP_BRK sp, carry, overflow, decimal, interrupt, value_a, handler
    SET_BRK_VECTOR handler
    lda #$C6
    sta $0100+((sp+1)&$FF)
    sta $0100+(sp&$FF)
    sta $0100+((sp-1)&$FF)
    sta $0100+((sp-2)&$FF)
    sta $0100+((sp-3)&$FF)
    sta $0100+((sp-4)&$FF)
    ldx #sp
    txs
    SEED carry, overflow, decimal, interrupt
    ldx #$A5
    ldy #$5A
    lda #value_a
.endmacro

; Must be the first code of the handler.
.macro CAPTURE_STATE
    php
    sta saved_a
    stx saved_x
    sty saved_y
    tsx
    stx saved_sp
.endmacro

; ret = BRK address + 2. pushed_p = old P | $30. handler_p = old P | $34.
.macro CHECK_BRK sp, ret, pushed_p, handler_p, value_a
    lda #1
    sta check_stage
    CHECK_MEM saved_sp, ((sp-4)&$FF) ; BRK: SP-3, then the checker PHP: SP-1
    CHECK_MEM $0100+(sp&$FF), >(ret)
    CHECK_MEM $0100+((sp-1)&$FF), <(ret)
    CHECK_MEM $0100+((sp-2)&$FF), pushed_p
    lda #2
    sta check_stage
    CHECK_MEM $0100+((sp-3)&$FF), handler_p ; P in the handler
    lda #3
    sta check_stage
    CHECK_MEM saved_a, value_a
    CHECK_MEM saved_x, $A5
    CHECK_MEM saved_y, $5A
    CHECK_MEM $0100+((sp+1)&$FF), $C6
    CHECK_MEM $0100+((sp-4)&$FF), $C6
    cli
    cld
    lda #0
    sta check_stage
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

; CASE 1: SP=$FF, C=1 V=1 I=0 -> frame $01FF..$01FD, pushed P $71, I=1 after.
.export brk_probe_01, brk_handler_01, brk_passed_01
    TEST_CASE 1
    SETUP_BRK $FF, 1, 1, 0, 0, $55, brk_handler_01
brk_probe_01:
    brk
    .byte $EA ; padding byte, skipped
    jmp fail
brk_handler_01:
    CAPTURE_STATE
    CHECK_BRK $FF, brk_probe_01+2, $71, $75, $55
brk_passed_01:

; CASE 2: I=1 already, D=1 and N=1 -> pushed P $BC; D is not cleared (NMOS).
.export brk_probe_02, brk_handler_02, brk_passed_02
    TEST_CASE 2
    SETUP_BRK $80, 0, 0, 1, 1, $80, brk_handler_02
brk_probe_02:
    brk
    .byte $EA
    jmp fail
brk_handler_02:
    CAPTURE_STATE
    CHECK_BRK $80, brk_probe_02+2, $BC, $BC, $80
brk_passed_02:

; CASE 3: SP=$01 wraps: return address at $0101/$0100, P at $01FF, SP=$FE.
.export brk_probe_03, brk_handler_03, brk_passed_03
    TEST_CASE 3
    SETUP_BRK $01, 1, 0, 0, 0, $00, brk_handler_03
brk_probe_03:
    brk
    .byte $EA
    jmp fail
brk_handler_03:
    CAPTURE_STATE
    CHECK_BRK $01, brk_probe_03+2, $33, $37, $00
brk_passed_03:

; CASE 4: SP=$00 wraps: high byte at $0100, low byte at $01FF, P at $01FE.
.export brk_probe_04, brk_handler_04, brk_passed_04
    TEST_CASE 4
    SETUP_BRK $00, 0, 1, 1, 0, $01, brk_handler_04
brk_probe_04:
    brk
    .byte $EA
    jmp fail
brk_handler_04:
    CAPTURE_STATE
    CHECK_BRK $00, brk_probe_04+2, $78, $7C, $01
brk_passed_04:

; CASE 5: BRK at $xxFE, so BRK+2 = $(xx+1)00; all flags clear, pushed P $30.
.export brk_probe_05, brk_handler_05, brk_passed_05
    TEST_CASE 5
    SETUP_BRK $FF, 0, 0, 0, 0, $7F, brk_handler_05
    jmp brk_probe_05
    .res (($FE-*)&$FF), $EA
brk_probe_05:
    .assert <brk_probe_05 = $FE, lderror, "BRK must be at $xxFE"
    brk
    .byte $EA
    jmp fail
brk_handler_05:
    CAPTURE_STATE
    CHECK_BRK $FF, brk_probe_05+2, $30, $34, $7F
brk_passed_05:

; CASE 6: BRK at $xxFF, padding at $(xx+1)00, BRK+2 = $(xx+1)01; all flags set.
.export brk_probe_06, brk_handler_06, brk_passed_06
    TEST_CASE 6
    SETUP_BRK $FF, 1, 1, 1, 1, $FF, brk_handler_06
    jmp brk_probe_06
    .res (($FF-*)&$FF), $EA
brk_probe_06:
    .assert <brk_probe_06 = $FF, lderror, "BRK must be at $xxFF"
    brk
    .byte $EA
    jmp fail
brk_handler_06:
    CAPTURE_STATE
    CHECK_BRK $FF, brk_probe_06+2, $FD, $FD, $FF
brk_passed_06:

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
