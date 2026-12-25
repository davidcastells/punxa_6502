# -*- coding: utf-8 -*-
"""
Created on Fri Nov 13 18:48:21 2026

@author: dcr
"""

import py4hw

from .sequencer import Sequencer
from punxa_6502.algorithmic.control_unit import ControlUnit6502Algorithmic

class MicrocodedControlUnit6502(py4hw.Logic):
    
    def __init__(self, parent, name:str, reset, status, control):        
        super().__init__(parent, name)

        self.addIn('reset', reset)

        for key in status.keys():
            self.addIn(key, status[key])

        
        for key in control.keys():
            self.addOut(key, control[key])
            
            
        self.status = status
        self.control = control
        
        # INS_EXE = 0
        # INS_JC =  1     # conditional jump
        # INS_JMP = 2     # jump 
        # INS_JSR = 3     # jump subroutine
        # INS_RET = 4     # ret subroutine
        
        rom_add_w = 11
        
        ins = self.wire('ins', 3)
        cond = self.wire('cond')
        dispatch = self.wire('dispatch')
        pc = self.wire('pc', rom_add_w )
        rom_address = self.wire('rom_address', rom_add_w )
        address = self.wire('address', rom_add_w )
        oe = self.wire('oe')
        
        # Dispatch indicates we are processing an instruction through the 
        # sequencer. Fetch indicates we should jump to the vector defined by IR
        # Dispatch
        #   - is set to 1 when fetch is over (how to know ?)
        #   - is reset to 0 when finish_dispatch if dispatch was active
        
        fetch = self.wire('fetch')
        finish_dispatch = self.wire('finish_dispatch')
        act_finish_dispatch = self.wire('act_finish_dispatch')
        set_dispatch= self.wire('set_dispatch')
        
        py4hw.And(self, 'act_finish_dispatch', [dispatch , finish_dispatch, oe], act_finish_dispatch)
        py4hw.Or2(self, 'set_dispatch', fetch, act_finish_dispatch, set_dispatch)
        py4hw.Not(self, 'fetch', dispatch, fetch)
        
        # We start by executing fetch 
        py4hw.Reg(self, 'dispatch', d=fetch, q=dispatch, enable=set_dispatch, reset=reset, reset_value=1)
        py4hw.Mux2(self, 'rom_address', sel=dispatch, sel0=status['q_IR'], sel1=pc, r=rom_address)
        
        
        
        # build condition mux
        nstatus = len(status) - 1 # ignore q_IR
        
        import math
        nsw = int(math.ceil(math.log2(nstatus * 2))) 
        nstatus_p2 = 1 << nsw
        
        sel_cond = self.wire('sel_cond', nsw)
        
        # We ignore q_IR from status signals
        # We have to build a condition mux, but we need 
        # both the positive and the negated value of the 
        # status signals
        list_status_keys = list(status.keys())
        list_status_keys.remove('q_IR')
        
        mux_wires = []
        for key in list_status_keys:
            status_signal = status[key]
            # Check if the source of this signal is not sequential,
            # if so, add a register. All conditions should be registered
            if not(status_signal.source.parent.isClockable()):
                registered_status = self.wire(f'reg_{key}')
                py4hw.Reg(self, f'reg_{key}', status_signal, registered_status)
                status_signal = registered_status
                
            negated_status_signal = self.wire(f'n_{key}')
            py4hw.Not(self, f'n_{key}', status_signal, negated_status_signal)
            mux_wires.append(status_signal)
            mux_wires.append(negated_status_signal)
        
        # fill the rest with zero
        zero = self.wire('zero')
        py4hw.Constant(self, 'zero', 0, zero)
        
        for i in range(len(mux_wires), nstatus_p2):
            mux_wires.append(zero)
            
        py4hw.Mux(self, 'cond_mux', sel=sel_cond, ins=mux_wires, r=cond)
        

        # With control signals we have to add finish_dispatch and use
        # the oe signal to enable them only in EXE instructions
        extended_control = {}
        extended_control['finish_dispatch'] = finish_dispatch
        
        for key_c in control.keys():
            c = control[key_c]
            enabled_c = self.wire(f'exe_{c.name}', c.getWidth())
            py4hw.BufEnable(self, f'exe_{c.name}', enabled_c, oe, c)
            extended_control[key_c] = enabled_c
            
        
        
        # @todo WE SHOULD AUTOMATICALLY BUILD THE ROM        
        # ANALYZING THE CODE OF THE ALGORITHMIC MODEL IMPLEMENTATION
        # TAKING INTO ACCOUNT THAT INSTEAD OF THE HUGE IF/ELSE STRUCTURE
        # WE SHOULD USE A VECTORED APPROACH HERE. THE FIRST 256 POSITIONS
        # SHOULD CONTAIN JMP INSTRUCTIONS TO THE INSTRUCTION SUBPROGRAM

        control_keys = list(extended_control.keys())
        control_widths = {}
        nc = 0
        for key in control_keys:
            control_widths[key] = extended_control[key].getWidth()
            nc += extended_control[key].getWidth()

        rom_control = self.wire('rom_control', nc)
        py4hw.RangesLSBF(self, 'control', rom_control, list(extended_control.values()), useWireNames=True)


        cond_index = {'q_B': 0, 'q_C':1, 'q_D':2, 'q_Z':3, 'q_N':4, 'q_I':5, 'q_V':6,
                      'alu_C':7, 'alu_V':8, 'alu_Z':9, 'alu_N':10 }
            
        na = rom_add_w # the address of the ROM memory is stored
        nac = max(nc, na) # number of address or control bits
        rom_line= self.wire('rom_line', 3 + nsw + nac)
        
        from .python2microcode import Python2SequencerROM
        
        rom = Python2SequencerROM(control_widths, cond_index, nsw, nac, 
                                  addr_width=rom_add_w , baseline={'alu_op': 0})
        rom.analyzeClass(ControlUnit6502Algorithmic)
        fetch_addr = rom.address_of('fetchIR')      # 257 with the current layout

        self.rom_compiler = rom
        print(*rom.warnings, sep='\n')
        contents, line_width = rom.contents(), rom.line_width   # feeds AsynchronousROM and the rom_line wire
        
        print('Expected ROM Line width=', 3+nsw+nac)
        print('ROM Line width=', line_width)

        MicrocodingROM(self, 'rom', rom_address, rom_line, contents, **rom.rom_metadata())
        
        auto_reset = self.wire('auto_reset')
        seq_reset = self.wire('seq_reset')
        
        py4hw.AutoReset(self, 'auto_reset', auto_reset)
        py4hw.Or2(self, 'seq_reset', reset, auto_reset, seq_reset)
        
        
        Sequencer(self, 'seq', seq_reset, ins, cond, address, pc, oe, 3, reset_pc=fetch_addr)
        
        # ROM Line structure
        # instruction (3 bits) | condition (nsw bits) | address / control (nac bits)
        py4hw.Range(self, 'rom_control', rom_line, nc-1, 0, rom_control)
        py4hw.Range(self, 'address', rom_line, na-1, 0, address)
        py4hw.Range(self, 'cond', rom_line, nac+nsw-1, nac, sel_cond)
        py4hw.Range(self, 'ins', rom_line, nac+3+nsw-1, nac+nsw, ins)

        RetiredInsCounter(self, 'retired', act_finish_dispatch)
        
        InstructionTracer(self, 'tracer', act_finish_dispatch, status,
                  self.parent.children['datapath'], control=control)

