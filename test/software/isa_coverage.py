# -*- coding: utf-8 -*-
"""
Created on Wed Dec  9 14:11:09 2026

@author: dcr
"""

#!/usr/bin/env python3
"""
m6502_isa_coverage.py - Extract the 6502 instructions used by an application.

Reads an Intel HEX (.ihx / .hex) file, decodes the 6502 machine code and
reports which instructions / opcodes / addressing modes are used, in the
spirit of https://github.com/davidcastells/riscvisacoverage

Examples:
    python3 m6502_isa_coverage.py prog.ihx
    python3 m6502_isa_coverage.py prog.ihx --html report.html --csv report.csv
    python3 m6502_isa_coverage.py prog.ihx --cpu 65c02 --mode flow --entry 0x0200
    python3 m6502_isa_coverage.py prog.ihx --json report.json --quiet

Analysis modes:
    linear  (default) decode every byte of every contiguous segment in order.
            Simple, like an objdump based tool, but data embedded in code
            will be decoded as (bogus) instructions.
    flow    recursive descent from the entry points (reset/NMI/IRQ vectors at
            $FFFA-$FFFF if present, the IHX start record, and any --entry).
            Follows JMP/JSR/branches, so inline data is skipped, but code only
            reached through indirect jumps / RTS tricks is missed.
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
                off = operand - 256 if operand & 0x80 else operand
                work.append((pc + 2 + off) & 0xFFFF)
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
    out = []
    for a in (0xFFFA, 0xFFFC, 0xFFFE):
        if a in mem and (a + 1) in mem:
            out.append(mem[a] | (mem[a + 1] << 8))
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
# Reports
# --------------------------------------------------------------------------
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


def html_report(meta, st):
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
    out.append('</table></body></html>')
    return '\n'.join(out)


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


def main():
    ap = argparse.ArgumentParser(description='6502 instruction coverage from an Intel HEX (.ihx) file')
    ap.add_argument('ihx', help='input Intel HEX file')
    ap.add_argument('--cpu', choices=['6502', '65c02'], default='6502',
                    help='instruction set to decode against (default: 6502, 151 official opcodes)')
    ap.add_argument('--mode', choices=['linear', 'flow'], default='linear',
                    help='linear sweep or recursive-descent from entry points (default: linear)')
    ap.add_argument('--entry', action='append', default=[], type=parse_int, metavar='ADDR',
                    help='extra entry point for --mode flow (e.g. 0x0200 or $0200); repeatable')
    ap.add_argument('--range', dest='ranges', action='append', default=[], metavar='START-END',
                    help='only analyse this address range (e.g. 0x8000-0xBFFF); repeatable')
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
        keep = []
        for r in args.ranges:
            a, b = r.replace('$', '0x').split('-')
            keep.append((int(a, 0), int(b, 0)))
        mem = {a: v for a, v in mem.items() if any(lo <= a <= hi for lo, hi in keep)}
        if not mem:
            sys.exit('error: no data inside the requested range(s)')

    isa, opcodes = build_isa(args.cpu)
    segs = segments_of(mem)

    entries = []
    if args.mode == 'linear':
        insns, undefined, truncated = decode_linear(mem, opcodes)
    else:
        entries = args.entry + vectors_of(mem)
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

    if not args.quiet:
        sys.stdout.write(text_report(meta, st, args.top))
    if args.html:
        with open(args.html, 'w') as f:
            f.write(html_report(meta, st))
        print('HTML report written to %s' % args.html, file=sys.stderr)
    if args.csv:
        write_csv(args.csv, st)
        print('CSV written to %s' % args.csv, file=sys.stderr)
    if args.json:
        with open(args.json, 'w') as f:
            json.dump({'meta': meta, 'stats': st}, f, indent=2)
        print('JSON written to %s' % args.json, file=sys.stderr)


if __name__ == '__main__':
    main()