# -*- coding: utf-8 -*-
"""
Multicycle 6502: structural datapath + behavioral (FSM) control unit.

Same structure and simulation API as MultiCycleAlgorithmicControlUnit6502
(hybrid/multicycle_processor.py); only the control unit class differs.
"""
import py4hw
import punxa_6502


class MultiCycleBehavioral6502(py4hw.Logic):

    def __init__(self, parent, name: str, memory: punxa_6502.MemoryInterface,
                 reset, irq, nmi, resetAddress):

        super().__init__(parent, name)

        self.reset = self.addIn('reset', reset)
        self.irq = self.addIn('irq', irq)
        self.nmi = self.addIn('nmi', nmi)

        self.mem = self.addInterfaceSource('memory', memory)

        status = {}
        control = {}

        control['mem_read'] = memory.read
        control['mem_write'] = memory.write
        status['mem_resp'] = memory.resp

        from punxa_6502.structural.datapath import DataPathStructural
        from punxa_6502.behavioral.control_unit import ControlUnit6502Behavioral

        DataPathStructural(self, 'datapath', reset, resetAddress, memory.address,
                           memory.write_data, memory.be, memory.read_data, status, control)
        ControlUnit6502Behavioral(self, 'control', reset, status, control)

        self.symbols = {}
        self.inv_symbols = {}
        self.control = control
        self.status = status

    def loadSymbols(self, symbols):
        self.symbols = symbols
        self.inv_symbols = {}
        for key in symbols.keys():
            val = symbols[key]
            self.inv_symbols[val] = key

    def getRetiredInstructions(self):
        return self.children['control'].getRetiredInstructions()

    def getRegister(self, r):
        r = r.upper()
        datapath = self.children['datapath']
        if (r == 'PC'):
            return datapath._wires['q_PC'].get()
        elif (r == 'A'):
            return datapath._wires['q_A'].get()
        elif (r == 'X'):
            return datapath._wires['q_X'].get()
        elif (r == 'Y'):
            return datapath._wires['q_Y'].get()
        elif (r == 'SP'):
            return datapath._wires['q_SP'].get()
        elif (r in ('N', 'V', 'B', 'D', 'I', 'C', 'Z')):
            return self.status['q_' + r].get()
        else:
            raise Exception(f'register {r} not known')
