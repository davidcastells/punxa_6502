# -*- coding: utf-8 -*-
"""
Created on Mon Nov 30 10:57:34 2026

@author: dcr
"""

import py4hw


import punxa_6502 as punxa

from punxa_6502.interactive_commands import *
import sdram

class ParseHexFile:
    def __init__(self, filename):
        self.n = 0
        with open(filename, 'r') as f:
            self.lines = f.readlines()
            
    def parseLine(self, line):
        line = line.strip()
        
        if not(line.startswith(':')):
            return None, None, None
        
        line = line[1:] # remove 
        
        byte_count_str = line[0:2]
        address_str = line[2:6]
        record_type_str = line[6:8]
        data_str = line[8:-2] # Data is everything between record type and checksum
        checksum_str = line[-2:]
        
        byte_count = int(byte_count_str, 16)
        address = int(address_str, 16)
        record_type = int(record_type_str, 16)
        provided_checksum = int(checksum_str, 16)

        data_bytes = []

        if record_type == 0x00:
            for i in range(0, len(data_str), 2):
                data_bytes.append(int(data_str[i:i+2], 16))
            
        return record_type, address, data_bytes

def buildHw(arch):
    # arch selects the architecture of the processor
    # 'sc' means single cycle
    # 'mc' means multi cycle
    global hw
    global cpu
    global mem
    global uart
    
    import punxa_6502.interactive_commands as cmd
    from py4hw.external.platforms.terasic import DE0
    
    hw = DE0()
    
    key = hw.getInputKey()
    switch = hw.getSwitch()
    
    vga_clk = hw.wire('VGA_CLK')
    py4hw.ClockDivider(hw, 'VGA_CLK', hw.clockDriver.freq, 25E6, vga_clk)

    vga_if = hw.getVGAController(vga_clk)
    
    import vga
    vga_pattern = vga.VGATestPattern(hw, 'vga', vga_if)
    vga_pattern.clockDriver = py4hw.ClockDriver('clk25', 25E6, wire=vga_clk)

    keys = hw.wires('key', key.getWidth(), 1)
    switches = hw.wires('switch', switch.getWidth(), 1)
    py4hw.BitsLSBF(hw, 'key', key, keys)
    py4hw.BitsLSBF(hw, 'switch', switch, switches)
    
    
    gpio_in, gpio_out, gpio_en = hw.getGPIO(0)
    
    py4hw.Constant(hw, 'tx_en', 1, gpio_en[7])
    
    # remove all GPIOs that we do not use
    for i in range(32):
        if (i != 7):
            hw.children.pop(f'GPIO0_D_{i}')
    
        
    #reset = switches[0]
    reset = keys[0]
    irq = hw.wire('irq')
    nmi = hw.wire('nmi')
    
    # intialize reset as zero
    hw._wires['BUTTON'].put(-1)
    
    mem_width = 8
    mem_base = 0
    
    port_c = punxa.MemoryInterface(hw, 'port_c', mem_width, 16) # 64 kB
    port_m = punxa.MemoryInterface(hw, 'port_m', mem_width, 12) # 4 kB
    port_s = punxa.MemoryInterface(hw, 'port_s', mem_width, 10) # 1 kB
    port_u = punxa.MemoryInterface(hw, 'port_u', mem_width, 2)
    port_p = punxa.MemoryInterface(hw, 'port_p', mem_width, 2)
    port_t = punxa.MemoryInterface(hw, 'port_t', mem_width, 2)
    
    serial = punxa.SerialInterface(hw, 'serial')
    
    py4hw.Buf(hw, 'tx', serial.tx, gpio_out[7])
    
    SDRAM_BASE  = 0x2000
    UART_BASE   = 0xE000
    PIO_BASE    = 0xE010
    TEMP_BASE   = 0xE020
        
    bus = punxa.MultiplexedBusStructural(hw, 'bus', port_c, [(port_m, mem_base),
                                          (port_s, SDRAM_BASE),
                                          (port_u, UART_BASE),
                                          (port_p, PIO_BASE),
                                          (port_t, TEMP_BASE),
                                          #(port_l, 0xFFF1020000)
                                          ])
    

    ctrl = sdram.MemoryControllerInterface(hw, 'ctrl')
    sdram_if = sdram.SDRAMInterface(hw, 'sdram')
    
    sdram.SdramWindow(hw, 'window', port_s, ctrl)
    sdram.SdramController(hw, 'ctrl', ctrl, sdram_if, clk_mhz=50, burst_len=1)
    sdram.SdramModel(hw, 'memory', sdram_if, 50)
    
    from intelhex import IntelHex
    ih = IntelHex('mandelbrot.ihx')
    
    nmi_lo =   ih[0xFFFA]
    nmi_hi =   ih[0xFFFB]
    reset_lo = ih[0xFFFC]
    reset_hi = ih[0xFFFD]
    irq_lo =   ih[0xFFFE]
    irq_hi =   ih[0xFFFF]
    
    
    if (arch == 'sc'):
        print('Building Single Cycle Algorithmic Model')
        cpu = punxa.SingleCycle6502(hw, 'cpu', port_c, reset, irq, nmi, 0)
        
        from punxa_6502.behavioral.uart_6551 import Uart6551
        uart = Uart6551(hw, 'uart', port_u, reset, serial)
        
        #memory = punxa.SparseMemory(hw, 'main_memory', mem_width, 32, port_m, mem_base=mem_base)
        from py4hw.external.altera.ip.alt import alt_sync_ram
        memory = alt_sync_ram(hw, 'main_memory', port_m.address, port_m.write_data, 
                          port_m.write, port_m.read_data, init_file='mandelbrot.ihx')
        
        cpu.nmi_address = (nmi_hi << 8) | nmi_lo
        cpu.reset_address = (reset_hi << 8) | reset_lo
        cpu.irq = (irq_hi << 8) | irq_lo
        
        cpu.pc = cpu.reset_address
        
        
    elif (arch == 'be'): 
        from punxa_6502.behavioral.multicycle_processor import MultiCycleBehavioral6502
        print('Building Multi Cycle Structural Datapath + Behavioral Control Unit Model')
        cpu = MultiCycleBehavioral6502(hw, 'cpu', port_c, reset, irq, nmi, (reset_hi << 8) | reset_lo)
    
        from py4hw.external.altera.ip.alt import alt_sync_ram
        memory = alt_sync_ram(hw, 'main_memory', port_m.address, port_m.write_data, 
                          port_m.write, port_m.read_data, init_file='mandelbrot.ihx')
    
        from punxa_6502.structural.uart_6551 import Uart6551
        uart = Uart6551(hw, 'uart', port_u, reset, serial)
        
        from punxa_6502.structural.gpio import ParallelOut
        pio = hw.wires('bcd', 4, 8)
        ParallelOut(hw, 'pio', port_p, reset, pio)
        
        for i in range(4):
            hex_port = hw.getOutputHex(i)
            py4hw.Range(hw, f'hex{i}', pio[i], 6, 0, hex_port)
            
        from punxa_6502.structural.temperature import TempSensor
        TempSensor(hw, 'temp', port_t, reset)
        
    elif (arch == 'mc'):
        print('Building Multi Cycle Structural Datapath + Algorithmic Control Unit Model')
        cpu = punxa.MultiCycle6502(hw, 'cpu', port_c, reset, irq, nmi, (reset_hi << 8) | reset_lo)
    
        from py4hw.external.altera.ip.alt import alt_sync_ram
        memory = alt_sync_ram(hw, 'main_memory', port_m.address, port_m.write_data, 
                      port_m.write, port_m.read_data, init_file='mandelbrot.ihx')
        
        py4hw.Constant(hw, 'resp', 1, port_m.resp) # force memory response
    
        from punxa_6502.structural.uart_6551 import Uart6551
        uart = Uart6551(hw, 'uart', port_u, reset, serial)
        
        from punxa_6502.structural.gpio import ParallelOut
        pio = hw.wires('bcd', 4, 8)
        ParallelOut(hw, 'pio', port_p, reset, pio)
        
        for i in range(4):
            hex_port = hw.getOutputHex(i)
            py4hw.Range(hw, f'hex{i}', pio[i], 6, 0, hex_port)
            
        from punxa_6502.structural.temperature import TempSensor
        TempSensor(hw, 'temp', port_t, reset)
    
    
    # Load symbols
    symbols = punxa.readSymbolsDir('mandelbrot.map')
    
    cpu.loadSymbols(symbols)
    
    
    cmd._ci_mem = memory
    cmd._ci_cpu = cpu
    cmd._ci_uart = uart

    if (arch == 'mc'):
        global wvf
        datapath = cpu.children['datapath']
        control = cpu.children['control']
        watch = []
        watch.extend( py4hw.debug.getInterfaceWires(port_c))
        watch.append( datapath._wires['q_PC_lo'])
        watch.append( datapath._wires['q_PC_hi'])
        watch.extend( py4hw.debug.getPorts(control.children['seq']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['datapath'].children['alu']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['SP']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['control']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['select_b']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['PC_lo']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['Y']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['C']))
        #watch.extend( py4hw.debug.getPorts(cpu.children['Z']))
        watch.append(serial.tx)
        wvf = py4hw.Waveform(hw, 'wvf', watch)
    
#buildHw('mc')  # microcoded control unit version
buildHw('be')   # behavioral control unit


