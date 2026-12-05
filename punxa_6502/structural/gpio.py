# -*- coding: utf-8 -*-
"""
Created on Fri Dec  4 07:20:58 2026

@author: dcr
"""

import math
import py4hw


class ParallelOut(py4hw.Logic):

    def __init__(self, parent:py4hw.Logic, name: str, mem, reset, ports):
        '''
        Parallel Output.

        Parameters
        ----------
        parent : Logic
            Parent circuit.
        name : str
            Instance name.
        memory : TYPE
            DESCRIPTION.
        reset : TYPE
            DESCRIPTION.
        ports : TYPE
            DESCRIPTION.

        Returns
        -------
        str
            DESCRIPTION.
        '''
        super().__init__(parent, name)


        self.addIn('reset', reset)
        self.addInterfaceSink('memory', mem)
        for i, p in enumerate(ports):
            self.addOut(f'port{i}', p)

        assert mem.write_data.getWidth() == 8 
        assert mem.read_data.getWidth() == 8

        nbytes = len(ports)
        assert nbytes >= 1
        aw = max(1, math.ceil(math.log2(nbytes)))

        # ---- low address bits ----
        addr = self.wire('addr', aw)
        py4hw.Range(self, 'addr', mem.address, aw - 1, 0, addr)


        sel = self.wires('sel', 1 << aw, 1)
        py4hw.Decoder(self, 'decoder', addr, sel)


        # ---- one register per byte ----
        for i in range(nbytes):
            write_reg = self.wire(f'write{i}')
            py4hw.And2(self, f'write{i}', mem.write, sel[i], write_reg)
            
            py4hw.Reg(self, f'reg{i}', mem.write_data, ports[i], enable=write_reg)

