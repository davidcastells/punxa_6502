# (Addressing Mode Constants defined above should precede this)
ADDRESSING_IMPLIED = 'IMP'
ADDRESSING_IMMEDIATE = 'IMM'
ADDRESSING_ABSOLUTE = 'ABS'
ADDRESSING_ABSOLUTEX = 'ABSX'
ADDRESSING_ABSOLUTEY = 'ABSY'
ADDRESSING_INDIRECT = 'IND'
ADDRESSING_INDIRECTX = 'INDX'
ADDRESSING_INDIRECTY = 'INDY'
ADDRESSING_ZEROPAGE = 'Z'
ADDRESSING_ZEROPAGEX = 'ZX'
ADDRESSING_ZEROPAGEY = 'ZY'
ADDRESSING_ACCUMULATOR = 'A'
ADDRESSING_RELATIVE = 'R'
ADDRESSING_NONE = '-'

OPCODE_BRK =        0x00
OPCODE_ORA_INDX =   0x01
OPCODE_ORA_ZP =     0x05
OPCODE_ASL_ZP =     0x06
OPCODE_PHP =        0x08
OPCODE_ORA_IMM =    0x09
OPCODE_ASL_ACC =    0x0A
OPCODE_ORA_ABS =    0x0D
OPCODE_ASL_ABS =    0x0E
OPCODE_BPL_REL =    0x10
OPCODE_ORA_INDY =   0x11
OPCODE_ORA_ZPX =    0x15
OPCODE_ASL_ZPX =    0x16
OPCODE_CLC =        0x18
OPCODE_ORA_ABSY =   0x19
OPCODE_ORA_ABSX =   0x1D
OPCODE_ASL_ABSX =   0x1E
OPCODE_JSR_ABS =    0x20
OPCODE_AND_INDX =   0x21
OPCODE_BIT_ZP =     0x24
OPCODE_AND_ZP =     0x25
OPCODE_ROL_ZP =     0x26
OPCODE_PLP =        0x28
OPCODE_AND_IMM =    0x29
OPCODE_ROL_ACC =    0x2A
OPCODE_BIT_ABS =    0x2C
OPCODE_AND_ABS =    0x2D
OPCODE_ROL_ABS =    0x2E
OPCODE_BMI_REL =    0x30
OPCODE_AND_INDY =   0x31
OPCODE_AND_ZPX =    0x35
OPCODE_ROL_ZPX =    0x36
OPCODE_SEC =        0x38
OPCODE_AND_ABSY =   0x39
OPCODE_AND_ABSX =   0x3D
OPCODE_ROL_ABSX =   0x3E
OPCODE_RTI =        0x40
OPCODE_EOR_INDX =   0x41
# # 0x42, 0x43, 0x44 are illegal/undocumented
OPCODE_EOR_ZP =     0x45
OPCODE_LSR_ZP =     0x46
# # 0x47 is illegal/undocumented
OPCODE_PHA =        0x48

OPCODE_EOR_IMM =    0x49
OPCODE_LSR_ACC =    0x4A
# # 0x4B is illegal/undocumented
OPCODE_JMP_ABS =    0x4C
OPCODE_EOR_ABS =    0x4D
OPCODE_LSR_ABS =    0x4E
# # 0x4F is illegal/undocumented

# # Row 0x50-0x5F
OPCODE_BVC_REL =    0x50
OPCODE_EOR_INDY =   0x51
# # 0x52, 0x53, 0x54 are illegal/undocumented
OPCODE_EOR_ZPX =    0x55
OPCODE_LSR_ZPX =    0x56
# # 0x57 is illegal/undocumented
OPCODE_CLI =        0x58
OPCODE_EOR_ABSY =   0x59
# # 0x5A, 0x5B, 0x5C are illegal/undocumented
OPCODE_EOR_ABSX =   0x5D
OPCODE_LSR_ABSX =   0x5E
# # 0x5F is illegal/undocumented

