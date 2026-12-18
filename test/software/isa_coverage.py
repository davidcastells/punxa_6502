#!/usr/bin/env python3
"""
m6502_isa_coverage.py - Extract the 6502 instructions used by an application
and estimate the memory it needs.

Reads an Intel HEX (.ihx / .hex) file, decodes the 6502 machine code and
reports which instructions / opcodes / addressing modes are used, in the
spirit of https://github.com/davidcastells/riscvisacoverage
It also produces a static memory analysis (code size, zero page, pointers,
absolute data accesses, stack depth, RAM footprint).

Examples:
    python3 m6502_isa_coverage.py prog.ihx
    python3 m6502_isa_coverage.py prog.ihx --html report.html --csv report.csv
    python3 m6502_isa_coverage.py prog.ihx --cpu 65c02 --mode flow --entry 0x0200
    python3 m6502_isa_coverage.py prog.ihx --json report.json --quiet
    python3 m6502_isa_coverage.py prog.ihx --mode flow --io 0xD000-0xDFFF --ram 0x0000-0x07FF

Analysis modes:
    linear  (default) decode every byte of every contiguous segment in order.
            Simple, like an objdump based tool, but data embedded in code
            will be decoded as (bogus) instructions, so the code/data split of
            the memory analysis is only approximate.
    flow    recursive descent from the entry points (reset/NMI/IRQ vectors at
            $FFFA-$FFFF if present, the IHX start record, and any --entry).
            Follows JMP/JSR/branches, so inline data is skipped (and reported
            as data), but code only reached through indirect jumps / RTS
            tricks is missed.

Memory analysis (what can and cannot be known statically):
    * Code size         exact for the decoded instructions (bytes per
                        category, instruction length histogram).
    * Data in the image bytes not covered by any decoded instruction
                        (reliable in flow mode), plus ROM tables referenced
                        through abs / abs,X / abs,Y.
    * Zero page         every direct, indexed and indirect zero-page access;
                        which locations are used as pointers ((zp),Y (zp,X)
                        (zp)) and how they are read / written.
    * Pointers          LDA #lo / STA zp / LDA #hi / STA zp+1 style
                        initialisations are resolved to the address the
                        pointer is set to; JMP (abs) vectors are listed.
    * Absolute accesses classified as RAM, I/O (--io), image (ROM) or stack
                        page; writes into the image (self-modifying code or
                        RAM inside the image) are flagged.
    * Stack             worst-case depth by walking the call graph (JSR = 2
                        bytes, PHA/PHP/PHX/PHY = 1, interrupts = 3 + handler).
                        Reported as unreliable if TXS is used with unknown
                        values, or if recursion / push loops are found.
    * RAM footprint     LOWER BOUND of statically referenced RAM. Heap /
                        dynamically allocated memory and the length of arrays
                        accessed through pointers or indexes cannot be
                        determined; the report gives upper bounds where it
                        can (distance to the next referenced address) and,
                        with --ram, how much RAM is left for dynamic data.
"""
import argparse
import csv
import html
import json
import sys
from collections import Counter, OrderedDict

# --------------------------------------------------------------------------
# Instruction set definition
# --------------------------------------------------------------------------
MODE_SIZE = {
    'imp': 1, 'acc': 1,
    'imm': 2, 'zp': 2, 'zpx': 2, 'zpy': 2, 'izx': 2, 'izy': 2, 'rel': 2,
    'izp': 2,                                   # 65C02 (zp)
    'abs': 3, 'abx': 3, 'aby': 3, 'ind': 3,
    'iax': 3,                                   # 65C02 (abs,X)
}

MODE_FMT = {
    'imp': '', 'acc': 'A', 'imm': '#$%02X', 'zp': '$%02X', 'zpx': '$%02X,X',
    'zpy': '$%02X,Y', 'izx': '($%02X,X)', 'izy': '($%02X),Y', 'izp': '($%02X)',
    'rel': '$%04X', 'abs': '$%04X', 'abx': '$%04X,X', 'aby': '$%04X,Y',
    'ind': '($%04X)', 'iax': '($%04X,X)',
}

# mnemonic: (category, "mode:opcode ...")
NMOS_6502 = OrderedDict([
    ('LDA', ('Load/Store', 'imm:A9 zp:A5 zpx:B5 abs:AD abx:BD aby:B9 izx:A1 izy:B1')),
    ('LDX', ('Load/Store', 'imm:A2 zp:A6 zpy:B6 abs:AE aby:BE')),
    ('LDY', ('Load/Store', 'imm:A0 zp:A4 zpx:B4 abs:AC abx:BC')),
    ('STA', ('Load/Store', 'zp:85 zpx:95 abs:8D abx:9D aby:99 izx:81 izy:91')),
    ('STX', ('Load/Store', 'zp:86 zpy:96 abs:8E')),
    ('STY', ('Load/Store', 'zp:84 zpx:94 abs:8C')),
    ('TAX', ('Transfer', 'imp:AA')), ('TAY', ('Transfer', 'imp:A8')),
    ('TXA', ('Transfer', 'imp:8A')), ('TYA', ('Transfer', 'imp:98')),
    ('TSX', ('Transfer', 'imp:BA')), ('TXS', ('Transfer', 'imp:9A')),
    ('PHA', ('Stack', 'imp:48')), ('PHP', ('Stack', 'imp:08')),
    ('PLA', ('Stack', 'imp:68')), ('PLP', ('Stack', 'imp:28')),
    ('ADC', ('Arithmetic', 'imm:69 zp:65 zpx:75 abs:6D abx:7D aby:79 izx:61 izy:71')),
    ('SBC', ('Arithmetic', 'imm:E9 zp:E5 zpx:F5 abs:ED abx:FD aby:F9 izx:E1 izy:F1')),
    ('AND', ('Logical', 'imm:29 zp:25 zpx:35 abs:2D abx:3D aby:39 izx:21 izy:31')),
    ('ORA', ('Logical', 'imm:09 zp:05 zpx:15 abs:0D abx:1D aby:19 izx:01 izy:11')),
    ('EOR', ('Logical', 'imm:49 zp:45 zpx:55 abs:4D abx:5D aby:59 izx:41 izy:51')),
    ('BIT', ('Logical', 'zp:24 abs:2C')),
    ('ASL', ('Shift/Rotate', 'acc:0A zp:06 zpx:16 abs:0E abx:1E')),
    ('LSR', ('Shift/Rotate', 'acc:4A zp:46 zpx:56 abs:4E abx:5E')),
    ('ROL', ('Shift/Rotate', 'acc:2A zp:26 zpx:36 abs:2E abx:3E')),
    ('ROR', ('Shift/Rotate', 'acc:6A zp:66 zpx:76 abs:6E abx:7E')),
    ('INC', ('Inc/Dec', 'zp:E6 zpx:F6 abs:EE abx:FE')),
    ('DEC', ('Inc/Dec', 'zp:C6 zpx:D6 abs:CE abx:DE')),
    ('INX', ('Inc/Dec', 'imp:E8')), ('INY', ('Inc/Dec', 'imp:C8')),
    ('DEX', ('Inc/Dec', 'imp:CA')), ('DEY', ('Inc/Dec', 'imp:88')),
    ('CMP', ('Compare', 'imm:C9 zp:C5 zpx:D5 abs:CD abx:DD aby:D9 izx:C1 izy:D1')),
    ('CPX', ('Compare', 'imm:E0 zp:E4 abs:EC')),
    ('CPY', ('Compare', 'imm:C0 zp:C4 abs:CC')),
    ('BCC', ('Branch', 'rel:90')), ('BCS', ('Branch', 'rel:B0')),
    ('BEQ', ('Branch', 'rel:F0')), ('BNE', ('Branch', 'rel:D0')),
    ('BMI', ('Branch', 'rel:30')), ('BPL', ('Branch', 'rel:10')),
    ('BVC', ('Branch', 'rel:50')), ('BVS', ('Branch', 'rel:70')),
    ('JMP', ('Jump/Call', 'abs:4C ind:6C')),
    ('JSR', ('Jump/Call', 'abs:20')),
    ('RTS', ('Jump/Call', 'imp:60')), ('RTI', ('Jump/Call', 'imp:40')),
    ('CLC', ('Flags', 'imp:18')), ('SEC', ('Flags', 'imp:38')),
    ('CLD', ('Flags', 'imp:D8')), ('SED', ('Flags', 'imp:F8')),
    ('CLI', ('Flags', 'imp:58')), ('SEI', ('Flags', 'imp:78')),
    ('CLV', ('Flags', 'imp:B8')),
    ('BRK', ('System', 'imp:00')), ('NOP', ('System', 'imp:EA')),
])

