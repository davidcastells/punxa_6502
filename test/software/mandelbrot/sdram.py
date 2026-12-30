# -*- coding: utf-8 -*-
"""
Created on Tue Dec 15 08:38:11 2026

@author: dcr
"""

# Controller for the ISSI IS42S16400F SDRAM chip

"""
SDRAM video memory for a 6502 system (ISSI IS42S16400F, 1M x 16 x 4 banks = 8 MB)
===================================================================================

Behavioural py4hw models (simulation first).  Every piece of state is an explicit
integer/flag, so porting to structural py4hw / Verilog is a mechanical step.

Modules
-------
SdramController   : talks to the chip.  Two ports: a READ port (burst) and a WRITE port
                    (single 16-bit word + byte enables).  Read has priority.
SdramDma          : 6502-visible register block.  Copies bytes from CPU memory to SDRAM.
SdramVideoReader  : (x, y) -> pixel byte.  Prefetches whole lines with burst reads.

Conventions
-----------
* One clock for everything (default 100 MHz).  The VGA pixel clock is a clock-enable /
  x,y that change every few clocks (100 MHz / 4 = 25 MHz).
* SDRAM word address (22 bits) = {bank[1:0], row[11:0], col[7:0]}
  byte address (23 bits)       = {word address, byte lane}.  Lane 0 = DQ[7:0].
* Request/ack protocol (both ports): the requester holds `req` (and the payload stable)
  until it sees a one-cycle `ack` pulse, then drops `req`.  The controller guarantees it
  stays busy at least 3 cycles after an accept, so a stale `req` is never re-accepted.
* Chip bus is split in dq_o / dq_oe / dq_i; do the tri-state in the top level.
* CKE is assumed tied HIGH, CS# is driven by the controller (always low = NOPs when idle).
"""
import math
import py4hw 
import punxa_6502 as punxa



def cycles(ns, clk_mhz):
    return max(1, math.ceil(ns * clk_mhz / 1000.0 - 1e-9))


class MemoryControllerInterface(py4hw.Interface):
    def __init__(self, parent, name:str):
        super().__init__(parent, name)
        
        self.rd_req = self.addSourceToSink('rd_req', 1)
        self.rd_addr = self.addSourceToSink('rd_addr', 14)
        self.wr_req = self.addSourceToSink('wr_req', 1)
        self.wr_addr = self.addSourceToSink('wr_addr', 14)
        self.wr_data = self.addSourceToSink('wr_data', 16)
        self.wr_be = self.addSourceToSink('wr_be', 2)
        
        self.rd_ack = self.addSinkToSource('rd_ack', 1)
        self.rd_valid = self.addSinkToSource('rd_valid', 1)
        self.rd_data = self.addSinkToSource('rd_data', 16)
        self.rd_last = self.addSinkToSource('rd_last', 1)
        self.wr_ack = self.addSinkToSource('wr_ack', 1)
        
        
class SDRAMInterface(py4hw.Interface):
    def __init__(self, parent, name:str):
        super().__init__(parent, name)
        
        self.dq_i = self.addSourceToSink('dq_i', 16)
        self.cs_n = self.addSinkToSource('cs_n', 1)
        self.ras_n = self.addSinkToSource('ras_n', 1)
        self.cas_n = self.addSinkToSource('cas_n', 1)
        self.we_n = self.addSinkToSource('we_n', 1)
        self.ba = self.addSinkToSource('ba', 2)
        self.a = self.addSinkToSource('a', 12)
        self.dqm = self.addSinkToSource('dqm', 2) # Byte enables
        self.dq_o = self.addSinkToSource('dq_o', 16)
        self.dq_oe = self.addSinkToSource('dq_oe', 16)
        