# # Row 0x60-0x6F
OPCODE_RTS =        0x60
OPCODE_ADC_INDX =   0x61
# # 0x62, 0x63, 0x64 are illegal/undocumented
OPCODE_ADC_ZP =     0x65
OPCODE_ROR_ZP =     0x66
# # 0x67 is illegal/undocumented
OPCODE_PLA =        0x68
OPCODE_ADC_IMM =    0x69
OPCODE_ROR_ACC =    0x6A
OPCODE_JMP_IND =    0x6C
OPCODE_ADC_ABS =    0x6D
OPCODE_ROR_ABS =    0x6E
# # 0x6F is illegal/undocumented

# # Row 0x70-0x7F
OPCODE_BVS_REL =    0x70
OPCODE_ADC_INDY =   0x71
# # 0x72, 0x73, 0x74 are illegal/undocumented
OPCODE_ADC_ZPX =    0x75
OPCODE_ROR_ZPX =    0x76
# # 0x77 is illegal/undocumented
OPCODE_SEI =        0x78
OPCODE_ADC_ABSY =   0x79
# # 0x7A, 0x7B, 0x7C are illegal/undocumented
OPCODE_ADC_ABSX =   0x7D
OPCODE_ROR_ABSX =   0x7E
# # 0x7F is illegal/undocumented

# # Row 0x80-0x8F
# # 0x80 is illegal/undocumented
OPCODE_STA_INDX =   0x81
# # 0x82, 0x83 are illegal/undocumented
OPCODE_STY_ZP =     0x84
OPCODE_STA_ZP =     0x85
OPCODE_STX_ZP =     0x86
OPCODE_DEY =        0x88
OPCODE_TXA =        0x8A
OPCODE_STY_ABS =    0x8C
OPCODE_STA_ABS =    0x8D
OPCODE_STX_ABS =    0x8E
OPCODE_BCC_REL =    0x90
OPCODE_STA_INDY =   0x91
OPCODE_STY_ZPX =    0x94
OPCODE_STA_ZPX =    0x95
OPCODE_STX_ZPY =    0x96
OPCODE_TYA =        0x98
OPCODE_STA_ABSY =   0x99
OPCODE_TXS =        0x9A
OPCODE_STA_ABSX =   0x9D
OPCODE_LDY_IMM =    0xA0
OPCODE_LDA_INDX =   0xA1
OPCODE_LDX_IMM =    0xA2
OPCODE_LDY_ZP =     0xA4
OPCODE_LDA_ZP =     0xA5
OPCODE_LDX_ZP =     0xA6
OPCODE_TAY =        0xA8
OPCODE_LDA_IMM =    0xA9
OPCODE_TAX =        0xAA
OPCODE_LDY_ABS =    0xAC
OPCODE_LDA_ABS =    0xAD
OPCODE_LDX_ABS =    0xAE
OPCODE_BCS_REL =    0xB0
OPCODE_LDA_INDY =   0xB1
# # 0xB2, 0xB3, B4 (illegal/undocumented) (LDY ZP,X was 0xB4 - this is for 65C02)
OPCODE_LDY_ZPX =    0xB4 # This is a 65C02 legal opcode, but was illegal on NMOS. 
OPCODE_LDA_ZPX =    0xB5
OPCODE_LDX_ZPY =    0xB6

# # 0xB7 is illegal/undocumented
OPCODE_CLV =        0xB8
OPCODE_LDA_ABSY =   0xB9
OPCODE_TSX =        0xBA
# # 0xBB is illegal/undocumented
OPCODE_LDY_ABSX =   0xBC
OPCODE_LDA_ABSX =   0xBD
OPCODE_LDX_ABSY =   0xBE
# # 0xBF is illegal/undocumented

# # Row 0xC0-0xCF
OPCODE_CPY_IMM =    0xC0
OPCODE_CMP_INDX =   0xC1
# # 0xC2, 0xC3 are illegal/undocumented
OPCODE_CPY_ZP =     0xC4
OPCODE_CMP_ZP =     0xC5
OPCODE_DEC_ZP =     0xC6
# # 0xC7 is illegal/undocumented
OPCODE_INY =        0xC8
OPCODE_CMP_IMM =    0xC9
OPCODE_DEX =        0xCA
# # 0xCB is illegal/undocumented
OPCODE_CPY_ABS =    0xCC
OPCODE_CMP_ABS =    0xCD
OPCODE_DEC_ABS =    0xCE
# # 0xCF is illegal/undocumented