# 65C02 additions (merged into the table above when --cpu 65c02)
CMOS_65C02_EXTRA = [
    ('BRA', 'Branch', 'rel:80'),
    ('PHX', 'Stack', 'imp:DA'), ('PHY', 'Stack', 'imp:5A'),
    ('PLX', 'Stack', 'imp:FA'), ('PLY', 'Stack', 'imp:7A'),
    ('STZ', 'Load/Store', 'zp:64 zpx:74 abs:9C abx:9E'),
    ('TRB', 'Logical', 'zp:14 abs:1C'), ('TSB', 'Logical', 'zp:04 abs:0C'),
    ('INC', 'Inc/Dec', 'acc:1A'), ('DEC', 'Inc/Dec', 'acc:3A'),
    ('BIT', 'Logical', 'imm:89 zpx:34 abx:3C'),
    ('JMP', 'Jump/Call', 'iax:7C'),
    ('ORA', 'Logical', 'izp:12'), ('AND', 'Logical', 'izp:32'),
    ('EOR', 'Logical', 'izp:52'), ('ADC', 'Arithmetic', 'izp:72'),
    ('STA', 'Load/Store', 'izp:92'), ('LDA', 'Load/Store', 'izp:B2'),
    ('CMP', 'Compare', 'izp:D2'), ('SBC', 'Arithmetic', 'izp:F2'),
]


def build_isa(cpu):
    """Return (isa, opcodes).
    isa:     mnemonic -> {'category': str, 'modes': OrderedDict(mode -> opcode)}
    opcodes: opcode   -> (mnemonic, mode, category)
    """
    isa = OrderedDict()

    def add(mn, cat, spec):
        entry = isa.setdefault(mn, {'category': cat, 'modes': OrderedDict()})
        for item in spec.split():
            mode, op = item.split(':')
            entry['modes'][mode] = int(op, 16)

    for mn, (cat, spec) in NMOS_6502.items():
        add(mn, cat, spec)
    if cpu == '65c02':
        for mn, cat, spec in CMOS_65C02_EXTRA:
            add(mn, cat, spec)

    opcodes = {}
    for mn, e in isa.items():
        for mode, op in e['modes'].items():
            opcodes[op] = (mn, mode, e['category'])
    return isa, opcodes


# --------------------------------------------------------------------------
# Intel HEX parsing
# --------------------------------------------------------------------------
def parse_ihex(path):
    """Return (memory dict addr->byte, start_address or None)."""
    mem = {}
    base = 0
    start = None
    with open(path, 'r') as f:
        for lineno, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            if line[0] != ':':
                raise ValueError('%s:%d: record does not start with ":"' % (path, lineno))
            try:
                raw = bytes.fromhex(line[1:])
            except ValueError:
                raise ValueError('%s:%d: invalid hex digits' % (path, lineno))
            if len(raw) < 5 or len(raw) != raw[0] + 5:
                raise ValueError('%s:%d: bad record length' % (path, lineno))
            if sum(raw) & 0xFF:
                raise ValueError('%s:%d: checksum error' % (path, lineno))
            count, addr, rtype = raw[0], (raw[1] << 8) | raw[2], raw[3]
            data = raw[4:4 + count]
            if rtype == 0x00:
                for i, b in enumerate(data):
                    mem[base + addr + i] = b
            elif rtype == 0x01:
                break
            elif rtype == 0x02:
                base = ((data[0] << 8) | data[1]) << 4
            elif rtype == 0x04:
                base = ((data[0] << 8) | data[1]) << 16
            elif rtype == 0x03 and count == 4:
                start = ((data[2] << 8) | data[3]) + (((data[0] << 8) | data[1]) << 4)
            elif rtype == 0x05 and count == 4:
                start = int.from_bytes(data, 'big')
    return mem, start


def segments_of(mem):
    """Contiguous (start, end) ranges, end inclusive."""
    segs = []
    for a in sorted(mem):
        if segs and a == segs[-1][1] + 1:
            segs[-1][1] = a
        else:
            segs.append([a, a])
    return [tuple(s) for s in segs]


# --------------------------------------------------------------------------
# Decoding
# --------------------------------------------------------------------------
def operand_of(mem, pc, size):
    if size == 2:
        return mem[pc + 1]
    if size == 3:
        return mem[pc + 1] | (mem[pc + 2] << 8)
    return None


def rel_target(pc, operand):
    off = operand - 256 if operand & 0x80 else operand
    return (pc + 2 + off) & 0xFFFF


def fetch(mem, opcodes, pc):
    """Decode one instruction at pc: (mnemonic, mode, size, operand) or None."""
    info = opcodes.get(mem.get(pc, -1))
    if info is None:
        return None
    size = MODE_SIZE[info[1]]
    if any((pc + i) not in mem for i in range(size)):
        return None
    return info[0], info[1], size, operand_of(mem, pc, size)


def decode_linear(mem, opcodes):
    """Returns (insns [(addr, opcode)], undefined [(addr, byte)], truncated)."""
    insns, undefined, truncated = [], [], 0
    for start, end in segments_of(mem):
        pc = start
        while pc <= end:
            op = mem[pc]
            info = opcodes.get(op)
            if info is None:
                undefined.append((pc, op))
                pc += 1
                continue
            size = MODE_SIZE[info[1]]
            if pc + size - 1 > end:
                truncated += 1
                break
            insns.append((pc, op))
            pc += size
    return insns, undefined, truncated


def decode_flow(mem, opcodes, entries):
    """Recursive descent. Returns (insns, undefined, skipped_entries)."""
    found, undefined, work, skipped = {}, [], list(entries), []
    seen_entries = set()
    while work:
        pc = work.pop() & 0xFFFF
        if pc in seen_entries:
            continue
        seen_entries.add(pc)
        if pc not in mem:
            skipped.append(pc)
            continue
        while pc in mem and pc not in found:
            op = mem[pc]
            info = opcodes.get(op)
            if info is None:
                undefined.append((pc, op))
                break
            mn, mode, _ = info
            size = MODE_SIZE[mode]
            if any((pc + i) not in mem for i in range(size)):
                break
            found[pc] = op
            operand = operand_of(mem, pc, size)
            if mode == 'rel':
                work.append(rel_target(pc, operand))
                if mn == 'BRA':
                    break
            elif mn == 'JMP':
                if mode == 'abs':
                    work.append(operand)
                break
            elif mn == 'JSR':
                work.append(operand)
            elif mn in ('RTS', 'RTI', 'BRK'):
                break
            pc += size
    return sorted(found.items()), undefined, skipped