# =====================================================================================
class SdramController(py4hw.Logic):
    """
    Read port : rd_req, rd_addr[22]  ->  rd_ack (pulse on accept), then burst_len words on
                rd_data[16] with rd_valid=1, the last one with rd_last=1.
                rd_addr must be aligned to burst_len words.
    Write port: wr_req, wr_addr[22], wr_data[16], wr_be[2] (1 = write that byte lane)
                -> wr_ack (pulse on accept; the write is guaranteed to complete in order).

    Timing uses the slowest speed grade (-7) values from the datasheet, converted to clocks.
    Every access is ACTIVE + READ/WRITE with auto-precharge, so no bank is ever left open.
    """
    

    def __init__(self, parent, name, ctrl, sdram,
                 clk_mhz=100, cas_latency=2, burst_len=8, init_us=200,
                 auto_refresh=True, enableAssertions=False):
        super().__init__(parent, name)
        
        # (cs_n, ras_n, cas_n, we_n)
        self.NOP =       0b1_1_1_1
        self.ACTIVE =    0b0_0_1_1
        self.READ =      0b0_1_0_1
        self.WRITE =     0b0_1_0_0
        self.PRECHARGE = 0b0_0_1_0
        self.REFRESH =   0b0_0_0_1
        self.LMR =       0b0_0_0_0
        
        self.S_INIT_PRE = 0     # Precharge all banks
        self.S_INIT_REF1 = 1    # First auto refresh
        self.S_INIT_REF2 = 2    # Second auto refresh
        self.S_INIT_MRS = 3     # Load mode register
        self.S_IDLE = 4         # Idle
        self.S_COL = 5          # Column access (read/write with autoprecharge)
        self.S_RDATA = 6        # Read Data
        

        self.rd_req = self.addIn('rd_req', ctrl.rd_req)
        self.rd_addr = self.addIn('rd_addr', ctrl.rd_addr)
        self.wr_req = self.addIn('wr_req', ctrl.wr_req)
        self.wr_addr = self.addIn('wr_addr', ctrl.wr_addr)
        self.wr_data = self.addIn('wr_data', ctrl.wr_data)
        self.wr_be = self.addIn('wr_be', ctrl.wr_be)
        self.rd_ack = self.addOut('rd_ack', ctrl.rd_ack)
        self.rd_valid = self.addOut('rd_valid', ctrl.rd_valid)
        self.rd_data = self.addOut('rd_data', ctrl.rd_data)
        self.rd_last = self.addOut('rd_last', ctrl.rd_last)
        self.wr_ack = self.addOut('wr_ack', ctrl.wr_ack)
        
        self.sd_cs_n = self.addOut('sd_cs_n', sdram.cs_n)
        self.sd_ras_n = self.addOut('sd_ras_n', sdram.ras_n)
        self.sd_cas_n = self.addOut('sd_cas_n', sdram.cas_n)
        self.sd_we_n = self.addOut('sd_we_n', sdram.we_n)
        self.sd_ba = self.addOut('sd_ba', sdram.ba)
        self.sd_a = self.addOut('sd_a', sdram.a)
        self.sd_dqm = self.addOut('sd_dqm', sdram.dqm) # Byte enables
        self.sd_dq_o = self.addOut('sd_dq_o', sdram.dq_o)
        self.sd_dq_oe = self.addOut('sd_dq_oe', sdram.dq_oe)
        self.sd_dq_i = self.addIn('sd_dq_i', sdram.dq_i)

        if (enableAssertions):
            assert burst_len in (1, 2, 4, 8) 
            assert cas_latency in (2, 3)
        
        self.CL = cas_latency
        self.BL = burst_len
        f = clk_mhz
        
        tRCD = cycles(20, f)
        tRP = cycles(20, f)
        tRC = max(3, cycles(63, f))        # >=3 : see request/ack protocol
        rp = int(15.0 * f)     # 64 ms / 4096 = 15.6 us, use 15 us
        
        self.tRCD = tRCD
        self.tRP = tRP
        self.tRC = tRC
        self.tMRD = 2
        self.auto_refresh = auto_refresh
        self.refresh_period = rp

        # mode register: BL, sequential, CL, normal op, M9=1 (burst read / single write)
        mode = {1: 0, 2: 1, 4: 2, 8: 3}[burst_len] | (cas_latency << 4) | (1 << 9)
        self.mode = mode
        print('Mode=', mode)

        self.state = 0 # self.S_INIT_PRE
        self.wt = int(init_us * f)            # power-up delay with NOPs + DQM high
        self.wait = self.wt
        self.rcnt = 0
        self.refresh_pending = False
        self.is_wr = False
        self.addr = 0
        self.wdata = 0
        self.be = 0
        self.rcount = 0
        self.twrite = max(self.tRC - self.tRCD, 2 + self.tRP)
        
        self.n_total = max(self.tRC - self.tRCD, 1 + self.BL + self.tRP)
        self.tread = max(0, self.n_total - (self.CL + self.BL + 1))
        
        # State transition tracking for GUI
        self.previous_state = self.state
        self.last_transition = (self.state, self.state)
        self.transition_count = 0
        self.clock_count = 0
        self.last_transition_clock = 0
        
    
    def clock(self):
        old_state = self.state
        
        cmd = self.NOP
        ba = 0
        a = 0
        dqm = 0
        dq_o = 0
        oe = 0
        ack_r = 0 
        ack_w = 0 
        valid = 0 
        last = 0
        rdata = 0
        
        if self.state < self.S_IDLE:
            dqm = 3

        if self.wait > 0:
            self.wait -= 1

        elif self.state == self.S_INIT_PRE:
            cmd= self.PRECHARGE
            a = 1 << 10                     # precharge all
            self.state = self.S_INIT_REF1
            self.wait = self.tRP - 1
            
        elif self.state == self.S_INIT_REF1:
            cmd = self.REFRESH
            self.state = self.S_INIT_REF2
            self.wait = self.tRC - 1
            
        elif self.state == self.S_INIT_REF2:
            cmd = self.REFRESH
            self.state = self.S_INIT_MRS
            self.wait = self.tRC - 1
            
        elif self.state  == self.S_INIT_MRS:
            cmd = self.LMR
            a = self.mode
            self.state = self.S_IDLE
            self.wait = self.tMRD - 1

        elif self.state == self.S_IDLE:
            if self.refresh_pending:
                cmd = self.REFRESH
                self.refresh_pending = False
                self.state = self.S_IDLE
                self.wait = self.tRC - 1
                
            elif self.rd_req.get() or self.wr_req.get():
                if self.rd_req.get():                        # read has priority
                    self.is_wr = False
                    self.addr = self.rd_addr.get()
                    ack_r = 1
                else:
                    self.is_wr = True
                    self.addr = self.wr_addr.get()
                    ack_w = 1
                    self.wdata = self.wr_data.get()
                    self.be = self.wr_be.get()
                cmd = self.ACTIVE
                ba = (self.addr >> 20) & 3
                a =  (self.addr >> 8) & 0xFFF
                self.state = self.S_COL
                self.wait = self.tRCD - 1

        elif self.state == self.S_COL:
            ba = (self.addr >> 20) & 3
            col = self.addr & 0xFF
            a = (1 << 10) | col                              # A10=1 -> auto precharge
            
            if self.is_wr:
                cmd =  self.WRITE
                dqm = (~self.be) & 3
                dq_o = self.wdata
                oe = 1
                # next ACTIVE >= tRC after previous ACTIVE and >= 2 clk + tRP after write
                self.state = self.S_IDLE
                self.wait = self.twrite  - 1
            else:
                cmd = self.READ
                self.rcount = self.BL
                self.state = self.S_RDATA
                self.wait = self.CL

        elif self.state == self.S_RDATA:
            valid = 1
            rdata = self.sd_dq_i.get()
            self.rcount -= 1
            
            if self.rcount == 0:
                last = 1
                # auto-precharge starts BL clocks after READ, then tRP
                
                self.state = self.S_IDLE
                self.wait = self.tread 

        # refresh timer (only after initialisation)
        if self.auto_refresh and self.state  >= self.S_IDLE:
            self.rcnt += 1
            if self.rcnt >= self.refresh_period:
                self.rcnt = 0
                self.refresh_pending = True

        self.sd_cs_n.prepare((cmd >> 3) & 1)
        self.sd_ras_n.prepare((cmd >> 2) & 1)
        self.sd_cas_n.prepare((cmd >> 1) & 1)
        self.sd_we_n.prepare(cmd & 1)
        self.sd_ba.prepare(ba)
        self.sd_a.prepare(a)
        self.sd_dqm.prepare(dqm)
        self.sd_dq_o.prepare(dq_o)
        self.sd_dq_oe.prepare(oe)
        self.rd_ack.prepare(ack_r)
        self.wr_ack.prepare(ack_w)
        self.rd_valid.prepare(valid)
        self.rd_last.prepare(last)
        self.rd_data.prepare(rdata)

        # Record every transition, including self-loops
        self.clock_count += 1
        self.previous_state = old_state
        self.last_transition = (old_state, self.state)
        self.last_transition_clock = self.clock_count

        if old_state != self.state:
            self.transition_count += 1
            
    def tkinter_gui(self, parent):
        import tkinter as tk
        from tkinter import ttk
        import math

        frame = ttk.Frame(parent, padding=10)

        canvas = tk.Canvas(
            frame,
            width=900,
            height=580,
            bg="white",
            highlightthickness=0
        )
        canvas.pack(fill="both", expand=True)

        states = {
            self.S_INIT_PRE: "S_INIT_PRE",
            self.S_INIT_REF1: "S_INIT_REF1",
            self.S_INIT_REF2: "S_INIT_REF2",
            self.S_INIT_MRS: "S_INIT_MRS",
            self.S_IDLE: "S_IDLE",
            self.S_COL: "S_COL",
            self.S_RDATA: "S_RDATA",
        }

        # All possible transitions, including self-loops.
        transitions = [
            (self.S_INIT_PRE, self.S_INIT_PRE),
            (self.S_INIT_PRE, self.S_INIT_REF1),

            (self.S_INIT_REF1, self.S_INIT_REF1),
            (self.S_INIT_REF1, self.S_INIT_REF2),

            (self.S_INIT_REF2, self.S_INIT_REF2),
            (self.S_INIT_REF2, self.S_INIT_MRS),

            (self.S_INIT_MRS, self.S_INIT_MRS),
            (self.S_INIT_MRS, self.S_IDLE),

            (self.S_IDLE, self.S_IDLE),
            (self.S_IDLE, self.S_COL),

            (self.S_COL, self.S_COL),
            (self.S_COL, self.S_IDLE),
            (self.S_COL, self.S_RDATA),

            (self.S_RDATA, self.S_RDATA),
            (self.S_RDATA, self.S_IDLE),
        ]

        # Node positions
        positions = {
            self.S_INIT_PRE:  (120, 100),
            self.S_INIT_REF1: (340, 100),
            self.S_INIT_REF2: (560, 100),
            self.S_INIT_MRS:  (780, 100),

            self.S_IDLE:  (450, 300),
            self.S_COL:   (230, 460),
            self.S_RDATA: (670, 460),
        }

        radius = 55

        node_items = {}
        edge_items = {}

        # ------------------------------------------------------------
        # Draw transitions
        # ------------------------------------------------------------

        def draw_edge(src, dst):

            x1, y1 = positions[src]
            x2, y2 = positions[dst]

            if src == dst:
                # Self-loop above the node
                item = canvas.create_arc(
                    x1 - 28,
                    y1 - radius - 35,
                    x1 + 28,
                    y1 - radius + 15,
                    start=25,
                    extent=300,
                    style=tk.ARC,
                    outline="#888888",
                    width=2
                )

                # Arrowhead for the self-loop
                arrow = canvas.create_line(
                    x1 + 20,
                    y1 - radius - 4,
                    x1 + 29,
                    y1 - radius + 5,
                    arrow=tk.LAST,
                    fill="#888888",
                    width=2
                )

                return (item, arrow)

            dx = x2 - x1
            dy = y2 - y1

            length = math.hypot(dx, dy)
            ux = dx / length
            uy = dy / length

            sx = x1 + ux * radius
            sy = y1 + uy * radius

            ex = x2 - ux * radius
            ey = y2 - uy * radius

            # Offset reciprocal edges to make both visible
            if (dst, src) in transitions:
                offset = 14
                px = -uy * offset
                py = ux * offset
                sx += px
                sy += py
                ex += px
                ey += py

            item = canvas.create_line(
                sx, sy, ex, ey,
                arrow=tk.LAST,
                arrowshape=(12, 15, 5),
                fill="#888888",
                width=2
            )

            return (item,)

        for src, dst in transitions:
            edge_items[(src, dst)] = draw_edge(src, dst)

        # ------------------------------------------------------------
        # Draw nodes
        # ------------------------------------------------------------

        for state, label in states.items():

            x, y = positions[state]

            oval = canvas.create_oval(
                x - radius,
                y - radius,
                x + radius,
                y + radius,
                fill="#eeeeee",
                outline="#444444",
                width=2
            )

            text = canvas.create_text(
                x, y,
                text=label,
                font=("Arial", 9, "bold"),
                fill="black"
            )

            node_items[state] = (oval, text)

        # ------------------------------------------------------------
        # Status information
        # ------------------------------------------------------------

        status = ttk.Frame(frame)
        status.pack(fill="x", pady=8)

        current_label = ttk.Label(
            status,
            text="Current state:",
            font=("Arial", 10, "bold")
        )
        current_label.grid(row=0, column=0, sticky="w")

        current_value = ttk.Label(status, text="")
        current_value.grid(row=0, column=1, sticky="w", padx=10)

        previous_label = ttk.Label(
            status,
            text="Previous state:",
            font=("Arial", 10, "bold")
        )
        previous_label.grid(row=1, column=0, sticky="w")

        previous_value = ttk.Label(status, text="")
        previous_value.grid(row=1, column=1, sticky="w", padx=10)

        transition_label = ttk.Label(
            status,
            text="Last transition:",
            font=("Arial", 10, "bold")
        )
        transition_label.grid(row=2, column=0, sticky="w")

        transition_value = ttk.Label(status, text="")
        transition_value.grid(row=2, column=1, sticky="w", padx=10)

        count_value = ttk.Label(status, text="")
        count_value.grid(row=3, column=1, sticky="w", padx=10)

        # ------------------------------------------------------------
        # Update visualization
        # ------------------------------------------------------------

        def refresh():

            current = self.state
            previous = self.previous_state
            last = self.last_transition

            # Reset nodes
            for state, (oval, text) in node_items.items():

                if state == current:
                    canvas.itemconfigure(
                        oval,
                        fill="#66dd88",
                        outline="#008833",
                        width=4
                    )
                else:
                    canvas.itemconfigure(
                        oval,
                        fill="#eeeeee",
                        outline="#444444",
                        width=2
                    )

            # Reset transitions
            for transition, items in edge_items.items():

                active = transition == last

                color = "#ff8800" if active else "#888888"
                width = 4 if active else 2

                for item in items:
                    item_type = canvas.type(item)
                
                    if item_type == "line":
                        canvas.itemconfigure(
                            item,
                            fill=color,
                            width=width
                        )
                
                    elif item_type == "arc":
                        canvas.itemconfigure(
                            item,
                            outline=color,
                            width=width
                        )

            current_value.configure(
                text=states.get(current, str(current))
            )

            previous_value.configure(
                text=states.get(previous, str(previous))
            )

            transition_value.configure(
                text="{} → {}".format(
                    states.get(last[0], str(last[0])),
                    states.get(last[1], str(last[1]))
                )
            )

            count_value.configure(
                text="Clock: {}   State changes: {}".format(
                    self.clock_count,
                    self.transition_count
                )
            )

        refresh()

        # ------------------------------------------------------------
        # Automatic refresh
        # ------------------------------------------------------------

        auto = tk.BooleanVar(value=True)

        controls = ttk.Frame(frame)
        controls.pack(fill="x")

        ttk.Checkbutton(
            controls,
            text="Auto update",
            variable=auto
        ).pack(side="left")

        ttk.Button(
            controls,
            text="Refresh",
            command=refresh
        ).pack(side="left", padx=10)

        def tick():
            try:
                if not frame.winfo_exists():
                    return

                if auto.get():
                    refresh()

                frame.after(100, tick)

            except tk.TclError:
                pass

        frame.after(100, tick)

        return frame

