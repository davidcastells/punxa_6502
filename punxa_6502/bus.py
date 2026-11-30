# -*- coding: utf-8 -*-
"""
Created on Wed May 28 17:54:30 2025

@author: 2016570
"""

import py4hw

class MultiplexedBus(py4hw.Logic):
    
    def __init__(self, parent:py4hw.Logic, name:str, master, slaves, verbose=False):
        super().__init__(parent, name);

        self.master = self.addInterfaceSink('master', master)

        self.slaves = []
        self.start = []
        self.stop = []
        
        
        for idx, slave in enumerate(slaves):
            port = slave[0]
            start = slave[1]
            
            size = (1 << port.address.getWidth())
            
            if (len(slave) > 2):
                # size is provided
                addressSize = size
                size = slave[2]
                if (size > addressSize):
                    raise Exception(f'address size given by address bit width {addressSize:X} does not allow required memory map {size:X}')
            
            stop = start + size - 1
            
            self.slaves.append(port)
            self.start.append(start)
            self.stop.append(stop)
            
            self.addInterfaceSource('slave_{}'.format(idx), port)
            
            if (verbose):
                print('Slave {} = [{:016X}]-[{:016X}]'.format(idx, start, stop))
            
    def propagate(self):
        addr = self.master.address.get()
        read = self.master.read.get()
        write = self.master.write.get()
        be = self.master.be.get()
        write_data = self.master.write_data.get()
        
        handled = False
        
        for idx, slave in enumerate(self.slaves):
            start = self.start[idx]
            stop = self.stop[idx]

            if (addr >= start and addr <= stop and (read > 0 or write > 0)):
                addr -= start
            
                slave.address.put(addr)
                slave.read.put(read)
                slave.write.put(write)
                slave.write_data.put(write_data)
                slave.be.put(be)
                
                self.master.read_data.put(slave.read_data.get())
                self.master.resp.put(slave.resp.get())
                handled = True
            else:
                slave.address.put(0)
                slave.read.put(0)
                slave.write.put(0)
                slave.write_data.put(0)
                slave.be.put(0)
                
                
        # if we reach here, this was an invalid 
        if (not(handled)):
            if (read):
                print('Invalid read access to : {:016X}'.format(addr))
                self.master.resp.put(1) # 1 means ERROR
                #self.parent.getSimulator().stop()
            if (write):
                print('Invalid write access to : {:016X}'.format(addr))
                self.master.resp.put(1) # 1 means ERROR
                #self.parent.getSimulator().stop()
                
                
                
            

class MultiplexedBusStructural(py4hw.Logic):

    def __init__(self, parent: py4hw.Logic, name: str, master, slaves, verbose=False):
        super().__init__(parent, name)

        self.master = self.addInterfaceSink('master', master)

        W = self.master.address.getWidth()
        
        # ---- memory map (elaboration time only) ----
        ports, starts, stops = [], [], []
        for idx, slave in enumerate(slaves):
            port, start = slave[0], slave[1]
            size = 1 << port.address.getWidth()
            if len(slave) > 2:
                if slave[2] > size:
                    raise Exception(f'address size {size:X} does not allow memory map {slave[2]:X}')
                size = slave[2]
            stop = start + size - 1
            ports.append(port)
            starts.append(start)
            stops.append(stop)
            if verbose:
                print('Slave {} = [{:016X}]-[{:016X}]'.format(idx, start, stop))

        
        

        actives, rdata_terms, resp_terms = [], [], []

        for idx, port in enumerate(ports):
            p = f's{idx}_'
            self.addInterfaceSource(f'slave_{idx}', port)
            Ws = port.address.getWidth()

            clz = py4hw.AbstractLogic(f'address_range_slave{idx}')
            obj = clz(self, f'address_range_slave{idx}')
            obj.addIn('address', self.master.address)
            
            c_start = obj.wire(p + 'c_start', W)
            c_stop = obj.wire(p + 'c_stop', W)
            py4hw.Constant(obj, 'c_start', starts[idx], c_start)
            py4hw.Constant(obj, 'c_stop', stops[idx], c_stop)

            # ---- address decode: start <= addr <= stop ----
            # addr < start
            s_gt = obj.wire('s_gt')
            s_eq = obj.wire('s_eq')
            s_lt = obj.wire('s_lt')
            py4hw.Comparator(obj, 'cmp_start', self.master.address, c_start, s_gt, s_eq, s_lt)

            # addr > stop
            e_gt = obj.wire('e_gt')
            e_eq = obj.wire('e_eq')
            e_lt = obj.wire('e_lt')
            py4hw.Comparator(obj, 'cmp_stop', self.master.address, c_stop, e_gt, e_eq, e_lt)

            # out_of_range = (addr < start) | (addr > stop)
            out_of_range = obj.wire('out_of_range')
            
            active = self.wire(p + 'active')
            py4hw.Or2(obj, 'out_of_range', s_lt, e_gt, out_of_range)
            py4hw.Not(obj, 'in_range', out_of_range, active)

            obj.addOut('active', active)
            actives.append(active)

            # ---- address translation: (addr - start), truncated ----
            clz = py4hw.AbstractLogic(f'slave_mux{idx}')
            obj = clz(self, f'slave_mux{idx}')
            
            obj.addIn('address', self.master.address)
            obj.addIn('write_data', self.master.write_data)
            obj.addIn('read', self.master.read)
            obj.addIn('write', self.master.write)
            obj.addIn('be', self.master.be)
            obj.addIn('active', active)
            
            obj.addOut('slave_address', port.address)            
            obj.addOut('slave_read', port.read)
            obj.addOut('slave_write', port.write)
            obj.addOut('slave_write_data', port.write_data)
            obj.addOut('slave_be', port.be)
            
            off = obj.wire(p + 'off', W)
            c_start = obj.wire('c_start', W)
            py4hw.Constant(obj, 'c_start', starts[idx], c_start)
            
            py4hw.Sub(obj, 'off', self.master.address, c_start, off)
            py4hw.Range(obj, 'off_s', off, Ws - 1, 0, port.address)

            # ---- request signals toward the slave ----
            
            py4hw.And2(obj, 'read', active, self.master.read, port.read)
            py4hw.And2(obj, 'write', active, self.master.write, port.write)
            py4hw.Buf(obj, 'wdata', self.master.write_data, port.write_data)
            py4hw.Buf(obj, 'be', self.master.be, port.be)

            # ---- response gating toward the master ----
            rdata_terms.append(port.read_data)
            resp_terms.append(port.resp)

        # ---- merge slave responses ----
        py4hw.Select(self, 'read_data', actives, rdata_terms, self.master.read_data)
        py4hw.Select(self, 'resp', actives, resp_terms, self.master.resp)
        

                