def vectors_of(mem):
    """Hardware vectors present in the image: OrderedDict name -> address."""
    out = OrderedDict()
    for name, a in (('nmi', 0xFFFA), ('reset', 0xFFFC), ('irq', 0xFFFE)):
        if a in mem and (a + 1) in mem:
            out[name] = mem[a] | (mem[a + 1] << 8)
    return out


# --------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------
def compute_stats(isa, opcodes, insns):
    op_counts = Counter(op for _, op in insns)
    total = sum(op_counts.values())

    mnemonics = OrderedDict()
    for mn, e in isa.items():
        modes = OrderedDict()
        for mode, op in e['modes'].items():
            modes[mode] = {'opcode': op, 'count': op_counts.get(op, 0)}
        count = sum(m['count'] for m in modes.values())
        mnemonics[mn] = {
            'category': e['category'], 'count': count,
            'percent': (100.0 * count / total) if total else 0.0,
            'modes': modes,
            'opcodes_used': sum(1 for m in modes.values() if m['count']),
            'opcodes_total': len(modes),
        }

    categories = OrderedDict()
    for mn, m in mnemonics.items():
        c = categories.setdefault(m['category'], {
            'count': 0, 'mnemonics_used': 0, 'mnemonics_total': 0,
            'opcodes_used': 0, 'opcodes_total': 0})
        c['count'] += m['count']
        c['mnemonics_total'] += 1
        c['mnemonics_used'] += 1 if m['count'] else 0
        c['opcodes_used'] += m['opcodes_used']
        c['opcodes_total'] += m['opcodes_total']

    return {
        'total_instructions': total,
        'mnemonics': mnemonics,
        'categories': categories,
        'mnemonics_used': sum(1 for m in mnemonics.values() if m['count']),
        'mnemonics_total': len(mnemonics),
        'opcodes_used': sum(1 for op in opcodes if op_counts.get(op)),
        'opcodes_total': len(opcodes),
    }


def pct(a, b):
    return 100.0 * a / b if b else 0.0


# --------------------------------------------------------------------------
# Memory analysis
# --------------------------------------------------------------------------
PUSH_MN = ('PHA', 'PHP', 'PHX', 'PHY')
PULL_MN = ('PLA', 'PLP', 'PLX', 'PLY')
STORE_MN = ('STA', 'STX', 'STY', 'STZ')
RMW_MN = ('INC', 'DEC', 'ASL', 'LSR', 'ROL', 'ROR', 'TRB', 'TSB')
CONST_WINDOW = 8          # max instructions between the two halves of a pointer init


def merge_ranges(addrs):
    out = []
    for a in sorted(set(addrs)):
        if out and a == out[-1][1] + 1:
            out[-1][1] = a
        else:
            out.append([a, a])
    return [tuple(r) for r in out]


def in_ranges(a, ranges):
    return any(lo <= a <= hi for lo, hi in ranges)


def region_of(a, mem, io_ranges):
    """zp / stack / io / image / ram."""
    if a < 0x100:
        return 'zp'
    if a < 0x200:
        return 'stack'
    if in_ranges(a, io_ranges):
        return 'io'
    if a in mem:
        return 'image'
    return 'ram'


def mem_effect(mn, mode):
    """'r', 'w', 'rw' or None: what the instruction does to the addressed byte."""
    if mode in ('imp', 'acc', 'imm', 'rel') or mn in ('JMP', 'JSR'):
        return None
    if mn in STORE_MN:
        return 'w'
    if mn in RMW_MN:
        return 'rw'
    return 'r'


def collect_accesses(insns, opcodes, mem):
    zp, zp_idx, ptr, ab, ab_idx, ind_jumps = {}, {}, {}, {}, {}, {}
    for pc, op in insns:
        mn, mode, _ = opcodes[op]
        size = MODE_SIZE[mode]
        if size < 2 or mode in ('imm', 'rel'):
            continue
        opd = operand_of(mem, pc, size)
        if mn == 'JMP' and mode in ('ind', 'iax'):
            e = ind_jumps.setdefault(opd, {'count': 0, 'mode': mode})
            e['count'] += 1
            continue
        eff = mem_effect(mn, mode)
        if eff is None:
            continue
        r, w = int('r' in eff), int('w' in eff)
        if mode == 'zp':
            e = zp.setdefault(opd, [0, 0]); e[0] += r; e[1] += w
        elif mode in ('zpx', 'zpy'):
            e = zp_idx.setdefault(opd, {'r': 0, 'w': 0, 'modes': set()})
            e['r'] += r; e['w'] += w; e['modes'].add(mode)
        elif mode in ('izx', 'izy', 'izp'):
            e = ptr.setdefault(opd, {'izx': 0, 'izy': 0, 'izp': 0, 'r': 0, 'w': 0})
            e[mode] += 1; e['r'] += r; e['w'] += w
        elif mode == 'abs':
            e = ab.setdefault(opd, [0, 0]); e[0] += r; e[1] += w
        elif mode in ('abx', 'aby'):
            e = ab_idx.setdefault(opd, {'r': 0, 'w': 0, 'modes': set()})
            e['r'] += r; e['w'] += w; e['modes'].add(mode)
    return zp, zp_idx, ptr, ab, ab_idx, ind_jumps


def scan_constants(insns, opcodes, mem, ptr_zps, io_ranges):
    """Track constants held in A/X/Y inside straight-line code to find
    pointer initialisations (two consecutive constant stores to zp, zp+1)
    and the initial stack pointer (constant X followed by TXS)."""
    targets = set()
    for pc, op in insns:
        mn, mode, _ = opcodes[op]
        if mode == 'rel':
            targets.add(rel_target(pc, mem[pc + 1]))
        elif mn in ('JMP', 'JSR') and mode == 'abs':
            targets.add(operand_of(mem, pc, 3))

    regs = {'A': None, 'X': None, 'Y': None}
    last = {}                 # zp addr -> (value, instruction index)
    inits, sp_inits = [], []
    xfer = {'TAX': ('X', 'A'), 'TAY': ('Y', 'A'), 'TXA': ('A', 'X'), 'TYA': ('A', 'Y')}
    for idx, (pc, op) in enumerate(insns):
        mn, mode, _ = opcodes[op]
        size = MODE_SIZE[mode]
        opd = operand_of(mem, pc, size)
        if pc in targets:
            regs = {'A': None, 'X': None, 'Y': None}
        if mn in ('LDA', 'LDX', 'LDY'):
            regs[mn[2]] = opd if mode == 'imm' else None
        elif mn in xfer:
            regs[xfer[mn][0]] = regs[xfer[mn][1]]
        elif mn in ('INX', 'DEX', 'INY', 'DEY'):
            r = mn[2]
            if regs[r] is not None:
                regs[r] = (regs[r] + (1 if mn[1] == 'N' else -1)) & 0xFF
        elif mn in ('ADC', 'SBC', 'AND', 'ORA', 'EOR', 'PLA') or \
                (mn in ('ASL', 'LSR', 'ROL', 'ROR', 'INC', 'DEC') and mode == 'acc'):
            regs['A'] = None
        elif mn in ('TSX', 'PLX'):
            regs['X'] = None
        elif mn == 'PLY':
            regs['Y'] = None
        elif mn == 'TXS':
            if regs['X'] is not None:
                sp_inits.append(regs['X'])
        elif mn in ('JSR', 'JMP', 'RTS', 'RTI', 'BRK'):
            regs = {'A': None, 'X': None, 'Y': None}
        elif mn in STORE_MN and mode == 'zp':
            val = 0 if mn == 'STZ' else regs[mn[2]]
            if val is None:
                continue
            last[opd] = (val, idx)
            for lo in (opd - 1, opd):
                hi = lo + 1
                if lo < 0 or hi > 0xFF or lo not in last or hi not in last:
                    continue
                if abs(last[lo][1] - last[hi][1]) > CONST_WINDOW:
                    continue
                value = last[lo][0] | (last[hi][0] << 8)
                inits.append({'pc': pc, 'zp': lo, 'target': value,
                              'region': region_of(value, mem, io_ranges),
                              'confirmed': lo in ptr_zps})
                del last[lo], last[hi]
                break
    return inits, sp_inits


