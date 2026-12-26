# -*- coding: utf-8 -*-
"""
Behavioral control unit for the multicycle 6502.

It drives the same DataPathStructural, through the same status/control
dictionaries, as ControlUnit6502Algorithmic. The difference is the description
style: instead of a generator advanced by clock(), the sequencing is an explicit
finite state machine (self.state) evaluated in clock(), which py4hw can
transpile to Verilog.

The algorithmic CU is the reference: every state issues the control word of one
clock() call of the generator, so both CUs are cycle equivalent, except where
noted in the deviations listed at the end of this docstring.

Control word convention: every state issues its complete control word, all
signals default to 0, except sel_memory, which keeps its previous value unless
a state sets it (as in the algorithmic CU, where e.g. pushP() leaves the stack
address selected until the next memory access). alu_op also keeps its value in
S_RETIRE, S_FETCH0..3, CLD/SED/CLI/SEI/CLV and clearC(), because JMP (ind),
BRK and RTI end with alu_op = INC and those cycles do not set it in the
algorithmic CU.

Implemented instructions (all 151 NMOS opcodes):
    NOP, CLC, SEC, CLD, SED, CLI, SEI, CLV, INX, INY, DEX, DEY,
    TAX, TAY, TXA, TYA, TXS, TSX, PHA, PHP, PLA, PLP, JSR, RTS, BRK, RTI
    LDA/LDX/LDY and CMP/CPX/CPY     #imm, zp, abs
    STA/STX/STY                     zp, abs
    ADC/SBC/AND/ORA/EOR             #imm, zp, zp,X, abs
    BIT                             zp, abs
    INC/DEC                         zp, zp,X, abs
    LDA/LDY/STA/STY/CMP zp,X, LDX/STX zp,Y, JMP abs, JMP (ind)
    LDA/STA/ADC/SBC/AND/ORA/EOR/CMP abs,X, abs,Y, (zp,X), (zp),Y
    LDY/INC/DEC                     abs,X
    LDX                             abs,Y
    ASL/LSR/ROL/ROR                 A, zp, zp,X, abs, abs,X
    BEQ, BNE, BCC, BCS, BMI, BPL, BVC, BVS

States (one state = one clock() call of the algorithmic CU):

    S_RESET, S_FETCH0..3        resetCycle(), fetchIR()
    S_DECODE                    q_IR valid; first cycle of every instruction
    S_RETIRE                    'retired += 1; yield' in run()
    S_HALT                      unknown (illegal) opcode
    S_PC_INC, S_PC_CHK, S_PC_HI incPC(); continues at ret_state
    S_OPR0..3                   fetch byte at PC -> A/X/Y/MBR  (fetchA/X/Y/MBR)
    S_ADL0..3, S_ADH0..3        fetch byte at PC -> MAR_lo / MAR_hi
    S_ZPR0..3                   fetch byte at 00:MAR_lo -> A/X/Y/MBR  (fetchZP_*)
    S_NZ0..1                    saveFlagsA/X/Y()
    S_ALU0..1, S_BIT2           aluCMP/ADD/SUB/AND/OR/XOR_MBR(), aluBIT_MBR()
    S_IDX0..8                   addX_to_MAR(), addY_to_MAR()
    S_IND0..1                   incMAR_lo()
    S_IND2..5                   fetchZP_MAR_hi(); JMP (ind), BRK: fetchMAR_PC_hi()
    S_IND6..7                   transferMBR_to_MAR_lo()
    S_RMW0..1                   incMBR(), decMBR()
    S_ST0..1                    storeA/X/Y/MBR(), storeA/X/Y/MBR_ZP()
    S_LDM0..3                   fetchMAR_X/Y/MBR/PC_lo(); fetchMAR_A() skips S_LDM2
    S_JMP0..2                   transferMAR_to_PC()
    S_FLAG1                     2nd cycle of CLC/SEC/CLD/SED/CLI/SEI/CLV
    S_INXY1                     2nd cycle of incX()/incY()/decX()/decY()
    S_TR0..1                    register transfers (transferX_to_S() ...)
    S_PSH1, S_DSP0..1           pushA()/pushP() 2nd cycle, decSP()
    S_ISP1, S_POP0..3           incSP() 2nd cycle, popA()/popMBR()
    S_JSR0..7                   pushPC_hi(), pushPC_lo()  (JSR, BRK)
    S_RTS0..10                  popPC_lo(), popPC_hi()  (RTS, RTI)
    S_RTI0                      incSP() 1st cycle of the RTI popPC_lo()
    S_RFL0..1                   restoreFlags()  (PLP, RTI)
    S_PSHP                      pushP() 1st cycle  (BRK)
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
    RTS          DECODE(SP+1) RTS0..10 incPC RETIRE
    RTI          DECODE(SP+1) ISP1 POP0..3 (P) RFL0 RFL1 RTI0 RTS0..10 RETIRE
    BRK          DECODE(PC+1) .. incPC JSR0..7 PSHP PSH1 DSP0 DSP1 INT0 INT1
                     VEC0..3 LDM0..3 (PC_lo) IND0..5 (PC_hi) RETIRE
    #imm         DECODE(PC+1) .. OPR0..3 (NZ0 NZ1 | ALU0 ALU1) incPC RETIRE
    CPX/CPY #imm DECODE(PC+1) .. SAVEA0 SAVEA1 TR0 TR1 OPR0..3 ALU0 ALU1
                     RESTA0 RESTA1 incPC RETIRE
    zp           DECODE(PC+1) .. ADL0..3 <access>
    zp,X  zp,Y   DECODE(PC+1) .. ADL0..3 IDX0..8 <access>
    abs          DECODE(PC+1) .. ADL0..3 incPC ADH0..3 <access>
    abs,X  abs,Y DECODE(PC+1) .. ADL0..3 incPC ADH0..3 IDX0..8 <access>
    (zp,X)       DECODE(PC+1) .. ADL0..3 IDX0..8 ZPR0..3 IND0..7 <access>
    (zp),Y       DECODE(PC+1) .. ADL0..3 ZPR0..3 IND0..7 IDX0..8 <access>
                     (ZPR0..3: pointer low byte -> MBR)
    <access>     (read = ZPR0..3 in zero page, LDM0..3 otherwise;
                  LDA and shifts from MAR: LDM0 LDM1 LDM3)
        store    ST0 ST1 incPC RETIRE
        load     read NZ0 NZ1 incPC RETIRE
        ALU op   read ALU0 ALU1 [BIT2] incPC RETIRE
        CPX,CPY  read SAVEA0 SAVEA1 TR0 TR1 ALU0 ALU1 RESTA0 RESTA1 incPC RETIRE
                     (zp: A is saved in MAR_hi, otherwise in MAR_lo)
        INC,DEC  read RMW0 RMW1 ST0 ST1 incPC RETIRE
                     (INC abs: the last incPC is done before the read)
        shifts   SAVEA0 SAVEA1 read [CLRC0 CLRC1] SH0 SH1 ST0 ST1
                     RESTA0 RESTA1 incPC RETIRE
                     (A is saved in MAR_hi in zero page, in MBR for abs, abs,X;
                     the operand is read into A; CLRC only in LSR)
        JMP abs  JMP0..2 RETIRE
        JMP ind  LDM0..3 (PC_lo) IND0..5 (PC_hi) RETIRE
        JSR      JSR0..7 JMP0..2 RETIRE
    Bcc          DECODE(PC+1) .. OPR0..3 incPC BR_TEST
                     not taken: BR_TEST is the retire cycle
                     taken: BR_TEST SAVEA1 BR_PCA0 .. RESTA0 RESTA1 RETIRE

Deviations from ControlUnit6502Algorithmic:
  * an unknown opcode raises an exception in the algorithmic CU; here the FSM
    goes to S_HALT (an exception cannot be synthesized)
  * fetchMAR_A() leaves mem_read = 1 until the next fetchIR(); here mem_read
    returns to 0 in S_LDM3, as in fetchMAR_X/Y/MBR(). Same number of cycles.
    In the shifts abs and abs,X this is needed for the result to be written:
    the memory ignores a write while mem_read = 1.
  * ASL, LSR and ROR abs and abs,X: the algorithmic CU saves A on the stack
    (pushA(), popA()), which writes $0100+SP and gives wrong results when the
    operand is at $0100+SP. Here they use the ROL abs sequence instead: A is
    saved in MBR (transferA_to_MBR(), fetchMAR_A(), shift, storeA(),
    transferMBR_to_A()), with clearC() before the shift in LSR. The stack is
    not accessed, and the cycles differ from the algorithmic CU.
  * the instruction trace is printed by @py4hw.do_not_synthesize functions,
    which are not transpiled

Rules imposed by the py4hw transpiler (verified on py4hw 03bc66a):
  * all the logic is inside clock(): no helper-method calls, no while/for;
    nested functions decorated with @py4hw.do_not_synthesize are simulation
    only and are left out of the generated Verilog
  * wires are accessed as self.status['name'].get() and
    self.control['name'].prepare(v) (a port is added for every key)
  * constants are module-level ints, or opcodes from instruction_decode,
    copied in __init__ as self.NAME = ...
    (class attributes or bare module names become uninitialized integers)
  * match/case only with value patterns (no '|' patterns)
  
"""
import py4hw
from punxa_6502.alu import ALU
import punxa_6502.instruction_decode as id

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
S_SAVEA1     = 44     # transferA_to_MAR_lo/MAR_hi/MBR() 2nd cycle (save A)
S_BR_PCA0    = 45     # addMBR_to_PC(): PC_lo -> A
S_BR_PCA1    = 46
S_BR_SIGN    = 47     # addMBR_to_PC(): ALU = MBR to test the sign
S_BR_ADD     = 48     # addMBR_to_PC(): PC_lo = A + MBR
S_BR_NEG     = 49     # negative offset: no carry -> PC_hi - 1
S_BR_POS     = 50     # positive offset: carry -> PC_hi + 1
S_BR_HI      = 51     # last cycle after the PC_hi adjust
S_RESTA0     = 52     # transferMAR_lo/MAR_hi/MBR_to_A() (restore A)
S_RESTA1     = 53
S_SAVEA0     = 54     # transferA_to_MAR_lo/MAR_hi/MBR() 1st cycle (save A)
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
S_IND0       = 76     # MAR_lo = MAR_lo + 1 (pointer lo in MBR)
S_IND1       = 77
S_IND2       = 78     # MAR_hi = mem[00:MAR_lo]
S_IND3       = 79
S_IND4       = 80
S_IND5       = 81
S_IND6       = 82     # MAR_lo = MBR
S_IND7       = 83
S_JSR0       = 84     # mem[01:SP] = PC_hi
S_JSR1       = 85
S_JSR2       = 86     # SP = SP - 1
S_JSR3       = 87
S_JSR4       = 88     # mem[01:SP] = PC_lo
S_JSR5       = 89
S_JSR6       = 90     # SP = SP - 1
S_JSR7       = 91
S_RTS0       = 92     # incSP() 2nd cycle (the 1st one is done in DECODE or RTI0)
S_RTS1       = 93     # PC_lo: read mem[01:SP]
S_RTS2       = 94
S_RTS3       = 95     # PC_lo = read_data
S_RTS4       = 96
S_RTS5       = 97     # SP = SP + 1
S_RTS6       = 98
S_RTS7       = 99     # PC_hi: read mem[01:SP]
S_RTS8       = 100
S_RTS9       = 101    # PC_hi = read_data
S_RTS10      = 102    # then incPC (RTS)
S_RFL0       = 103    # PLP, RTI: restoreFlags(), flags = MBR
S_RFL1       = 104
S_CLRC0      = 105    # LSR: clearC(), C = 0
S_CLRC1      = 106
S_SH0        = 107    # shift / rotate A (aluASL/ROL/ROR_A)
S_SH1        = 108
S_RTI0       = 109    # RTI: incSP() 1st cycle, then S_RTS0..10 pull PC
S_PSHP       = 110    # BRK: pushP()
S_INT0       = 111    # BRK: setI()
S_INT1       = 112
S_VEC0       = 113    # BRK: loadVector_to_MAR(), MAR = $FFFF
S_VEC1       = 114
S_VEC2       = 115    # MAR_lo - 1: MAR = $FFFE
S_VEC3       = 116
S_WWAIT      = 117    # Wait for resp after Write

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