OPCODE_BNE_REL =    0xD0
OPCODE_CMP_INDY =   0xD1
# # 0xD2, 0xD3, 0xD4 are illegal/undocumented
# _OPCODE_MAP[0xD5] = ('CMP', ADDRESSING_ZEROPAGEX)
OPCODE_CMP_ZPX =    0xD5
OPCODE_DEC_ZPX =    0xD6
# # 0xD7 is illegal/undocumented
OPCODE_CLD =        0xD8
OPCODE_CMP_ABSY =   0xD9
# # 0xDA, 0xDB, 0xDC are illegal/undocumented
OPCODE_CMP_ABSX =   0xDD
OPCODE_DEC_ABSX =   0xDE
# # 0xDF is illegal/undocumented

# # Row 0xE0-0xEF
OPCODE_CPX_IMM =    0xE0
OPCODE_SBC_INDX =   0xE1
# # 0xE2, 0xE3 are illegal/undocumented
OPCODE_CPX_ZP =     0xE4
OPCODE_SBC_ZP =     0xE5
OPCODE_INC_ZP =     0xE6
# # 0xE7 is illegal/undocumented
OPCODE_INX =        0xE8
OPCODE_SBC_IMM =    0xE9
OPCODE_NOP =        0xEA
OPCODE_CPX_ABS =    0xEC
OPCODE_SBC_ABS =    0xED
OPCODE_INC_ABS =    0xEE
OPCODE_BEQ_REL =    0xF0
OPCODE_SBC_INDY =   0xF1
# # 0xF2, 0xF3, 0xF4 are illegal/undocumented
OPCODE_SBC_ZPX =    0xF5
OPCODE_INC_ZPX =    0xF6
# # 0xF7 is illegal/undocumented
OPCODE_SED =        0xF8
OPCODE_SBC_ABSY =   0xF9
# # 0xFA, 0xFB, 0xFC are illegal/undocumented
OPCODE_SBC_ABSX =   0xFD
OPCODE_INC_ABSX =   0xFE

# The lookup table for all 256 opcodes.
# Each entry is a tuple: (mnemonic, addressing_mode)
# 'None' or ('ILL', ADDRESSING_NONE) for illegal opcodes.
_OPCODE_MAP = [None] * 256 # Initialize with None for all 256 possible opcodes

# Fill in the legal opcodes based on the sorted table provided previously
# Format: (mnemonic, addressing_mode)

# Row 0x00-0x0F
_OPCODE_MAP[0x00] = ('BRK', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x01] = ('ORA', ADDRESSING_INDIRECTX)
# 0x02, 0x03, 0x04 are illegal/undocumented
_OPCODE_MAP[0x05] = ('ORA', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x06] = ('ASL', ADDRESSING_ZEROPAGE)
# 0x07 is illegal/undocumented
_OPCODE_MAP[0x08] = ('PHP', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x09] = ('ORA', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0x0A] = ('ASL', ADDRESSING_ACCUMULATOR)
# 0x0B, 0x0C are illegal/undocumented
_OPCODE_MAP[0x0D] = ('ORA', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x0E] = ('ASL', ADDRESSING_ABSOLUTE)
# 0x0F is illegal/undocumented

# Row 0x10-0x1F
_OPCODE_MAP[0x10] = ('BPL', ADDRESSING_RELATIVE)
_OPCODE_MAP[0x11] = ('ORA', ADDRESSING_INDIRECTY)
# 0x12, 0x13, 0x14 are illegal/undocumented
_OPCODE_MAP[0x15] = ('ORA', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0x16] = ('ASL', ADDRESSING_ZEROPAGEX)
# 0x17 is illegal/undocumented
_OPCODE_MAP[0x18] = ('CLC', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x19] = ('ORA', ADDRESSING_ABSOLUTEY)
# 0x1A, 0x1B, 0x1C are illegal/undocumented
_OPCODE_MAP[0x1D] = ('ORA', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0x1E] = ('ASL', ADDRESSING_ABSOLUTEX)
# 0x1F is illegal/undocumented