def stack_analysis(mem, opcodes, main_entries, nmi, irq, limit=256):
    memo, in_progress = {}, set()
    recursive, unbounded, txs = set(), set(), set()

    def func_depth(f):
        f &= 0xFFFF
        if f in memo:
            return memo[f]
        if f in in_progress:
            recursive.add(f)
            return 0
        in_progress.add(f)
        best, seen, work = 0, set(), [(f, 0)]
        while work:
            pc, d = work.pop()
            while True:
                pc &= 0xFFFF
                if (pc, d) in seen:
                    break
                seen.add((pc, d))
                ins = fetch(mem, opcodes, pc)
                if ins is None:
                    break
                mn, mode, size, opd = ins
                if mn in PUSH_MN:
                    d += 1
                    best = max(best, d)
                    if d > limit:
                        unbounded.add(f)
                        break
                elif mn in PULL_MN:
                    d = max(d - 1, 0)
                elif mn == 'TXS':
                    txs.add(pc)
                elif mn == 'JSR':
                    best = max(best, d + 2 + func_depth(opd))
                elif mn in ('RTS', 'RTI', 'BRK'):
                    break
                elif mn == 'JMP':
                    if mode == 'abs':
                        pc = opd
                        continue
                    break
                elif mode == 'rel':
                    tgt = rel_target(pc, opd)
                    if mn == 'BRA':
                        pc = tgt
                        continue
                    work.append((tgt, d))
                pc += size
        in_progress.discard(f)
        memo[f] = best
        return best

    main_depth = max([func_depth(e) for e in main_entries] or [0])
    nmi_depth = func_depth(nmi) if nmi is not None else None
    irq_depth = func_depth(irq) if irq is not None else None
    worst = main_depth
    if irq_depth is not None:
        worst += 3 + irq_depth
    if nmi_depth is not None:
        worst += 3 + nmi_depth
    top = sorted(memo.items(), key=lambda kv: -kv[1])[:8]
    return {
        'main_depth': main_depth, 'nmi_depth': nmi_depth, 'irq_depth': irq_depth,
        'worst_case': worst,
        'functions_analysed': len(memo),
        'deepest_functions': [{'addr': a, 'depth': d} for a, d in top],
        'recursive': sorted(recursive), 'unbounded': sorted(unbounded),
        'txs_sites': sorted(txs),
    }


def analyze_memory(mem, opcodes, insns, undefined, entries_info, io_ranges, ram_range):
    segs = segments_of(mem)

    # ---- code size / data split ------------------------------------------
    covered = set()
    size_hist = Counter()
    cat_bytes = Counter()
    for pc, op in insns:
        size = MODE_SIZE[opcodes[op][1]]
        covered.update(range(pc, pc + size))
        size_hist[size] += 1
        cat_bytes[opcodes[op][2]] += size
    code_bytes = len(covered)
    other = merge_ranges(a for a in mem if a not in covered)
    seg_rows = []
    for s, e in segs:
        c = sum(1 for a in range(s, e + 1) if a in covered)
        seg_rows.append({'start': s, 'end': e, 'size': e - s + 1,
                         'code': c, 'other': e - s + 1 - c})
    image = {
        'bytes': len(mem), 'code_bytes': code_bytes,
        'other_bytes': len(mem) - code_bytes,
        'avg_insn_len': (code_bytes / float(len(insns))) if insns else 0.0,
        'size_hist': dict(sorted(size_hist.items())),
        'code_by_category': dict(sorted(cat_bytes.items(), key=lambda kv: -kv[1])),
        'segments': seg_rows,
        'non_code_runs': sorted(({'start': a, 'end': b, 'size': b - a + 1} for a, b in other),
                                key=lambda r: -r['size'])[:12],
        'non_code_run_count': len(other),
    }

    # ---- accesses --------------------------------------------------------
    zp, zp_idx, ptr, ab, ab_idx, ind_jumps = collect_accesses(insns, opcodes, mem)

    zp_used = set(zp) | set(zp_idx)
    for p, e in ptr.items():
        zp_used.add(p)
        if e['izy'] or e['izp']:
            zp_used.add((p + 1) & 0xFF)       # (zp),Y and (zp) read two bytes
        # (zp,X): pointer table base only; its length is unknown
    zero_page = {
        'bytes_used': len(zp_used),
        'ranges': merge_ranges(zp_used),
        'direct': {a: {'reads': v[0], 'writes': v[1]} for a, v in sorted(zp.items())},
        'indexed': {a: {'reads': v['r'], 'writes': v['w'], 'modes': sorted(v['modes'])}
                    for a, v in sorted(zp_idx.items())},
    }

    inits, sp_inits = scan_constants(insns, opcodes, mem, set(ptr), io_ranges)
    inits_by_zp = {}
    for i in inits:
        inits_by_zp.setdefault(i['zp'], []).append(i)
    pointers = []
    for p, e in sorted(ptr.items()):
        kinds = [k for k in ('izy', 'izx', 'izp') if e[k]]
        pointers.append({
            'zp': p, 'kinds': kinds, 'uses': sum(e[k] for k in kinds),
            'reads': e['r'], 'writes': e['w'],
            'targets': sorted({(i['target'], i['region']) for i in inits_by_zp.get(p, [])}),
        })
    pointer_info = {
        'indirect_pointers': pointers,
        'initialisations': inits,
        'indirect_jumps': [{'ptr': a, 'mode': v['mode'], 'count': v['count'],
                            'in_image': a in mem}
                           for a, v in sorted(ind_jumps.items())],
    }

    # ---- absolute accesses ---------------------------------------------------
    groups = {'ram': {}, 'io': {}, 'image_reads': {}, 'image_writes': {}, 'stack': {}}
    refs = {'ram': set(), 'image': set()}
    for a, (r, w) in ab.items():
        reg = region_of(a, mem, io_ranges)
        key = reg if reg in ('ram', 'io', 'stack') else ('image_writes' if w else 'image_reads')
        groups[key][a] = {'reads': r, 'writes': w}
        if reg in refs:
            refs[reg].add(a)
    tables = []
    for base, v in ab_idx.items():
        reg = region_of(base, mem, io_ranges)
        if reg in refs:
            refs[reg].add(base)
    seg_end = lambda a: next((e for s, e in segs if s <= a <= e), None)
    for base, v in sorted(ab_idx.items()):
        reg = region_of(base, mem, io_ranges)
        ext = None
        if reg in refs:
            nxt = [a for a in refs[reg] if a > base]
            if nxt:
                ext = min(nxt) - base
            if reg == 'image':
                se = seg_end(base)
                if se is not None and (ext is None or base + ext > se + 1):
                    ext = se + 1 - base
        tables.append({'base': base, 'region': reg, 'reads': v['r'], 'writes': v['w'],
                       'modes': sorted(v['modes']), 'max_extent': ext})
    absolute = {
        'ram_variables': {a: v for a, v in sorted(groups['ram'].items())},
        'io': {a: v for a, v in sorted(groups['io'].items())},
        'stack_page': {a: v for a, v in sorted(groups['stack'].items())},
        'image_reads': {a: v for a, v in sorted(groups['image_reads'].items())},
        'image_writes': {a: v for a, v in sorted(groups['image_writes'].items())},
        'tables': tables,
    }

    # ---- stack -----------------------------------------------------------------
    st = stack_analysis(mem, opcodes, entries_info['main'], entries_info['nmi'], entries_info['irq'])
    st['stack_ops_in_code'] = {
        'push': sum(1 for _, op in insns if opcodes[op][0] in PUSH_MN),
        'pull': sum(1 for _, op in insns if opcodes[op][0] in PULL_MN),
        'jsr': sum(1 for _, op in insns if opcodes[op][0] == 'JSR'),
    }
    st['initial_sp'] = sorted(set(sp_inits))
    # a TXS fed by a constant LDX #imm (normal start-up code) is harmless;
    # only TXS with an unknown value makes the depth estimate unreliable
    st['txs_unknown'] = len(st['txs_sites']) > len(sp_inits)
    st['reliable'] = not (st['recursive'] or st['unbounded'] or st['txs_unknown'])

    # ---- RAM footprint (lower bound) ---------------------------------------------
    ram_addrs = set(groups['ram']) | {t['base'] for t in tables if t['region'] == 'ram'}
    ram_ranges = merge_ranges(ram_addrs)
    static_ram = len(zp_used) + len(ram_addrs)
    ptr_ram_targets = sorted({i['target'] for i in inits
                              if i['region'] in ('ram', 'zp', 'stack') and i['confirmed']})
    est = {
        'zero_page_bytes': len(zp_used),
        'ram_bytes_lower_bound': len(ram_addrs),
        'ram_ranges': ram_ranges,
        'static_total_lower_bound': static_ram,
        'stack_worst_case': st['worst_case'],
        'pointer_targets_in_ram': ptr_ram_targets,
        'ram_window': ram_range,
    }
    est['total_with_stack'] = static_ram + st['worst_case']
    if ram_range:
        lo, hi = ram_range
        used = sum(1 for a in zp_used | ram_addrs if lo <= a <= hi)
        stack_in = lo <= 0x100 <= hi
        est['ram_window_size'] = hi - lo + 1
        est['ram_window_static'] = used
        est['ram_window_free_for_dynamic'] = (hi - lo + 1) - used - (st['worst_case'] if stack_in else 0)

    return {'image': image, 'zero_page': zero_page, 'pointers': pointer_info,
            'absolute': absolute, 'stack': st, 'ram_estimate': est}


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------
def fmt_range(a, b):
    return '$%04X' % a if a == b else '$%04X-$%04X (%d B)' % (a, b, b - a + 1)