class RetiredInsCounter(py4hw.Logic):
    def __init__(self, parent, name, inc):
        super().__init__(parent, name)
        
        self.inc = self.addIn('inc', inc)
        self.v = 0
        
    def isSynthesizable(self):
        return False
    
    def clock(self):
        if (self.inc.get() == 1):
            self.v += 1 


        
class MicrocodingROM(py4hw.AsynchronousROM):

    def __init__(self, parent, name, address, data, contents,
                 layout=None, nsw=0, nac=0, labels=None,
                 ins_names=None, cond_names=None):
        """
        layout:     ordered {signal: (lsb, width)} of the control fields
        nsw, nac:   widths of the condition-select field and of the shared
                    address/control field (line = ins | cond | addr/ctrl)
        labels:     {rom_address: 'label1,label2'}
        ins_names:  {ins_value: 'EXE'}
        cond_names: {cond_value: 'q_Z'}  (odd values are inverted: '!q_Z')
        """
        super().__init__(parent, name, address, data, contents)
        self.layout = dict(layout or {})
        self.nsw, self.nac = nsw, nac
        self.labels = labels or {}
        self.ins_names = ins_names or {}
        self.cond_names = cond_names or {}
        self._tree = None          # set by tkinter_gui, cleared on destroy
        self._shown = None         # last address shown in the GUI
        self._pending = False      # an update is already scheduled

    def propagate(self):
        super().propagate()        # normal ROM behavior: data = contents[address]
        if self._tree is not None and not self._pending:
            self._pending = True
            try:
                self._tree.after_idle(self._update_selection)
            except Exception:
                self._pending = False   # widget is going away

    SCROLL_MARGIN = 3

    def _update_selection(self):
        self._pending = False
        tree = self._tree
        if tree is None:
            return
        
        a = self.read_address.get()
        
        items = tree.get_children()
        if a >= len(items):
            return
        
        self._shown = a
        item = items[a]
        tree.selection_set(item)
        tree.focus(item)
        
        print('Select ROM line:', a, item)
        #self._scroll_to_row(a)
        
    def _viewport(self):
        """(first_row_index, visible_row_count) or None if not laid out yet."""
        tree = self._tree
        first_item = ''
        for y in range(0, 80):                    # skip the heading
            first_item = tree.identify_row(y)
            if first_item:
                break
        if not first_item:
            return None
        bb = tree.bbox(first_item)
        if not bb:
            return None
        _, y, _, rowh = bb
        if rowh <= 0:
            return None

        # real bottom edge = smallest bottom among the tree and all its ancestors
        bottom = tree.winfo_rooty() + tree.winfo_height()
        w = tree.master
        while w is not None:
            b = w.winfo_rooty() + w.winfo_height() - getattr(self, '_reserved', 0)
            bottom = min(bottom, b)
            w = w.master
        top = tree.winfo_rooty() + y
        visible = max(1, int((bottom - top) // rowh))
        return tree.index(first_item), visible

    def _scroll_to_row(self, a):
        vp = self._viewport()
        if vp is None:
            return
        
        first, visible = vp
        last = first + visible - 1
        m = min(self.SCROLL_MARGIN, (visible - 1) // 2)

        if first + m <= a <= last - m:
            return                                 # comfortably visible

        if first - visible <= a <= last + visible:
            delta = (a - m - first) if a < first + m else (a - (last - m))
        else:
            delta = a - visible // 2 - first       # far jump: center

        if delta:
            self._tree.yview_scroll(delta, 'units')
            
    def on_button_click(self):
        pass

    # ----- decoding of one ROM line -----
    def decode_line(self, v):
        ins = (v >> (self.nac + self.nsw)) & 0x7
        cond = (v >> self.nac) & ((1 << self.nsw) - 1) if self.nsw else 0
        addr = v & ((1 << self.nac) - 1)
        ctrl = {k: (v >> lsb) & ((1 << w) - 1) for k, (lsb, w) in self.layout.items()}
        return ins, cond, addr, ctrl

    def cond_text(self, cond):
        name = self.cond_names.get(cond >> 1)
        if name is None:
            return ''
        return ('!' if cond & 1 else '') + name

    # target as hex address, with the label of the target line in parentheses
    def target_text(self, addr):
        lbl = self.labels.get(addr, '')
        return '{:04X} ({})'.format(addr, lbl) if lbl else '{:04X}'.format(addr)
    
    def tkinter_gui(self, parent):
        from tkinter import ttk
        import tkinter as tk

        frame = ttk.Frame(parent, padding="10")

        signals = list(self.layout.keys())
        fixed = ["address", "label", "ins", "cond", "target"]
        columns = fixed + signals
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        
        self.tree = tree

        vsb = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(frame, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)

        # headings and widths
        fixed_width = dict(address=70, label=150, ins=90, cond=90, target=70)
        for col in fixed:
            tree.heading(col, text=col)
            tree.column(col, anchor="w" if col == "label" else "center",
                        width=fixed_width[col], stretch=False)
        for k in signals:
            w = self.layout[k][1]
            tree.heading(k, text=k)
            tree.column(k, anchor="center", stretch=False,
                        width=max(8 * len(k), 10 * w) + 16)

        # data: self.data is assumed to hold the ROM words, as in the original code
        words = getattr(self, 'contents', self.data)
        for i in range(len(words)):
            ins, cond, addr, ctrl = self.decode_line(words[i])
            ins_name = self.ins_names.get(ins, '?')
            is_exe = (ins_name == 'EXE')

            if ins_name == 'JC':
                cond_s = '{} ({})'.format(cond, self.cond_text(cond))
            else:
                cond_s = '{}'.format(cond)

            # jump lines use the address/control bits as the target address
            target = '' if is_exe or ins_name == 'RET' else self.target_text(addr)


            controls = []
            for k in signals:
                w = self.layout[k][1]
                controls.append(format(ctrl[k], '0{}b'.format(w)) if is_exe else '')

            tree.insert("", "end", values=(
                "{:04X}".format(i),
                self.labels.get(i, ''),
                '{} ({})'.format(ins, ins_name),
                cond_s,
                target,
                *controls))

        self._tree = tree

        def on_destroy(_event):
            self._tree = None

        tree.bind('<Destroy>', on_destroy)
        self._update_selection()       # show the current line right away
        
        # edit controls (unchanged)
        label = ttk.Label(frame, text="Selected Item:")
        edit_box = ttk.Entry(frame)
        button = ttk.Button(frame, text="Update", command=self.on_button_click)

        tree.grid(column=0, row=0, columnspan=3, sticky="nsew", padx=10, pady=10)
        vsb.grid(column=3, row=0, sticky="ns")
        hsb.grid(column=0, row=1, columnspan=3, sticky="ew", padx=10)

        label.grid(column=0, row=2, padx=10, pady=5, sticky="w")
        edit_box.grid(column=1, row=2, padx=10, pady=5, sticky="ew")
        button.grid(column=2, row=2, padx=10, pady=5, sticky="e")

        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(0, weight=1)

        return frame
    

import punxa_6502.instruction_decode as idec

class InstructionTracer(py4hw.Logic):
    """Simulation-only. Prints one line per retired instruction, in the same
    format as the debug output of ControlUnit6502Behavioral."""

    # control signals that identify "an operand byte from PC is being latched"
    SNOOP = ('sel_memory', 'sel_databus', 'e_IR', 'e_A', 'e_X', 'e_Y',
             'e_MBR', 'e_MAR_lo', 'e_MAR_hi')

    MEM_PC = 0      # sel_memory
    DATA_MEM = 1    # sel_databus

    def __init__(self, parent, name, retire, status, datapath, control=None):
        super().__init__(parent, name)
        self.addIn('retire', retire)
        self.addIn('q_IR', status['q_IR'])
        self.retire = retire
        self.status = status
        self.dp = datapath

        self.ctl = {}
        if control is not None:
            for key in self.SNOOP:
                self.ctl[key] = self.addIn('c_' + key, control[key])

        self.pending = False        # retire seen on the previous cycle
        self.pc_start = None        # PC of the instruction being executed
        self.ops = []               # operand bytes of the current instruction
        self.prev_rec = False       # operand recorded on the previous cycle

    def isSynthesizable(self):
        return False

    def clock(self):
        w = self.dp._wires

        if self.pc_start is None:
            self.pc_start = w['q_PC'].get()     # first instruction

        # Report one cycle AFTER retire so the last micro-op has latched
        if self.pending:
            self.pending = False
            self.report()
            self.pc_start = w['q_PC'].get()     # PC of the next instruction
            self.ops = []
            self.prev_rec = False

        self.snoop_operand()

        if self.retire.get():
            self.pending = True

    def snoop_operand(self):
        """Records the operand bytes like debug_operand() in the behavioral CU:
        a byte read at PC and latched into A/X/Y/MBR/MAR_lo/MAR_hi."""
        if not self.ctl:
            return
        c = {k: p.get() for k, p in self.ctl.items()}
        latching = (c['e_A'] or c['e_X'] or c['e_Y'] or c['e_MBR']
                    or c['e_MAR_lo'] or c['e_MAR_hi'])
        rec = False
        if (c['sel_memory'] == self.MEM_PC and c['sel_databus'] == self.DATA_MEM
                and latching and not c['e_IR']):
            from punxa_6502 import OPERAND_SIZE_MAP
            _, mode = idec.ins_to_str(self.status['q_IR'].get())
            # the cap and prev_rec ignore later reads that also use sel_memory=PC
            # (e.g. the 2nd cycle of fetchMAR_MBR) and double-latched cycles
            if len(self.ops) < OPERAND_SIZE_MAP[mode] and not self.prev_rec:
                self.ops.append(self.dp._wires['databus'].get())
                rec = True
        self.prev_rec = rec

    def report(self):
        dp = self.dp._wires
        st = self.status
        ir = st['q_IR'].get()
        mn, mode = idec.ins_to_str(ir)
        b = self.ops
        pc_start = self.pc_start

        # label of the instruction address (printed before the line)
        symbols = getattr(self.parent.parent, 'inv_symbols', {})
        if pc_start in symbols:
            print('{}:'.format(symbols[pc_start]))

        # ---- operand text -------------------------------------------------
        op = ''
        if mode == idec.ADDRESSING_ACCUMULATOR:
            op = 'A'
        elif mode == idec.ADDRESSING_IMMEDIATE and len(b) >= 1:
            op = f'#{b[0]:02X}'
        elif mode == idec.ADDRESSING_RELATIVE and len(b) >= 1:
            off = b[0] - 256 if b[0] & 0x80 else b[0]
            op = f'${(pc_start + 2 + off) & 0xFFFF:04X}'
        elif len(b) == 1:
            op = f'${b[0]:02X}'
        elif len(b) == 2:
            op = f'${b[1]:02X}{b[0]:02X}'
        op = {idec.ADDRESSING_ZEROPAGEX: '{},X', idec.ADDRESSING_ZEROPAGEY: '{},Y',
              idec.ADDRESSING_ABSOLUTEX: '{},X', idec.ADDRESSING_ABSOLUTEY: '{},Y',
              idec.ADDRESSING_INDIRECT: '({})', idec.ADDRESSING_INDIRECTX: '({},X)',
              idec.ADDRESSING_INDIRECTY: '({}),Y'}.get(mode, '{}').format(op)

        # ---- results ------------------------------------------------------
        r = lambda name: dp['q_' + name].get()
        reg = lambda name: f'{name}={r(name):02X}'
        flags = lambda names: ' '.join(f'{n}={st["q_" + n].get()}' for n in names)
        pc = f'PC={r("PC"):04X}'
        sp = reg('SP')
        target = {'LDA': 'A', 'LDX': 'X', 'LDY': 'Y', 'AND': 'A', 'ORA': 'A', 'EOR': 'A',
                  'TAX': 'X', 'TAY': 'Y', 'TXA': 'A', 'TYA': 'A', 'TSX': 'X',
                  'INX': 'X', 'INY': 'Y', 'DEX': 'X', 'DEY': 'Y'}
        stored = {'STA': 'A', 'STX': 'X', 'STY': 'Y'}
        compared = {'CMP': 'A', 'CPX': 'X', 'CPY': 'Y'}
        branch = {'BCC': 'C', 'BCS': 'C', 'BNE': 'Z', 'BEQ': 'Z',
                  'BPL': 'N', 'BMI': 'N', 'BVC': 'V', 'BVS': 'V'}    # flag tested
        branch_taken_if = {'BCC': 0, 'BCS': 1, 'BNE': 0, 'BEQ': 1,
                           'BPL': 0, 'BMI': 1, 'BVC': 0, 'BVS': 1}
        flag = {'CLC': 'C', 'SEC': 'C', 'CLD': 'D', 'SED': 'D',
                'CLI': 'I', 'SEI': 'I', 'CLV': 'V'}
        res = []
        if mn in target:
            res += [reg(target[mn]), flags('NZ')]
        elif mn in stored:
            zp = mode in (idec.ADDRESSING_ZEROPAGE, idec.ADDRESSING_ZEROPAGEX,
                          idec.ADDRESSING_ZEROPAGEY)
            ea = r('MAR_lo') if zp else r('MAR')
            res.append(f'[{ea:04X}]={r(stored[mn]):02X}')
        elif mn in ('ADC', 'SBC'):
            res += [reg('A'), flags('NVZC')]
        elif mn in compared:
            res += [reg(compared[mn]), flags('NZC')]
        elif mn == 'BIT':
            res += [reg('A'), flags('NVZ')]
        elif mn in ('INC', 'DEC'):
            res.append(flags('NZ'))
        elif mn in ('ASL', 'LSR', 'ROL', 'ROR'):
            if mode == idec.ADDRESSING_ACCUMULATOR:
                res.append(reg('A'))
            res.append(flags('NZC'))
        elif mn in branch:
            taken = (st['q_' + branch[mn]].get() == branch_taken_if[mn])
            res.append(f'{flags(branch[mn])} {"taken" if taken else "not taken"} {pc}')
        elif mn in flag:
            res.append(flags(flag[mn]))
        elif mn == 'TXS':
            res.append(sp)
        elif mn in ('PHA', 'PHP'):
            v = r('A') if mn == 'PHA' else r('P')
            res += [f'[{0x100 + ((r("SP") + 1) & 0xFF):04X}]={v:02X}', sp]
        elif mn == 'PLA':
            res += [f'[{0x100 + r("SP"):04X}]={r("A"):02X}', reg('A'), flags('NZ'), sp]
        elif mn == 'PLP':
            res += [flags('NVDIZC'), sp]
        elif mn == 'JMP':
            res.append(pc)
        elif mn in ('JSR', 'RTS'):
            res += [pc, sp]
        elif mn == 'BRK':
            res += [pc, sp, flags('I')]
        elif mn == 'RTI':
            res += [pc, sp, flags('NVDIZC')]

        line = f'\t\t{mn} {op}'.rstrip()
        if res:
            line += '\t\t--> ' + ' '.join(res)
        print(f'{pc_start:04X} - {ir:02X} ' + line)    