class SdramWindow(py4hw.Logic):
    """
    6502-visible registers (reg_sel 0..8, `reg_we` = one-clock write strobe):
      0 mapped memory
      ...
    """
    

    def __init__(self, parent, name, mem:punxa.MemoryInterface,
                 ctrl:MemoryControllerInterface, mem_latency=1):
        super().__init__(parent, name)
        
        self.reg_re = self.addIn('reg_re', mem.read)
        self.reg_we = self.addIn('reg_we', mem.write)
        self.reg_wdata = self.addIn('reg_wdata', mem.write_data)
        self.reg_rdata = self.addOut('reg_rdata', mem.read_data)
        self.reg_resp = self.addOut('reg_resp', mem.resp)
        self.reg_addr = self.addIn('reg_addr', mem.address)
        
        self.mem_rdata = self.addIn('mem_rdata', ctrl.rd_data)
        self.wr_ack = self.addIn('wr_ack', ctrl.wr_ack)
        self.mem_addr = self.addOut('mem_addr', ctrl.rd_addr)
        self.wr_req = self.addOut('wr_req', ctrl.wr_req)
        self.wr_addr = self.addOut('wr_addr', ctrl.wr_addr)
        self.wr_data = self.addOut('wr_data', ctrl.wr_data)
        self.wr_be = self.addOut('wr_be', ctrl.wr_be)
        
        self.rd_req = self.addOut('rd_req', ctrl.rd_req)
        self.rd_addr = self.addOut('rd_addr', ctrl.rd_addr)
        self.rd_ack = self.addIn('rd_ack', ctrl.rd_ack)
        self.rd_valid = self.addIn('rd_valid', ctrl.rd_valid)
        self.rd_data = self.addIn('rd_data', ctrl.rd_data)
        self.rd_last = self.addIn('rd_last', ctrl.rd_last)
        
        
        cw = ctrl.rd_addr.getWidth()
        base_addr = self.wire('base_addr', cw)
        
        full_addr = self.wire('full_addr', cw)
        py4hw.Add(self, 'add', base_addr, mem.address, full_addr)
        
        full_addr_word = self.wire('full_addr_word', cw-1)
        full_addr_be = self.wire('full_addr_be')
        py4hw.Range(self, 'full_addr_word', full_addr, cw-1, 1, full_addr_word)
        py4hw.Bit(self, 'full_addr_be', full_addr, 0, full_addr_be)
        
        e_ba = self.wire('e_ba')
        py4hw.Constant(self, 'e_ba', 0, e_ba)
        py4hw.Reg(self, 'base_addr', d=mem.write_data, enable=e_ba, q=base_addr)
        
        write_data_down = self.wire('write_data_down', 16)
        write_data_up = self.wire('write_data_up', 16)
        read_bytes = self.wires('read_byte', 2, 8)
        read_byte = self.wire('read_byte', 8)
        last_read = self.wire('last_read')
        read_resp = self.wire('read_resp')
        k1 = self.wire('k1', 2)
        k2 = self.wire('k2', 2)
        
        py4hw.Buf(self, 'write_data_down', mem.write_data, write_data_down)
        py4hw.ShiftLeftConstant(self, 'write_data_up', mem.write_data, 8, write_data_up)
        
        py4hw.RangesLSBF(self, 'read_bytes', ctrl.rd_data, read_bytes)
        
        py4hw.Buf(self, 'ctrl_rd_addr', full_addr_word, ctrl.rd_addr)
        py4hw.Buf(self, 'ctrl_wr_addr', full_addr_word, ctrl.wr_addr)
        py4hw.Buf(self, 'ctrl_wr_req', mem.write, ctrl.wr_req)
        py4hw.Mux2(self, 'ctrl_wr_data', full_addr_be, write_data_down, write_data_up, ctrl.wr_data)
        py4hw.Mux(self, 'read_byte', full_addr_be, read_bytes, read_byte)
        py4hw.Reg(self, 'ctrl_read_data', d=read_byte, enable=last_read, q=mem.read_data)
        
        py4hw.Constant(self, 'k1', 1, k1)
        py4hw.Constant(self, 'k2', 2, k2)
        py4hw.Mux2(self, 'ctrl_be', full_addr_be, k1, k2, ctrl.wr_be)
        #py4hw.Constant(self, 'resp', 1, mem.resp)
        
        
        
        
        py4hw.And2(self, 'last_read', ctrl.rd_valid, ctrl.rd_last, last_read)
        py4hw.Or2(self, 'resp', ctrl.wr_ack, read_resp, mem.resp)
        
        
        class ReadFsm(py4hw.Logic):
            def __init__(self, parent, name, req, ack, end, ext_req, resp):
                super().__init__(parent, name)
                
                self.req = self.addIn('req', req)
                self.end = self.addIn('end', end)
                self.ack = self.addIn('ack', ack)
                self.ext_req = self.addOut('ext_req', ext_req)
                self.resp = self.addOut('resp', resp)
                self.state = 0
                
            def clock(self):
                if (self.state == 0):
                    # IDLE
                    
                    if (self.req.get()):
                        self.state = 1 # waiting for ACK
                        self.ext_req.prepare(1)
                    else:
                        self.ext_req.prepare(0)
                    self.resp.prepare(0)
                    
                elif (self.state == 1):
                    # waiting for ACK
                    if (self.ack.get()):
                        self.state = 2 # ack received
                        self.ext_req.prepare(0)
                    else:
                        self.ext_req.prepare(1)
                    self.resp.prepare(0)
                elif (self.state == 2):
                    # ack received
                    if (self.end.get()):
                        self.state = 3 # finished, wait for no read request
                        self.ext_req.prepare(0)
                        self.resp.prepare(1)
                    else:
                        self.ext_req.prepare(0)
                        self.resp.prepare(0)
                elif (self.state == 3):
                    self.resp.prepare(0)
                    if (self.req.get() == 0):
                        self.state = 0 # idle
                        
                
                        
        ReadFsm(self, 'read_fsm', req=mem.read, ack=ctrl.rd_ack, end=last_read, ext_req=ctrl.rd_req, resp=read_resp)
        
