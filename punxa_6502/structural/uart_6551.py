# -*- coding: utf-8 -*-
"""
Created on Fri Nov 27 16:37:08 2026

@author: dcr
"""

import py4hw
import punxa_6502
from punxa_6502.uart import SerialInterface

class VirtualConsole(py4hw.Logic):
    def __init__(self, parent, name, write, data):
        super().__init__(parent, name)
        
        self.write = self.addIn('write', write)
        self.data = self.addIn('data', data)
        self.console = ''
        
    def isSynthesizable(self):
        return False
    
    def clock(self):
        if (self.write.get()):
            self.console += chr(self.data.get())
        
class Uart6551(py4hw.Logic):
    
    UART_TDR = 0
    UART_DDR = 0
    
    def __init__(self, parent, name:str, memory:punxa_6502.MemoryInterface, 
                 reset, serial:SerialInterface):
        super().__init__(parent, name)
        
        self.reset = self.addIn('reset', reset)
        
        self.mem = self.addInterfaceSink('memory', memory)
        self.serial = self.addInterfaceSource('serial', serial)
        
        sysFreq = self.getTop().clockDriver.freq 
        uartFreq = 115200
        uartClk = self.wire('uartClk')
        tx_clk_pulse = self.wire('tx_clk_pulse')
        
        py4hw.ClockDivider(self, 'uart_clk', sysFreq, uartFreq, uartClk)
        py4hw.EdgeDetector(self, 'pos_edge', uartClk, tx_clk_pulse, 'pos')
        
        ser_ready = self.wire('ser_ready')
        ser_valid = self.wire('ser_valid')
        
        
        reg_index = self.wire('reg_index', 2)
        isTDR = self.wire('isTDR')
        writeTDR = self.wire('writeTDR')
        TDR_q = self.wire('TDR_q', 8)
        
        py4hw.Range(self, 'reg_index', memory.address, 1, 0, reg_index)
        py4hw.EqualConstant(self, 'isTDR', reg_index, self.UART_TDR, isTDR)
        py4hw.And2(self, 'writeTDR', isTDR, memory.write, writeTDR)
        
        py4hw.Reg(self, 'TDR', d=memory.write_data, enable=writeTDR, q=TDR_q)
        py4hw.Reg(self, 'ser_valid', writeTDR, ser_valid)
        
        VirtualConsole(self, 'console', writeTDR, memory.write_data)
        
        from py4hw.logic.protocol.uart import UARTSerializer
        UARTSerializer(self, 'ser', ser_ready, ser_valid, TDR_q, tx_clk_pulse, serial.tx)
    
        SR_q = self.wire('SR_q', 8)
        
        irq = self.wire('irq') # Interrupt Has Occurred
        dsr_n = self.wire('dsr_n') # Data Set Not Ready 
        dcd_n = self.wire('dcd_n') # Data Carrier Not Detected 
        tdre = self.wire('tdre')   # Transmitter Data Register Empty
        rdrf = self.wire('rdrf')   # Receiver Data Register Full
        ovr = self.wire('ovr')     # overrun
        ferr = self.wire('ferr')   # framing error
        perr = self.wire('perr')   # parity error
        
        py4hw.Constant(self, 'irq', 0, irq)
        py4hw.Constant(self, 'dsr_n', 0, dsr_n)
        py4hw.Constant(self, 'dcd_n', 0, dcd_n)
        py4hw.Constant(self, 'rdrf', 0, rdrf)
        py4hw.Constant(self, 'ovr', 0, ovr)
        py4hw.Constant(self, 'ferr', 0, ferr)
        py4hw.Constant(self, 'perr', 0, perr)
        
        py4hw.Buf(self, 'trde', ser_ready, tdre)
        
        py4hw.ConcatenateMSBF(self, 'SR_q', 
                              [irq, dsr_n, dcd_n, tdre, rdrf, ovr, ferr, perr], SR_q)
    
        # @todo by now we always respond with SR
        py4hw.Buf(self, 'read_data', SR_q, memory.read_data)
        
        mem_tr = self.wire('mem_tr') # memory transaction
        py4hw.Or2(self, 'mem_tr', memory.read, memory.write, mem_tr)
        py4hw.Reg(self, 'resp', mem_tr, memory.resp)
        
        
    def getConsole(self):
        return self.children['console'].console
    
#     Receive Data Register (RDR) / Transmit Data Register (TDR)
# Address: Often the base address of the 6551's memory block (e.g., $F000 or $C300, depending on the system's memory map).
# Read (CPU reads from this address): This reads the received data character from the ACIA's receive buffer.
# Write (CPU writes to this address): This writes a character to the ACIA's transmit buffer, which will then be serialized and sent out the TxD pin.
# Note: This is usually the same memory address for both read and write operations; the R/W line from the CPU determines if it's a read or a write.


# Status Register (SR)
# Address: Base address + 1 (e.g., $F001 or $C301).
# Read (CPU reads from this address): This register provides information about the current state of the UART, including:
# Receive Data Ready (RxDR): Indicates if a new character has been received and is available in the RDR.
# Transmit Data Register Empty (TDRE): Indicates if the transmit buffer is empty and ready to accept a new character for transmission.
# Transmit Shift Register Empty (TSRE): Indicates if the transmit shift register (which actually sends the bits out) is empty.
# Parity Error (PE): Indicates a parity error in the received data.
# Framing Error (FE): Indicates a framing error (missing stop bit) in the received data.
# Overrun Error (OE): Indicates that a new character was received before the previous one was read from the RDR, causing data loss.
# Interrupt Request (IRQ): Indicates if an interrupt is pending (though the specific bits for why an IRQ occurred might vary or be implied).
# Write (CPU writes to this address): Sometimes a soft reset of the ACIA can be triggered by writing to this address, although its primary function is reading status.



# Command Register (CR)
# Address: Base address + 2 (e.g., $F002 or $C302).
# Write (CPU writes to this address): This register is used to control various operational aspects of the UART, such as:
# Enabling/disabling the transmitter and receiver.
# Enabling/disabling receive and transmit interrupts.
# Setting the serial echo mode.
# Controlling the DTR (Data Terminal Ready) and RTS (Request To Send) modem control lines.
# Software reset of the ACIA (different from power-on reset).


# Control Register (CtlR)
# Address: Base address + 3 (e.g., $F003 or $C303).
# Write (CPU writes to this address): This register configures the serial communication parameters:
# Baud Rate Selection: Selects one of 15 programmable baud rates from the on-chip generator or enables an external 16x clock input.
# Word Length: Sets the number of data bits (e.g., 5, 6, 7, 8).
# Number of Stop Bits: Configures 1 or 2 stop bits.
# Parity Generation/Detection: Sets parity (None, Odd, Even, Mark, Space).
# Summary of Register Access and Purpose: