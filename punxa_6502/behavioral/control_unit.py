# -*- coding: utf-8 -*-
"""
Behavioral control unit for the multicycle 6502.

It drives the same DataPathStructural, through the same status/control
dictionaries, as ControlUnit6502Algorithmic. The difference is the description
style: instead of a generator advanced by clock(), the sequencing is an explicit
finite state machine (self.state) evaluated in clock(), which py4hw can
transpile to Verilog.

The algorithmic CU is the reference: every state issues the control word of one
clock() call of the generator, so both CUs are cycle equivalent.

Control word convention: every state issues its complete control word, all
signals default to 0, except sel_memory, which keeps its previous value unless
a state sets it (as in the algorithmic CU, where e.g. pushP() leaves the stack
address selected until the next memory access). alu_op also keeps its value in
S_RETIRE, S_FETCH0..3, CLD/SED/CLI/SEI/CLV and clearC(), because JMP (ind),
BRK and RTI end with alu_op = INC and those cycles do not set it in the
algorithmic CU.

Implemented instructions:
    NOP, CLC, SEC, CLD, SED, CLI, SEI, CLV, INX, INY, DEX, DEY,
    TAX, TAY, TXA, TYA, TXS, TSX, PHA, PHP, PLA, PLP, JSR, RTS,
    BRK, RTI,
    LDA/LDX/LDY and CMP/CPX/CPY     #imm, zp, abs
    STA/STX/STY                     zp, abs
    ADC/SBC/AND/ORA/EOR             #imm, zp, zp,X, abs
    BIT                             zp, abs
    INC/DEC                         zp, zp,X, abs
    LDA/LDY/STA/STY/CMP zp,X, LDX/STX zp,Y, JMP abs, JMP (ind),
    LDA/STA/ADC/SBC/AND/ORA/EOR/CMP abs,X, abs,Y
    LDY/INC/DEC                     abs,X
    LDX                             abs,Y
    LDA/STA/ADC/SBC/AND/ORA/EOR/CMP (zp,X), (zp),Y
    ASL/LSR/ROR                     A, zp, zp,X
    ROL                             A, zp, zp,X, abs, abs,X
    BEQ, BNE, BCC, BCS, BMI, BPL, BVC, BVS

States (one state = one clock() call of the algorithmic CU):

    S_RESET, S_FETCH0..3        resetCycle(), fetchIR()
    S_DECODE                    q_IR valid; first cycle of every instruction
    S_RETIRE                    'retired += 1; yield' in run()
    S_HALT                      unknown / not yet implemented opcode
    S_PC_INC, S_PC_CHK, S_PC_HI incPC(); continues at ret_state
    S_OPR0..3                   fetch byte at PC -> A/X/Y/MBR  (fetchA/X/Y/MBR)
    S_ADL0..3, S_ADH0..3        fetch byte at PC -> MAR_lo / MAR_hi
    S_ZPR0..3                   fetch byte at 00:MAR_lo -> A/X/Y/MBR  (fetchZP_*)
    S_NZ0..1                    saveFlagsA/X/Y()
    S_ALU0..1, S_BIT2           aluCMP/ADD/SUB/AND/OR/XOR_MBR(), aluBIT_MBR()
    S_IDX0..8                   addX_to_MAR(), addY_to_MAR()
    S_PTR0..1                   incMAR_lo()
    S_PTR2..5                   fetchZP_MAR_hi(); JMP (ind), BRK: fetchMAR_PC_hi()
    S_PTR6..7                   transferMBR_to_MAR_lo()
    S_RMW0..1                   incMBR(), decMBR()
    S_ST0..1                    storeA/X/Y/MBR(), storeA/X/Y/MBR_ZP()
    S_LDM0..3                   fetchMAR_X/Y/MBR/PC_lo(); fetchMAR_A() skips S_LDM2
    S_JMP0..2                   transferMAR_to_PC()
    S_FLAG1                     2nd cycle of CLC/SEC/CLD/SED/CLI/SEI/CLV
    S_INXY1                     2nd cycle of incX()/incY()/decX()/decY()
    S_TR0..1                    register transfers (transferX_to_S() ...)
    S_PSHH, S_PSHL, S_PSHP      pushPC_hi(), pushPC_lo(), pushP() 1st cycle
    S_PSH1, S_DSP0..1           pushA/P/PC_hi/PC_lo() 2nd cycle, decSP()
    S_ISP0                      incSP() 1st cycle, 2nd pop of RTS, 2nd and 3rd of RTI
    S_ISP1, S_POP0..3           incSP() 2nd cycle, popA/MBR/PC_lo/PC_hi()
    S_RFL0..1                   restoreFlags()
    S_INT0..1                   setI()  (BRK)
    S_VEC0..3                   loadVector_to_MAR()  (BRK)
    S_CLRC0..1                  clearC()  (LSR)
    S_SH0..1                    aluASL_A(), aluROL_A(), aluROR_A()
    S_SAVEA0..1                 transferA_to_MAR_lo/MAR_hi/MBR()  (save A)
    S_RESTA0..1                 transferMAR_lo/MAR_hi/MBR_to_A()  (restore A)
    S_BR_TEST ... S_BR_HI       branch condition and addMBR_to_PC()

    NOP          DECODE(PC+1) PC_CHK [PC_HI] RETIRE
    flags        DECODE(flag) FLAG1 incPC RETIRE
    INX..DEY     DECODE(inc/dec) INXY1 incPC RETIRE
    ASL,ROL,ROR A  DECODE(shift) SH1 incPC RETIRE
    LSR A        DECODE(C=0) CLRC1 SH0 SH1 incPC RETIRE
    TXS,TSX,TXA  DECODE(PC+1) .. TR0 TR1 RETIRE
    TAX,TAY,TYA  DECODE(PC+1) .. TR0 TR1 NZ0 NZ1 RETIRE
    PHA, PHP     DECODE(push) PSH1 DSP0 DSP1 incPC RETIRE
    PLA          DECODE(SP+1) ISP1 POP0..3 NZ0 NZ1 incPC RETIRE
    PLP          DECODE(SP+1) ISP1 POP0..3 RFL0 RFL1 incPC RETIRE
    RTS          DECODE(SP+1) ISP1 POP0..3 ISP0 ISP1 POP0..3 incPC RETIRE
    RTI          DECODE(SP+1) ISP1 POP0..3 (P) RFL0 RFL1 ISP0 ISP1 POP0..3 (PC_lo)
                     ISP0 ISP1 POP0..3 (PC_hi) RETIRE
    BRK          DECODE(PC+1) .. incPC PSHH PSH1 DSP0 DSP1 PSHL PSH1 DSP0 DSP1
                     PSHP PSH1 DSP0 DSP1 INT0 INT1 VEC0..3 LDM0..3 (PC_lo)
                     PTR0..5 (PC_hi) RETIRE
    #imm         DECODE(PC+1) .. OPR0..3 (NZ0 NZ1 | ALU0 ALU1) incPC RETIRE
    CPX/CPY #imm DECODE(PC+1) .. SAVEA0 SAVEA1 TR0 TR1 OPR0..3 ALU0 ALU1
                     RESTA0 RESTA1 incPC RETIRE
    zp           DECODE(PC+1) .. ADL0..3 <access>
    zp,X  zp,Y   DECODE(PC+1) .. ADL0..3 IDX0..8 <access>
    abs          DECODE(PC+1) .. ADL0..3 incPC ADH0..3 <access>
    abs,X  abs,Y DECODE(PC+1) .. ADL0..3 incPC ADH0..3 IDX0..8 <access>
    (zp,X)       DECODE(PC+1) .. ADL0..3 IDX0..8 ZPR0..3 PTR0..7 <access>
    (zp),Y       DECODE(PC+1) .. ADL0..3 ZPR0..3 PTR0..7 IDX0..8 <access>
                     (ZPR0..3: pointer low byte -> MBR)
    <access>     (read = ZPR0..3 in zero page, LDM0..3 otherwise;
                  LDA and ROL from MAR: LDM0 LDM1 LDM3)
        store    ST0 ST1 incPC RETIRE
        load     read NZ0 NZ1 incPC RETIRE
        ALU op   read ALU0 ALU1 [BIT2] incPC RETIRE
        CPX,CPY  read SAVEA0 SAVEA1 TR0 TR1 ALU0 ALU1 RESTA0 RESTA1 incPC RETIRE
                     (zp: A is saved in MAR_hi, otherwise in MAR_lo)
        INC,DEC  read RMW0 RMW1 ST0 ST1 incPC RETIRE
                     (INC abs: the last incPC is done before the read)
        shifts   SAVEA0 SAVEA1 read [CLRC0 CLRC1] SH0 SH1 ST0 ST1
                     RESTA0 RESTA1 incPC RETIRE
                     (A is saved in MAR_hi in zero page, in MBR for ROL abs;
                     the operand is read into A; CLRC only in LSR)
        JMP abs  JMP0..2 RETIRE
        JMP ind  LDM0..3 (PC_lo) PTR0..5 (PC_hi) RETIRE
        JSR      PSHH PSH1 DSP0 DSP1 PSHL PSH1 DSP0 DSP1 JMP0..2 RETIRE
    Bcc          DECODE(PC+1) .. OPR0..3 incPC BR_TEST
                     not taken: BR_TEST is the retire cycle
                     taken: BR_TEST SAVEA1 BR_PCA0 .. RESTA0 RESTA1 RETIRE

Deviations from ControlUnit6502Algorithmic:
  * an unknown opcode raises an exception in the algorithmic CU; here the FSM
    goes to S_HALT (an exception cannot be synthesized)
  * fetchMAR_A() leaves mem_read = 1 until the next fetchIR(); here mem_read
    returns to 0 in S_LDM3, as in fetchMAR_X/Y/MBR(). Same number of cycles.
    In ROL abs and abs,X this is needed for the result to be written: the
    memory ignores a write while mem_read = 1.
  * no instruction trace printing (it reads internal datapath wires through
    self.parent, which cannot be transpiled)

Rules imposed by the py4hw transpiler (verified on py4hw 8d411a7):
  * all the logic is inside clock(): no helper-method calls, no while/for
  * wires are accessed only as self.<port>.get() / self.<port>.prepare(v),
    and the attribute name is equal to the port name
  * constants are module-level ints copied in __init__ as self.NAME = NAME
    (class attributes or bare module names become uninitialized integers)
  * match/case only with value patterns (no '|' patterns)
  * no run() and no propagate() methods in this class
  * each output is prepared exactly once per cycle: the control word is
    computed in local v_* variables and prepared at the end
"""
import py4hw
from punxa_6502.alu import ALU

# ---- FSM state encoding ----------------------------------------------------
S_RESET      = 0
S_FETCH0     = 1
S_FETCH1     = 2
S_FETCH2     = 3
S_FETCH3     = 4
S_DECODE     = 5
S_RETIRE     = 6
S_HALT       = 7
S_PC_INC     = 8      # incPC(): PC_lo + 1
S_PC_CHK     = 9      # incPC(): carry? -> PC_hi + 1, else done
S_PC_HI      = 10     # incPC(): last cycle after PC_hi + 1
S_FLAG1      = 11     # 2nd cycle of the flag instructions
S_OPR0       = 12     # fetch byte at PC -> A/X/Y/MBR
S_OPR1       = 13
S_OPR2       = 14
S_OPR3       = 15
S_NZ0        = 16     # saveFlags: N, Z from A/X/Y
S_NZ1        = 17
S_ADL0       = 18     # fetch byte at PC -> MAR_lo
S_ADL1       = 19
S_ADL2       = 20
S_ADL3       = 21
S_ADH0       = 22     # fetch byte at PC -> MAR_hi
S_ADH1       = 23
S_ADH2       = 24
S_ADH3       = 25
S_ST0        = 26     # store A/X/Y at MAR
S_ST1        = 27
S_LDM0       = 28     # load A from MAR
S_LDM1       = 29
S_LDM2       = 30
S_LDM3       = 31
S_JMP0       = 32     # PC = MAR
S_JMP1       = 33
S_JMP2       = 34
S_ALU0       = 35     # CMP / ADC with MBR
S_ALU1       = 36
S_INXY1      = 37     # 2nd cycle of INX/INY
S_TR0        = 38     # TXS / TSX
S_TR1        = 39
S_PSH1       = 40     # 2nd cycle of pushP()
S_DSP0       = 41     # decSP()
S_DSP1       = 42
S_BR_TEST    = 43     # branch condition; retire cycle when not taken
S_SAVEA1     = 44     # transferA_to_MAR_lo() 2nd cycle (save A)
S_BR_PCA0    = 45     # addMBR_to_PC(): PC_lo -> A
S_BR_PCA1    = 46
S_BR_SIGN    = 47     # addMBR_to_PC(): ALU = MBR to test the sign
S_BR_ADD     = 48     # addMBR_to_PC(): PC_lo = A + MBR
S_BR_NEG     = 49     # negative offset: no carry -> PC_hi - 1
S_BR_POS     = 50     # positive offset: carry -> PC_hi + 1
S_BR_HI      = 51     # last cycle after the PC_hi adjust
S_RESTA0     = 52     # transferMAR_lo_to_A() (restore A)
S_RESTA1     = 53
S_SAVEA0     = 54     # transferA_to_MAR_lo() 1st cycle (save A)
S_ISP1       = 55     # incSP() 2nd cycle
S_POP0       = 56     # popA(): A = mem[01:SP]
S_POP1       = 57
S_POP2       = 58
S_POP3       = 59
S_ZPR0       = 60     # fetch byte at 00:MAR_lo -> A/X/Y/MBR
S_ZPR1       = 61
S_ZPR2       = 62
S_ZPR3       = 63
S_BIT2       = 64     # BIT: last cycle of aluBIT_MBR()
S_RMW0       = 65     # INC/DEC memory: MBR +/- 1
S_RMW1       = 66
S_IDX0       = 67     # addX/Y_to_MAR(): A -> MBR (save A)
S_IDX1       = 68
S_IDX2       = 69     # MAR_lo -> A
S_IDX3       = 70
S_IDX4       = 71     # MAR_lo = A + X/Y
S_IDX5       = 72     # carry? -> MAR_hi + 1
S_IDX6       = 73     # last cycle after MAR_hi + 1
S_IDX7       = 74     # MBR -> A (restore A)
S_IDX8       = 75
S_PTR0       = 76     # indirect pointer: MAR_lo + 1
S_PTR1       = 77
S_PTR2       = 78     # pointer high byte at 00:MAR_lo -> MAR_hi
S_PTR3       = 79
S_PTR4       = 80
S_PTR5       = 81
S_PTR6       = 82     # MBR (pointer low byte) -> MAR_lo
S_PTR7       = 83
S_PSHH       = 84     # JSR: push PC_hi
S_PSHL       = 85     # JSR: push PC_lo
S_ISP0       = 86     # RTS: SP + 1 before the second pop
S_RFL0       = 87     # PLP: flags = MBR
S_RFL1       = 88
S_CLRC0      = 89     # LSR: C = 0
S_CLRC1      = 90
S_SH0        = 91     # shift / rotate A
S_SH1        = 92
S_PSHP       = 93     # BRK: push P
S_INT0       = 94     # BRK: I = 1
S_INT1       = 95
S_VEC0       = 96     # BRK: MAR = $FFFF
S_VEC1       = 97
S_VEC2       = 98     # BRK: MAR_lo - 1, MAR = $FFFE
S_VEC3       = 99

# ---- datapath encodings (same values as ControlUnit6502Algorithmic) -------
DATA_ALU = 0     # sel_databus
DATA_MEM = 1
MEM_PC   = 0     # sel_memory
MEM_MAR  = 1
MEM_ZP   = 2
MEM_SP   = 3

ALU_OP_BYPASS       = ALU.OP_BYPASS
ALU_OP_ADD          = ALU.OP_ADD
ALU_OP_ADD_NO_CARRY = ALU.OP_ADD_NO_CARRY
ALU_OP_SUB          = ALU.OP_SUB
ALU_OP_INC          = ALU.OP_INC
ALU_OP_DEC          = ALU.OP_DEC
ALU_OP_OR           = ALU.OP_OR
ALU_OP_AND          = ALU.OP_AND
ALU_OP_XOR          = ALU.OP_XOR
ALU_OP_CMP          = ALU.OP_CMP
ALU_OP_ROR          = ALU.OP_ROR

# ---- opcodes ---------------------------------------------------------------
OPCODE_NOP     = 0xEA
OPCODE_CLC     = 0x18
OPCODE_SEC     = 0x38
OPCODE_CLD     = 0xD8
OPCODE_SED     = 0xF8
OPCODE_CLI     = 0x58
OPCODE_SEI     = 0x78
OPCODE_INX     = 0xE8
OPCODE_INY     = 0xC8
OPCODE_TXS     = 0x9A
OPCODE_TSX     = 0xBA
OPCODE_TAX     = 0xAA
OPCODE_TAY     = 0xA8
OPCODE_TXA     = 0x8A
OPCODE_TYA     = 0x98
OPCODE_PHA     = 0x48
OPCODE_PHP     = 0x08
OPCODE_PLA     = 0x68
OPCODE_CPX_IMM = 0xE0
OPCODE_CPY_IMM = 0xC0
OPCODE_STA_ZP  = 0x85
OPCODE_STX_ZP  = 0x86
OPCODE_STY_ZP  = 0x84
OPCODE_LDA_IMM = 0xA9
OPCODE_LDX_IMM = 0xA2
OPCODE_LDY_IMM = 0xA0
OPCODE_CMP_IMM = 0xC9
OPCODE_ADC_IMM = 0x69
OPCODE_LDA_ABS = 0xAD
OPCODE_STA_ABS = 0x8D
OPCODE_STX_ABS = 0x8E
OPCODE_STY_ABS = 0x8C
OPCODE_JMP_ABS = 0x4C
OPCODE_BEQ_REL = 0xF0
OPCODE_BNE_REL = 0xD0
OPCODE_BCC_REL = 0x90
OPCODE_BCS_REL = 0xB0
OPCODE_BMI_REL = 0x30
OPCODE_BPL_REL = 0x10
OPCODE_BVC_REL = 0x50
OPCODE_BVS_REL = 0x70
OPCODE_CLV     = 0xB8
OPCODE_DEX     = 0xCA
OPCODE_DEY     = 0x88
OPCODE_AND_IMM = 0x29
OPCODE_ORA_IMM = 0x09
OPCODE_EOR_IMM = 0x49
OPCODE_LDA_ZP  = 0xA5
OPCODE_LDX_ZP  = 0xA6
OPCODE_LDY_ZP  = 0xA4
OPCODE_CMP_ZP  = 0xC5
OPCODE_CPX_ZP  = 0xE4
OPCODE_CPY_ZP  = 0xC4
OPCODE_SBC_IMM = 0xE9
OPCODE_ADC_ZP  = 0x65
OPCODE_SBC_ZP  = 0xE5
OPCODE_AND_ZP  = 0x25
OPCODE_ORA_ZP  = 0x05
OPCODE_EOR_ZP  = 0x45
OPCODE_BIT_ZP  = 0x24
OPCODE_INC_ZP  = 0xE6
OPCODE_DEC_ZP  = 0xC6
OPCODE_LDA_ZPX = 0xB5
OPCODE_LDY_ZPX = 0xB4
OPCODE_STA_ZPX = 0x95
OPCODE_STY_ZPX = 0x94
OPCODE_ADC_ZPX = 0x75
OPCODE_SBC_ZPX = 0xF5
OPCODE_AND_ZPX = 0x35
OPCODE_ORA_ZPX = 0x15
OPCODE_EOR_ZPX = 0x55
OPCODE_CMP_ZPX = 0xD5
OPCODE_INC_ZPX = 0xF6
OPCODE_DEC_ZPX = 0xD6
OPCODE_LDX_ZPY = 0xB6
OPCODE_STX_ZPY = 0x96
OPCODE_LDX_ABS = 0xAE
OPCODE_LDY_ABS = 0xAC
OPCODE_ADC_ABS = 0x6D
OPCODE_SBC_ABS = 0xED
OPCODE_AND_ABS = 0x2D
OPCODE_ORA_ABS = 0x0D
OPCODE_EOR_ABS = 0x4D
OPCODE_CMP_ABS = 0xCD
OPCODE_CPX_ABS = 0xEC
OPCODE_CPY_ABS = 0xCC
OPCODE_BIT_ABS = 0x2C
OPCODE_INC_ABS = 0xEE
OPCODE_DEC_ABS = 0xCE
OPCODE_LDA_ABSX = 0xBD
OPCODE_LDY_ABSX = 0xBC
OPCODE_STA_ABSX = 0x9D
OPCODE_ADC_ABSX = 0x7D
OPCODE_SBC_ABSX = 0xFD
OPCODE_AND_ABSX = 0x3D
OPCODE_ORA_ABSX = 0x1D
OPCODE_EOR_ABSX = 0x5D
OPCODE_CMP_ABSX = 0xDD
OPCODE_INC_ABSX = 0xFE
OPCODE_DEC_ABSX = 0xDE
OPCODE_LDA_ABSY = 0xB9
OPCODE_LDX_ABSY = 0xBE
OPCODE_STA_ABSY = 0x99
OPCODE_ADC_ABSY = 0x79
OPCODE_SBC_ABSY = 0xF9
OPCODE_AND_ABSY = 0x39
OPCODE_ORA_ABSY = 0x19
OPCODE_EOR_ABSY = 0x59
OPCODE_CMP_ABSY = 0xD9
OPCODE_LDA_INDX = 0xA1
OPCODE_STA_INDX = 0x81
OPCODE_ADC_INDX = 0x61
OPCODE_SBC_INDX = 0xE1
OPCODE_AND_INDX = 0x21
OPCODE_ORA_INDX = 0x01
OPCODE_EOR_INDX = 0x41
OPCODE_CMP_INDX = 0xC1
OPCODE_LDA_INDY = 0xB1
OPCODE_STA_INDY = 0x91
OPCODE_ADC_INDY = 0x71
OPCODE_SBC_INDY = 0xF1
OPCODE_AND_INDY = 0x31
OPCODE_ORA_INDY = 0x11
OPCODE_EOR_INDY = 0x51
OPCODE_CMP_INDY = 0xD1
OPCODE_JMP_IND = 0x6C
OPCODE_JSR_ABS = 0x20
OPCODE_RTS     = 0x60
OPCODE_PLP     = 0x28
OPCODE_ASL_ACC = 0x0A
OPCODE_ASL_ZP  = 0x06
OPCODE_ASL_ZPX = 0x16
OPCODE_LSR_ACC = 0x4A
OPCODE_LSR_ZP  = 0x46
OPCODE_LSR_ZPX = 0x56
OPCODE_ROL_ACC = 0x2A
OPCODE_ROL_ZP  = 0x26
OPCODE_ROL_ZPX = 0x36
OPCODE_ROL_ABS = 0x2E
OPCODE_ROL_ABSX = 0x3E
OPCODE_ROR_ACC = 0x6A
OPCODE_ROR_ZP  = 0x66
OPCODE_ROR_ZPX = 0x76
OPCODE_BRK     = 0x00
OPCODE_RTI     = 0x40

# Control outputs driven every cycle (keys of the control dictionary filled by
# DataPathStructural plus mem_read/mem_write). Not used by the FSM itself.
CONTROL_SIGNALS = (
    'mem_read', 'mem_write', 'sel_memory', 'sel_databus', 'alu_op',
    'alu_sel_PC_lo', 'alu_sel_PC_hi', 'alu_sel_MAR_lo', 'alu_sel_MAR_hi',
    'alu_sel_A', 'alu_sel_X', 'alu_sel_Y', 'alu_sel_SP', 'alu_sel_MBR', 'alu_sel_P',
    'e_A', 'e_X', 'e_Y', 'e_SP', 'e_PC_lo', 'e_PC_hi', 'e_MAR_lo', 'e_MAR_hi',
    'e_IR', 'e_MBR', 'e_N', 'e_V', 'e_B', 'e_D', 'e_I', 'e_Z', 'e_C',
    'sel_C', 'sel_V', 'sel_flags', 'd_B', 'd_C', 'd_D', 'd_I', 'd_V',
)


class ControlUnit6502Behavioral(py4hw.Logic):

    def __init__(self, parent, name: str, reset, status, control):
        super().__init__(parent, name)

        self.reset = self.addIn('reset', reset)

        # one attribute per port, attribute name == port name
        for key in status.keys():
            setattr(self, key, self.addIn(key, status[key]))
        for key in control.keys():
            setattr(self, key, self.addOut(key, control[key]))

        # constants (become literals in the generated Verilog)
        self.S_RESET = S_RESET
        self.S_FETCH0 = S_FETCH0
        self.S_FETCH1 = S_FETCH1
        self.S_FETCH2 = S_FETCH2
        self.S_FETCH3 = S_FETCH3
        self.S_DECODE = S_DECODE
        self.S_RETIRE = S_RETIRE
        self.S_HALT = S_HALT
        self.S_PC_INC = S_PC_INC
        self.S_PC_CHK = S_PC_CHK
        self.S_PC_HI = S_PC_HI
        self.S_FLAG1 = S_FLAG1
        self.S_OPR0 = S_OPR0
        self.S_OPR1 = S_OPR1
        self.S_OPR2 = S_OPR2
        self.S_OPR3 = S_OPR3
        self.S_NZ0 = S_NZ0
        self.S_NZ1 = S_NZ1
        self.S_ADL0 = S_ADL0
        self.S_ADL1 = S_ADL1
        self.S_ADL2 = S_ADL2
        self.S_ADL3 = S_ADL3
        self.S_ADH0 = S_ADH0
        self.S_ADH1 = S_ADH1
        self.S_ADH2 = S_ADH2
        self.S_ADH3 = S_ADH3
        self.S_ST0 = S_ST0
        self.S_ST1 = S_ST1
        self.S_LDM0 = S_LDM0
        self.S_LDM1 = S_LDM1
        self.S_LDM2 = S_LDM2
        self.S_LDM3 = S_LDM3
        self.S_JMP0 = S_JMP0
        self.S_JMP1 = S_JMP1
        self.S_JMP2 = S_JMP2
        self.S_ALU0 = S_ALU0
        self.S_ALU1 = S_ALU1
        self.S_INXY1 = S_INXY1
        self.S_TR0 = S_TR0
        self.S_TR1 = S_TR1
        self.S_PSH1 = S_PSH1
        self.S_DSP0 = S_DSP0
        self.S_DSP1 = S_DSP1
        self.S_BR_TEST = S_BR_TEST
        self.S_SAVEA1 = S_SAVEA1
        self.S_BR_PCA0 = S_BR_PCA0
        self.S_BR_PCA1 = S_BR_PCA1
        self.S_BR_SIGN = S_BR_SIGN
        self.S_BR_ADD = S_BR_ADD
        self.S_BR_NEG = S_BR_NEG
        self.S_BR_POS = S_BR_POS
        self.S_BR_HI = S_BR_HI
        self.S_RESTA0 = S_RESTA0
        self.S_RESTA1 = S_RESTA1
        self.S_SAVEA0 = S_SAVEA0
        self.S_ISP1 = S_ISP1
        self.S_POP0 = S_POP0
        self.S_POP1 = S_POP1
        self.S_POP2 = S_POP2
        self.S_POP3 = S_POP3
        self.S_ZPR0 = S_ZPR0
        self.S_ZPR1 = S_ZPR1
        self.S_ZPR2 = S_ZPR2
        self.S_ZPR3 = S_ZPR3
        self.S_BIT2 = S_BIT2
        self.S_RMW0 = S_RMW0
        self.S_RMW1 = S_RMW1
        self.S_IDX0 = S_IDX0
        self.S_IDX1 = S_IDX1
        self.S_IDX2 = S_IDX2
        self.S_IDX3 = S_IDX3
        self.S_IDX4 = S_IDX4
        self.S_IDX5 = S_IDX5
        self.S_IDX6 = S_IDX6
        self.S_IDX7 = S_IDX7
        self.S_IDX8 = S_IDX8
        self.S_PTR0 = S_PTR0
        self.S_PTR1 = S_PTR1
        self.S_PTR2 = S_PTR2
        self.S_PTR3 = S_PTR3
        self.S_PTR4 = S_PTR4
        self.S_PTR5 = S_PTR5
        self.S_PTR6 = S_PTR6
        self.S_PTR7 = S_PTR7
        self.S_PSHH = S_PSHH
        self.S_PSHL = S_PSHL
        self.S_ISP0 = S_ISP0
        self.S_RFL0 = S_RFL0
        self.S_RFL1 = S_RFL1
        self.S_CLRC0 = S_CLRC0
        self.S_CLRC1 = S_CLRC1
        self.S_SH0 = S_SH0
        self.S_SH1 = S_SH1
        self.S_PSHP = S_PSHP
        self.S_INT0 = S_INT0
        self.S_INT1 = S_INT1
        self.S_VEC0 = S_VEC0
        self.S_VEC1 = S_VEC1
        self.S_VEC2 = S_VEC2
        self.S_VEC3 = S_VEC3

        self.DATA_ALU = DATA_ALU
        self.DATA_MEM = DATA_MEM
        self.MEM_PC = MEM_PC
        self.MEM_MAR = MEM_MAR
        self.MEM_ZP = MEM_ZP
        self.MEM_SP = MEM_SP
        self.ALU_OP_BYPASS = ALU_OP_BYPASS
        self.ALU_OP_ADD = ALU_OP_ADD
        self.ALU_OP_ADD_NO_CARRY = ALU_OP_ADD_NO_CARRY
        self.ALU_OP_SUB = ALU_OP_SUB
        self.ALU_OP_INC = ALU_OP_INC
        self.ALU_OP_DEC = ALU_OP_DEC
        self.ALU_OP_OR = ALU_OP_OR
        self.ALU_OP_AND = ALU_OP_AND
        self.ALU_OP_XOR = ALU_OP_XOR
        self.ALU_OP_CMP = ALU_OP_CMP
        self.ALU_OP_ROR = ALU_OP_ROR

        self.OPCODE_NOP = OPCODE_NOP
        self.OPCODE_CLC = OPCODE_CLC
        self.OPCODE_SEC = OPCODE_SEC
        self.OPCODE_CLD = OPCODE_CLD
        self.OPCODE_SED = OPCODE_SED
        self.OPCODE_CLI = OPCODE_CLI
        self.OPCODE_SEI = OPCODE_SEI
        self.OPCODE_INX = OPCODE_INX
        self.OPCODE_INY = OPCODE_INY
        self.OPCODE_TXS = OPCODE_TXS
        self.OPCODE_TSX = OPCODE_TSX
        self.OPCODE_TAX = OPCODE_TAX
        self.OPCODE_TAY = OPCODE_TAY
        self.OPCODE_TXA = OPCODE_TXA
        self.OPCODE_TYA = OPCODE_TYA
        self.OPCODE_PHA = OPCODE_PHA
        self.OPCODE_PHP = OPCODE_PHP
        self.OPCODE_PLA = OPCODE_PLA
        self.OPCODE_CPX_IMM = OPCODE_CPX_IMM
        self.OPCODE_CPY_IMM = OPCODE_CPY_IMM
        self.OPCODE_STA_ZP = OPCODE_STA_ZP
        self.OPCODE_STX_ZP = OPCODE_STX_ZP
        self.OPCODE_STY_ZP = OPCODE_STY_ZP
        self.OPCODE_LDA_IMM = OPCODE_LDA_IMM
        self.OPCODE_LDX_IMM = OPCODE_LDX_IMM
        self.OPCODE_LDY_IMM = OPCODE_LDY_IMM
        self.OPCODE_CMP_IMM = OPCODE_CMP_IMM
        self.OPCODE_ADC_IMM = OPCODE_ADC_IMM
        self.OPCODE_LDA_ABS = OPCODE_LDA_ABS
        self.OPCODE_STA_ABS = OPCODE_STA_ABS
        self.OPCODE_STX_ABS = OPCODE_STX_ABS
        self.OPCODE_STY_ABS = OPCODE_STY_ABS
        self.OPCODE_JMP_ABS = OPCODE_JMP_ABS
        self.OPCODE_BEQ_REL = OPCODE_BEQ_REL
        self.OPCODE_BNE_REL = OPCODE_BNE_REL
        self.OPCODE_BCC_REL = OPCODE_BCC_REL
        self.OPCODE_BCS_REL = OPCODE_BCS_REL
        self.OPCODE_BMI_REL = OPCODE_BMI_REL
        self.OPCODE_BPL_REL = OPCODE_BPL_REL
        self.OPCODE_BVC_REL = OPCODE_BVC_REL
        self.OPCODE_BVS_REL = OPCODE_BVS_REL
        self.OPCODE_CLV = OPCODE_CLV
        self.OPCODE_DEX = OPCODE_DEX
        self.OPCODE_DEY = OPCODE_DEY
        self.OPCODE_AND_IMM = OPCODE_AND_IMM
        self.OPCODE_ORA_IMM = OPCODE_ORA_IMM
        self.OPCODE_EOR_IMM = OPCODE_EOR_IMM
        self.OPCODE_LDA_ZP = OPCODE_LDA_ZP
        self.OPCODE_LDX_ZP = OPCODE_LDX_ZP
        self.OPCODE_LDY_ZP = OPCODE_LDY_ZP
        self.OPCODE_CMP_ZP = OPCODE_CMP_ZP
        self.OPCODE_CPX_ZP = OPCODE_CPX_ZP
        self.OPCODE_CPY_ZP = OPCODE_CPY_ZP
        self.OPCODE_SBC_IMM = OPCODE_SBC_IMM
        self.OPCODE_ADC_ZP = OPCODE_ADC_ZP
        self.OPCODE_SBC_ZP = OPCODE_SBC_ZP
        self.OPCODE_AND_ZP = OPCODE_AND_ZP
        self.OPCODE_ORA_ZP = OPCODE_ORA_ZP
        self.OPCODE_EOR_ZP = OPCODE_EOR_ZP
        self.OPCODE_BIT_ZP = OPCODE_BIT_ZP
        self.OPCODE_INC_ZP = OPCODE_INC_ZP
        self.OPCODE_DEC_ZP = OPCODE_DEC_ZP
        self.OPCODE_LDA_ZPX = OPCODE_LDA_ZPX
        self.OPCODE_LDY_ZPX = OPCODE_LDY_ZPX
        self.OPCODE_STA_ZPX = OPCODE_STA_ZPX
        self.OPCODE_STY_ZPX = OPCODE_STY_ZPX
        self.OPCODE_ADC_ZPX = OPCODE_ADC_ZPX
        self.OPCODE_SBC_ZPX = OPCODE_SBC_ZPX
        self.OPCODE_AND_ZPX = OPCODE_AND_ZPX
        self.OPCODE_ORA_ZPX = OPCODE_ORA_ZPX
        self.OPCODE_EOR_ZPX = OPCODE_EOR_ZPX
        self.OPCODE_CMP_ZPX = OPCODE_CMP_ZPX
        self.OPCODE_INC_ZPX = OPCODE_INC_ZPX
        self.OPCODE_DEC_ZPX = OPCODE_DEC_ZPX
        self.OPCODE_LDX_ZPY = OPCODE_LDX_ZPY
        self.OPCODE_STX_ZPY = OPCODE_STX_ZPY
        self.OPCODE_LDX_ABS = OPCODE_LDX_ABS
        self.OPCODE_LDY_ABS = OPCODE_LDY_ABS
        self.OPCODE_ADC_ABS = OPCODE_ADC_ABS
        self.OPCODE_SBC_ABS = OPCODE_SBC_ABS
        self.OPCODE_AND_ABS = OPCODE_AND_ABS
        self.OPCODE_ORA_ABS = OPCODE_ORA_ABS
        self.OPCODE_EOR_ABS = OPCODE_EOR_ABS
        self.OPCODE_CMP_ABS = OPCODE_CMP_ABS
        self.OPCODE_CPX_ABS = OPCODE_CPX_ABS
        self.OPCODE_CPY_ABS = OPCODE_CPY_ABS
        self.OPCODE_BIT_ABS = OPCODE_BIT_ABS
        self.OPCODE_INC_ABS = OPCODE_INC_ABS
        self.OPCODE_DEC_ABS = OPCODE_DEC_ABS
        self.OPCODE_LDA_ABSX = OPCODE_LDA_ABSX
        self.OPCODE_LDY_ABSX = OPCODE_LDY_ABSX
        self.OPCODE_STA_ABSX = OPCODE_STA_ABSX
        self.OPCODE_ADC_ABSX = OPCODE_ADC_ABSX
        self.OPCODE_SBC_ABSX = OPCODE_SBC_ABSX
        self.OPCODE_AND_ABSX = OPCODE_AND_ABSX
        self.OPCODE_ORA_ABSX = OPCODE_ORA_ABSX
        self.OPCODE_EOR_ABSX = OPCODE_EOR_ABSX
        self.OPCODE_CMP_ABSX = OPCODE_CMP_ABSX
        self.OPCODE_INC_ABSX = OPCODE_INC_ABSX
        self.OPCODE_DEC_ABSX = OPCODE_DEC_ABSX
        self.OPCODE_LDA_ABSY = OPCODE_LDA_ABSY
        self.OPCODE_LDX_ABSY = OPCODE_LDX_ABSY
        self.OPCODE_STA_ABSY = OPCODE_STA_ABSY
        self.OPCODE_ADC_ABSY = OPCODE_ADC_ABSY
        self.OPCODE_SBC_ABSY = OPCODE_SBC_ABSY
        self.OPCODE_AND_ABSY = OPCODE_AND_ABSY
        self.OPCODE_ORA_ABSY = OPCODE_ORA_ABSY
        self.OPCODE_EOR_ABSY = OPCODE_EOR_ABSY
        self.OPCODE_CMP_ABSY = OPCODE_CMP_ABSY
        self.OPCODE_LDA_INDX = OPCODE_LDA_INDX
        self.OPCODE_STA_INDX = OPCODE_STA_INDX
        self.OPCODE_ADC_INDX = OPCODE_ADC_INDX
        self.OPCODE_SBC_INDX = OPCODE_SBC_INDX
        self.OPCODE_AND_INDX = OPCODE_AND_INDX
        self.OPCODE_ORA_INDX = OPCODE_ORA_INDX
        self.OPCODE_EOR_INDX = OPCODE_EOR_INDX
        self.OPCODE_CMP_INDX = OPCODE_CMP_INDX
        self.OPCODE_LDA_INDY = OPCODE_LDA_INDY
        self.OPCODE_STA_INDY = OPCODE_STA_INDY
        self.OPCODE_ADC_INDY = OPCODE_ADC_INDY
        self.OPCODE_SBC_INDY = OPCODE_SBC_INDY
        self.OPCODE_AND_INDY = OPCODE_AND_INDY
        self.OPCODE_ORA_INDY = OPCODE_ORA_INDY
        self.OPCODE_EOR_INDY = OPCODE_EOR_INDY
        self.OPCODE_CMP_INDY = OPCODE_CMP_INDY
        self.OPCODE_JMP_IND = OPCODE_JMP_IND
        self.OPCODE_JSR_ABS = OPCODE_JSR_ABS
        self.OPCODE_RTS = OPCODE_RTS
        self.OPCODE_PLP = OPCODE_PLP
        self.OPCODE_ASL_ACC = OPCODE_ASL_ACC
        self.OPCODE_ASL_ZP = OPCODE_ASL_ZP
        self.OPCODE_ASL_ZPX = OPCODE_ASL_ZPX
        self.OPCODE_LSR_ACC = OPCODE_LSR_ACC
        self.OPCODE_LSR_ZP = OPCODE_LSR_ZP
        self.OPCODE_LSR_ZPX = OPCODE_LSR_ZPX
        self.OPCODE_ROL_ACC = OPCODE_ROL_ACC
        self.OPCODE_ROL_ZP = OPCODE_ROL_ZP
        self.OPCODE_ROL_ZPX = OPCODE_ROL_ZPX
        self.OPCODE_ROL_ABS = OPCODE_ROL_ABS
        self.OPCODE_ROL_ABSX = OPCODE_ROL_ABSX
        self.OPCODE_ROR_ACC = OPCODE_ROR_ACC
        self.OPCODE_ROR_ZP = OPCODE_ROR_ZP
        self.OPCODE_ROR_ZPX = OPCODE_ROR_ZPX
        self.OPCODE_BRK = OPCODE_BRK
        self.OPCODE_RTI = OPCODE_RTI

        # FSM registers
        self.state = 0
        self.ret_state = 0      # where a shared sequence (incPC) continues

        # retired instruction counter (simulation API)
        self.retired = 0

    def getRetiredInstructions(self):
        return self.retired

    def clock(self):
        ir = self.q_IR.get()

        # ---------------- predecode: operation and addressing mode ----------
        is_lda = (ir == self.OPCODE_LDA_IMM or ir == self.OPCODE_LDA_ABS or ir == self.OPCODE_LDA_ZP
                or ir == self.OPCODE_LDA_ZPX
                or ir == self.OPCODE_LDA_ABSX or ir == self.OPCODE_LDA_ABSY
                or ir == self.OPCODE_LDA_INDX or ir == self.OPCODE_LDA_INDY)
        is_ldx = (ir == self.OPCODE_LDX_IMM or ir == self.OPCODE_LDX_ZP or ir == self.OPCODE_LDX_ZPY
                or ir == self.OPCODE_LDX_ABS or ir == self.OPCODE_LDX_ABSY)
        is_ldy = (ir == self.OPCODE_LDY_IMM or ir == self.OPCODE_LDY_ZP or ir == self.OPCODE_LDY_ZPX
                or ir == self.OPCODE_LDY_ABS or ir == self.OPCODE_LDY_ABSX)
        is_sta = (ir == self.OPCODE_STA_ZP or ir == self.OPCODE_STA_ABS or ir == self.OPCODE_STA_ZPX
                or ir == self.OPCODE_STA_ABSX or ir == self.OPCODE_STA_ABSY
                or ir == self.OPCODE_STA_INDX or ir == self.OPCODE_STA_INDY)
        is_stx = (ir == self.OPCODE_STX_ZP or ir == self.OPCODE_STX_ABS or ir == self.OPCODE_STX_ZPY)
        is_sty = (ir == self.OPCODE_STY_ZP or ir == self.OPCODE_STY_ABS or ir == self.OPCODE_STY_ZPX)
        is_adc = (ir == self.OPCODE_ADC_IMM or ir == self.OPCODE_ADC_ZP or ir == self.OPCODE_ADC_ZPX
                or ir == self.OPCODE_ADC_ABS or ir == self.OPCODE_ADC_ABSX or ir == self.OPCODE_ADC_ABSY
                or ir == self.OPCODE_ADC_INDX or ir == self.OPCODE_ADC_INDY)
        is_sbc = (ir == self.OPCODE_SBC_IMM or ir == self.OPCODE_SBC_ZP or ir == self.OPCODE_SBC_ZPX
                or ir == self.OPCODE_SBC_ABS or ir == self.OPCODE_SBC_ABSX or ir == self.OPCODE_SBC_ABSY
                or ir == self.OPCODE_SBC_INDX or ir == self.OPCODE_SBC_INDY)
        is_and = (ir == self.OPCODE_AND_IMM or ir == self.OPCODE_AND_ZP or ir == self.OPCODE_AND_ZPX
                or ir == self.OPCODE_AND_ABS or ir == self.OPCODE_AND_ABSX or ir == self.OPCODE_AND_ABSY
                or ir == self.OPCODE_AND_INDX or ir == self.OPCODE_AND_INDY)
        is_ora = (ir == self.OPCODE_ORA_IMM or ir == self.OPCODE_ORA_ZP or ir == self.OPCODE_ORA_ZPX
                or ir == self.OPCODE_ORA_ABS or ir == self.OPCODE_ORA_ABSX or ir == self.OPCODE_ORA_ABSY
                or ir == self.OPCODE_ORA_INDX or ir == self.OPCODE_ORA_INDY)
        is_eor = (ir == self.OPCODE_EOR_IMM or ir == self.OPCODE_EOR_ZP or ir == self.OPCODE_EOR_ZPX
                or ir == self.OPCODE_EOR_ABS or ir == self.OPCODE_EOR_ABSX or ir == self.OPCODE_EOR_ABSY
                or ir == self.OPCODE_EOR_INDX or ir == self.OPCODE_EOR_INDY)
        is_cmp = (ir == self.OPCODE_CMP_IMM or ir == self.OPCODE_CMP_ZP or ir == self.OPCODE_CMP_ZPX
                or ir == self.OPCODE_CMP_ABS or ir == self.OPCODE_CMP_ABSX or ir == self.OPCODE_CMP_ABSY
                or ir == self.OPCODE_CMP_INDX or ir == self.OPCODE_CMP_INDY)
        is_cpx = (ir == self.OPCODE_CPX_IMM or ir == self.OPCODE_CPX_ZP or ir == self.OPCODE_CPX_ABS)
        is_cpy = (ir == self.OPCODE_CPY_IMM or ir == self.OPCODE_CPY_ZP or ir == self.OPCODE_CPY_ABS)
        is_bit = (ir == self.OPCODE_BIT_ZP or ir == self.OPCODE_BIT_ABS)
        is_inc = (ir == self.OPCODE_INC_ZP or ir == self.OPCODE_INC_ZPX or ir == self.OPCODE_INC_ABS
                or ir == self.OPCODE_INC_ABSX)
        is_dec = (ir == self.OPCODE_DEC_ZP or ir == self.OPCODE_DEC_ZPX or ir == self.OPCODE_DEC_ABS
                or ir == self.OPCODE_DEC_ABSX)
        is_asl = (ir == self.OPCODE_ASL_ACC or ir == self.OPCODE_ASL_ZP or ir == self.OPCODE_ASL_ZPX)
        is_lsr = (ir == self.OPCODE_LSR_ACC or ir == self.OPCODE_LSR_ZP or ir == self.OPCODE_LSR_ZPX)
        is_rol = (ir == self.OPCODE_ROL_ACC or ir == self.OPCODE_ROL_ZP or ir == self.OPCODE_ROL_ZPX
                or ir == self.OPCODE_ROL_ABS or ir == self.OPCODE_ROL_ABSX)
        is_ror = (ir == self.OPCODE_ROR_ACC or ir == self.OPCODE_ROR_ZP or ir == self.OPCODE_ROR_ZPX)
        is_branch = (ir == self.OPCODE_BEQ_REL or ir == self.OPCODE_BNE_REL or ir == self.OPCODE_BCC_REL
                or ir == self.OPCODE_BCS_REL or ir == self.OPCODE_BMI_REL or ir == self.OPCODE_BPL_REL
                or ir == self.OPCODE_BVC_REL or ir == self.OPCODE_BVS_REL)
        is_transfer = (ir == self.OPCODE_TXS or ir == self.OPCODE_TSX or ir == self.OPCODE_TAX
                or ir == self.OPCODE_TAY or ir == self.OPCODE_TXA or ir == self.OPCODE_TYA)
        is_load = (is_lda or is_ldx or is_ldy)
        is_store = (is_sta or is_stx or is_sty)
        is_cpxy = (is_cpx or is_cpy)
        is_rmw = (is_inc or is_dec)
        is_shift = (is_asl or is_lsr or is_rol or is_ror)
        m_acc = (ir == self.OPCODE_ASL_ACC or ir == self.OPCODE_LSR_ACC or ir == self.OPCODE_ROL_ACC
                or ir == self.OPCODE_ROR_ACC)
        m_imm = (ir == self.OPCODE_CPX_IMM or ir == self.OPCODE_CPY_IMM or ir == self.OPCODE_LDA_IMM
                or ir == self.OPCODE_LDX_IMM or ir == self.OPCODE_LDY_IMM or ir == self.OPCODE_CMP_IMM
                or ir == self.OPCODE_ADC_IMM or ir == self.OPCODE_AND_IMM or ir == self.OPCODE_ORA_IMM
                or ir == self.OPCODE_EOR_IMM or ir == self.OPCODE_SBC_IMM)
        m_zp = (ir == self.OPCODE_STA_ZP or ir == self.OPCODE_STX_ZP or ir == self.OPCODE_STY_ZP
                or ir == self.OPCODE_LDA_ZP or ir == self.OPCODE_LDX_ZP or ir == self.OPCODE_LDY_ZP
                or ir == self.OPCODE_CMP_ZP or ir == self.OPCODE_CPX_ZP or ir == self.OPCODE_CPY_ZP
                or ir == self.OPCODE_ADC_ZP or ir == self.OPCODE_SBC_ZP or ir == self.OPCODE_AND_ZP
                or ir == self.OPCODE_ORA_ZP or ir == self.OPCODE_EOR_ZP or ir == self.OPCODE_BIT_ZP
                or ir == self.OPCODE_INC_ZP or ir == self.OPCODE_DEC_ZP or ir == self.OPCODE_ASL_ZP
                or ir == self.OPCODE_LSR_ZP or ir == self.OPCODE_ROL_ZP or ir == self.OPCODE_ROR_ZP)
        m_zpx = (ir == self.OPCODE_LDA_ZPX or ir == self.OPCODE_LDY_ZPX or ir == self.OPCODE_STA_ZPX
                or ir == self.OPCODE_STY_ZPX or ir == self.OPCODE_ADC_ZPX or ir == self.OPCODE_SBC_ZPX
                or ir == self.OPCODE_AND_ZPX or ir == self.OPCODE_ORA_ZPX or ir == self.OPCODE_EOR_ZPX
                or ir == self.OPCODE_CMP_ZPX or ir == self.OPCODE_INC_ZPX or ir == self.OPCODE_DEC_ZPX
                or ir == self.OPCODE_ASL_ZPX or ir == self.OPCODE_LSR_ZPX or ir == self.OPCODE_ROL_ZPX
                or ir == self.OPCODE_ROR_ZPX)
        m_zpy = (ir == self.OPCODE_LDX_ZPY or ir == self.OPCODE_STX_ZPY)
        m_zpage = (m_zp or m_zpx or m_zpy)
        m_abs = (ir == self.OPCODE_LDA_ABS or ir == self.OPCODE_STA_ABS or ir == self.OPCODE_STX_ABS
                or ir == self.OPCODE_STY_ABS or ir == self.OPCODE_JMP_ABS or ir == self.OPCODE_LDX_ABS
                or ir == self.OPCODE_LDY_ABS or ir == self.OPCODE_ADC_ABS or ir == self.OPCODE_SBC_ABS
                or ir == self.OPCODE_AND_ABS or ir == self.OPCODE_ORA_ABS or ir == self.OPCODE_EOR_ABS
                or ir == self.OPCODE_CMP_ABS or ir == self.OPCODE_CPX_ABS or ir == self.OPCODE_CPY_ABS
                or ir == self.OPCODE_BIT_ABS or ir == self.OPCODE_INC_ABS or ir == self.OPCODE_DEC_ABS
                or ir == self.OPCODE_JMP_IND or ir == self.OPCODE_JSR_ABS or ir == self.OPCODE_ROL_ABS)
        m_absx = (ir == self.OPCODE_LDA_ABSX or ir == self.OPCODE_LDY_ABSX or ir == self.OPCODE_STA_ABSX
                or ir == self.OPCODE_ADC_ABSX or ir == self.OPCODE_SBC_ABSX or ir == self.OPCODE_AND_ABSX
                or ir == self.OPCODE_ORA_ABSX or ir == self.OPCODE_EOR_ABSX or ir == self.OPCODE_CMP_ABSX
                or ir == self.OPCODE_INC_ABSX or ir == self.OPCODE_DEC_ABSX or ir == self.OPCODE_ROL_ABSX)
        m_absy = (ir == self.OPCODE_LDA_ABSY or ir == self.OPCODE_LDX_ABSY or ir == self.OPCODE_STA_ABSY
                or ir == self.OPCODE_ADC_ABSY or ir == self.OPCODE_SBC_ABSY or ir == self.OPCODE_AND_ABSY
                or ir == self.OPCODE_ORA_ABSY or ir == self.OPCODE_EOR_ABSY or ir == self.OPCODE_CMP_ABSY)
        m_absxy = (m_absx or m_absy)
        m_indx = (ir == self.OPCODE_LDA_INDX or ir == self.OPCODE_STA_INDX or ir == self.OPCODE_ADC_INDX
                or ir == self.OPCODE_SBC_INDX or ir == self.OPCODE_AND_INDX or ir == self.OPCODE_ORA_INDX
                or ir == self.OPCODE_EOR_INDX or ir == self.OPCODE_CMP_INDX)
        m_indy = (ir == self.OPCODE_LDA_INDY or ir == self.OPCODE_STA_INDY or ir == self.OPCODE_ADC_INDY
                or ir == self.OPCODE_SBC_INDY or ir == self.OPCODE_AND_INDY or ir == self.OPCODE_ORA_INDY
                or ir == self.OPCODE_EOR_INDY or ir == self.OPCODE_CMP_INDY)
        m_ind = (m_indx or m_indy)
        # PC is loaded from the address in MAR (pointer or interrupt vector)
        m_pcind = (ir == self.OPCODE_JMP_IND or ir == self.OPCODE_BRK)

        # ---------------- default control word ------------------------------
        v_mem_read = 0
        v_mem_write = 0
        v_sel_memory = self.sel_memory.get()    # keeps the selected address
        v_sel_databus = 0
        v_alu_op = 0
        v_alu_sel_PC_lo = 0
        v_alu_sel_PC_hi = 0
        v_alu_sel_MAR_lo = 0
        v_alu_sel_MAR_hi = 0
        v_alu_sel_A = 0
        v_alu_sel_X = 0
        v_alu_sel_Y = 0
        v_alu_sel_SP = 0
        v_alu_sel_MBR = 0
        v_alu_sel_P = 0
        v_e_A = 0
        v_e_X = 0
        v_e_Y = 0
        v_e_SP = 0
        v_e_PC_lo = 0
        v_e_PC_hi = 0
        v_e_MAR_lo = 0
        v_e_MAR_hi = 0
        v_e_IR = 0
        v_e_MBR = 0
        v_e_N = 0
        v_e_V = 0
        v_e_B = 0
        v_e_D = 0
        v_e_I = 0
        v_e_Z = 0
        v_e_C = 0
        v_sel_C = 0
        v_sel_V = 0
        v_sel_flags = 0
        v_d_B = 0
        v_d_C = 0
        v_d_D = 0
        v_d_I = 0
        v_d_V = 0

        # ---------------- next state and control word -----------------------
        if self.reset.get():
            v_sel_memory = self.MEM_PC
            self.state = self.S_RESET
        else:
            match self.state:
                # ======== reset and fetch ========================================
                case self.S_RESET:
                    # resetCycle(): sel_databus, sel_memory, e_PC_* = 0
                    v_sel_memory = self.MEM_PC
                    self.state = self.S_FETCH0
                case self.S_FETCH0:
                    # address = PC, start memory read; alu_op is kept (JMP ind)
                    v_alu_op = self.alu_op.get()
                    v_sel_memory = self.MEM_PC
                    v_mem_read = 1
                    self.state = self.S_FETCH1
                case self.S_FETCH1:
                    # memory latency cycle: keep the read active
                    v_alu_op = self.alu_op.get()
                    v_mem_read = 1
                    self.state = self.S_FETCH2
                case self.S_FETCH2:
                    # databus = read_data, load IR
                    v_alu_op = self.alu_op.get()
                    v_sel_databus = self.DATA_MEM
                    v_e_IR = 1
                    self.state = self.S_FETCH3
                case self.S_FETCH3:
                    # IR latches during this cycle; databus back to ALU
                    v_alu_op = self.alu_op.get()
                    v_sel_databus = self.DATA_ALU
                    self.state = self.S_DECODE

                # ======== decode: first cycle of each instruction ================
                case self.S_DECODE:
                    if (ir == self.OPCODE_NOP or ir == self.OPCODE_BRK or is_transfer or is_branch
                            or m_imm or m_zpage or m_abs or m_absxy or m_ind):
                        # instructions starting with incPC(): PC_lo = PC_lo + 1
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_PC_lo = 1
                        v_e_PC_lo = 1
                        self.state = self.S_PC_CHK
                        if ir == self.OPCODE_NOP:
                            self.ret_state = self.S_RETIRE
                        elif ir == self.OPCODE_BRK:
                            # second incPC(): skip the padding byte
                            self.ret_state = self.S_PC_INC
                        elif is_transfer:
                            self.ret_state = self.S_TR0
                        elif m_imm and is_cpxy:
                            self.ret_state = self.S_SAVEA0
                        elif m_zpage or m_abs or m_absxy or m_ind:
                            # address operand: fetchMAR_lo()
                            self.ret_state = self.S_ADL0
                        else:
                            # immediate operand or branch offset
                            self.ret_state = self.S_OPR0
                    elif ir == self.OPCODE_CLC:
                        # C = carry of (A | B) = 0
                        v_alu_op = self.ALU_OP_OR
                        v_e_C = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_SEC:
                        # C = carry of A + ~A + 1 = 1
                        v_alu_op = self.ALU_OP_CMP
                        v_alu_sel_A = 1
                        v_d_C = 1
                        v_sel_C = 1
                        v_e_C = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_CLD:
                        v_alu_op = self.alu_op.get()
                        v_d_D = 0
                        v_e_D = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_SED:
                        v_alu_op = self.alu_op.get()
                        v_d_D = 1
                        v_e_D = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_CLI:
                        v_alu_op = self.alu_op.get()
                        v_d_I = 0
                        v_e_I = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_SEI:
                        v_alu_op = self.alu_op.get()
                        v_d_I = 1
                        v_e_I = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_CLV:
                        # V = d_V = 0, taken from the CU (sel_V), not the ALU
                        v_alu_op = self.alu_op.get()
                        v_d_V = 0
                        v_sel_V = 1
                        v_e_V = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_INX:
                        # incX(): X = X + 1, N, Z
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_X = 1
                        v_e_X = 1
                        v_e_Z = 1
                        v_e_N = 1
                        self.state = self.S_INXY1
                    elif ir == self.OPCODE_INY:
                        # incY(): Y = Y + 1, N, Z
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_Y = 1
                        v_e_Y = 1
                        v_e_Z = 1
                        v_e_N = 1
                        self.state = self.S_INXY1
                    elif ir == self.OPCODE_DEX:
                        # decX(): X = X - 1, N, Z
                        v_alu_op = self.ALU_OP_DEC
                        v_alu_sel_X = 1
                        v_e_X = 1
                        v_e_Z = 1
                        v_e_N = 1
                        self.state = self.S_INXY1
                    elif ir == self.OPCODE_DEY:
                        # decY(): Y = Y - 1, N, Z
                        v_alu_op = self.ALU_OP_DEC
                        v_alu_sel_Y = 1
                        v_e_Y = 1
                        v_e_Z = 1
                        v_e_N = 1
                        self.state = self.S_INXY1
                    elif ir == self.OPCODE_LSR_ACC:
                        # clearC(): C = d_C = 0, taken from the CU (sel_C)
                        v_alu_op = self.alu_op.get()
                        v_d_C = 0
                        v_sel_C = 1
                        v_e_C = 1
                        self.state = self.S_CLRC1
                    elif m_acc:
                        # ASL, ROL, ROR A: same control word as S_SH0
                        if is_asl:
                            # A + A
                            v_alu_op = self.ALU_OP_ADD_NO_CARRY
                            v_alu_sel_A = 1
                        elif is_rol:
                            # A + A + C (V is not written)
                            v_alu_op = self.ALU_OP_ADD
                            v_alu_sel_A = 1
                        else:
                            # ROR: {C, A[7:1]}
                            v_alu_op = self.ALU_OP_ROR
                        v_e_A = 1
                        v_e_C = 1
                        v_e_N = 1
                        v_e_Z = 1
                        self.state = self.S_SH1
                    elif ir == self.OPCODE_PHP:
                        # pushP(): mem[01:SP] = P
                        v_sel_memory = self.MEM_SP
                        v_mem_write = 1
                        v_alu_op = self.ALU_OP_BYPASS
                        v_alu_sel_P = 1
                        self.state = self.S_PSH1
                    elif ir == self.OPCODE_PHA:
                        # pushA(): mem[01:SP] = A
                        v_sel_memory = self.MEM_SP
                        v_mem_write = 1
                        v_alu_op = self.ALU_OP_BYPASS
                        v_alu_sel_A = 1
                        self.state = self.S_PSH1
                    elif (ir == self.OPCODE_PLA or ir == self.OPCODE_PLP or ir == self.OPCODE_RTS
                            or ir == self.OPCODE_RTI):
                        # popA/MBR/PC_lo() start with incSP(): SP = SP + 1
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_SP = 1
                        v_e_SP = 1
                        if ir == self.OPCODE_RTS:
                            # first pop (PC_lo), then the second one
                            self.ret_state = self.S_ISP0
                        elif ir == self.OPCODE_RTI:
                            # first pop (P), then PC_lo and PC_hi
                            self.ret_state = self.S_RFL0
                        self.state = self.S_ISP1
                    else:
                        # unknown or not yet implemented opcode
                        self.state = self.S_HALT

                # ======== incPC(), shared, returns to ret_state ==================
                case self.S_PC_INC:
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_PC_lo = 1
                    v_e_PC_lo = 1
                    if ir == self.OPCODE_BRK:
                        # BRK only comes here for its second incPC()
                        self.ret_state = self.S_PSHH
                    self.state = self.S_PC_CHK
                case self.S_PC_CHK:
                    if self.alu_C.get():
                        # PC_lo overflowed: PC_hi = PC_hi + 1
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_PC_hi = 1
                        v_e_PC_hi = 1
                        self.state = self.S_PC_HI
                    else:
                        self.state = self.ret_state
                case self.S_PC_HI:
                    self.state = self.ret_state

                # ======== single-cycle register / flag instructions ==============
                case self.S_FLAG1:
                    if ir == self.OPCODE_CLC:
                        # executeCLC() leaves alu_op = OR in this cycle
                        v_alu_op = self.ALU_OP_OR
                    elif ir != self.OPCODE_SEC:
                        # CLD, SED, CLI, SEI, CLV do not set alu_op
                        v_alu_op = self.alu_op.get()
                    self.ret_state = self.S_RETIRE
                    self.state = self.S_PC_INC
                case self.S_INXY1:
                    if ir == self.OPCODE_INX or ir == self.OPCODE_INY:
                        # incX()/incY() leave alu_op = INC in this cycle
                        v_alu_op = self.ALU_OP_INC
                    # decX()/decY() set alu_op = BYPASS (default) in this cycle
                    self.ret_state = self.S_RETIRE
                    self.state = self.S_PC_INC
                case self.S_TR0:
                    # register transfer through the ALU (transferR_to_R())
                    v_alu_op = self.ALU_OP_BYPASS
                    if ir == self.OPCODE_TXS:
                        # transferX_to_S()
                        v_alu_sel_X = 1
                        v_e_SP = 1
                    elif ir == self.OPCODE_TSX:
                        # transferS_to_X(): X = SP, N, Z
                        v_alu_sel_SP = 1
                        v_e_X = 1
                        v_e_N = 1
                        v_e_Z = 1
                    elif ir == self.OPCODE_TAX:
                        # transferA_to_X()
                        v_alu_sel_A = 1
                        v_e_X = 1
                    elif ir == self.OPCODE_TAY:
                        # transferA_to_Y()
                        v_alu_sel_A = 1
                        v_e_Y = 1
                    elif ir == self.OPCODE_TXA or is_cpx:
                        # transferX_to_A(): A = X, N, Z
                        v_alu_sel_X = 1
                        v_e_A = 1
                        v_e_N = 1
                        v_e_Z = 1
                    else:
                        # TYA, CPY: transferY_to_A()
                        v_alu_sel_Y = 1
                        v_e_A = 1
                    self.state = self.S_TR1
                case self.S_TR1:
                    if ir == self.OPCODE_TAX or ir == self.OPCODE_TAY or ir == self.OPCODE_TYA:
                        self.state = self.S_NZ0
                    elif is_cpxy and m_imm:
                        # then fetchMBR()
                        self.state = self.S_OPR0
                    elif is_cpxy:
                        # MBR already holds the operand: aluCMP_MBR()
                        self.state = self.S_ALU0
                    else:
                        # TXS, TSX, TXA
                        self.state = self.S_RETIRE

                # ======== stack: PHA, PHP, JSR, PLA, PLP, RTS, BRK, RTI ==========
                case self.S_PSHH:
                    # pushPC_hi(): mem[01:SP] = PC_hi
                    # (PC = last byte of the JSR, or BRK address + 2)
                    v_sel_memory = self.MEM_SP
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_PC_hi = 1
                    self.ret_state = self.S_PSHL
                    self.state = self.S_PSH1
                case self.S_PSHL:
                    # pushPC_lo(): mem[01:SP] = PC_lo
                    v_sel_memory = self.MEM_SP
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_PC_lo = 1
                    if ir == self.OPCODE_BRK:
                        self.ret_state = self.S_PSHP
                    else:
                        # JSR: transferMAR_to_PC()
                        self.ret_state = self.S_JMP0
                    self.state = self.S_PSH1
                case self.S_PSHP:
                    # pushP(): mem[01:SP] = P with bits 4 and 5 set, I still old
                    v_sel_memory = self.MEM_SP
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_P = 1
                    self.ret_state = self.S_INT0
                    self.state = self.S_PSH1
                case self.S_PSH1:
                    # push 2nd cycle; sel_memory stays on the stack
                    self.state = self.S_DSP0
                case self.S_DSP0:
                    # decSP(): SP = SP - 1
                    v_alu_op = self.ALU_OP_DEC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    self.state = self.S_DSP1
                case self.S_DSP1:
                    v_alu_op = self.ALU_OP_DEC
                    if ir == self.OPCODE_JSR_ABS or ir == self.OPCODE_BRK:
                        # next push, or S_JMP0 (JSR) / S_INT0 (BRK) after the last
                        self.state = self.ret_state
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
                case self.S_ISP0:
                    # popPC_lo() of RTI, popPC_hi(): incSP() 1st cycle
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    if self.ret_state == self.S_RFL0:
                        # RTI, second pop (PC_lo); one more pop follows
                        self.ret_state = self.S_ISP0
                    else:
                        # last pop (PC_hi)
                        self.ret_state = self.S_RETIRE
                    self.state = self.S_ISP1
                case self.S_ISP1:
                    # incSP() 2nd cycle; alu_op = INC is kept during the pop
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_POP0
                case self.S_POP0:
                    # address = 01:SP, start memory read
                    v_alu_op = self.ALU_OP_INC
                    v_sel_memory = self.MEM_SP
                    v_mem_read = 1
                    self.state = self.S_POP1
                case self.S_POP1:
                    v_alu_op = self.ALU_OP_INC
                    v_mem_read = 1
                    self.state = self.S_POP2
                case self.S_POP2:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_MEM
                    if ir == self.OPCODE_PLA:
                        v_e_A = 1
                    elif ir == self.OPCODE_PLP or self.ret_state == self.S_RFL0:
                        # PLP, or first pop of RTI
                        v_e_MBR = 1
                    elif self.ret_state == self.S_ISP0:
                        # RTS, RTI: PC_lo, one more pop follows
                        v_e_PC_lo = 1
                    else:
                        # RTS, RTI: last pop
                        v_e_PC_hi = 1
                    self.state = self.S_POP3
                case self.S_POP3:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_ALU
                    if ir == self.OPCODE_PLA:
                        self.state = self.S_NZ0
                    elif ir == self.OPCODE_PLP or self.ret_state == self.S_RFL0:
                        self.state = self.S_RFL0
                    elif self.ret_state == self.S_ISP0:
                        self.state = self.S_ISP0
                    elif ir == self.OPCODE_RTI:
                        # no incPC(): BRK pushed the return address itself
                        self.state = self.S_RETIRE
                    else:
                        # RTS: return address + 1, then ret_state = S_RETIRE
                        self.state = self.S_PC_INC
                case self.S_RFL0:
                    # restoreFlags(): C Z I D V N = MBR bits (B is not written)
                    v_alu_op = self.ALU_OP_INC
                    v_sel_flags = 1
                    v_e_C = 1
                    v_e_Z = 1
                    v_e_I = 1
                    v_e_D = 1
                    v_e_V = 1
                    v_e_N = 1
                    self.state = self.S_RFL1
                case self.S_RFL1:
                    v_alu_op = self.ALU_OP_INC
                    if ir == self.OPCODE_RTI:
                        # ret_state is still S_RFL0: S_ISP0 starts the PC_lo pop
                        self.state = self.S_ISP0
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC

                # ======== BRK: I = 1, MAR = $FFFE (setI, loadVector_to_MAR) ======
                # alu_op = DEC is kept from decSP() until S_VEC3
                case self.S_INT0:
                    v_alu_op = self.ALU_OP_DEC
                    v_d_I = 1
                    v_e_I = 1
                    self.state = self.S_INT1
                case self.S_INT1:
                    v_alu_op = self.ALU_OP_DEC
                    self.state = self.S_VEC0
                case self.S_VEC0:
                    # no ALU operand selected: 0 - 1 = $FF into MAR_lo and MAR_hi
                    v_alu_op = self.ALU_OP_DEC
                    v_e_MAR_lo = 1
                    v_e_MAR_hi = 1
                    self.state = self.S_VEC1
                case self.S_VEC1:
                    v_alu_op = self.ALU_OP_DEC
                    self.state = self.S_VEC2
                case self.S_VEC2:
                    # MAR_lo = $FF - 1 = $FE
                    v_alu_op = self.ALU_OP_DEC
                    v_alu_sel_MAR_lo = 1
                    v_e_MAR_lo = 1
                    self.state = self.S_VEC3
                case self.S_VEC3:
                    # PC_lo = mem[$FFFE], then S_PTR0..5: PC_hi = mem[$FFFF]
                    self.state = self.S_LDM0

                # ======== byte at PC -> A/X/Y/MBR (fetchA/X/Y/MBR) ===============
                case self.S_OPR0:
                    v_sel_memory = self.MEM_PC
                    v_mem_read = 1
                    self.state = self.S_OPR1
                case self.S_OPR1:
                    v_mem_read = 1
                    self.state = self.S_OPR2
                case self.S_OPR2:
                    v_sel_databus = self.DATA_MEM
                    if is_lda:
                        v_e_A = 1
                    elif is_ldx:
                        v_e_X = 1
                    elif is_ldy:
                        v_e_Y = 1
                    else:
                        v_e_MBR = 1
                    self.state = self.S_OPR3
                case self.S_OPR3:
                    v_sel_databus = self.DATA_ALU
                    if is_branch:
                        self.ret_state = self.S_BR_TEST
                        self.state = self.S_PC_INC
                    elif is_load:
                        self.state = self.S_NZ0
                    else:
                        self.state = self.S_ALU0

                # ======== N, Z from A/X/Y (saveFlagsA/X/Y) =======================
                case self.S_NZ0:
                    v_alu_op = self.ALU_OP_BYPASS
                    if is_ldx or ir == self.OPCODE_TAX:
                        v_alu_sel_X = 1
                    elif is_ldy or ir == self.OPCODE_TAY:
                        v_alu_sel_Y = 1
                    else:
                        # LDA, PLA, TYA
                        v_alu_sel_A = 1
                    v_e_N = 1
                    v_e_Z = 1
                    self.state = self.S_NZ1
                case self.S_NZ1:
                    if ir == self.OPCODE_TAX or ir == self.OPCODE_TAY or ir == self.OPCODE_TYA:
                        # transfers end without incPC()
                        self.state = self.S_RETIRE
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC

                # ======== A op MBR (aluCMP/ADD/SUB/AND/OR/XOR/BIT_MBR) ===========
                case self.S_ALU0:
                    v_alu_sel_MBR = 1
                    v_e_Z = 1
                    if is_adc:
                        # A = A + MBR + C; C and V from the ALU
                        v_alu_op = self.ALU_OP_ADD
                        v_e_A = 1
                        v_e_N = 1
                        v_e_C = 1
                        v_e_V = 1
                    elif is_sbc:
                        # A = A + ~MBR + C; C and V from the ALU
                        v_alu_op = self.ALU_OP_SUB
                        v_e_A = 1
                        v_e_N = 1
                        v_e_C = 1
                        v_e_V = 1
                    elif is_and:
                        v_alu_op = self.ALU_OP_AND
                        v_e_A = 1
                        v_e_N = 1
                    elif is_ora:
                        v_alu_op = self.ALU_OP_OR
                        v_e_A = 1
                        v_e_N = 1
                    elif is_eor:
                        v_alu_op = self.ALU_OP_XOR
                        v_e_A = 1
                        v_e_N = 1
                    elif is_bit:
                        # only Z from A & MBR; A is not written
                        v_alu_op = self.ALU_OP_AND
                    else:
                        # CMP, CPX, CPY (A holds X or Y for CPX/CPY)
                        v_alu_op = self.ALU_OP_CMP
                        v_e_N = 1
                        v_e_C = 1
                    self.state = self.S_ALU1
                case self.S_ALU1:
                    # the ALU operation is kept in this cycle, except in SBC,
                    # BIT and ADC zp, which go back to BYPASS (default)
                    if is_adc:
                        if ir != self.OPCODE_ADC_ZP:
                            v_alu_op = self.ALU_OP_ADD
                    elif is_and:
                        v_alu_op = self.ALU_OP_AND
                    elif is_ora:
                        v_alu_op = self.ALU_OP_OR
                    elif is_eor:
                        v_alu_op = self.ALU_OP_XOR
                    elif is_cmp or is_cpxy:
                        v_alu_op = self.ALU_OP_CMP
                    if is_bit:
                        # N = MBR bit 7, V = MBR bit 6
                        v_sel_flags = 1
                        v_e_N = 1
                        v_e_V = 1
                        self.state = self.S_BIT2
                    elif is_cpxy:
                        self.state = self.S_RESTA0
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
                case self.S_BIT2:
                    self.ret_state = self.S_RETIRE
                    self.state = self.S_PC_INC

                # ======== absolute address: byte at PC -> MAR_lo, MAR_hi =========
                case self.S_ADL0:
                    v_sel_memory = self.MEM_PC
                    v_mem_read = 1
                    self.state = self.S_ADL1
                case self.S_ADL1:
                    v_mem_read = 1
                    self.state = self.S_ADL2
                case self.S_ADL2:
                    v_sel_databus = self.DATA_MEM
                    v_e_MAR_lo = 1
                    self.state = self.S_ADL3
                case self.S_ADL3:
                    v_sel_databus = self.DATA_ALU
                    if m_zpx or m_zpy or m_indx:
                        # zero page indexed: addX_to_MAR() / addY_to_MAR()
                        self.state = self.S_IDX0
                    elif m_indy:
                        # pointer low byte: fetchZP_MBR()
                        self.state = self.S_ZPR0
                    elif m_zp and is_store:
                        self.state = self.S_ST0
                    elif m_zp and is_shift:
                        # save A, then fetchZP_A()
                        self.state = self.S_SAVEA0
                    elif m_zp:
                        # zero page read: fetchZP_A/X/Y/MBR()
                        self.state = self.S_ZPR0
                    else:
                        self.ret_state = self.S_ADH0
                        self.state = self.S_PC_INC
                case self.S_ADH0:
                    v_sel_memory = self.MEM_PC
                    v_mem_read = 1
                    self.state = self.S_ADH1
                case self.S_ADH1:
                    v_mem_read = 1
                    self.state = self.S_ADH2
                case self.S_ADH2:
                    v_sel_databus = self.DATA_MEM
                    v_e_MAR_hi = 1
                    self.state = self.S_ADH3
                case self.S_ADH3:
                    v_sel_databus = self.DATA_ALU
                    if ir == self.OPCODE_JMP_ABS:
                        self.state = self.S_JMP0
                    elif ir == self.OPCODE_JSR_ABS:
                        # push the return address, then PC = MAR
                        self.state = self.S_PSHH
                    elif m_absxy:
                        # absolute indexed: addX_to_MAR() / addY_to_MAR()
                        self.state = self.S_IDX0
                    elif is_store:
                        self.state = self.S_ST0
                    elif ir == self.OPCODE_INC_ABS:
                        # executeINC_ABS() does its last incPC() here
                        self.ret_state = self.S_LDM0
                        self.state = self.S_PC_INC
                    elif is_shift:
                        # ROL: save A, then fetchMAR_A()
                        self.state = self.S_SAVEA0
                    else:
                        self.state = self.S_LDM0

                # ======== MAR = MAR + X/Y (addX_to_MAR, addY_to_MAR) =============
                case self.S_IDX0:
                    # transferA_to_MBR(): save A
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_A = 1
                    v_e_MBR = 1
                    self.state = self.S_IDX1
                case self.S_IDX1:
                    self.state = self.S_IDX2
                case self.S_IDX2:
                    # transferMAR_lo_to_A()
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_MAR_lo = 1
                    v_e_A = 1
                    self.state = self.S_IDX3
                case self.S_IDX3:
                    self.state = self.S_IDX4
                case self.S_IDX4:
                    # MAR_lo = A (old MAR_lo) + X/Y
                    v_alu_op = self.ALU_OP_ADD_NO_CARRY
                    if m_zpy or m_absy or m_indy:
                        v_alu_sel_Y = 1
                    else:
                        v_alu_sel_X = 1
                    v_e_MAR_lo = 1
                    self.state = self.S_IDX5
                case self.S_IDX5:
                    if self.alu_C.get():
                        # MAR_hi = MAR_hi + 1 (not used by zero page accesses)
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_MAR_hi = 1
                        v_e_MAR_hi = 1
                        self.state = self.S_IDX6
                    else:
                        self.state = self.S_IDX7
                case self.S_IDX6:
                    self.state = self.S_IDX7
                case self.S_IDX7:
                    # transferMBR_to_A(): restore A
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_MBR = 1
                    v_e_A = 1
                    self.state = self.S_IDX8
                case self.S_IDX8:
                    if m_indx:
                        # pointer low byte: fetchZP_MBR()
                        self.state = self.S_ZPR0
                    elif is_shift:
                        # save A, then read the operand into A
                        self.state = self.S_SAVEA0
                    elif is_store:
                        self.state = self.S_ST0
                    elif m_absxy or m_indy:
                        self.state = self.S_LDM0
                    else:
                        self.state = self.S_ZPR0

                # ======== byte at 00:MAR_lo -> A/X/Y/MBR (fetchZP_A/X/Y/MBR) =====
                case self.S_ZPR0:
                    v_sel_memory = self.MEM_ZP
                    v_mem_read = 1
                    self.state = self.S_ZPR1
                case self.S_ZPR1:
                    v_mem_read = 1
                    self.state = self.S_ZPR2
                case self.S_ZPR2:
                    # sel_memory stays on ZP (fetchZP_* does not restore PC)
                    v_sel_databus = self.DATA_MEM
                    if m_ind:
                        # pointer low byte, also for LDA
                        v_e_MBR = 1
                    elif is_lda or is_shift:
                        v_e_A = 1
                    elif is_ldx:
                        v_e_X = 1
                    elif is_ldy:
                        v_e_Y = 1
                    else:
                        v_e_MBR = 1
                    self.state = self.S_ZPR3
                case self.S_ZPR3:
                    v_sel_databus = self.DATA_ALU
                    if m_ind:
                        self.state = self.S_PTR0
                    elif is_load:
                        self.state = self.S_NZ0
                    elif is_lsr:
                        self.state = self.S_CLRC0
                    elif is_shift:
                        self.state = self.S_SH0
                    elif is_cpxy:
                        # save A, then X/Y -> A
                        self.state = self.S_SAVEA0
                    elif is_rmw:
                        self.state = self.S_RMW0
                    else:
                        self.state = self.S_ALU0

                # ======== (zp,X), (zp),Y: rest of the pointer -> MAR; JMP (ind), BRK
                case self.S_PTR0:
                    # incMAR_lo(): no carry to MAR_hi, the pointer wraps inside
                    # its page (zero page, and NMOS JMP ($xxFF))
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_MAR_lo = 1
                    v_e_MAR_lo = 1
                    self.state = self.S_PTR1
                case self.S_PTR1:
                    # incMAR_lo() leaves alu_op = INC until S_PTR6
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_PTR2
                case self.S_PTR2:
                    # fetchZP_MAR_hi() / fetchMAR_PC_hi()
                    if m_pcind:
                        v_sel_memory = self.MEM_MAR
                    else:
                        v_sel_memory = self.MEM_ZP
                    v_mem_read = 1
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_PTR3
                case self.S_PTR3:
                    v_mem_read = 1
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_PTR4
                case self.S_PTR4:
                    v_sel_databus = self.DATA_MEM
                    if m_pcind:
                        v_sel_memory = self.MEM_PC
                        v_e_PC_hi = 1
                    else:
                        v_e_MAR_hi = 1
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_PTR5
                case self.S_PTR5:
                    v_sel_databus = self.DATA_ALU
                    v_alu_op = self.ALU_OP_INC
                    if m_pcind:
                        # alu_op = INC is kept until the next instruction
                        self.state = self.S_RETIRE
                    else:
                        self.state = self.S_PTR6
                case self.S_PTR6:
                    # transferMBR_to_MAR_lo()
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_MBR = 1
                    v_e_MAR_lo = 1
                    self.state = self.S_PTR7
                case self.S_PTR7:
                    if m_indy:
                        # addY_to_MAR()
                        self.state = self.S_IDX0
                    elif is_store:
                        self.state = self.S_ST0
                    else:
                        self.state = self.S_LDM0

                # ======== store A/X/Y/MBR at MAR or 00:MAR_lo (storeR, storeR_ZP)
                case self.S_ST0:
                    if m_zpage:
                        v_sel_memory = self.MEM_ZP
                    else:
                        v_sel_memory = self.MEM_MAR
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    if is_sta or is_shift:
                        v_alu_sel_A = 1
                    elif is_stx:
                        v_alu_sel_X = 1
                    elif is_sty:
                        v_alu_sel_Y = 1
                    else:
                        # INC, DEC
                        v_alu_sel_MBR = 1
                    self.state = self.S_ST1
                case self.S_ST1:
                    v_sel_memory = self.MEM_PC
                    if ir == self.OPCODE_INC_ABS:
                        # PC was already incremented before the read
                        self.state = self.S_RETIRE
                    elif is_shift:
                        self.state = self.S_RESTA0
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC

                # ======== byte at MAR -> A/X/Y/MBR/PC_lo (fetchMAR_*) ============
                # fetchMAR_A() (LDA, ROL) loads A during the two read cycles (the second one
                # latches the valid data) and skips S_LDM2
                case self.S_LDM0:
                    v_sel_memory = self.MEM_MAR
                    v_mem_read = 1
                    if is_lda or is_rol:
                        v_sel_databus = self.DATA_MEM
                        v_e_A = 1
                    self.state = self.S_LDM1
                case self.S_LDM1:
                    v_mem_read = 1
                    if is_lda or is_rol:
                        v_sel_databus = self.DATA_MEM
                        v_e_A = 1
                        self.state = self.S_LDM3
                    else:
                        self.state = self.S_LDM2
                case self.S_LDM2:
                    v_sel_memory = self.MEM_PC
                    v_sel_databus = self.DATA_MEM
                    if is_ldx:
                        v_e_X = 1
                    elif is_ldy:
                        v_e_Y = 1
                    elif m_pcind:
                        v_e_PC_lo = 1
                    else:
                        v_e_MBR = 1
                    self.state = self.S_LDM3
                case self.S_LDM3:
                    # mem_read = 0 (default) also after fetchMAR_A()
                    v_sel_memory = self.MEM_PC
                    v_sel_databus = self.DATA_ALU
                    if is_load:
                        self.state = self.S_NZ0
                    elif is_rol:
                        self.state = self.S_SH0
                    elif m_pcind:
                        # incMAR_lo(), then PC_hi
                        self.state = self.S_PTR0
                    elif is_cpxy:
                        # save A, then X/Y -> A
                        self.state = self.S_SAVEA0
                    elif is_rmw:
                        self.state = self.S_RMW0
                    else:
                        self.state = self.S_ALU0

                # ======== INC/DEC memory (incMBR, decMBR), then store MBR ========
                case self.S_RMW0:
                    if is_inc:
                        v_alu_op = self.ALU_OP_INC
                    else:
                        v_alu_op = self.ALU_OP_DEC
                    v_alu_sel_MBR = 1
                    v_e_MBR = 1
                    v_e_N = 1
                    v_e_Z = 1
                    self.state = self.S_RMW1
                case self.S_RMW1:
                    self.state = self.S_ST0

                # ======== shifts and rotates of A (aluASL/ROL/ROR_A) =============
                case self.S_CLRC0:
                    # clearC(): LSR is a ROR with C = 0
                    v_alu_op = self.alu_op.get()
                    v_d_C = 0
                    v_sel_C = 1
                    v_e_C = 1
                    self.state = self.S_CLRC1
                case self.S_CLRC1:
                    # clearC() does not set alu_op
                    v_alu_op = self.alu_op.get()
                    self.state = self.S_SH0
                case self.S_SH0:
                    if is_asl:
                        # A + A
                        v_alu_op = self.ALU_OP_ADD_NO_CARRY
                        v_alu_sel_A = 1
                    elif is_rol:
                        # A + A + C (V is not written)
                        v_alu_op = self.ALU_OP_ADD
                        v_alu_sel_A = 1
                    else:
                        # ROR, LSR: {C, A[7:1]}
                        v_alu_op = self.ALU_OP_ROR
                    v_e_A = 1
                    v_e_C = 1
                    v_e_N = 1
                    v_e_Z = 1
                    self.state = self.S_SH1
                case self.S_SH1:
                    if m_acc:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
                    else:
                        self.state = self.S_ST0

                # ======== PC = MAR (transferMAR_to_PC) ===========================
                case self.S_JMP0:
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_MAR_lo = 1
                    v_e_PC_lo = 1
                    self.state = self.S_JMP1
                case self.S_JMP1:
                    v_alu_sel_MAR_hi = 1
                    v_e_PC_hi = 1
                    self.state = self.S_JMP2
                case self.S_JMP2:
                    self.state = self.S_RETIRE

                # ======== branches (executeBxx_REL, addMBR_to_PC) ================
                case self.S_BR_TEST:
                    taken = 0
                    if ir == self.OPCODE_BEQ_REL:
                        if self.q_Z.get():
                            taken = 1
                    elif ir == self.OPCODE_BNE_REL:
                        if not self.q_Z.get():
                            taken = 1
                    elif ir == self.OPCODE_BCS_REL:
                        if self.q_C.get():
                            taken = 1
                    elif ir == self.OPCODE_BCC_REL:
                        if not self.q_C.get():
                            taken = 1
                    elif ir == self.OPCODE_BMI_REL:
                        if self.q_N.get():
                            taken = 1
                    elif ir == self.OPCODE_BPL_REL:
                        if not self.q_N.get():
                            taken = 1
                    elif ir == self.OPCODE_BVS_REL:
                        if self.q_V.get():
                            taken = 1
                    else:
                        # BVC
                        if not self.q_V.get():
                            taken = 1
                    if taken:
                        # addMBR_to_PC() starts with transferA_to_MAR_lo()
                        v_alu_op = self.ALU_OP_BYPASS
                        v_alu_sel_A = 1
                        v_e_MAR_lo = 1
                        self.state = self.S_SAVEA1
                    else:
                        # not taken: this is the retire cycle
                        self.retired += 1
                        self.state = self.S_FETCH0

                # ======== save / restore A (branches, CPX, CPY, shifts) ==========
                # MAR_lo is used, except when it holds the operand address: zero
                # page CPX/CPY/shifts use MAR_hi and ROL abs, abs,X use MBR
                case self.S_SAVEA0:
                    # transferA_to_MAR_lo() / _MAR_hi() / _MBR()
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_A = 1
                    if m_zpage:
                        v_e_MAR_hi = 1
                    elif is_shift:
                        v_e_MBR = 1
                    else:
                        v_e_MAR_lo = 1
                    self.state = self.S_SAVEA1
                case self.S_SAVEA1:
                    if is_cpxy:
                        # then transferX_to_A() / transferY_to_A()
                        self.state = self.S_TR0
                    elif is_shift and m_zpage:
                        self.state = self.S_ZPR0
                    elif is_shift:
                        self.state = self.S_LDM0
                    else:
                        # branches: continue addMBR_to_PC()
                        self.state = self.S_BR_PCA0
                case self.S_RESTA0:
                    # transferMAR_lo_to_A() / MAR_hi / MBR
                    v_alu_op = self.ALU_OP_BYPASS
                    if m_zpage:
                        v_alu_sel_MAR_hi = 1
                    elif is_shift:
                        v_alu_sel_MBR = 1
                    else:
                        v_alu_sel_MAR_lo = 1
                    v_e_A = 1
                    self.state = self.S_RESTA1
                case self.S_RESTA1:
                    if is_cpxy or is_shift:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
                    else:
                        # branches end after addMBR_to_PC()
                        self.state = self.S_RETIRE

                # ======== addMBR_to_PC() after saving A ==========================
                case self.S_BR_PCA0:
                    # transferPC_lo_to_A()
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_PC_lo = 1
                    v_e_A = 1
                    self.state = self.S_BR_PCA1
                case self.S_BR_PCA1:
                    self.state = self.S_BR_SIGN
                case self.S_BR_SIGN:
                    # ALU output = MBR, to read its sign in the next cycle
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_MBR = 1
                    self.state = self.S_BR_ADD
                case self.S_BR_ADD:
                    # PC_lo = A (old PC_lo) + MBR
                    v_alu_op = self.ALU_OP_ADD_NO_CARRY
                    v_alu_sel_MBR = 1
                    v_e_PC_lo = 1
                    if self.alu_N.get():
                        self.state = self.S_BR_NEG
                    else:
                        self.state = self.S_BR_POS
                case self.S_BR_NEG:
                    if not self.alu_C.get():
                        # negative offset without carry: PC_hi = PC_hi - 1
                        v_alu_op = self.ALU_OP_DEC
                        v_alu_sel_PC_hi = 1
                        v_e_PC_hi = 1
                        self.state = self.S_BR_HI
                    else:
                        self.state = self.S_RESTA0
                case self.S_BR_POS:
                    if self.alu_C.get():
                        # positive offset with carry: PC_hi = PC_hi + 1
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_PC_hi = 1
                        v_e_PC_hi = 1
                        self.state = self.S_BR_HI
                    else:
                        self.state = self.S_RESTA0
                case self.S_BR_HI:
                    self.state = self.S_RESTA0

                # ======== end of instruction =====================================
                case self.S_RETIRE:
                    # alu_op is kept (JMP ind, BRK and RTI end with alu_op = INC)
                    v_alu_op = self.alu_op.get()
                    self.retired += 1
                    self.state = self.S_FETCH0
                case _:
                    # S_HALT (and any unused encoding): stay, all controls 0
                    self.state = self.S_HALT

        # ---------------- drive every output exactly once -------------------
        self.mem_read.prepare(v_mem_read)
        self.mem_write.prepare(v_mem_write)
        self.sel_memory.prepare(v_sel_memory)
        self.sel_databus.prepare(v_sel_databus)
        self.alu_op.prepare(v_alu_op)
        self.alu_sel_PC_lo.prepare(v_alu_sel_PC_lo)
        self.alu_sel_PC_hi.prepare(v_alu_sel_PC_hi)
        self.alu_sel_MAR_lo.prepare(v_alu_sel_MAR_lo)
        self.alu_sel_MAR_hi.prepare(v_alu_sel_MAR_hi)
        self.alu_sel_A.prepare(v_alu_sel_A)
        self.alu_sel_X.prepare(v_alu_sel_X)
        self.alu_sel_Y.prepare(v_alu_sel_Y)
        self.alu_sel_SP.prepare(v_alu_sel_SP)
        self.alu_sel_MBR.prepare(v_alu_sel_MBR)
        self.alu_sel_P.prepare(v_alu_sel_P)
        self.e_A.prepare(v_e_A)
        self.e_X.prepare(v_e_X)
        self.e_Y.prepare(v_e_Y)
        self.e_SP.prepare(v_e_SP)
        self.e_PC_lo.prepare(v_e_PC_lo)
        self.e_PC_hi.prepare(v_e_PC_hi)
        self.e_MAR_lo.prepare(v_e_MAR_lo)
        self.e_MAR_hi.prepare(v_e_MAR_hi)
        self.e_IR.prepare(v_e_IR)
        self.e_MBR.prepare(v_e_MBR)
        self.e_N.prepare(v_e_N)
        self.e_V.prepare(v_e_V)
        self.e_B.prepare(v_e_B)
        self.e_D.prepare(v_e_D)
        self.e_I.prepare(v_e_I)
        self.e_Z.prepare(v_e_Z)
        self.e_C.prepare(v_e_C)
        self.sel_C.prepare(v_sel_C)
        self.sel_V.prepare(v_sel_V)
        self.sel_flags.prepare(v_sel_flags)
        self.d_B.prepare(v_d_B)
        self.d_C.prepare(v_d_C)
        self.d_D.prepare(v_d_D)
        self.d_I.prepare(v_d_I)
        self.d_V.prepare(v_d_V)