# # =====================================================================================
# class SdramDma(hw.Logic):
#     """
#     6502-visible registers (reg_sel 0..8, `reg_we` = one-clock write strobe):
#       0 CONTROL  bit0 = START (write 1)
#       1 STATUS   bit0 = BUSY, bit1 = DONE (cleared by START)           (read only)
#       2 SRC_L   3 SRC_H                 16-bit CPU source address
#       4 DST_0   5 DST_1   6 DST_2       destination BYTE address in SDRAM (bit 23 ignored)
#       7 SIZE_L  8 SIZE_H                number of bytes (0 = nothing to do)
#     `reg_rdata` is registered (1 clock after reg_sel).

#     CPU memory read port: `mem_addr` out, `mem_rdata` in, sampled `mem_latency` clocks after
#     the address changes (1 = asynchronous RAM, 2 = registered/block RAM).  Use the second
#     port of a dual-port RAM so the CPU does not need to be stalled.

#     Odd destination address / odd size are handled with the byte enables.
#     """
#     R_CONTROL, R_STATUS, R_SRC_L, R_SRC_H, R_DST0, R_DST1, R_DST2, R_SIZE_L, R_SIZE_H = range(9)
#     IDLE, NEXT, RD, WR = range(4)

#     def __init__(self, parent, name, mem:punxa.MemoryInterface,
#                  ctrl:MemoryControllerInterface, mem_latency=1):
#         super().__init__(parent, name)
        
#         self.reg_re = self.addIn('reg_re', mem.read)
#         self.reg_we = self.addIn('reg_we', mem.write)
#         self.reg_wdata = self.addIn('reg_wdata', mem.write_data)
#         self.reg_rdata = self.addOut('reg_rdata', mem.read_data)
#         self.reg_resp = self.addOut('reg_resp', mem.resp)
        