# Row 0x20-0x2F
_OPCODE_MAP[0x20] = ('JSR', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x21] = ('AND', ADDRESSING_INDIRECTX)
# 0x22, 0x23 are illegal/undocumented
_OPCODE_MAP[0x24] = ('BIT', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x25] = ('AND', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x26] = ('ROL', ADDRESSING_ZEROPAGE)
# 0x27 is illegal/undocumented
_OPCODE_MAP[0x28] = ('PLP', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x29] = ('AND', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0x2A] = ('ROL', ADDRESSING_ACCUMULATOR)
# 0x2B is illegal/undocumented
_OPCODE_MAP[0x2C] = ('BIT', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x2D] = ('AND', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x2E] = ('ROL', ADDRESSING_ABSOLUTE)
# 0x2F is illegal/undocumented

# Row 0x30-0x3F
_OPCODE_MAP[0x30] = ('BMI', ADDRESSING_RELATIVE)
_OPCODE_MAP[0x31] = ('AND', ADDRESSING_INDIRECTY)
# 0x32, 0x33, 0x34 are illegal/undocumented
_OPCODE_MAP[0x35] = ('AND', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0x36] = ('ROL', ADDRESSING_ZEROPAGEX)
# 0x37 is illegal/undocumented
_OPCODE_MAP[0x38] = ('SEC', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x39] = ('AND', ADDRESSING_ABSOLUTEY)
# 0x3A, 0x3B, 0x3C are illegal/undocumented
_OPCODE_MAP[0x3D] = ('AND', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0x3E] = ('ROL', ADDRESSING_ABSOLUTEX)
# 0x3F is illegal/undocumented

# Row 0x40-0x4F
_OPCODE_MAP[0x40] = ('RTI', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x41] = ('EOR', ADDRESSING_INDIRECTX)
# 0x42, 0x43, 0x44 are illegal/undocumented
_OPCODE_MAP[0x45] = ('EOR', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x46] = ('LSR', ADDRESSING_ZEROPAGE)
# 0x47 is illegal/undocumented
_OPCODE_MAP[0x48] = ('PHA', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x49] = ('EOR', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0x4A] = ('LSR', ADDRESSING_ACCUMULATOR)
# 0x4B is illegal/undocumented
_OPCODE_MAP[0x4C] = ('JMP', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x4D] = ('EOR', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x4E] = ('LSR', ADDRESSING_ABSOLUTE)
# 0x4F is illegal/undocumented

# Row 0x50-0x5F
_OPCODE_MAP[0x50] = ('BVC', ADDRESSING_RELATIVE)
_OPCODE_MAP[0x51] = ('EOR', ADDRESSING_INDIRECTY)
# 0x52, 0x53, 0x54 are illegal/undocumented
_OPCODE_MAP[0x55] = ('EOR', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0x56] = ('LSR', ADDRESSING_ZEROPAGEX)
# 0x57 is illegal/undocumented
_OPCODE_MAP[0x58] = ('CLI', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x59] = ('EOR', ADDRESSING_ABSOLUTEY)
# 0x5A, 0x5B, 0x5C are illegal/undocumented
_OPCODE_MAP[0x5D] = ('EOR', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0x5E] = ('LSR', ADDRESSING_ABSOLUTEX)
# 0x5F is illegal/undocumented

