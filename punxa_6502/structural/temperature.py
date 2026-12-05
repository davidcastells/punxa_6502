import py4hw

class RingOscillator(py4hw.Logic):
    """31-inversion ring (NAND with enable + inverters), all nodes kept by Quartus.
    Simulation stand-in: square wave toggling every sim_half_period system clocks."""

    def __init__(self, parent, name, enable, out, stages=31, sim_half_period=1):
        super().__init__(parent, name)
        assert stages % 2 == 1
        self.enable = self.addIn('enable', enable)
        self.out = self.addOut('out', out)
        self.stages = stages
        self.sim_half_period = sim_half_period
        self._cnt, self._val = 0, 0

    #def structureName(self):
    #    return f'ring_osc_{self.stages}'

    def clock(self):
        if not self.enable.get():
            self._cnt, self._val = 0, 0
        else:
            self._cnt += 1
            if self._cnt >= self.sim_half_period:
                self._cnt, self._val = 0, self._val ^ 1
        self.out.prepare(self._val)

    def verilogBody(self):
        n = self.stages
        ret = '(* keep = 1, syn_keep = 1, preserve = 1 *) '
        ret += f'wire [{n - 1}:0] chain;\n'
        ret += f'assign chain[0] = ~(chain[{n - 1}] & enable);\n'
        for i in range(1, n):
            ret += f'assign chain[{i}] = ~chain[{i - 1}];\n'
        ret += f'assign out = chain[{n - 1}];\n'
        return ret
        
        
class TempSensor(py4hw.Logic):

    def __init__(self, parent, name, mem, reset):
    
        super().__init__(parent, name)
        
        self.addIn('reset', reset)
        self.addInterfaceSink('memory', mem)
        
        aw = 2
        addr = self.wire('addr', aw)
        py4hw.Range(self, 'addr', mem.address, aw-1, 0, addr) # we export 4 bytes 
        
        #sel = self.wires('sel', 1 << aw, 1)
        #py4hw.Decoder(self, 'decoder', addr, sel)
        
        enable = self.wire('enable')
        py4hw.Constant(self, 'enable', 1, enable)
        
        
        ring_out = self.wire('ring_out')
        RingOscillator(self, 'ring_osc', enable, ring_out)
        
        reset_count = self.wire('reset_count')
        reset_count_z1 = self.wire('reset_count_z1')
                
        inc = self.wire('inc')
        py4hw.Constant(self, 'inc', 1, inc)
        
        ring_count = self.wire('ring_count', 33)
        mod_count = self.wire('mod_count', 32)
        value = self.wire('value', 32)
        
        counter = py4hw.Counter(self, 'count', inc=inc, reset=reset_count_z1, q=ring_count)
        counter.clockDriver = py4hw.ClockDriver('ring_clk', wire=ring_out)
        
        py4hw.ModuloCounter(self, 'ref_count', inc=inc, reset=reset, mod=int(50E6), q=mod_count, carryout=reset_count)
        py4hw.Reg(self, 'value', d=ring_count, enable=reset_count, q=value)
        py4hw.Reg(self, 'reset_count_z1', d=reset_count, q=reset_count_z1)
        
        bytes = self.wires('bytes', 4, 8)
        py4hw.RangesLSBF(self, 'bytes', value, bytes)
        
        py4hw.Mux(self, 'readdata', addr, bytes, mem.read_data)
        py4hw.Constant(self, 'resp', 1, mem.resp)

        
        
