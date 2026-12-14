# -*- coding: utf-8 -*-
"""
Created on Mon Dec 14 19:40:40 2026

@author: dcr
"""

import py4hw


class VGATestPattern(py4hw.Logic):
    """
    VGA 640x480 @ 60 Hz colour bar generator.
    Requires a pixel clock of 25.175 MHz (25 MHz usually works).
    hsync and vsync are active low.
    """

    # Horizontal timing, in pixel clocks (total 800)
    H_ACTIVE, H_FRONT, H_SYNC, H_BACK = 640, 16, 96, 48
    # Vertical timing, in lines (total 525)
    V_ACTIVE, V_FRONT, V_SYNC, V_BACK = 480, 10, 2, 33

    H_TOTAL = H_ACTIVE + H_FRONT + H_SYNC + H_BACK
    V_TOTAL = V_ACTIVE + V_FRONT + V_SYNC + V_BACK

    def __init__(self, parent, name, vga_if):
        super().__init__(parent, name)
        
       
        self.vga_if = self.addInterfaceSource('', vga_if)

        
        self.x = 0
        self.y = 0

    def clock(self):
        

        hactive = self.x < self.H_ACTIVE
        vactive = self.y < self.V_ACTIVE

        hs_start = self.H_ACTIVE + self.H_FRONT
        vs_start = self.V_ACTIVE + self.V_FRONT
        in_hsync = hs_start <= self.x < hs_start + self.H_SYNC
        in_vsync = vs_start <= self.y < vs_start + self.V_SYNC

        # 8 vertical colour bars; black during blanking
        bar = self.x // (self.H_ACTIVE // 8) if (hactive and vactive) else 0

        self.vga_if.r.prepare(0xFF if bar & 1 else 0)
        self.vga_if.g.prepare(0xFF if bar & 2 else 0)
        self.vga_if.b.prepare(0xFF if bar & 4 else 0)
        self.vga_if.hsync.prepare(0 if in_hsync else 1)
        self.vga_if.vsync.prepare(0 if in_vsync else 1)
        self.vga_if.hactive.prepare(1 if hactive else 0)
        self.vga_if.vactive.prepare(1 if vactive else 0)

        self.x += 1
        if self.x >= self.H_TOTAL:
            self.x = 0
            self.y += 1
            if self.y >= self.V_TOTAL:
                self.y = 0