# Row 0x60-0x6F
_OPCODE_MAP[0x60] = ('RTS', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x61] = ('ADC', ADDRESSING_INDIRECTX)
# 0x62, 0x63, 0x64 are illegal/undocumented
_OPCODE_MAP[0x65] = ('ADC', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x66] = ('ROR', ADDRESSING_ZEROPAGE)
# 0x67 is illegal/undocumented
_OPCODE_MAP[0x68] = ('PLA', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x69] = ('ADC', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0x6A] = ('ROR', ADDRESSING_ACCUMULATOR)
# 0x6B is illegal/undocumented
_OPCODE_MAP[0x6C] = ('JMP', ADDRESSING_INDIRECT) # JMP only uses this mode
_OPCODE_MAP[0x6D] = ('ADC', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x6E] = ('ROR', ADDRESSING_ABSOLUTE)
# 0x6F is illegal/undocumented

# Row 0x70-0x7F
_OPCODE_MAP[0x70] = ('BVS', ADDRESSING_RELATIVE)
_OPCODE_MAP[0x71] = ('ADC', ADDRESSING_INDIRECTY)
# 0x72, 0x73, 0x74 are illegal/undocumented
_OPCODE_MAP[0x75] = ('ADC', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0x76] = ('ROR', ADDRESSING_ZEROPAGEX)
# 0x77 is illegal/undocumented
_OPCODE_MAP[0x78] = ('SEI', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x79] = ('ADC', ADDRESSING_ABSOLUTEY)
# 0x7A, 0x7B, 0x7C are illegal/undocumented
_OPCODE_MAP[0x7D] = ('ADC', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0x7E] = ('ROR', ADDRESSING_ABSOLUTEX)
# 0x7F is illegal/undocumented

# Row 0x80-0x8F
# 0x80 is illegal/undocumented
_OPCODE_MAP[0x81] = ('STA', ADDRESSING_INDIRECTX)
# 0x82, 0x83 are illegal/undocumented
_OPCODE_MAP[0x84] = ('STY', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x85] = ('STA', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0x86] = ('STX', ADDRESSING_ZEROPAGE)
# 0x87 is illegal/undocumented
_OPCODE_MAP[0x88] = ('DEY', ADDRESSING_IMPLIED)
# 0x89 is illegal/undocumented
_OPCODE_MAP[0x8A] = ('TXA', ADDRESSING_IMPLIED)
# 0x8B is illegal/undocumented
_OPCODE_MAP[0x8C] = ('STY', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x8D] = ('STA', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0x8E] = ('STX', ADDRESSING_ABSOLUTE)
# 0x8F is illegal/undocumented

# Row 0x90-0x9F
_OPCODE_MAP[0x90] = ('BCC', ADDRESSING_RELATIVE)
_OPCODE_MAP[0x91] = ('STA', ADDRESSING_INDIRECTY)
# 0x92, 0x93 are illegal/undocumented
_OPCODE_MAP[0x94] = ('STY', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0x95] = ('STA', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0x96] = ('STX', ADDRESSING_ZEROPAGEY) # Note: STX uses Y, not X for Zero Page indexed
# 0x97 is illegal/undocumented
_OPCODE_MAP[0x98] = ('TYA', ADDRESSING_IMPLIED)
_OPCODE_MAP[0x99] = ('STA', ADDRESSING_ABSOLUTEY)
_OPCODE_MAP[0x9A] = ('TXS', ADDRESSING_IMPLIED)
# 0x9B, 0x9C are illegal/undocumented
_OPCODE_MAP[0x9D] = ('STA', ADDRESSING_ABSOLUTEX)
# 0x9E, 0x9F are illegal/undocumented

# Row 0xA0-0xAF
_OPCODE_MAP[0xA0] = ('LDY', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0xA1] = ('LDA', ADDRESSING_INDIRECTX)
_OPCODE_MAP[0xA2] = ('LDX', ADDRESSING_IMMEDIATE)
# 0xA3 is illegal/undocumented
_OPCODE_MAP[0xA4] = ('LDY', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0xA5] = ('LDA', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0xA6] = ('LDX', ADDRESSING_ZEROPAGE)
# 0xA7 is illegal/undocumented
_OPCODE_MAP[0xA8] = ('TAY', ADDRESSING_IMPLIED)
_OPCODE_MAP[0xA9] = ('LDA', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0xAA] = ('TAX', ADDRESSING_IMPLIED)
# 0xAB is illegal/undocumented
_OPCODE_MAP[0xAC] = ('LDY', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0xAD] = ('LDA', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0xAE] = ('LDX', ADDRESSING_ABSOLUTE)
# 0xAF is illegal/undocumented