#         self.mem_rdata = self.addIn('mem_rdata', ctrl.rdata)
#         self.wr_ack = self.addIn('wr_ack', ctrl.wr_ack)
#         self.mem_addr = self.addOut('mem_addr', ctrl.rd_addr)
#         self.wr_req = self.addOut('wr_req', ctrl.wr_req)
#         self.wr_addr = self.addOut('wr_addr', ctrl.wr_addr)
#         self.wr_data = self.addOut('wr_data', ctrl.wr_data)
#         self.wr_be = self.addOut('wr_be', ctrl.wr_be)

#         self.mem_latency = mem_latency
#         self.regs = [0] * 9
#         self.state = self.IDLE
#         self.busy = 0
#         self.done = 0
#         self.src = self.dst = self.rem = 0
#         self.nb = 0
#         self.bytes = []
#         self.lat = 0
#         self.req = 0
#         self.waddr = self.wdata = self.be = 0

#     def clock(self):
#         #sel = self.reg_sel.get()
#         start = False
        
#         if self.reg_we.get():
#             v = self.reg_wdata.get() & 0xFF
#             if sel == self.R_CONTROL:
#                 start = bool(v & 1)
#             elif self.R_SRC_L <= sel <= self.R_SIZE_H:
#                 self.regs[sel] = v

#         # register read (registered output)
#         if sel == self.R_STATUS:
#             rd = self.busy | (self.done << 1)
#         elif self.R_SRC_L <= sel <= self.R_SIZE_H:
#             rd = self.regs[sel]
#         else:
#             rd = 0

#         if start and not self.busy:
#             r = self.regs
#             self.src = r[2] | (r[3] << 8)
#             self.dst = r[4] | (r[5] << 8) | ((r[6] & 0x7F) << 16)
#             self.rem = r[7] | (r[8] << 8)
#             self.busy, self.done = 1, 0
#             self.state = self.NEXT

#         elif self.state == self.NEXT:
#             if self.rem == 0:
#                 self.busy, self.done, self.state = 0, 1, self.IDLE
#             else:
#                 self.nb = 1 if ((self.dst & 1) or self.rem == 1) else 2
#                 self.bytes = []
#                 self.lat = self.mem_latency          # address (self.src) is prepared below
#                 self.state = self.RD

#         elif self.state == self.RD:
#             self.lat -= 1
#             if self.lat == 0:
#                 self.bytes.append(self.mem_rdata.get() & 0xFF)
#                 self.src = (self.src + 1) & 0xFFFF
#                 if len(self.bytes) < self.nb:
#                     self.lat = self.mem_latency
#                 else:
#                     b = self.bytes
#                     if self.nb == 2:
#                         self.wdata, self.be = b[0] | (b[1] << 8), 3
#                     elif self.dst & 1:
#                         self.wdata, self.be = b[0] << 8, 2
#                     else:
#                         self.wdata, self.be = b[0], 1
#                     self.waddr = (self.dst >> 1) & 0x3FFFFF
#                     self.req = 1
#                     self.state = self.WR

#         elif self.state == self.WR:
#             if self.wr_ack.get():
#                 self.req = 0
#                 self.dst = (self.dst + self.nb) & 0x7FFFFF
#                 self.rem -= self.nb
#                 self.state = self.NEXT

#         self.reg_rdata.prepare(rd)
#         self.mem_addr.prepare(self.src)
#         self.wr_req.prepare(self.req)
#         self.wr_addr.prepare(self.waddr)
#         self.wr_data.prepare(self.wdata)
#         self.wr_be.prepare(self.be)


# # =====================================================================================
# class SdramVideoReader(hw.Logic):
#     """
#     (x, y) -> pixel (8 bits), 1 clock latency (delay hsync/vsync/de by one clock).
#     x, y are the raw VGA counters (they may run past width/height in the blanking
#     intervals; pixel = 0 there).

#     While line y is displayed, line y+1 is fetched with burst reads into the other half
#     of a double line buffer (a BRAM in hardware).  During vertical blanking line 0 is
#     fetched.  `base` (byte address of the frame) is sampled when line 0 is fetched, so
#     changing it flips pages cleanly at the frame boundary.
#     Constraints: height even, width a multiple of 2*burst_len, base and stride multiples
#     of 2*burst_len bytes.
#     """
#     F_IDLE, F_REQ, F_RECV = range(3)

#     def __init__(self, parent, name, x, y, base, pixel,
#                  rd_req, rd_addr, rd_ack, rd_valid, rd_data, rd_last,
#                  width=640, height=480, stride=None, burst_len=8):
        
#         super().__init__(parent, name)
        
#         self.x = self.addIn('x', x)
#         self.y = self.addIn('y', y)
#         self.base = self.addIn('base', base)
#         self.rd_ack = self.addIn('rd_ack', rd_ack)
#         self.rd_valid = self.addIn('rd_valid', rd_valid)
#         self.rd_data = self.addIn('rd_data', rd_data)
#         self.rd_last = self.addIn('rd_last', rd_last)
#         self.pixel = self.addOut('pixel', pixel)
#         self.rd_req = self.addOut('rd_req', rd_req)
#         self.rd_addr = self.addOut('rd_addr', rd_addr)

#         self.W, self.H = width, height
#         self.stride = stride or width
#         self.BL = burst_len
#         assert height % 2 == 0 and width % (2 * burst_len) == 0
#         assert self.stride % (2 * burst_len) == 0
#         self.LW = width // 2                       # words per line
#         self.buf = [[0] * width for _ in range(2)]
#         self.fs = self.F_IDLE
#         self.fkey = -1
#         self.fline = 0
#         self.fword = 0
#         self.fbase = 0

#     def clock(self):
#         xv, yv = self.x.get(), self.y.get()
#         self.pixel.prepare(self.buf[yv & 1][xv] if (xv < self.W and yv < self.H) else 0)

#         if self.fs == self.F_IDLE:
#             key = min(yv, self.H - 1)
#             if key != self.fkey:
#                 self.fkey = key
#                 self.fline = (key + 1) % self.H
#                 if self.fline == 0:
#                     self.fbase = self.base.get()
#                 self.fword = 0
#                 self.fs = self.F_REQ
#         elif self.fs == self.F_REQ:
#             if self.rd_ack.get():
#                 self.fs = self.F_RECV
                
#         elif self.fs == self.F_RECV:
#             if self.rd_valid.get():
#                 w = self.rd_data.get()
#                 b = self.buf[self.fline & 1]
#                 b[2 * self.fword] = w & 0xFF
#                 b[2 * self.fword + 1] = (w >> 8) & 0xFF
#                 self.fword += 1
#             if self.rd_last.get():
#                 self.fs = self.F_IDLE if self.fword >= self.LW else self.F_REQ