def fmt_ranges(rs, limit=10):
    s = ', '.join(fmt_range(a, b) for a, b in rs[:limit])
    if len(rs) > limit:
        s += ', ... (+%d more)' % (len(rs) - limit)
    return s or '-'


def text_report(meta, st, top):
    L = []
    L.append('6502 ISA coverage report')
    L.append('=' * 72)
    L.append('File           : %s' % meta['file'])
    L.append('CPU / mode     : %s / %s' % (meta['cpu'], meta['mode']))
    L.append('Segments       : %s' % ', '.join('$%04X-$%04X' % s for s in meta['segments']))
    L.append('Image size     : %d bytes' % meta['bytes'])
    L.append('Instructions   : %d decoded' % st['total_instructions'])
    L.append('Mnemonics used : %d / %d (%.1f%%)' % (
        st['mnemonics_used'], st['mnemonics_total'], pct(st['mnemonics_used'], st['mnemonics_total'])))
    L.append('Opcodes used   : %d / %d (%.1f%%)' % (
        st['opcodes_used'], st['opcodes_total'], pct(st['opcodes_used'], st['opcodes_total'])))
    if meta['undefined']:
        L.append('Undefined bytes: %d (likely data in the code stream; first at $%04X)' % (
            meta['undefined'], meta['first_undefined']))
    if meta.get('entries'):
        L.append('Entry points   : %s' % ', '.join('$%04X' % e for e in meta['entries']))
    L.append('')

    L.append('By category')
    L.append('-' * 72)
    L.append('%-14s %9s %9s %12s %12s' % ('Category', 'Instr.', '% total', 'Mnemonics', 'Opcodes'))
    for name, c in st['categories'].items():
        L.append('%-14s %9d %8.1f%% %7d/%-4d %7d/%-4d' % (
            name, c['count'], pct(c['count'], st['total_instructions']),
            c['mnemonics_used'], c['mnemonics_total'], c['opcodes_used'], c['opcodes_total']))
    L.append('')

    L.append('By instruction (sorted by usage)')
    L.append('-' * 72)
    L.append('%-5s %-13s %9s %8s  %s' % ('Mnem', 'Category', 'Count', '% total', 'Addressing modes used'))
    used = sorted((m for m in st['mnemonics'].items() if m[1]['count']),
                  key=lambda kv: -kv[1]['count'])
    for mn, m in used:
        modes = ' '.join('%s:%d' % (k, v['count']) for k, v in m['modes'].items() if v['count'])
        L.append('%-5s %-13s %9d %7.2f%%  %s' % (mn, m['category'], m['count'], m['percent'], modes))
    L.append('')

    unused = [mn for mn, m in st['mnemonics'].items() if not m['count']]
    L.append('Unused instructions (%d): %s' % (len(unused), ' '.join(unused) if unused else '-'))
    partial = [(mn, [k for k, v in m['modes'].items() if not v['count']])
               for mn, m in st['mnemonics'].items() if m['count'] and m['opcodes_used'] < m['opcodes_total']]
    if partial:
        L.append('')
        L.append('Addressing modes not used by otherwise-used instructions')
        for mn, miss in partial:
            L.append('  %-4s %s' % (mn, ' '.join(miss)))
    if top:
        L.append('')
        L.append('Top %d opcodes' % top)
        rows = sorted(((v['count'], mn, mode, v['opcode'])
                       for mn, m in st['mnemonics'].items()
                       for mode, v in m['modes'].items() if v['count']), reverse=True)[:top]
        for c, mn, mode, op in rows:
            L.append('  $%02X  %-4s %-4s %9d' % (op, mn, mode, c))
    return '\n'.join(L) + '\n'