# Row 0xB0-0xBF
_OPCODE_MAP[0xB0] = ('BCS', ADDRESSING_RELATIVE)
_OPCODE_MAP[0xB1] = ('LDA', ADDRESSING_INDIRECTY)
# 0xB2, 0xB3, B4 (illegal/undocumented) (LDY ZP,X was 0xB4 - this is for 65C02)
_OPCODE_MAP[0xB4] = ('LDY', ADDRESSING_ZEROPAGEX) # This is a 65C02 legal opcode, but was illegal on NMOS. Assuming you want legal NMOS.
_OPCODE_MAP[0xB5] = ('LDA', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0xB6] = ('LDX', ADDRESSING_ZEROPAGEY) # Note: LDX uses Y, not X for Zero Page indexed
# 0xB7 is illegal/undocumented
_OPCODE_MAP[0xB8] = ('CLV', ADDRESSING_IMPLIED)
_OPCODE_MAP[0xB9] = ('LDA', ADDRESSING_ABSOLUTEY)
_OPCODE_MAP[0xBA] = ('TSX', ADDRESSING_IMPLIED)
# 0xBB is illegal/undocumented
_OPCODE_MAP[0xBC] = ('LDY', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0xBD] = ('LDA', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0xBE] = ('LDX', ADDRESSING_ABSOLUTEY)
# 0xBF is illegal/undocumented

# Row 0xC0-0xCF
_OPCODE_MAP[0xC0] = ('CPY', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0xC1] = ('CMP', ADDRESSING_INDIRECTX)
# 0xC2, 0xC3 are illegal/undocumented
_OPCODE_MAP[0xC4] = ('CPY', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0xC5] = ('CMP', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0xC6] = ('DEC', ADDRESSING_ZEROPAGE)
# 0xC7 is illegal/undocumented
_OPCODE_MAP[0xC8] = ('INY', ADDRESSING_IMPLIED)
_OPCODE_MAP[0xC9] = ('CMP', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0xCA] = ('DEX', ADDRESSING_IMPLIED)
# 0xCB is illegal/undocumented
_OPCODE_MAP[0xCC] = ('CPY', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0xCD] = ('CMP', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0xCE] = ('DEC', ADDRESSING_ABSOLUTE)
# 0xCF is illegal/undocumented

# Row 0xD0-0xDF
_OPCODE_MAP[0xD0] = ('BNE', ADDRESSING_RELATIVE)
_OPCODE_MAP[0xD1] = ('CMP', ADDRESSING_INDIRECTY)
# 0xD2, 0xD3, 0xD4 are illegal/undocumented
_OPCODE_MAP[0xD5] = ('CMP', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0xD6] = ('DEC', ADDRESSING_ZEROPAGEX)
# 0xD7 is illegal/undocumented
_OPCODE_MAP[0xD8] = ('CLD', ADDRESSING_IMPLIED)
_OPCODE_MAP[0xD9] = ('CMP', ADDRESSING_ABSOLUTEY)
# 0xDA, 0xDB, 0xDC are illegal/undocumented
_OPCODE_MAP[0xDD] = ('CMP', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0xDE] = ('DEC', ADDRESSING_ABSOLUTEX)
# 0xDF is illegal/undocumented