class ControlUnit6502Behavioral(py4hw.Logic):

    def __init__(self, parent, name: str, reset, status, control):
        super().__init__(parent, name)

        self.reset = self.addIn('reset', reset)

        # one attribute per port, attribute name == port name
        for key in status.keys():
            self.addIn(key, status[key])
        for key in control.keys():
            self.addOut(key, control[key])

        self.status = status
        self.control = control
        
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
        self.S_IND0 = S_IND0
        self.S_IND1 = S_IND1
        self.S_IND2 = S_IND2
        self.S_IND3 = S_IND3
        self.S_IND4 = S_IND4
        self.S_IND5 = S_IND5
        self.S_IND6 = S_IND6
        self.S_IND7 = S_IND7
        self.S_JSR0 = S_JSR0
        self.S_JSR1 = S_JSR1
        self.S_JSR2 = S_JSR2
        self.S_JSR3 = S_JSR3
        self.S_JSR4 = S_JSR4
        self.S_JSR5 = S_JSR5
        self.S_JSR6 = S_JSR6
        self.S_JSR7 = S_JSR7
        self.S_RTS0 = S_RTS0
        self.S_RTS1 = S_RTS1
        self.S_RTS2 = S_RTS2
        self.S_RTS3 = S_RTS3
        self.S_RTS4 = S_RTS4
        self.S_RTS5 = S_RTS5
        self.S_RTS6 = S_RTS6
        self.S_RTS7 = S_RTS7
        self.S_RTS8 = S_RTS8
        self.S_RTS9 = S_RTS9
        self.S_RTS10 = S_RTS10
        self.S_RFL0 = S_RFL0
        self.S_RFL1 = S_RFL1
        self.S_CLRC0 = S_CLRC0
        self.S_CLRC1 = S_CLRC1
        self.S_SH0 = S_SH0
        self.S_SH1 = S_SH1
        self.S_RTI0 = S_RTI0
        self.S_PSHP = S_PSHP
        self.S_INT0 = S_INT0
        self.S_INT1 = S_INT1
        self.S_VEC0 = S_VEC0
        self.S_VEC1 = S_VEC1
        self.S_VEC2 = S_VEC2
        self.S_VEC3 = S_VEC3
        self.S_WWAIT = S_WWAIT
        
        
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

        self.OPCODE_ADC_ABSX =  id.OPCODE_ADC_ABSX
        self.OPCODE_ADC_ABSY =  id.OPCODE_ADC_ABSY
        self.OPCODE_ADC_INDX =  id.OPCODE_ADC_INDX
        self.OPCODE_ADC_INDY =  id.OPCODE_ADC_INDY
        self.OPCODE_CLC =       id.OPCODE_CLC
        self.OPCODE_CMP_ABSX =  id.OPCODE_CMP_ABSX
        self.OPCODE_CMP_ABSY =  id.OPCODE_CMP_ABSY
        self.OPCODE_CMP_INDX =  id.OPCODE_CMP_INDX
        self.OPCODE_CMP_INDY =  id.OPCODE_CMP_INDY
        self.OPCODE_JSR_ABS =   id.OPCODE_JSR_ABS
        self.OPCODE_LDA_INDY =  id.OPCODE_LDA_INDY
        self.OPCODE_NOP =       id.OPCODE_NOP
        self.OPCODE_STA_INDY =  id.OPCODE_STA_INDY

        self.OPCODE_RTS =       id.OPCODE_RTS
        
        self.OPCODE_SEC =       id.OPCODE_SEC
        self.OPCODE_CLD = id.OPCODE_CLD
        self.OPCODE_SED = id.OPCODE_SED
        self.OPCODE_CLI = id.OPCODE_CLI
        self.OPCODE_SEI = id.OPCODE_SEI
        self.OPCODE_INX = id.OPCODE_INX
        self.OPCODE_INY = id.OPCODE_INY
        self.OPCODE_TXS = id.OPCODE_TXS
        self.OPCODE_TSX = id.OPCODE_TSX
        self.OPCODE_TAX = id.OPCODE_TAX
        self.OPCODE_TAY = id.OPCODE_TAY
        self.OPCODE_TXA = id.OPCODE_TXA
        self.OPCODE_TYA = id.OPCODE_TYA
        self.OPCODE_PHA = id.OPCODE_PHA
        self.OPCODE_PHP = id.OPCODE_PHP
        self.OPCODE_PLA = id.OPCODE_PLA
        self.OPCODE_CPX_IMM = id.OPCODE_CPX_IMM
        self.OPCODE_CPY_IMM = id.OPCODE_CPY_IMM
        self.OPCODE_STA_ZP = id.OPCODE_STA_ZP
        self.OPCODE_STX_ZP = id.OPCODE_STX_ZP
        self.OPCODE_STY_ZP = id.OPCODE_STY_ZP
        self.OPCODE_LDA_IMM = id.OPCODE_LDA_IMM
        self.OPCODE_LDX_IMM = id.OPCODE_LDX_IMM
        self.OPCODE_LDY_IMM = id.OPCODE_LDY_IMM
        self.OPCODE_CMP_IMM = id.OPCODE_CMP_IMM
        self.OPCODE_ADC_IMM = id.OPCODE_ADC_IMM
        self.OPCODE_LDA_ABS = id.OPCODE_LDA_ABS
        self.OPCODE_STA_ABS = id.OPCODE_STA_ABS
        self.OPCODE_STX_ABS = id.OPCODE_STX_ABS
        self.OPCODE_STY_ABS = id.OPCODE_STY_ABS
        self.OPCODE_JMP_ABS = id.OPCODE_JMP_ABS
        self.OPCODE_BEQ_REL = id.OPCODE_BEQ_REL
        self.OPCODE_BNE_REL = id.OPCODE_BNE_REL
        self.OPCODE_BCC_REL = id.OPCODE_BCC_REL
        self.OPCODE_BCS_REL = id.OPCODE_BCS_REL
        self.OPCODE_BMI_REL = id.OPCODE_BMI_REL
        self.OPCODE_BPL_REL = id.OPCODE_BPL_REL
        self.OPCODE_BVC_REL = id.OPCODE_BVC_REL
        self.OPCODE_BVS_REL = id.OPCODE_BVS_REL
        self.OPCODE_CLV = id.OPCODE_CLV
        self.OPCODE_DEX = id.OPCODE_DEX
        self.OPCODE_DEY = id.OPCODE_DEY
        self.OPCODE_AND_IMM = id.OPCODE_AND_IMM
        self.OPCODE_ORA_IMM = id.OPCODE_ORA_IMM
        self.OPCODE_EOR_IMM = id.OPCODE_EOR_IMM
        self.OPCODE_LDA_ZP = id.OPCODE_LDA_ZP
        self.OPCODE_LDX_ZP = id.OPCODE_LDX_ZP
        self.OPCODE_LDY_ZP = id.OPCODE_LDY_ZP
        self.OPCODE_CMP_ZP = id.OPCODE_CMP_ZP
        self.OPCODE_CPX_ZP = id.OPCODE_CPX_ZP
        self.OPCODE_CPY_ZP = id.OPCODE_CPY_ZP
        self.OPCODE_SBC_IMM = id.OPCODE_SBC_IMM
        self.OPCODE_ADC_ZP = id.OPCODE_ADC_ZP
        self.OPCODE_SBC_ZP = id.OPCODE_SBC_ZP
        self.OPCODE_AND_ZP = id.OPCODE_AND_ZP
        self.OPCODE_ORA_ZP = id.OPCODE_ORA_ZP
        self.OPCODE_EOR_ZP = id.OPCODE_EOR_ZP
        self.OPCODE_BIT_ZP = id.OPCODE_BIT_ZP
        self.OPCODE_INC_ZP = id.OPCODE_INC_ZP
        self.OPCODE_DEC_ZP = id.OPCODE_DEC_ZP
        self.OPCODE_LDA_ZPX = id.OPCODE_LDA_ZPX
        self.OPCODE_LDY_ZPX = id.OPCODE_LDY_ZPX
        self.OPCODE_STA_ZPX = id.OPCODE_STA_ZPX
        self.OPCODE_STY_ZPX = id.OPCODE_STY_ZPX
        self.OPCODE_ADC_ZPX = id.OPCODE_ADC_ZPX
        self.OPCODE_SBC_ZPX = id.OPCODE_SBC_ZPX
        self.OPCODE_AND_ZPX = id.OPCODE_AND_ZPX
        self.OPCODE_ORA_ZPX = id.OPCODE_ORA_ZPX
        self.OPCODE_EOR_ZPX = id.OPCODE_EOR_ZPX
        self.OPCODE_CMP_ZPX = id.OPCODE_CMP_ZPX
        self.OPCODE_INC_ZPX = id.OPCODE_INC_ZPX
        self.OPCODE_DEC_ZPX = id.OPCODE_DEC_ZPX
        self.OPCODE_LDX_ZPY = id.OPCODE_LDX_ZPY
        self.OPCODE_STX_ZPY = id.OPCODE_STX_ZPY
        self.OPCODE_LDX_ABS = id.OPCODE_LDX_ABS
        self.OPCODE_LDY_ABS = id.OPCODE_LDY_ABS
        self.OPCODE_ADC_ABS = id.OPCODE_ADC_ABS
        self.OPCODE_SBC_ABS = id.OPCODE_SBC_ABS
        self.OPCODE_AND_ABS = id.OPCODE_AND_ABS
        self.OPCODE_ORA_ABS = id.OPCODE_ORA_ABS
        self.OPCODE_EOR_ABS = id.OPCODE_EOR_ABS
        self.OPCODE_CMP_ABS = id.OPCODE_CMP_ABS
        self.OPCODE_CPX_ABS = id.OPCODE_CPX_ABS
        self.OPCODE_CPY_ABS = id.OPCODE_CPY_ABS
        self.OPCODE_BIT_ABS = id.OPCODE_BIT_ABS
        self.OPCODE_INC_ABS = id.OPCODE_INC_ABS
        self.OPCODE_DEC_ABS = id.OPCODE_DEC_ABS
        self.OPCODE_LDA_ABSX = id.OPCODE_LDA_ABSX
        self.OPCODE_LDA_ABSY = id.OPCODE_LDA_ABSY
        self.OPCODE_LDX_ABSY = id.OPCODE_LDX_ABSY
        self.OPCODE_LDY_ABSX = id.OPCODE_LDY_ABSX
        self.OPCODE_STA_ABSX = id.OPCODE_STA_ABSX
        self.OPCODE_STA_ABSY = id.OPCODE_STA_ABSY
        self.OPCODE_SBC_ABSX = id.OPCODE_SBC_ABSX
        self.OPCODE_SBC_ABSY = id.OPCODE_SBC_ABSY
        self.OPCODE_AND_ABSX = id.OPCODE_AND_ABSX
        self.OPCODE_AND_ABSY = id.OPCODE_AND_ABSY
        self.OPCODE_ORA_ABSX = id.OPCODE_ORA_ABSX
        self.OPCODE_ORA_ABSY = id.OPCODE_ORA_ABSY
        self.OPCODE_EOR_ABSX = id.OPCODE_EOR_ABSX
        self.OPCODE_EOR_ABSY = id.OPCODE_EOR_ABSY
        self.OPCODE_INC_ABSX = id.OPCODE_INC_ABSX
        self.OPCODE_DEC_ABSX = id.OPCODE_DEC_ABSX
        self.OPCODE_LDA_INDX = id.OPCODE_LDA_INDX
        self.OPCODE_STA_INDX = id.OPCODE_STA_INDX
        self.OPCODE_SBC_INDX = id.OPCODE_SBC_INDX
        self.OPCODE_SBC_INDY = id.OPCODE_SBC_INDY
        self.OPCODE_AND_INDX = id.OPCODE_AND_INDX
        self.OPCODE_AND_INDY = id.OPCODE_AND_INDY
        self.OPCODE_ORA_INDX = id.OPCODE_ORA_INDX
        self.OPCODE_ORA_INDY = id.OPCODE_ORA_INDY
        self.OPCODE_EOR_INDX = id.OPCODE_EOR_INDX
        self.OPCODE_EOR_INDY = id.OPCODE_EOR_INDY
        self.OPCODE_PLP = id.OPCODE_PLP
        self.OPCODE_JMP_IND = id.OPCODE_JMP_IND
        self.OPCODE_ASL_ACC = id.OPCODE_ASL_ACC
        self.OPCODE_ASL_ZP = id.OPCODE_ASL_ZP
        self.OPCODE_ASL_ZPX = id.OPCODE_ASL_ZPX
        self.OPCODE_ASL_ABS = id.OPCODE_ASL_ABS
        self.OPCODE_ASL_ABSX = id.OPCODE_ASL_ABSX
        self.OPCODE_LSR_ACC = id.OPCODE_LSR_ACC
        self.OPCODE_LSR_ZP = id.OPCODE_LSR_ZP
        self.OPCODE_LSR_ZPX = id.OPCODE_LSR_ZPX
        self.OPCODE_LSR_ABS = id.OPCODE_LSR_ABS
        self.OPCODE_LSR_ABSX = id.OPCODE_LSR_ABSX
        self.OPCODE_ROL_ACC = id.OPCODE_ROL_ACC
        self.OPCODE_ROL_ZP = id.OPCODE_ROL_ZP
        self.OPCODE_ROL_ZPX = id.OPCODE_ROL_ZPX
        self.OPCODE_ROL_ABS = id.OPCODE_ROL_ABS
        self.OPCODE_ROL_ABSX = id.OPCODE_ROL_ABSX
        self.OPCODE_ROR_ACC = id.OPCODE_ROR_ACC
        self.OPCODE_ROR_ZP = id.OPCODE_ROR_ZP
        self.OPCODE_ROR_ZPX = id.OPCODE_ROR_ZPX
        self.OPCODE_ROR_ABS = id.OPCODE_ROR_ABS
        self.OPCODE_ROR_ABSX = id.OPCODE_ROR_ABSX
        self.OPCODE_BRK = id.OPCODE_BRK
        self.OPCODE_RTI = id.OPCODE_RTI

        # FSM registers
        self.state = 0
        self.ret_state = 0      # where a shared sequence (incPC) continues

        # retired instruction counter (simulation API)
        self.retired = 0

    def getRetiredInstructions(self):
        return self.retired

    def clock(self):
        ir = self.status['q_IR'].get()

        # ---------------- predecode: operation and addressing mode ----------
        is_lda = (ir == self.OPCODE_LDA_IMM or ir == self.OPCODE_LDA_ABS or ir == self.OPCODE_LDA_ZP
                or ir == self.OPCODE_LDA_ZPX or ir == self.OPCODE_LDA_INDY
                or ir == self.OPCODE_LDA_ABSX or ir == self.OPCODE_LDA_ABSY
                or ir == self.OPCODE_LDA_INDX)
        is_ldx = (ir == self.OPCODE_LDX_IMM or ir == self.OPCODE_LDX_ZP or ir == self.OPCODE_LDX_ZPY
                or ir == self.OPCODE_LDX_ABS or ir == self.OPCODE_LDX_ABSY)
        is_ldy = (ir == self.OPCODE_LDY_IMM or ir == self.OPCODE_LDY_ZP or ir == self.OPCODE_LDY_ZPX
                or ir == self.OPCODE_LDY_ABS or ir == self.OPCODE_LDY_ABSX)
        is_sta = (ir == self.OPCODE_STA_ZP or ir == self.OPCODE_STA_ABS 
                  or ir == self.OPCODE_STA_ZPX or ir == self.OPCODE_STA_INDY
                  or ir == self.OPCODE_STA_ABSX or ir == self.OPCODE_STA_ABSY
                  or ir == self.OPCODE_STA_INDX)
        is_stx = (ir == self.OPCODE_STX_ZP or ir == self.OPCODE_STX_ABS or ir == self.OPCODE_STX_ZPY)
        is_sty = (ir == self.OPCODE_STY_ZP or ir == self.OPCODE_STY_ABS or ir == self.OPCODE_STY_ZPX)
        
        is_adc = (ir == self.OPCODE_ADC_IMM or ir == self.OPCODE_ADC_ZP 
                  or ir == self.OPCODE_ADC_ZPX or ir == self.OPCODE_ADC_ABS 
                  or ir == self.OPCODE_ADC_ABSX or ir == self.OPCODE_ADC_ABSY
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
                  or ir == self.OPCODE_CMP_ABS or ir == self.OPCODE_CMP_ABSX
                  or ir == self.OPCODE_CMP_ABSY or ir == self.OPCODE_CMP_INDX 
                  or ir == self.OPCODE_CMP_INDY)
        
        is_cpx = (ir == self.OPCODE_CPX_IMM or ir == self.OPCODE_CPX_ZP or ir == self.OPCODE_CPX_ABS)
        is_cpy = (ir == self.OPCODE_CPY_IMM or ir == self.OPCODE_CPY_ZP or ir == self.OPCODE_CPY_ABS)
        is_bit = (ir == self.OPCODE_BIT_ZP or ir == self.OPCODE_BIT_ABS)
        is_inc = (ir == self.OPCODE_INC_ZP or ir == self.OPCODE_INC_ZPX or ir == self.OPCODE_INC_ABS
                or ir == self.OPCODE_INC_ABSX)
        is_dec = (ir == self.OPCODE_DEC_ZP or ir == self.OPCODE_DEC_ZPX or ir == self.OPCODE_DEC_ABS
                or ir == self.OPCODE_DEC_ABSX)
        is_asl = (ir == self.OPCODE_ASL_ACC or ir == self.OPCODE_ASL_ZP or ir == self.OPCODE_ASL_ZPX
                or ir == self.OPCODE_ASL_ABS or ir == self.OPCODE_ASL_ABSX)
        is_lsr = (ir == self.OPCODE_LSR_ACC or ir == self.OPCODE_LSR_ZP or ir == self.OPCODE_LSR_ZPX
                or ir == self.OPCODE_LSR_ABS or ir == self.OPCODE_LSR_ABSX)
        is_rol = (ir == self.OPCODE_ROL_ACC or ir == self.OPCODE_ROL_ZP or ir == self.OPCODE_ROL_ZPX
                or ir == self.OPCODE_ROL_ABS or ir == self.OPCODE_ROL_ABSX)
        is_ror = (ir == self.OPCODE_ROR_ACC or ir == self.OPCODE_ROR_ZP or ir == self.OPCODE_ROR_ZPX
                or ir == self.OPCODE_ROR_ABS or ir == self.OPCODE_ROR_ABSX)
        is_shift = (is_asl or is_lsr or is_rol or is_ror)
        m_acc = (ir == self.OPCODE_ASL_ACC or ir == self.OPCODE_LSR_ACC or ir == self.OPCODE_ROL_ACC
                or ir == self.OPCODE_ROR_ACC)
        is_branch = (ir == self.OPCODE_BEQ_REL or ir == self.OPCODE_BNE_REL or ir == self.OPCODE_BCC_REL
                or ir == self.OPCODE_BCS_REL or ir == self.OPCODE_BMI_REL or ir == self.OPCODE_BPL_REL
                or ir == self.OPCODE_BVC_REL or ir == self.OPCODE_BVS_REL)
        is_transfer = (ir == self.OPCODE_TXS or ir == self.OPCODE_TSX or ir == self.OPCODE_TAX
                or ir == self.OPCODE_TAY or ir == self.OPCODE_TXA or ir == self.OPCODE_TYA)
        is_load = (is_lda or is_ldx or is_ldy)
        is_store = (is_sta or is_stx or is_sty)
        is_cpxy = (is_cpx or is_cpy)
        is_rmw = (is_inc or is_dec)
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
        m_indx = (ir == self.OPCODE_LDA_INDX or ir == self.OPCODE_STA_INDX or ir == self.OPCODE_ADC_INDX
                or ir == self.OPCODE_SBC_INDX or ir == self.OPCODE_AND_INDX or ir == self.OPCODE_ORA_INDX
                or ir == self.OPCODE_EOR_INDX or ir == self.OPCODE_CMP_INDX)
        m_indy = (ir == self.OPCODE_LDA_INDY or ir == self.OPCODE_STA_INDY or ir == self.OPCODE_ADC_INDY
                or ir == self.OPCODE_SBC_INDY or ir == self.OPCODE_AND_INDY or ir == self.OPCODE_ORA_INDY
                or ir == self.OPCODE_EOR_INDY or ir == self.OPCODE_CMP_INDY)
        m_zpage = (m_zp or m_zpx or m_zpy or m_indx or m_indy)
        
        
        m_absx = (ir == self.OPCODE_LDA_ABSX or ir == self.OPCODE_LDY_ABSX or ir == self.OPCODE_STA_ABSX
                or ir == self.OPCODE_ADC_ABSX or ir == self.OPCODE_SBC_ABSX or ir == self.OPCODE_AND_ABSX
                or ir == self.OPCODE_ORA_ABSX or ir == self.OPCODE_EOR_ABSX or ir == self.OPCODE_CMP_ABSX
                or ir == self.OPCODE_INC_ABSX or ir == self.OPCODE_DEC_ABSX or ir == self.OPCODE_ROL_ABSX
                or ir == self.OPCODE_ASL_ABSX or ir == self.OPCODE_LSR_ABSX or ir == self.OPCODE_ROR_ABSX)
        m_absy = (ir == self.OPCODE_LDA_ABSY or ir == self.OPCODE_LDX_ABSY or ir == self.OPCODE_STA_ABSY
                or ir == self.OPCODE_ADC_ABSY or ir == self.OPCODE_SBC_ABSY or ir == self.OPCODE_AND_ABSY
                or ir == self.OPCODE_ORA_ABSY or ir == self.OPCODE_EOR_ABSY or ir == self.OPCODE_CMP_ABSY)
        
        m_absidx = (m_absx or m_absy)
        m_abs = (ir == self.OPCODE_LDA_ABS or ir == self.OPCODE_STA_ABS or ir == self.OPCODE_STX_ABS
                or ir == self.OPCODE_STY_ABS or ir == self.OPCODE_JMP_ABS or ir == self.OPCODE_LDX_ABS
                or ir == self.OPCODE_LDY_ABS or ir == self.OPCODE_ADC_ABS or ir == self.OPCODE_SBC_ABS
                or ir == self.OPCODE_AND_ABS or ir == self.OPCODE_ORA_ABS or ir == self.OPCODE_EOR_ABS
                or ir == self.OPCODE_CMP_ABS or ir == self.OPCODE_CPX_ABS or ir == self.OPCODE_CPY_ABS
                or ir == self.OPCODE_BIT_ABS or ir == self.OPCODE_INC_ABS or ir == self.OPCODE_DEC_ABS
                or ir == self.OPCODE_JSR_ABS or ir == self.OPCODE_JMP_IND or ir == self.OPCODE_ROL_ABS
                or ir == self.OPCODE_ASL_ABS or ir == self.OPCODE_LSR_ABS or ir == self.OPCODE_ROR_ABS
                or m_absidx)
        # PC is loaded from the address in MAR (JMP pointer, BRK vector)
        m_pcind = (ir == self.OPCODE_JMP_IND or ir == self.OPCODE_BRK)

        # ---------------- default control word ------------------------------
        v_mem_read = 0
        v_mem_write = 0
        v_sel_memory = self.control['sel_memory'].get()    # keeps the selected address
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

        # ---------------- debugging output (simulation only) ----------------
        # debug_fetch (S_FETCH0) prints the PC and debug_decode (S_DECODE) the
        # opcode. debug_operand records each operand byte in the cycle it is on
        # the databus (S_OPR3, S_ADL3, S_ADH3), and debug_retire prints the
        # instruction and its results in the retire cycle (S_RETIRE, or
        # S_BR_TEST for a branch not taken). These two are defined here
        # because they are called from more than one state. _debug_pc and
        # _debug_ops are created by debug_fetch, not in __init__, where every
        # attribute becomes a Verilog variable.
        @py4hw.do_not_synthesize
        def debug_operand():
            self._debug_ops.append(self.parent.children['datapath']._wires['databus'].get())

        @py4hw.do_not_synthesize
        def debug_write():
            # value being written to memory (STx, INC, DEC, shifts)
            self._debug_wdata = self.parent.children['datapath']._wires['databus'].get()
            
        @py4hw.do_not_synthesize
        def debug_retire(taken):
            # taken: for a branch, whether it was taken
            dp = self.parent.children['datapath']._wires
            r = lambda name: dp['q_' + name].get()
            f = lambda names: ' '.join(f'{n}={self.status["q_" + n].get()}' for n in names)
    
            mn, mode = id.ins_to_str(ir)
            b = self._debug_ops
            pc = r('PC')
            sp = r('SP')
            stack = lambda offset: 0x0100 | ((sp + offset) & 0xFF)
    
            stored = {'STA': 'A', 'STX': 'X', 'STY': 'Y'}
            loaded = {'LDA': 'A', 'LDX': 'X', 'LDY': 'Y'}
            compared = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}
            shifts = ('ASL', 'LSR', 'ROL', 'ROR')
            branch = {'BCC': 'C', 'BCS': 'C', 'BNE': 'Z', 'BEQ': 'Z',
                      'BPL': 'N', 'BMI': 'N', 'BVC': 'V', 'BVS': 'V'}
    
            # value read from memory (or immediate), before the operation
            w = None
            if mn in loaded:
                w = r(loaded[mn])
            elif mn in compared or mn in ('ADC', 'SBC', 'AND', 'ORA', 'EOR', 'BIT'):
                w = r('MBR')
            elif mn == 'INC':
                w = (self._debug_wdata - 1) & 0xFF
            elif mn == 'DEC':
                w = (self._debug_wdata + 1) & 0xFF
            elif mn in shifts and mode != id.ADDRESSING_ACCUMULATOR:
                # rebuild the original operand from the result and the carry
                res, c = self._debug_wdata, self.status['q_C'].get()
                if mn in ('ASL', 'ROL'):
                    w = (res >> 1) | (c << 7)
                else:
                    w = ((res << 1) & 0xFF) | c
    
            # operand text (ws), effective address (add), memory text (ms)
            ws = ''
            ms = ''
            add = 0
            if mode == id.ADDRESSING_IMMEDIATE:
                ws = f'#{b[0]:02X}'
            elif mode == id.ADDRESSING_ZEROPAGE:
                add = b[0]
                ws = f'${add:02X}  '
                ms = f'[{add:04X}]'
            elif mode in (id.ADDRESSING_ZEROPAGEX, id.ADDRESSING_ZEROPAGEY):
                i = 'X' if mode == id.ADDRESSING_ZEROPAGEX else 'Y'
                add = (b[0] + r(i)) & 0xFF
                ws = f'${b[0]:02X},{i}'
                ms = f'[{b[0]:04X}+{r(i):02X}]'
            elif mode == id.ADDRESSING_ABSOLUTE:
                add = b[0] | b[1] << 8
                ws = f'{add:04X}'
                ms = f'[{add:04X}]'
            elif mode in (id.ADDRESSING_ABSOLUTEX, id.ADDRESSING_ABSOLUTEY):
                i = 'X' if mode == id.ADDRESSING_ABSOLUTEX else 'Y'
                base = b[0] | b[1] << 8
                add = (base + r(i)) & 0xFFFF
                ws = f'{base:04X},{i}'
                ms = f'[{base:04X}+{r(i):02X}]'
            elif mode == id.ADDRESSING_INDIRECTX:
                add = r('MAR')
                ws = f'(${b[0]:02X},X)'
                ms = f'[{b[0]:04X}+{r("X"):02X}]={add:04X}->[{add:04X}]'
            elif mode == id.ADDRESSING_INDIRECTY:
                add = r('MAR')
                ptr = (add - r('Y')) & 0xFFFF
                ws = f'(${b[0]:02X}),Y'
                ms = f'[{b[0]:04X}]={ptr:04X}->[{ptr:04X}+{r("Y"):02X}]'
            ms = f'{ms}={w:02X} ' if (ms and w is not None) else ''
    
            name = f'{mn} {ws}'
            if mn in loaded:
                st = f'{ms}{loaded[mn]}={w:02X} {f("NZ")}'
            elif mn in stored:
                st = f'[{add:04X}]={r(stored[mn]):02X}'
            elif mn == 'ADC':
                st = f'{ms}A={r("A"):02X} {f("CNZD")}'
            elif mn == 'SBC':
                st = f'{ms}A={r("A"):02X} {f("CNZDV")}'
            elif mn in ('AND', 'ORA', 'EOR'):
                st = f'{ms}A={r("A"):02X} {f("NZ")}'
            elif mn in compared:
                st = f'{ms}{f("CNZ")}'
            elif mn == 'BIT':
                st = f'{ms}{f("NVZ")}'
            elif mn in ('INC', 'DEC'):
                sep = ' ' if mn == 'INC' else ''
                name = mn
                st = f'{ms}{sep}[{add:04X}]={self._debug_wdata:02X} {f("NZ")}'
            elif mn in shifts:
                if mode == id.ADDRESSING_ACCUMULATOR:
                    st = f'A={r("A"):02X} {f("CNZ")}'
                else:
                    sep = '' if mn == 'ASL' else ' '
                    st = f'{ms}{sep}[{add:04X}]={self._debug_wdata:02X} {f("CNZ")}'
            elif mn in branch:
                off = b[0] - 256 if b[0] & 0x80 else b[0]
                name = f'{mn} {off:3}'
                st = f'({f(branch[mn])})' + (f' pc={pc:04X}' if taken else '')
            elif mn in ('CLC', 'SEC'):
                name, st = mn, f('C')
            elif mn in ('CLD', 'SED'):
                st = f('D')
            elif mn in ('CLI', 'SEI'):
                st = f('I')
            elif mn == 'CLV':
                st = f('V')
            elif mn in ('INX', 'DEX', 'TAX'):
                st = f'X={r("X"):02X} {f("NZ")}'
            elif mn in ('INY', 'DEY', 'TAY'):
                st = f'Y={r("Y"):02X} {f("NZ")}'
            elif mn in ('TXA', 'TYA'):
                st = f'A={r("A"):02X} {f("NZ")}'
            elif mn == 'TSX':
                st = f'X=0x{r("X"):02X} {f("NZ")}'
            elif mn == 'TXS':
                st = f'SP={sp:02X}'
            elif mn == 'PHA':
                st = f'SP[{stack(1):04X}]={r("A"):02X}'
            elif mn == 'PHP':
                st = f'[{stack(1):04X}]={r("P"):02X} SP={sp:02X}'
            elif mn == 'PLA':
                st = f'[{stack(0):04X}]={r("A"):02X} A={r("A"):02X} {f("NZ")} SP={sp:02X} '
            elif mn == 'PLP':
                st = f'[{stack(0):04X}]={r("MBR"):02X} {f("NVDIZC")} SP={sp:02X}'
            elif mn == 'JMP':
                target = b[0] | b[1] << 8
                name = f'JMP (${target:04X})' if mode == id.ADDRESSING_INDIRECT else f'JMP {target:04X}'
                st = f'pc={pc:04X}'
            elif mn == 'JSR':
                ra = (self._debug_pc + 2) & 0xFFFF
                st = (f'[{stack(2):04X}]={ra >> 8:02X} [{stack(1):04X}]={ra & 0xFF:02X} '
                      f'pc={pc:04X}')
            elif mn == 'RTS':
                ra = (pc - 1) & 0xFFFF
                st = (f'SP[{stack(0):04X}]={ra >> 8:02X} SP[{stack(-1):04X}]={ra & 0xFF:02X} '
                      f'pc={pc:04X}')
            elif mn == 'BRK':
                st = f'pc={pc:04X} SP={sp:02X} {f("I")}'
            elif mn == 'RTI':
                st = f'pc={pc:04X} SP={sp:02X} {f("NVDIZC")}'
            else:
                st = ''
    
            ops = ' '.join(f'{v:02X}' for v in b)
            prefix = f'{self._debug_pc:04X} = {ir:02X} {ops:10} - '
    
            if mn == 'NOP':
                print(prefix + 'NOP')
            elif mn in ('PHA', 'PHP', 'PLA', 'PLP', 'TYA'):
                print(prefix + f'{mn:12} --> {st}')
            else:
                print(prefix + f'{name:12} --> {st}')

        # states that latch read data
        read_latch = (self.state == self.S_FETCH2 or self.state == self.S_OPR2
                or self.state == self.S_ADL2 or self.state == self.S_ADH2
                or self.state == self.S_ZPR2 or self.state == self.S_LDM2
                or self.state == self.S_POP2 or self.state == self.S_RTS3
                or self.state == self.S_RTS9 or self.state == self.S_IND4
                # fetchMAR_A() (LDA, shifts) skips S_LDM2
                or (self.state == self.S_LDM3 and (is_lda or is_shift)))
        read_wait = read_latch and not self.status['mem_resp'].get()
        
        # ---------------- next state and control word -----------------------
        if self.reset.get():
            v_sel_memory = self.MEM_PC
            self.state = self.S_RESET
        elif read_wait:
            # stay in this state and hold the request
            # (sel_memory already keeps its value by default)
            v_mem_read = 1
            v_alu_op = self.control['alu_op'].get()
            if self.state == self.S_LDM3:
                v_sel_databus = self.DATA_MEM
                v_e_A = 1
        else:
            match self.state:
                # ======== reset and fetch ========================================
                case self.S_RESET:
                    # resetCycle(): sel_databus, sel_memory, e_PC_* = 0
                    v_sel_memory = self.MEM_PC
                    self.state = self.S_FETCH0
                case self.S_FETCH0:
                    @py4hw.do_not_synthesize
                    def debug_fetch():
                        pc = self.parent.children['datapath']._wires['q_PC'].get()
                        self._debug_pc = pc
                        self._debug_ops = []
                        if pc in self.parent.inv_symbols.keys():
                            print('{}:'.format(self.parent.inv_symbols[pc]))
                    
                    debug_fetch()
                    
                    # address = PC, start memory read; alu_op is kept (JMP ind)
                    v_alu_op = self.control['alu_op'].get()
                    v_sel_memory = self.MEM_PC
                    v_mem_read = 1
                    self.state = self.S_FETCH1
                case self.S_FETCH1:
                    # memory latency cycle: keep the read active
                    v_alu_op = self.control['alu_op'].get()
                    v_mem_read = 1
                    self.state = self.S_FETCH2
                case self.S_FETCH2:
                    # databus = read_data, load IR
                    v_alu_op = self.control['alu_op'].get()
                    v_sel_databus = self.DATA_MEM
                    v_e_IR = 1
                    self.state = self.S_FETCH3
                case self.S_FETCH3:
                    # IR latches during this cycle; databus back to ALU
                    v_alu_op = self.control['alu_op'].get()
                    v_sel_databus = self.DATA_ALU
                    self.state = self.S_DECODE

                    
                # ======== decode: first cycle of each instruction ================
                case self.S_DECODE:
                    ir = self.status['q_IR'].get()
                    @py4hw.do_not_synthesize
                    def debug_decode():
                        print(f'{ir:02X} ', end='')

                    debug_decode()
                    
                    if (ir == self.OPCODE_NOP or ir == self.OPCODE_BRK or is_transfer or is_branch
                            or m_imm or m_zpage or m_abs):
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
                        elif m_zpage or m_abs:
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
                        v_alu_op = self.control['alu_op'].get()
                        v_d_D = 0
                        v_e_D = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_SED:
                        v_alu_op = self.control['alu_op'].get()
                        v_d_D = 1
                        v_e_D = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_CLI:
                        v_alu_op = self.control['alu_op'].get()
                        v_d_I = 0
                        v_e_I = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_SEI:
                        v_alu_op = self.control['alu_op'].get()
                        v_d_I = 1
                        v_e_I = 1
                        self.state = self.S_FLAG1
                    elif ir == self.OPCODE_CLV:
                        # V = d_V = 0, taken from the CU (sel_V), not the ALU
                        v_alu_op = self.control['alu_op'].get()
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
                        v_alu_op = self.control['alu_op'].get()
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
                    elif ir == self.OPCODE_PLA or ir == self.OPCODE_PLP or ir == self.OPCODE_RTI:
                        # popA() / popMBR() start with incSP(): SP = SP + 1
                        # (RTI: first pop, P)
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_SP = 1
                        v_e_SP = 1
                        self.state = self.S_ISP1
                    elif ir == self.OPCODE_RTS:
                        # popPC() starts with incSP(): SP = SP + 1
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_SP = 1
                        v_e_SP = 1
                        self.state = self.S_RTS0
                    else:
                        # unknown (illegal) opcode
                        @py4hw.do_not_synthesize
                        def debug_halt():
                            print(f'{self._debug_pc:04X} = {ir:02X} - not handled')

                        debug_halt()
                        self.state = self.S_HALT

                # ======== incPC(), shared, returns to ret_state ==================
                case self.S_PC_INC:
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_PC_lo = 1
                    v_e_PC_lo = 1
                    if ir == self.OPCODE_BRK:
                        # BRK only comes here for its second incPC(), then
                        # pushPC_hi(), pushPC_lo() in S_JSR0..7
                        self.ret_state = self.S_JSR0
                    self.state = self.S_PC_CHK
                case self.S_PC_CHK:
                    if self.status['alu_C'].get():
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
                        v_alu_op = self.control['alu_op'].get()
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

                # ======== stack: PHA, PHP, PLA ====================================
                case self.S_PSH1:
                    self.wret = self.S_DSP0
                    self.state = self.S_WWAIT
                case self.S_DSP0:
                    # decSP(): SP = SP - 1
                    v_alu_op = self.ALU_OP_DEC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    self.state = self.S_DSP1
                case self.S_DSP1:
                    v_alu_op = self.ALU_OP_DEC
                    if ir == self.OPCODE_BRK:
                        # after pushP(): setI()
                        self.state = self.S_INT0
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
                case self.S_ISP1:
                    # incSP() 2nd cycle; alu_op = INC is kept by popA()
                    # until saveFlagsA()
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_POP0
                case self.S_POP0:
                    # popA(): address = 01:SP, start memory read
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
                    else:
                        # PLP: popMBR()
                        v_e_MBR = 1
                    self.state = self.S_POP3
                case self.S_POP3:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_ALU
                    if ir == self.OPCODE_PLA:
                        self.state = self.S_NZ0
                    else:
                        self.state = self.S_RFL0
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
                        # then popPC_lo(), popPC_hi()
                        self.state = self.S_RTI0
                    else:
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
                case self.S_RTI0:
                    # popPC_lo() starts with incSP(): SP = SP + 1, then S_RTS0..10
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    self.state = self.S_RTS0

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
                    debug_operand()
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
                    debug_operand()
                    v_sel_databus = self.DATA_ALU
                    if m_zpx or m_zpy or m_indx:
                        # zero page indexed: addX_to_MAR() / addY_to_MAR()
                        self.state = self.S_IDX0
                    elif m_indy:
                        # (zp),Y: read pointer low byte from 00:MAR_lo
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
                    debug_operand()
                    v_sel_databus = self.DATA_ALU
                    if ir == self.OPCODE_JMP_ABS:
                        self.state = self.S_JMP0
                    elif ir == self.OPCODE_JSR_ABS:
                        # push return address, then PC = MAR
                        self.state = self.S_JSR0
                    elif m_absidx:
                        # abs,X / abs,Y: MAR = MAR + X/Y (with carry into MAR_hi),
                        # also for stores and INC/DEC abs,X
                        self.state = self.S_IDX0
                    elif is_store:
                        self.state = self.S_ST0
                    elif ir == self.OPCODE_INC_ABS:
                        # executeINC_ABS() does its last incPC() here
                        self.ret_state = self.S_LDM0
                        self.state = self.S_PC_INC
                    elif is_shift:
                        # shifts abs: save A in MBR, then fetchMAR_A()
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
                    if self.status['alu_C'].get():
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
                        # (zp,X): pointer low byte at 00:MAR_lo, fetchZP_MBR()
                        self.state = self.S_ZPR0
                    elif is_shift:
                        # save A, then read the operand into A
                        self.state = self.S_SAVEA0
                    elif is_store:
                        self.state = self.S_ST0
                    elif m_absidx or m_indy:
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
                    v_sel_databus = self.DATA_MEM
                    if m_indx or m_indy:
                        v_e_MBR = 1          # pointer low byte
                    elif is_lda or is_shift:
                        # shifts: fetchZP_A(), A was saved in MAR_hi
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
                    if m_indx or m_indy:
                        self.state = self.S_IND0
                    elif is_load:
                        self.state = self.S_NZ0
                    elif is_lsr:
                        self.state = self.S_CLRC0
                    elif is_shift:
                        self.state = self.S_SH0
                    elif is_cpxy:
                        self.state = self.S_SAVEA0
                    elif is_rmw:
                        self.state = self.S_RMW0
                    else:
                        self.state = self.S_ALU0

                # ======== store A/X/Y/MBR at MAR or 00:MAR_lo (storeR, storeR_ZP)
                case self.S_ST0:
                    if m_zpage and not (m_indx or m_indy):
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
                    debug_write()
                    
                    if ir == self.OPCODE_INC_ABS:
                        self.wret = self.S_RETIRE
                    elif is_shift:
                        self.wret = self.S_RESTA0
                    else:
                        self.ret_state = self.S_RETIRE
                        self.wret = self.S_PC_INC
                    self.state = self.S_WWAIT

                # ======== byte at MAR -> A/X/Y/MBR (fetchMAR_A/X/Y/MBR) ==========
                # fetchMAR_A() (LDA, shifts abs and abs,X) loads A during the two
                # read cycles (the second one latches the valid data) and skips S_LDM2
                case self.S_LDM0:
                    v_sel_memory = self.MEM_MAR
                    v_mem_read = 1
                    if is_lda or is_shift:
                        v_sel_databus = self.DATA_MEM
                        v_e_A = 1
                    self.state = self.S_LDM1
                case self.S_LDM1:
                    v_mem_read = 1
                    if is_lda or is_shift:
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
                        # fetchMAR_PC_lo()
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
                    elif is_lsr:
                        self.state = self.S_CLRC0
                    elif is_shift:
                        self.state = self.S_SH0
                    elif m_pcind:
                        # incMAR_lo(), then PC_hi
                        self.state = self.S_IND0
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
                    v_alu_op = self.control['alu_op'].get()
                    v_d_C = 0
                    v_sel_C = 1
                    v_e_C = 1
                    self.state = self.S_CLRC1
                case self.S_CLRC1:
                    # clearC() does not set alu_op
                    v_alu_op = self.control['alu_op'].get()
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
                        # memory operand: store the result (A), then restore A
                        self.state = self.S_ST0

                # ======== JSR abs: push PC (hi, lo), then jump ==================
                case self.S_JSR0:
                    # pushPC_hi(): mem[01:SP] = PC_hi
                    v_sel_memory = self.MEM_SP
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_PC_hi = 1
                    self.state = self.S_JSR1
                case self.S_JSR1:
                    self.wret = self.S_JSR2
                    self.state = self.S_WWAIT
                case self.S_JSR2:
                    # decSP()
                    v_alu_op = self.ALU_OP_DEC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    self.state = self.S_JSR3
                case self.S_JSR3:
                    # decSP() 2nd cycle keeps alu_op = DEC
                    v_alu_op = self.ALU_OP_DEC
                    self.state = self.S_JSR4
                case self.S_JSR4:
                    # pushPC_lo(): mem[01:SP] = PC_lo
                    v_sel_memory = self.MEM_SP
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_PC_lo = 1
                    self.state = self.S_JSR5
                    
                case self.S_JSR5:
                    self.wret = self.S_JSR6
                    self.state = self.S_WWAIT
                case self.S_JSR6:
                    # decSP()
                    v_alu_op = self.ALU_OP_DEC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    self.state = self.S_JSR7
                case self.S_JSR7:
                    # decSP() 2nd cycle keeps alu_op = DEC
                    v_alu_op = self.ALU_OP_DEC
                    if ir == self.OPCODE_BRK:
                        # then pushP()
                        self.state = self.S_PSHP
                    else:
                        # JSR: transferMAR_to_PC()
                        self.state = self.S_JMP0
                case self.S_WWAIT:
                    v_alu_op = self.control['alu_op'].get()
                    if self.status['mem_resp'].get():
                        self.state = self.wret
                
                case self.S_PSHP:
                    # BRK pushP(): mem[01:SP] = P with bits 4 and 5 set, I still old
                    v_sel_memory = self.MEM_SP
                    v_mem_write = 1
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_P = 1
                    self.state = self.S_PSH1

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
                    # PC_lo = mem[$FFFE] (S_LDM0..3), then S_IND0..5: PC_hi = mem[$FFFF]
                    self.state = self.S_LDM0
                    
                # ======== RTS: pull PC_lo, PC_hi, then incPC =====================
                # popPC_lo(), popPC_hi(): incSP() leaves alu_op = INC, and the
                # byte read from the stack goes directly from the databus to PC
                case self.S_RTS0:
                    # incSP() 2nd cycle (the 1st one is done in S_DECODE or S_RTI0)
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_RTS1
                case self.S_RTS1:
                    # PC_lo: read mem[01:SP]
                    v_alu_op = self.ALU_OP_INC
                    v_sel_memory = self.MEM_SP
                    v_mem_read = 1
                    self.state = self.S_RTS2
                case self.S_RTS2:
                    v_alu_op = self.ALU_OP_INC
                    v_mem_read = 1
                    self.state = self.S_RTS3
                case self.S_RTS3:
                    # PC_lo = read_data
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_MEM
                    v_e_PC_lo = 1
                    self.state = self.S_RTS4
                case self.S_RTS4:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_ALU
                    self.state = self.S_RTS5
                case self.S_RTS5:
                    # incSP()
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_SP = 1
                    v_e_SP = 1
                    self.state = self.S_RTS6
                case self.S_RTS6:
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_RTS7
                case self.S_RTS7:
                    # PC_hi: read mem[01:SP]
                    v_alu_op = self.ALU_OP_INC
                    v_sel_memory = self.MEM_SP
                    v_mem_read = 1
                    self.state = self.S_RTS8
                case self.S_RTS8:
                    v_alu_op = self.ALU_OP_INC
                    v_mem_read = 1
                    self.state = self.S_RTS9
                case self.S_RTS9:
                    # PC_hi = read_data
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_MEM
                    v_e_PC_hi = 1
                    self.state = self.S_RTS10
                case self.S_RTS10:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_ALU
                    if ir == self.OPCODE_RTI:
                        # no incPC(): BRK pushed the return address itself
                        self.state = self.S_RETIRE
                    else:
                        # RTS: PC = PC + 1 (return address + 1)
                        self.ret_state = self.S_RETIRE
                        self.state = self.S_PC_INC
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
                        if self.status['q_Z'].get():
                            taken = 1
                    elif ir == self.OPCODE_BNE_REL:
                        if not self.status['q_Z'].get():
                            taken = 1
                    elif ir == self.OPCODE_BCS_REL:
                        if self.status['q_C'].get():
                            taken = 1
                    elif ir == self.OPCODE_BCC_REL:
                        if not self.status['q_C'].get():
                            taken = 1
                    elif ir == self.OPCODE_BMI_REL:
                        if self.status['q_N'].get():
                            taken = 1
                    elif ir == self.OPCODE_BPL_REL:
                        if not self.status['q_N'].get():
                            taken = 1
                    elif ir == self.OPCODE_BVS_REL:
                        if self.status['q_V'].get():
                            taken = 1
                    else:
                        # BVC
                        if not self.status['q_V'].get():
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
                        debug_retire(taken)

                # ======== save / restore A (branches, CPX, CPY, shifts) ==========
                # MAR_lo is used, except when it holds the operand address: zero
                # page CPX/CPY/shifts use MAR_hi and shifts abs, abs,X use MBR
                case self.S_SAVEA0:
                    # transferA_to_MAR_lo() / _MAR_hi() / _MBR()
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_A = 1
                    if (is_cpxy or is_shift) and (m_zp or m_zpx):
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
                    elif is_shift and (m_zp or m_zpx):
                        # fetchZP_A()
                        self.state = self.S_ZPR0
                    elif is_shift:
                        # fetchMAR_A()
                        self.state = self.S_LDM0
                    else:
                        # branches: continue addMBR_to_PC()
                        self.state = self.S_BR_PCA0
                case self.S_RESTA0:
                    # transferMAR_lo_to_A() / _MAR_hi_ / _MBR_
                    v_alu_op = self.ALU_OP_BYPASS
                    if (is_cpxy or is_shift) and (m_zp or m_zpx):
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
                    if self.status['alu_N'].get():
                        self.state = self.S_BR_NEG
                    else:
                        self.state = self.S_BR_POS
                case self.S_BR_NEG:
                    if not self.status['alu_C'].get():
                        # negative offset without carry: PC_hi = PC_hi - 1
                        v_alu_op = self.ALU_OP_DEC
                        v_alu_sel_PC_hi = 1
                        v_e_PC_hi = 1
                        self.state = self.S_BR_HI
                    else:
                        self.state = self.S_RESTA0
                case self.S_BR_POS:
                    if self.status['alu_C'].get():
                        # positive offset with carry: PC_hi = PC_hi + 1
                        v_alu_op = self.ALU_OP_INC
                        v_alu_sel_PC_hi = 1
                        v_e_PC_hi = 1
                        self.state = self.S_BR_HI
                    else:
                        self.state = self.S_RESTA0
                case self.S_BR_HI:
                    self.state = self.S_RESTA0

                # ======== (zp,X), (zp),Y: rest of the pointer -> MAR; JMP (ind) ======
                case self.S_IND0:
                    # incMAR_lo(): MAR_lo = MAR_lo + 1, no carry to MAR_hi: the
                    # pointer wraps inside its page (zero page, NMOS JMP ($xxFF))
                    v_alu_op = self.ALU_OP_INC
                    v_alu_sel_MAR_lo = 1
                    v_e_MAR_lo = 1
                    self.state = self.S_IND1
                case self.S_IND1:
                    # incMAR_lo() leaves alu_op = INC until S_IND6
                    v_alu_op = self.ALU_OP_INC
                    self.state = self.S_IND2
                case self.S_IND2:
                    # fetchZP_MAR_hi(): byte at 00:MAR_lo -> MAR_hi
                    # JMP (ind): fetchMAR_PC_hi(), byte at MAR -> PC_hi
                    v_alu_op = self.ALU_OP_INC
                    if m_pcind:
                        v_sel_memory = self.MEM_MAR
                    else:
                        v_sel_memory = self.MEM_ZP
                    v_mem_read = 1
                    self.state = self.S_IND3
                case self.S_IND3:
                    v_alu_op = self.ALU_OP_INC
                    v_mem_read = 1
                    self.state = self.S_IND4
                case self.S_IND4:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_MEM
                    if m_pcind:
                        v_sel_memory = self.MEM_PC
                        v_e_PC_hi = 1
                    else:
                        v_e_MAR_hi = 1
                    self.state = self.S_IND5
                case self.S_IND5:
                    v_alu_op = self.ALU_OP_INC
                    v_sel_databus = self.DATA_ALU
                    if m_pcind:
                        # alu_op = INC is kept until the next instruction
                        self.state = self.S_RETIRE
                    else:
                        self.state = self.S_IND6
                case self.S_IND6:
                    # MAR_lo = pointer low byte (MBR)
                    v_alu_op = self.ALU_OP_BYPASS
                    v_alu_sel_MBR = 1
                    v_e_MAR_lo = 1
                    self.state = self.S_IND7
                case self.S_IND7:
                    if m_indy:
                        # MAR = pointer + Y (carry into MAR_hi in IDX5/6)
                        self.state = self.S_IDX0
                    elif is_store:
                        # STA (zp,X): storeA() at MAR
                        self.state = self.S_ST0
                    else:
                        self.state = self.S_LDM0
                # ======== end of instruction =====================================
                case self.S_RETIRE:
                    # alu_op is kept (JMP ind, BRK and RTI end with alu_op = INC)
                    v_alu_op = self.control['alu_op'].get()
                    self.retired += 1
                    self.state = self.S_FETCH0
                    # a branch only reaches S_RETIRE when it is taken
                    debug_retire(1)
                case _:
                    # S_HALT (and any unused encoding): stay, all controls 0
                    # except sel_memory, which keeps its value
                    self.state = self.S_HALT

        # ---------------- drive every output exactly once -------------------
        self.control['mem_read'].prepare(v_mem_read)
        self.control['mem_write'].prepare(v_mem_write)
        self.control['sel_memory'].prepare(v_sel_memory)
        self.control['sel_databus'].prepare(v_sel_databus)
        self.control['alu_op'].prepare(v_alu_op)
        self.control['alu_sel_PC_lo'].prepare(v_alu_sel_PC_lo)
        self.control['alu_sel_PC_hi'].prepare(v_alu_sel_PC_hi)
        self.control['alu_sel_MAR_lo'].prepare(v_alu_sel_MAR_lo)
        self.control['alu_sel_MAR_hi'].prepare(v_alu_sel_MAR_hi)
        self.control['alu_sel_A'].prepare(v_alu_sel_A)
        self.control['alu_sel_X'].prepare(v_alu_sel_X)
        self.control['alu_sel_Y'].prepare(v_alu_sel_Y)
        self.control['alu_sel_SP'].prepare(v_alu_sel_SP)
        self.control['alu_sel_MBR'].prepare(v_alu_sel_MBR)
        self.control['alu_sel_P'].prepare(v_alu_sel_P)
        self.control['e_A'].prepare(v_e_A)
        self.control['e_X'].prepare(v_e_X)
        self.control['e_Y'].prepare(v_e_Y)
        self.control['e_SP'].prepare(v_e_SP)
        self.control['e_PC_lo'].prepare(v_e_PC_lo)
        self.control['e_PC_hi'].prepare(v_e_PC_hi)
        self.control['e_MAR_lo'].prepare(v_e_MAR_lo)
        self.control['e_MAR_hi'].prepare(v_e_MAR_hi)
        self.control['e_IR'].prepare(v_e_IR)
        self.control['e_MBR'].prepare(v_e_MBR)
        self.control['e_N'].prepare(v_e_N)
        self.control['e_V'].prepare(v_e_V)
        self.control['e_B'].prepare(v_e_B)
        self.control['e_D'].prepare(v_e_D)
        self.control['e_I'].prepare(v_e_I)
        self.control['e_Z'].prepare(v_e_Z)
        self.control['e_C'].prepare(v_e_C)
        self.control['sel_C'].prepare(v_sel_C)
        self.control['sel_V'].prepare(v_sel_V)
        self.control['sel_flags'].prepare(v_sel_flags)
        self.control['d_B'].prepare(v_d_B)
        self.control['d_C'].prepare(v_d_C)
        self.control['d_D'].prepare(v_d_D)
        self.control['d_I'].prepare(v_d_I)
        self.control['d_V'].prepare(v_d_V)
