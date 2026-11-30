# -*- coding: utf-8 -*-
"""
Created on Mon Jun  2 12:34:42 2025

@author: dcr
"""

import py4hw

class SerialInterface(py4hw.Interface):
    
    def __init__(self, parent:py4hw.Logic, name:str):
        super().__init__(parent, name);
        self.tx = self.addSourceToSink("tx", 1)
        self.rx = self.addSinkToSource("rx", 1)