# Row 0xE0-0xEF
_OPCODE_MAP[0xE0] = ('CPX', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0xE1] = ('SBC', ADDRESSING_INDIRECTX)
# 0xE2, 0xE3 are illegal/undocumented
_OPCODE_MAP[0xE4] = ('CPX', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0xE5] = ('SBC', ADDRESSING_ZEROPAGE)
_OPCODE_MAP[0xE6] = ('INC', ADDRESSING_ZEROPAGE)
# 0xE7 is illegal/undocumented
_OPCODE_MAP[0xE8] = ('INX', ADDRESSING_IMPLIED)
_OPCODE_MAP[0xE9] = ('SBC', ADDRESSING_IMMEDIATE)
_OPCODE_MAP[0xEA] = ('NOP', ADDRESSING_IMPLIED)
# 0xEB is illegal/undocumented
_OPCODE_MAP[0xEC] = ('CPX', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0xED] = ('SBC', ADDRESSING_ABSOLUTE)
_OPCODE_MAP[0xEE] = ('INC', ADDRESSING_ABSOLUTE)
# 0xEF is illegal/undocumented

# Row 0xF0-0xFF
_OPCODE_MAP[0xF0] = ('BEQ', ADDRESSING_RELATIVE)
_OPCODE_MAP[0xF1] = ('SBC', ADDRESSING_INDIRECTY)
# 0xF2, 0xF3, 0xF4 are illegal/undocumented
_OPCODE_MAP[0xF5] = ('SBC', ADDRESSING_ZEROPAGEX)
_OPCODE_MAP[0xF6] = ('INC', ADDRESSING_ZEROPAGEX)
# 0xF7 is illegal/undocumented
_OPCODE_MAP[0xF8] = ('SED', ADDRESSING_IMPLIED)
_OPCODE_MAP[0xF9] = ('SBC', ADDRESSING_ABSOLUTEY)
# 0xFA, 0xFB, 0xFC are illegal/undocumented
_OPCODE_MAP[0xFD] = ('SBC', ADDRESSING_ABSOLUTEX)
_OPCODE_MAP[0xFE] = ('INC', ADDRESSING_ABSOLUTEX)
# 0xFF is illegal/undocumented

OPERAND_SIZE_MAP = {ADDRESSING_IMPLIED : 0, 
              ADDRESSING_ACCUMULATOR: 0,
              ADDRESSING_IMMEDIATE: 1,
              ADDRESSING_ZEROPAGE: 1,
              ADDRESSING_ZEROPAGEX: 1,
              ADDRESSING_ZEROPAGEY: 1,
              ADDRESSING_ABSOLUTE: 2,
              ADDRESSING_ABSOLUTEX: 2,
              ADDRESSING_ABSOLUTEY: 2,
              ADDRESSING_INDIRECT: 2,
              ADDRESSING_INDIRECTX: 1,
              ADDRESSING_INDIRECTY: 1,
              ADDRESSING_RELATIVE: 1,
              }    

def encode_opcode(aaa: int, bbb: int, cc: int) -> int:
    """Pack (aaa, bbb, cc) bit fields into a single 8-bit 6502 opcode."""
    return ((aaa & 0b111) << 5) | ((bbb & 0b111) << 2) | (cc & 0b11)


def decode_opcode(opcode: int) -> tuple[int, int, int]:
    """Extract (aaa, bbb, cc) bit fields from an 8-bit 6502 opcode."""
    aaa = (opcode >> 5) & 0b111
    bbb = (opcode >> 2) & 0b111
    cc = opcode & 0b11
    return aaa, bbb, cc


# ---------------------------------------------------------------------------
# cc (bits 1..0) - Instruction group / encoding class
# ---------------------------------------------------------------------------
CC_GROUP_0 = 0b00  # Control, branches, BIT, JMP, STx, LDx, CPx
CC_ALU     = 0b01  # Standard ALU group (ORA, AND, EOR, ADC, STA, LDA, CMP, SBC)
CC_RMW     = 0b10  # Read-modify-write & X-register ops (ASL, ROL, LSR, ROR, STX, LDX, DEC, INC)
CC_ILLEGAL = 0b11  # Undocumented / illegal opcodes on NMOS 6502

# ---------------------------------------------------------------------------
# aaa (bits 7..5) - Primary function within each cc group
# ---------------------------------------------------------------------------
# When cc == CC_ALU (0b01)
AAA_ALU_ORA = 0b000
AAA_ALU_AND = 0b001
AAA_ALU_EOR = 0b010
AAA_ALU_ADC = 0b011
AAA_ALU_STA = 0b100
AAA_ALU_LDA = 0b101
AAA_ALU_CMP = 0b110
AAA_ALU_SBC = 0b111