def text_memory_report(meta, mm):
    im, zp, pt, ab = mm['image'], mm['zero_page'], mm['pointers'], mm['absolute']
    sk, es = mm['stack'], mm['ram_estimate']
    L = ['', '6502 memory analysis', '=' * 72]

    L.append('Image (ROM / initialised data)')
    L.append('-' * 72)
    L.append('Total bytes     : %d' % im['bytes'])
    L.append('Code            : %d bytes (%.1f%%)' % (im['code_bytes'], pct(im['code_bytes'], im['bytes'])))
    L.append('Data / non-code : %d bytes (%.1f%%)' % (im['other_bytes'], pct(im['other_bytes'], im['bytes'])))
    L.append('Avg insn length : %.2f bytes   (%s)' % (
        im['avg_insn_len'], ', '.join('%d-byte: %d' % kv for kv in im['size_hist'].items())))
    if meta['mode'] == 'linear':
        L.append('Note            : linear mode counts every decodable byte as code; use')
        L.append('                  --mode flow for a more reliable code/data split.')
    L.append('')
    L.append('%-21s %8s %8s %8s' % ('Segment', 'Size', 'Code', 'Data'))
    for s in im['segments']:
        L.append('$%04X-$%04X         %8d %8d %8d' % (s['start'], s['end'], s['size'], s['code'], s['other']))
    L.append('')
    L.append('Code bytes by category')
    for cat, b in im['code_by_category'].items():
        L.append('  %-14s %7d bytes %6.1f%%' % (cat, b, pct(b, im['code_bytes'])))
    if im['non_code_runs']:
        L.append('')
        L.append('Largest non-code runs (%d total) - data tables, strings, padding, unreached code'
                 % im['non_code_run_count'])
        for r in im['non_code_runs'][:8]:
            L.append('  %s' % fmt_range(r['start'], r['end']))
    L.append('')

    L.append('Zero page')
    L.append('-' * 72)
    L.append('Bytes referenced: %d / 256 (%.1f%%)' % (zp['bytes_used'], pct(zp['bytes_used'], 256)))
    L.append('Ranges          : %s' % fmt_ranges(zp['ranges']))
    hot = sorted(zp['direct'].items(), key=lambda kv: -(kv[1]['reads'] + kv[1]['writes']))[:8]
    if hot:
        L.append('Most used direct locations (reads/writes):')
        for a, v in hot:
            L.append('  $%02X  r:%-5d w:%-5d' % (a, v['reads'], v['writes']))
    if zp['indexed']:
        L.append('Indexed bases (zp,X / zp,Y): %s' % ' '.join(
            '$%02X' % a for a in zp['indexed']))
    L.append('')

    L.append('Pointers')
    L.append('-' * 72)
    L.append('Zero-page pointers used through (zp),Y / (zp,X) / (zp): %d' % len(pt['indirect_pointers']))
    if pt['indirect_pointers']:
        L.append('%-10s %-10s %6s %6s %6s  %s' % ('ZP ptr', 'Mode', 'Uses', 'Reads', 'Writes', 'Statically set to'))
        for p in pt['indirect_pointers']:
            tg = ', '.join('$%04X [%s]' % t for t in p['targets']) or '(not statically initialised)'
            L.append('$%02X/$%02X    %-10s %6d %6d %6d  %s' % (
                p['zp'], (p['zp'] + 1) & 0xFF, ','.join(p['kinds']), p['uses'], p['reads'], p['writes'], tg))
    conf = [i for i in pt['initialisations'] if i['confirmed']]
    unconf = len(pt['initialisations']) - len(conf)
    if conf:
        L.append('Pointer initialisations found: %d' % len(conf))
        for i in conf[:12]:
            L.append('  at $%04X: $%02X/$%02X <- $%04X (%s)' % (
                i['pc'], i['zp'], i['zp'] + 1, i['target'], i['region']))
    if unconf:
        L.append('(%d further constant zp,zp+1 store pairs are not used as pointers; ignored)' % unconf)
    if pt['indirect_jumps']:
        L.append('Indirect jumps (JMP (abs) / JMP (abs,X)): %s' % ', '.join(
            '$%04X x%d%s' % (j['ptr'], j['count'], '' if j['in_image'] else ' [RAM vector]')
            for j in pt['indirect_jumps']))
    L.append('')

    L.append('Absolute data accesses')
    L.append('-' * 72)
    L.append('RAM variables (abs) : %d addresses  %s' % (
        len(ab['ram_variables']), fmt_ranges(merge_ranges(ab['ram_variables']), 6)))
    if ab['io']:
        L.append('I/O (--io)          : %d addresses  %s' % (
            len(ab['io']), fmt_ranges(merge_ranges(ab['io']), 6)))
    if ab['stack_page']:
        L.append('Stack page accessed : %s' % ' '.join('$%04X' % a for a in ab['stack_page']))
    L.append('Image data read    : %d addresses  %s' % (
        len(ab['image_reads']), fmt_ranges(merge_ranges(ab['image_reads']), 6)))
    if ab['image_writes']:
        L.append('WRITES INTO IMAGE   : %s  (self-modifying code or RAM inside the image)' %
                 ' '.join('$%04X' % a for a in ab['image_writes']))
    if ab['tables']:
        L.append('Indexed tables / arrays (abs,X / abs,Y):')
        L.append('  %-8s %-6s %6s %6s  %-8s %s' % ('Base', 'Where', 'Reads', 'Writes', 'Index', 'Extent <='))
        for t in ab['tables'][:20]:
            L.append('  $%04X   %-6s %6d %6d  %-8s %s' % (
                t['base'], t['region'], t['reads'], t['writes'], ','.join(t['modes']),
                '%d B' % t['max_extent'] if t['max_extent'] else 'unknown'))
        if len(ab['tables']) > 20:
            L.append('  ... (+%d more)' % (len(ab['tables']) - 20))
    L.append('')

    L.append('Stack')
    L.append('-' * 72)
    so = sk['stack_ops_in_code']
    L.append('Static counts   : JSR %d, push %d, pull %d' % (so['jsr'], so['push'], so['pull']))
    L.append('Main depth      : %d bytes' % sk['main_depth'])
    if sk['irq_depth'] is not None:
        L.append('IRQ/BRK handler : %d bytes (+3 for the interrupt frame)' % sk['irq_depth'])
    if sk['nmi_depth'] is not None:
        L.append('NMI handler     : %d bytes (+3 for the interrupt frame)' % sk['nmi_depth'])
    L.append('Worst case      : %d bytes of the 256-byte stack page%s' % (
        sk['worst_case'], '' if sk['reliable'] else '  (UNRELIABLE, see below)'))
    if sk['initial_sp']:
        L.append('Initial SP      : %s' % ', '.join('$%02X' % v for v in sk['initial_sp']))
    if sk['recursive']:
        L.append('Recursion at   : %s (depth unbounded)' % ' '.join('$%04X' % a for a in sk['recursive']))
    if sk['unbounded']:
        L.append('Push loops in : %s (depth unbounded)' % ' '.join('$%04X' % a for a in sk['unbounded']))
    if sk['txs_unknown']:
        L.append('TXS at         : %s (stack pointer set from an unknown value)' %
                 ' '.join('$%04X' % a for a in sk['txs_sites']))
    if sk['deepest_functions'] and sk['functions_analysed'] > 1:
        L.append('Deepest routines: %s' % ', '.join(
            '$%04X:%d' % (f['addr'], f['depth']) for f in sk['deepest_functions'][:5]))
    L.append('')

    L.append('RAM footprint estimate (lower bound for static data)')
    L.append('-' * 72)
    L.append('Zero page       : %d bytes' % es['zero_page_bytes'])
    L.append('Other RAM       : %d bytes in %d range(s)  %s' % (
        es['ram_bytes_lower_bound'], len(es['ram_ranges']), fmt_ranges(es['ram_ranges'], 6)))
    L.append('Stack (worst)   : %d bytes' % es['stack_worst_case'])
    L.append('Total           : >= %d bytes   (array lengths, pointer buffers and heap not included)'
             % es['total_with_stack'])
    if es['pointer_targets_in_ram']:
        L.append('Buffers reached through pointers (size unknown): %s' % ' '.join(
            '$%04X' % a for a in es['pointer_targets_in_ram']))
    if 'ram_window_size' in es:
        L.append('RAM window      : %d bytes, %d referenced statically -> about %d bytes left '
                 'for dynamic data' % (es['ram_window_size'], es['ram_window_static'],
                                       es['ram_window_free_for_dynamic']))
    L.append('Dynamic memory  : not determinable statically (heap / pointer buffer sizes depend on run time)')
    return '\n'.join(L) + '\n'