#         if self.fs == self.F_REQ:
#             byte = self.fbase + self.fline * self.stride + self.fword * 2
#             self.rd_req.prepare(1)
#             self.rd_addr.prepare((byte >> 1) & 0x3FFFFF)
#         else:
#             self.rd_req.prepare(0)

EPS = 1e-6

import py4hw

EPS = 1e-6

import bisect
import py4hw

EPS = 1e-6
TOTAL_WORDS = 1 << 22                   # 4 banks x 4096 rows x 256 columns


class SdramModel(py4hw.Logic):
    # Information from 
    # https://www.issi.com/WW/pdf/42S16400F.pdf
    
    tRCD, tRC, tRP = 20.0, 63.0, 20.0
    RETENTION_NS = 64e6                     # 64 ms refresh period (4096 cycles)

    def __init__(self, parent, name, sdram: 'SDRAMInterface', clk_mhz=100, enableAssertions=False):
        super().__init__(parent, name)

        self.cs_n = self.addIn('cs_n', sdram.cs_n)
        self.ras_n = self.addIn('ras_n', sdram.ras_n)
        self.cas_n = self.addIn('cas_n', sdram.cas_n)
        self.we_n = self.addIn('we_n', sdram.we_n)
        self.ba = self.addIn('ba', sdram.ba)
        self.a = self.addIn('a', sdram.a)
        self.dqm = self.addIn('dqm', sdram.dqm)
        self.dq_o = self.addIn('dq_o', sdram.dq_o)
        self.dq_oe = self.addIn('dq_oe', sdram.dq_oe)
        self.dq_i = self.addOut('dq_i', sdram.dq_i)
        self.clk_mhz = clk_mhz
        self.period = 1000.0 / clk_mhz
        self.t = 0
        self.mem = {}                       # word address -> 16 bit
        self.row = [None] * 4
        self.free = [0.0] * 4               # earliest time of next ACTIVE per bank
        self.act_t = [-1e9] * 4
        self.mode = None
        self.mode_t = 0.0
        self.bl = None
        self.cl = None
        self.single_write = False
        self.seen_pre = False
        self.n_ref = 0
        self.rq = {}                        # call index -> word to put on the bus
        self.n_refresh_total = 0
        self.log = []

        # --- retention tracking (time in ns of the last restore of each row) ---
        self.act_ref = {}                   # (bank, row) -> time of last ACTIVE
        self.auto_ref = [None] * 4096       # row -> time of last AUTO REFRESH (all banks)
        self.ref_ptr = 0                    # internal refresh row counter

        # (cs_n, ras_n, cas_n, we_n)
        self.NOP =       0b0_1_1_1
        self.ACTIVE =    0b0_0_1_1
        self.READ =      0b0_1_0_1
        self.WRITE =     0b0_1_0_0
        self.PRECHARGE = 0b0_0_1_0
        self.REFRESH =   0b0_0_0_1
        self.LMR =       0b0_0_0_0
        
        self.enableAssertions = enableAssertions

    # ------------------------------------------------------------------ retention
    def now_ns(self):
        return self.t * self.period

    def last_restore_ns(self, key):
        """time (ns) at which the row holding word `key` was last refreshed.
        Words that were poked into self.mem without any access count from t = 0."""
        ba, row = key >> 20, (key >> 8) & 0xFFF
        c = [v for v in (self.act_ref.get((ba, row)), self.auto_ref[row]) if v is not None]
        return max(c) if c else 0.0

    def retention_left_ms(self, key, now=None):
        """milliseconds until the word is lost (negative = already lost)"""
        now = self.now_ns() if now is None else now
        return (self.RETENTION_NS - (now - self.last_restore_ns(key))) / 1e6

    def clock(self):
        self.t += 1
        if (self.t == 1):
            # ignore the first clock
            return

        now = self.t * self.period
        cmd = (self.cs_n.get() << 3) | (self.ras_n.get() << 2) | (self.cas_n.get() << 1) | self.we_n.get()
        ba = self.ba.get()
        a = self.a.get()
        ap = (a >> 10) & 1

        if cmd == self.ACTIVE:
            if (self.enableAssertions):
                assert self.mode is not None, 'ACTIVE before LOAD MODE REGISTER'
                assert now >= self.mode_t + 2 * self.period - EPS, 'tMRD violated'
                assert self.row[ba] is None, 'ACTIVE to an open bank %d' % ba
                assert now >= self.free[ba] - EPS, 'tRC/tRP violated on bank %d' % ba
            self.row[ba] = a
            self.act_t[ba] = now
            self.free[ba] = now + self.tRC
            self.act_ref[(ba, a)] = now             # opening a row restores its cells

        elif cmd == self.READ:
            if (self.enableAssertions):
                assert self.row[ba] is not None, 'READ to idle bank'
                assert now - self.act_t[ba] >= self.tRCD - EPS, 'tRCD violated (READ)'
            bl, cl = self.bl, self.cl
            col = a & 0xFF
            for i in range(bl):
                c = (col & ~(bl - 1)) | ((col + i) & (bl - 1))
                key = (ba << 20) | (self.row[ba] << 8) | c
                self.rq[self.t + cl + i - 1] = self.mem.get(key, 0)

            if (self.enableAssertions):
                assert ap, 'controller must use auto precharge'
            self.free[ba] = max(self.free[ba], now + bl * self.period + self.tRP)
            self.row[ba] = None

        elif cmd == self.WRITE:
            if (self.enableAssertions):
                assert self.row[ba] is not None, 'WRITE to idle bank'
                assert now - self.act_t[ba] >= self.tRCD - EPS, 'tRCD violated (WRITE)'
                assert self.single_write, 'mode register must select single-location writes'
                assert self.dq_oe.get() == 1
            key = (ba << 20) | (self.row[ba] << 8) | (a & 0xFF)
            
            old = self.mem.get(key, 0)  # Old memory value
            new = self.dq_o.get()       # new value to write
            m = self.dqm.get()
            
            
            for lane in (0, 1):
                if not (m >> lane) & 1:
                    mask = 0xFF << (8 * lane)
                    old = (old & ~mask) | (new & mask)

            self.mem[key] = old
            
            if (self.enableAssertions):
                assert ap
            self.free[ba] = max(self.free[ba], now + 2 * self.period + self.tRP)   # tDAL
            self.row[ba] = None

        elif cmd == self.PRECHARGE:
            banks = range(4) if ap else [ba]
            for b in banks:
                self.row[b] = None
                self.free[b] = max(self.free[b], now + self.tRP)
            self.seen_pre = True

        elif cmd == self.REFRESH:
            if (self.enableAssertions):
                assert all(r is None for r in self.row), 'REFRESH with an open bank'
                assert now >= max(self.free) - EPS, 'REFRESH too early'
            for b in range(4):
                self.free[b] = now + self.tRC
            self.n_ref += 1
            self.n_refresh_total += 1
            self.auto_ref[self.ref_ptr] = now       # internal counter: same row in all 4 banks
            self.ref_ptr = (self.ref_ptr + 1) % 4096

        elif cmd == self.LMR:
            if (self.enableAssertions):
                assert all(r is None for r in self.row) and now >= max(self.free) - EPS
                assert self.n_ref >= 2, 'need 2 AUTO REFRESH before LOAD MODE REGISTER'
                assert (a >> 10) & 3 == 0, 'A11/A10 must be 0 in mode register'
                assert (a >> 7) & 3 == 0, 'M8/M7 must be 0'
                assert not (a >> 3) & 1, 'sequential burst expected'
            
            self.bl = {0: 1, 1: 2, 2: 4, 3: 8}[a & 7]
            self.cl = (a >> 4) & 7
            
            if (self.enableAssertions):
                assert self.cl in (2, 3)
            self.single_write = bool((a >> 9) & 1)
            self.mode, self.mode_t = a, now

        # data bus: what the controller samples on the NEXT edge
        self.dq_i.prepare(self.rq.pop(self.t, 0xBEEF))

    # ------------------------------------------------------------------ views (no tkinter)
    def cell_row(self, key, now=None):
        """(byte address, bank, row, col, high byte, low byte, time left, tag) of one word"""
        now = self.now_ns() if now is None else now
        addr, ba, row, col = '{:06X}'.format(key * 2), key >> 20, (key >> 8) & 0xFFF, key & 0xFF
        if key not in self.mem:
            return (addr, ba, '{:03X}'.format(row), '{:02X}'.format(col), '--', '--', '-', 'empty')
        v = self.mem[key]
        left = self.retention_left_ms(key, now)
        if left < 0:
            txt, tag = 'LOST', 'lost'
        else:
            txt, tag = '{:.3f} ms'.format(left), ('warn' if left < 0.1 * self.RETENTION_NS / 1e6 else 'ok')
        return (addr, ba, '{:03X}'.format(row), '{:02X}'.format(col),
                '{:02X}'.format((v >> 8) & 0xFF), '{:02X}'.format(v & 0xFF), txt, tag)

    def window_rows(self, top, n):
        now = self.now_ns()
        return [self.cell_row(k, now) if k < TOTAL_WORDS else ('', '', '', '', '', '', '', 'empty')
                for k in range(top, top + n)]

    def status_info(self):
        """[(label, value)] in a fixed order"""
        now = self.now_ns()
        if self.mode is not None:
            state = 'Initialized (ready)'
        elif self.seen_pre or self.n_ref:
            state = 'Initializing...'
        else:
            state = 'Not initialized'
        yn = lambda b: 'yes' if b else 'no'
        if self.mode is not None:
            mr = '0x{:03X}'.format(self.mode)
            bl, bt = str(self.bl), 'Interleaved' if (self.mode >> 3) & 1 else 'Sequential'
            cl = str(self.cl)
            wm = 'Single location' if self.single_write else 'Programmed burst length'
        else:
            mr = bl = bt = cl = wm = '-'
        rows_left = {}
        for k in self.mem:
            rk = (k >> 20, (k >> 8) & 0xFFF)
            if rk not in rows_left:
                rows_left[rk] = self.retention_left_ms(k, now)
        left = [rows_left[(k >> 20, (k >> 8) & 0xFFF)] for k in self.mem]
        banks = ['row 0x{:03X} open'.format(r) if r is not None else 'idle' for r in self.row]
        return [
            ('State', state),
            ('Init: PRECHARGE ALL', yn(self.seen_pre)),
            ('Init: AUTO REFRESH (min 2)', str(self.n_ref)),
            ('Init: LOAD MODE REGISTER', yn(self.mode is not None)),
            ('Mode register', mr),
            ('Burst length', bl),
            ('Burst type', bt),
            ('CAS latency', cl),
            ('Write mode', wm),
            ('Clock', '{:g} MHz ({:g} ns)'.format(self.clk_mhz, self.period)),
            ('Cycles / sim time', '{} / {:.3f} ms'.format(self.t, now / 1e6)),
            ('Bank 0 / Bank 1', '{} / {}'.format(banks[0], banks[1])),
            ('Bank 2 / Bank 3', '{} / {}'.format(banks[2], banks[3])),
            ('AUTO REFRESH total', str(self.n_refresh_total)),
            ('Next refresh row', '{} / 4096'.format(self.ref_ptr)),
            ('Words stored', str(len(self.mem))),
            ('Min time left', '{:.3f} ms'.format(min(left)) if left else '-'),
            ('Words lost', str(sum(1 for v in left if v < 0))),
        ]

    # ------------------------------------------------------------------ GUI
    def tkinter_gui(self, parent, rows=24):
        from tkinter import ttk
        import tkinter as tk

        frame = ttk.Frame(parent, padding="10")

        # ---- status panel
        sbox = ttk.LabelFrame(frame, text="Status", padding=6)
        sbox.grid(column=0, row=0, columnspan=2, sticky="ew", padx=10, pady=(0, 6))
        status_vals = []
        for i, (lab, _) in enumerate(self.status_info()):
            r, c = i // 3, (i % 3) * 2
            ttk.Label(sbox, text=lab + ":").grid(column=c, row=r, sticky="w", padx=(0, 4))
            v = ttk.Label(sbox, text="", width=26, anchor="w", font=("TkDefaultFont", 9, "bold"))
            v.grid(column=c + 1, row=r, sticky="w", padx=(0, 14))
            status_vals.append(v)

        # ---- virtual table: `rows` visible rows over the 4M words, scrollbar maps to address
        columns = ("address", "bank", "row", "col", "1", "0", "time left")
        tree = ttk.Treeview(frame, columns=columns, show="headings", height=rows, selectmode="browse")
        widths = (90, 50, 60, 50, 50, 50, 110)
        for col, w in zip(columns, widths):
            tree.heading(col, text=col)
            tree.column(col, anchor="center", width=w)
        tree.tag_configure("empty", foreground="#999999")
        tree.tag_configure("lost", foreground="#cc0000")
        tree.tag_configure("warn", foreground="#cc7700")
        for i in range(rows):
            tree.insert("", "end", iid="r%d" % i, values=("",) * len(columns))
        vsb = ttk.Scrollbar(frame, orient="vertical")

        state = {"top": 0}
        pos_label = ttk.Label(frame, text="")

        def fill_status():
            for w, (_, v) in zip(status_vals, self.status_info()):
                w.configure(text=v)

        def fill_tree():
            top = state["top"]
            for i, rw in enumerate(self.window_rows(top, rows)):
                tree.item("r%d" % i, values=rw[:-1], tags=(rw[-1],))
            vsb.set(top / TOTAL_WORDS, (top + rows) / TOTAL_WORDS)
            pos_label.configure(text="words {:06X}-{:06X} of {:06X}  (byte address {:06X}-{:06X})".format(
                top, min(top + rows, TOTAL_WORDS) - 1, TOTAL_WORDS - 1, top * 2,
                min(top + rows, TOTAL_WORDS) * 2 - 1))

        def refresh():
            fill_status()
            fill_tree()

        def set_top(t):
            state["top"] = max(0, min(TOTAL_WORDS - rows, int(t)))
            tree.selection_remove(tree.selection())      # selection is by row, not by address
            fill_tree()

        def on_scroll(*args):
            if args[0] == "moveto":
                set_top(float(args[1]) * TOTAL_WORDS)
            else:                                        # ('scroll', n, 'units' | 'pages')
                step = int(args[1]) * (rows if args[2] == "pages" else 1)
                set_top(state["top"] + step)

        vsb.configure(command=on_scroll)

        def wheel(delta_rows):
            set_top(state["top"] + delta_rows)

        tree.bind("<MouseWheel>", lambda e: wheel(-3 if e.delta > 0 else 3))
        tree.bind("<Button-4>", lambda e: wheel(-3))
        tree.bind("<Button-5>", lambda e: wheel(3))

        # ---- navigation bar
        nav = ttk.Frame(frame)
        goto_box = ttk.Entry(nav, width=9)
        goto_box.insert(0, "000000")

        def on_goto(_e=None):
            try:
                set_top(int(goto_box.get(), 16) // 2)
            except ValueError:
                pass

        def stored_keys():
            return sorted(self.mem)

        def on_next():
            ks = stored_keys()
            i = bisect.bisect_right(ks, state["top"])
            if i < len(ks):
                set_top(ks[i])

        def on_prev():
            ks = stored_keys()
            i = bisect.bisect_left(ks, state["top"]) - 1
            if i >= 0:
                set_top(ks[i])

        ttk.Label(nav, text="Go to byte address (hex):").grid(column=0, row=0, padx=(0, 4))
        goto_box.grid(column=1, row=0)
        ttk.Button(nav, text="Go", width=4, command=on_goto).grid(column=2, row=0, padx=4)
        ttk.Button(nav, text="Prev stored", command=on_prev).grid(column=3, row=0, padx=(14, 2))
        ttk.Button(nav, text="Next stored", command=on_next).grid(column=4, row=0, padx=2)
        goto_box.bind("<Return>", on_goto)
        auto = tk.BooleanVar(value=True)
        ttk.Checkbutton(nav, text="Auto update", variable=auto).grid(column=5, row=0, padx=(14, 2))
        ttk.Button(nav, text="Reload", command=refresh).grid(column=6, row=0, padx=2)

        # ---- edit bar (debug poke of the selected word)
        edit = ttk.Frame(frame)
        sel_label = ttk.Label(edit, text="Selected word: -")
        edit_box = ttk.Entry(edit, width=8)

        def selected_key():
            sel = tree.selection()
            return state["top"] + int(sel[0][1:]) if sel else None

        def on_select(_e=None):
            k = selected_key()
            if k is not None and k < TOTAL_WORDS:
                sel_label.configure(text="Selected word: {:06X}".format(k * 2))
                edit_box.delete(0, tk.END)
                if k in self.mem:
                    edit_box.insert(0, "{:04X}".format(self.mem[k]))

        def on_update():
            k = selected_key()
            if k is None or k >= TOTAL_WORDS:
                return
            try:
                self.mem[k] = int(edit_box.get(), 16) & 0xFFFF   # debug poke: does not refresh the row
            except ValueError:
                return
            refresh()

        tree.bind("<<TreeviewSelect>>", on_select)
        sel_label.grid(column=0, row=0, padx=(0, 10))
        edit_box.grid(column=1, row=0)
        ttk.Button(edit, text="Update", command=on_update).grid(column=2, row=0, padx=6)

        # ---- layout
        tree.grid(column=0, row=1, sticky="nsew", padx=(10, 0), pady=6)
        vsb.grid(column=1, row=1, sticky="ns", pady=6)
        pos_label.grid(column=0, row=2, sticky="w", padx=10)
        nav.grid(column=0, row=3, columnspan=2, sticky="w", padx=10, pady=4)
        edit.grid(column=0, row=4, columnspan=2, sticky="w", padx=10, pady=4)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(1, weight=1)

        refresh()

        def tick():
            try:
                if not frame.winfo_exists():
                    return
                if auto.get():
                    refresh()
                frame.after(500, tick)
            except tk.TclError:
                pass
        frame.after(500, tick)
        return frame
    
class SDRAMControllerStimuli(py4hw.Logic):
    def __init__(self, parent, name, mem:punxa.MemoryInterface):
        super().__init__(parent, name)
        
        self.mem = self.addInterfaceSource('', mem)
        self.debug = ''
        
        self.co = self.run()
        
    def clock(self):
        next(self.co)
        
    def doRead(self, i):
        self.debug = f'RD{i}'
        self.mem.address.prepare(i)
        self.mem.read.prepare(1)
        self.mem.write.prepare(0)
        
        while not(self.mem.resp.get()):
            yield
            
        self.mem.read.prepare(0)
        yield
        
    def doWrite(self, i):
        self.debug = f'WR{i}'
        self.mem.address.prepare(i)
        self.mem.read.prepare(0)
        self.mem.write.prepare(1)
        self.mem.write_data.prepare(0xF0 + i)
        
        while not(self.mem.resp.get()):
            yield
            
        self.mem.write.prepare(0)
        yield
        
        
    def run(self):
        yield
        for i in range(10000):
            yield
        
        while (True):
            for i in range(5):
                yield from self.doWrite(i)
                
            for i in range(5):
                yield from self.doRead(i)
        
            self.debug = f'WAIT'
            for i in range(500):
                yield
                
def test():
    hw = py4hw.HWSystem()
    
    port_m = punxa.MemoryInterface(hw, 'mem', 8, 8)
    ctrl = MemoryControllerInterface(hw, 'ctrl')
    sdram = SDRAMInterface(hw, 'sdram')
    
    SdramWindow(hw, 'window', port_m, ctrl)
    SdramController(hw, 'ctrl', ctrl, sdram, clk_mhz=50, burst_len=1)
    SdramModel(hw, 'memory', sdram, 50)
    
    SDRAMControllerStimuli(hw, 'stimuli', port_m)
    
    return hw


def run_test():        
    hw = test()
    ctrl = hw.children['ctrl']
    window = hw.children['window']
    stimuli = hw.children['stimuli']
    #rtlgen = py4hw.VerilogGenerator(hw)
    #rtl = rtlgen.getVerilogForHierarchy(ctrl)        
    
    #print(rtl)
    hw.getSimulator().clk(10000)
    
    watch = py4hw.debug.getPorts(ctrl)
    watch.append(py4hw.FieldInspector(window.children['read_fsm'], 'state'))
    watch.append(window.getInPortByName('reg_re'))
    watch.append(window.getInPortByName('reg_we'))
    watch.append(window.getInPortByName('reg_wdata'))
    watch.append(window.getInPortByName('reg_addr'))
    watch.append(window.getOutPortByName('reg_rdata'))
    watch.append(window.getOutPortByName('reg_resp'))
    watch.append(py4hw.FieldInspector(stimuli, 'debug'))
    
    wvf = py4hw.Waveform(hw, 'wvf', watch)
    
    wvf.gui(detached=True)
    py4hw.gui.Workbench(hw)