# When cc == CC_RMW (0b10)
AAA_RMW_ASL = 0b000
AAA_RMW_ROL = 0b001
AAA_RMW_LSR = 0b010
AAA_RMW_ROR = 0b011
AAA_RMW_STX = 0b100
AAA_RMW_LDX = 0b101
AAA_RMW_DEC = 0b110
AAA_RMW_INC = 0b111

# When cc == CC_GROUP_0 (0b00)
AAA_G0_BRK  = 0b000  # Also PHP (bbb=010), BPL (bbb=100)
AAA_G0_JSR  = 0b001  # Also PLP (bbb=010), BMI (bbb=100)
AAA_G0_RTI  = 0b010  # Also PHA (bbb=010), BVC (bbb=100)
AAA_G0_RTS  = 0b011  # Also PLA (bbb=010), BVS (bbb=100)
AAA_G0_STY  = 0b100  # Also DEY (bbb=010), BCC (bbb=100)
AAA_G0_LDY  = 0b101  # Also TAY (bbb=010), BCS (bbb=100)
AAA_G0_CPY  = 0b110  # Also INY (bbb=010), BNE (bbb=100)
AAA_G0_CPX  = 0b111  # Also INX (bbb=010), BEQ (bbb=100)

# ---------------------------------------------------------------------------
# bbb (bits 4..2) - Addressing mode / sub-decode
# ---------------------------------------------------------------------------
# Shared across cc == CC_ALU (0b01) and cc == CC_RMW (0b10)
BBB_IND_X      = 0b000  # (zp,X) for cc=01; #imm for cc=10 (except STX)
BBB_ZP         = 0b001  # zp
BBB_IMM        = 0b010  # #imm for cc=01; Accumulator for cc=10 (RMW)
BBB_ABS        = 0b011  # abs
BBB_IND_Y      = 0b100  # (zp),Y for cc=01; unused/illegal hole for cc=10
BBB_ZP_X       = 0b101  # zp,X (or zp,Y when aaa is STX/LDX in cc=10)
BBB_ABS_Y      = 0b110  # abs,Y for cc=01; unused/illegal hole for cc=10
BBB_ABS_X      = 0b111  # abs,X (or abs,Y when aaa is LDX in cc=10)

# Specific to cc == CC_GROUP_0 (0b00)
BBB_G0_IMM_ABS = 0b000  # #imm for LDY/CPY/CPX (aaa >= 101); abs for JSR (aaa=001)
BBB_G0_ZP      = 0b001  # zp
BBB_G0_IMP     = 0b010  # Implied (BRK, PHP, PLP, PHA, PLA, DEY, TAY, INY, INX)
BBB_G0_ABS     = 0b011  # abs
BBB_G0_REL     = 0b100  # Relative branch (BPL, BMI, BVC, BVS, BCC, BCS, BNE, BEQ)
BBB_G0_ZP_X    = 0b101  # zp,X (65C02 for LDY 0xB4; NMOS 6502 had 0xB4 undocumented)
BBB_G0_ABS_X   = 0b111  # abs,X

def ins_to_str(op_code):
    """
    Looks up the mnemonic and addressing mode for a given 6502 opcode.

    Args:
        op_code (int): The 8-bit opcode (0x00 to 0xFF).

    Returns:
        tuple: A tuple containing (mnemonic_string, addressing_mode_constant).
               Returns ('ILL', ADDRESSING_NONE) for illegal/undocumented opcodes.
    """
    if not (0x00 <= op_code <= 0xFF):
        raise ValueError("Opcode must be an 8-bit value (0x00 to 0xFF).")

    info = _OPCODE_MAP[op_code]

    if info is None:
        return 'ILL', ADDRESSING_NONE # Represents an illegal/undocumented opcode
    else:
        return info