def html_report(meta, st, mm=None):
    e = html.escape
    out = []
    out.append('<!DOCTYPE html><html><head><meta charset="utf-8">')
    out.append('<title>6502 ISA coverage - %s</title>' % e(meta['file']))
    out.append('''<style>
body{font-family:system-ui,sans-serif;margin:2rem;color:#222}
table{border-collapse:collapse;margin:1rem 0}
th,td{border:1px solid #ccc;padding:.25rem .6rem;text-align:right}
th{background:#f0f0f0}td.l,th.l{text-align:left}
tr.unused td{color:#999}
.used{background:#cfe8cf}.none{background:#f4d4d4}
.bar{display:inline-block;height:.7em;background:#4a8;vertical-align:middle}
.cbar{display:inline-block;height:.7em;background:#58c;vertical-align:middle}
code{background:#f4f4f4;padding:0 .3em}
</style></head><body>''')
    out.append('<h1>6502 ISA coverage report</h1>')
    out.append('<p><b>File:</b> %s<br><b>CPU / mode:</b> %s / %s<br><b>Segments:</b> %s<br>'
               '<b>Instructions decoded:</b> %d<br><b>Mnemonics used:</b> %d / %d (%.1f%%)<br>'
               '<b>Opcodes used:</b> %d / %d (%.1f%%)</p>' % (
                   e(meta['file']), meta['cpu'], meta['mode'],
                   ', '.join('$%04X-$%04X' % s for s in meta['segments']),
                   st['total_instructions'], st['mnemonics_used'], st['mnemonics_total'],
                   pct(st['mnemonics_used'], st['mnemonics_total']),
                   st['opcodes_used'], st['opcodes_total'], pct(st['opcodes_used'], st['opcodes_total'])))
    if meta['undefined']:
        out.append('<p><b>Undefined bytes:</b> %d (likely data inside the code stream)</p>' % meta['undefined'])

    out.append('<h2>By category</h2><table><tr><th class="l">Category</th><th>Instructions</th>'
               '<th>% total</th><th>Mnemonics</th><th>Opcodes</th></tr>')
    for name, c in st['categories'].items():
        out.append('<tr><td class="l">%s</td><td>%d</td><td>%.1f%%</td><td>%d/%d</td><td>%d/%d</td></tr>' % (
            e(name), c['count'], pct(c['count'], st['total_instructions']),
            c['mnemonics_used'], c['mnemonics_total'], c['opcodes_used'], c['opcodes_total']))
    out.append('</table>')

    out.append('<h2>By instruction</h2><table><tr><th class="l">Mnemonic</th><th class="l">Category</th>'
               '<th>Count</th><th>% total</th><th class="l">Opcodes (mode, <code>opcode</code>, count)</th></tr>')
    for mn, m in st['mnemonics'].items():
        cells = []
        for mode, v in m['modes'].items():
            cls = 'used' if v['count'] else 'none'
            cells.append('<span class="%s">&nbsp;%s <code>$%02X</code>: %d&nbsp;</span>' % (
                cls, mode, v['opcode'], v['count']))
        bar = '<span class="bar" style="width:%dpx"></span> ' % int(min(m['percent'], 100) * 2)
        out.append('<tr class="%s"><td class="l"><b>%s</b></td><td class="l">%s</td><td>%d</td>'
                   '<td>%s%.2f%%</td><td class="l">%s</td></tr>' % (
                       '' if m['count'] else 'unused', mn, e(m['category']), m['count'],
                       bar, m['percent'], ' '.join(cells)))
    out.append('</table>')
    if mm:
        out.append(html_memory_section(meta, mm))
    out.append('</body></html>')
    return '\n'.join(out)


def html_memory_section(meta, mm):
    e = html.escape
    im, zp, pt, ab = mm['image'], mm['zero_page'], mm['pointers'], mm['absolute']
    sk, es = mm['stack'], mm['ram_estimate']
    o = ['<h1>Memory analysis</h1>']
    o.append('<h2>Image</h2><p><b>Total:</b> %d bytes &mdash; <b>code:</b> %d (%.1f%%), '
             '<b>data / non-code:</b> %d (%.1f%%)<br><b>Average instruction length:</b> %.2f bytes (%s)</p>' % (
                 im['bytes'], im['code_bytes'], pct(im['code_bytes'], im['bytes']),
                 im['other_bytes'], pct(im['other_bytes'], im['bytes']), im['avg_insn_len'],
                 ', '.join('%d-byte: %d' % kv for kv in im['size_hist'].items())))
    if meta['mode'] == 'linear':
        o.append('<p><i>Linear mode counts every decodable byte as code; use <code>--mode flow</code> '
                 'for a more reliable code/data split.</i></p>')
    o.append('<table><tr><th class="l">Segment</th><th>Size</th><th>Code</th><th>Data</th></tr>')
    for s in im['segments']:
        o.append('<tr><td class="l">$%04X-$%04X</td><td>%d</td><td>%d</td><td>%d</td></tr>' % (
            s['start'], s['end'], s['size'], s['code'], s['other']))
    o.append('</table><table><tr><th class="l">Category</th><th>Code bytes</th><th>% of code</th></tr>')
    for cat, b in im['code_by_category'].items():
        o.append('<tr><td class="l">%s</td><td>%d</td><td><span class="cbar" style="width:%dpx"></span> %.1f%%</td></tr>' % (
            e(cat), b, int(pct(b, im['code_bytes']) * 2), pct(b, im['code_bytes'])))
    o.append('</table>')
    if im['non_code_runs']:
        o.append('<p><b>Largest non-code runs:</b> %s</p>' % e(', '.join(
            fmt_range(r['start'], r['end']) for r in im['non_code_runs'][:8])))

    o.append('<h2>Zero page</h2><p><b>%d / 256 bytes referenced.</b> Ranges: %s</p>' % (
        zp['bytes_used'], e(fmt_ranges(zp['ranges']))))

    o.append('<h2>Pointers</h2>')
    if pt['indirect_pointers']:
        o.append('<table><tr><th class="l">ZP pointer</th><th class="l">Mode</th><th>Uses</th>'
                 '<th>Reads</th><th>Writes</th><th class="l">Statically set to</th></tr>')
        for p in pt['indirect_pointers']:
            tg = ', '.join('$%04X [%s]' % t for t in p['targets']) or '(not statically initialised)'
            o.append('<tr><td class="l">$%02X/$%02X</td><td class="l">%s</td><td>%d</td><td>%d</td>'
                     '<td>%d</td><td class="l">%s</td></tr>' % (
                         p['zp'], (p['zp'] + 1) & 0xFF, ','.join(p['kinds']), p['uses'],
                         p['reads'], p['writes'], e(tg)))
        o.append('</table>')
    else:
        o.append('<p>No indirect zero-page pointers used.</p>')
    if pt['indirect_jumps']:
        o.append('<p><b>Indirect jumps:</b> %s</p>' % e(', '.join(
            '$%04X x%d' % (j['ptr'], j['count']) for j in pt['indirect_jumps'])))

    o.append('<h2>Absolute data accesses</h2><ul>')
    o.append('<li>RAM variables: %d addresses %s</li>' % (
        len(ab['ram_variables']), e(fmt_ranges(merge_ranges(ab['ram_variables']), 6))))
    if ab['io']:
        o.append('<li>I/O: %d addresses %s</li>' % (len(ab['io']), e(fmt_ranges(merge_ranges(ab['io']), 6))))
    o.append('<li>Image data read: %d addresses</li>' % len(ab['image_reads']))
    if ab['image_writes']:
        o.append('<li><b>Writes into image:</b> %s</li>' % e(' '.join('$%04X' % a for a in ab['image_writes'])))
    o.append('</ul>')
    if ab['tables']:
        o.append('<table><tr><th class="l">Base</th><th class="l">Where</th><th>Reads</th><th>Writes</th>'
                 '<th class="l">Index</th><th>Extent &le;</th></tr>')
        for t in ab['tables'][:40]:
            o.append('<tr><td class="l">$%04X</td><td class="l">%s</td><td>%d</td><td>%d</td>'
                     '<td class="l">%s</td><td>%s</td></tr>' % (
                         t['base'], t['region'], t['reads'], t['writes'], ','.join(t['modes']),
                         '%d B' % t['max_extent'] if t['max_extent'] else 'unknown'))
        o.append('</table>')

    o.append('<h2>Stack</h2><p>Main: %d B' % sk['main_depth'])
    if sk['irq_depth'] is not None:
        o.append(' &middot; IRQ: %d B (+3)' % sk['irq_depth'])
    if sk['nmi_depth'] is not None:
        o.append(' &middot; NMI: %d B (+3)' % sk['nmi_depth'])
    o.append('<br><b>Worst case: %d bytes</b>%s</p>' % (
        sk['worst_case'], '' if sk['reliable'] else ' <i>(unreliable: recursion, push loop or TXS found)</i>'))

    o.append('<h2>RAM footprint (lower bound)</h2><p>Zero page: %d B &middot; other RAM: %d B &middot; '
             'stack: %d B<br><b>Total &ge; %d bytes</b> (array lengths, pointer buffers and heap not included)</p>' % (
                 es['zero_page_bytes'], es['ram_bytes_lower_bound'], es['stack_worst_case'],
                 es['total_with_stack']))
    if 'ram_window_size' in es:
        o.append('<p>RAM window %d B, %d referenced statically &rarr; about %d B left for dynamic data.</p>' % (
            es['ram_window_size'], es['ram_window_static'], es['ram_window_free_for_dynamic']))
    return '\n'.join(o)


def write_csv(path, st):
    with open(path, 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['mnemonic', 'category', 'mode', 'opcode', 'count', 'percent_of_total'])
        for mn, m in st['mnemonics'].items():
            for mode, v in m['modes'].items():
                w.writerow([mn, m['category'], mode, '0x%02X' % v['opcode'], v['count'],
                            '%.4f' % pct(v['count'], st['total_instructions'])])


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def parse_int(s):
    return int(s, 0) if not s.startswith('$') else int(s[1:], 16)


def parse_range(s):
    a, b = s.replace('$', '0x').split('-')
    return int(a, 0), int(b, 0)


def main():
    ap = argparse.ArgumentParser(description='6502 instruction coverage and memory analysis '
                                             'from an Intel HEX (.ihx) file')
    ap.add_argument('ihx', help='input Intel HEX file')
    ap.add_argument('--cpu', choices=['6502', '65c02'], default='6502',
                    help='instruction set to decode against (default: 6502, 151 official opcodes)')
    ap.add_argument('--mode', choices=['linear', 'flow'], default='linear',
                    help='linear sweep or recursive-descent from entry points (default: linear)')
    ap.add_argument('--entry', action='append', default=[], type=parse_int, metavar='ADDR',
                    help='extra entry point for --mode flow and the stack analysis '
                         '(e.g. 0x0200 or $0200); repeatable')
    ap.add_argument('--range', dest='ranges', action='append', default=[], metavar='START-END',
                    help='only analyse this address range (e.g. 0x8000-0xBFFF); repeatable')
    ap.add_argument('--io', action='append', default=[], metavar='START-END',
                    help='address range of memory-mapped I/O, excluded from RAM (e.g. 0xD000-0xDFFF); repeatable')
    ap.add_argument('--ram', metavar='START-END',
                    help='RAM window of the target (e.g. 0x0000-0x07FF) to estimate the space left for dynamic data')
    ap.add_argument('--no-mem', action='store_true', help='skip the memory analysis')
    ap.add_argument('--html', metavar='FILE', help='write an HTML report')
    ap.add_argument('--csv', metavar='FILE', help='write a CSV with one row per opcode')
    ap.add_argument('--json', metavar='FILE', help='write a JSON report')
    ap.add_argument('--top', type=int, default=10, help='show the N most used opcodes (default 10, 0 = off)')
    ap.add_argument('--quiet', action='store_true', help='do not print the text report')
    args = ap.parse_args()

    try:
        mem, ihx_start = parse_ihex(args.ihx)
    except (OSError, ValueError) as ex:
        sys.exit('error: %s' % ex)
    if not mem:
        sys.exit('error: no data records found in %s' % args.ihx)

    if args.ranges:
        keep = [parse_range(r) for r in args.ranges]
        mem = {a: v for a, v in mem.items() if any(lo <= a <= hi for lo, hi in keep)}
        if not mem:
            sys.exit('error: no data inside the requested range(s)')

    io_ranges = [parse_range(r) for r in args.io]
    ram_range = parse_range(args.ram) if args.ram else None

    isa, opcodes = build_isa(args.cpu)
    segs = segments_of(mem)
    vec = vectors_of(mem)

    entries = []
    if args.mode == 'linear':
        insns, undefined, truncated = decode_linear(mem, opcodes)
    else:
        entries = args.entry + list(vec.values())
        if ihx_start is not None:
            entries.append(ihx_start)
        if not entries:
            entries = [s[0] for s in segs]
        insns, undefined, _ = decode_flow(mem, opcodes, entries)

    st = compute_stats(isa, opcodes, insns)
    meta = {
        'file': args.ihx, 'cpu': args.cpu, 'mode': args.mode,
        'segments': segs, 'bytes': len(mem),
        'undefined': len(undefined),
        'first_undefined': undefined[0][0] if undefined else None,
        'entries': entries,
    }

    mm = None
    if not args.no_mem:
        main_entries = list(args.entry)
        if 'reset' in vec:
            main_entries.append(vec['reset'])
        if ihx_start is not None:
            main_entries.append(ihx_start)
        if not main_entries and 'nmi' not in vec and 'irq' not in vec:
            main_entries = [segs[0][0]]
        mm = analyze_memory(mem, opcodes, insns, undefined,
                            {'main': main_entries, 'nmi': vec.get('nmi'), 'irq': vec.get('irq')},
                            io_ranges, ram_range)

    if not args.quiet:
        sys.stdout.write(text_report(meta, st, args.top))
        if mm:
            sys.stdout.write(text_memory_report(meta, mm))
    if args.html:
        with open(args.html, 'w') as f:
            f.write(html_report(meta, st, mm))
        print('HTML report written to %s' % args.html, file=sys.stderr)
    if args.csv:
        write_csv(args.csv, st)
        print('CSV written to %s' % args.csv, file=sys.stderr)
    if args.json:
        data = {'meta': meta, 'stats': st}
        if mm:
            data['memory'] = mm
        with open(args.json, 'w') as f:
            json.dump(data, f, indent=2)
        print('JSON written to %s' % args.json, file=sys.stderr)


if __name__ == '__main__':
    main()