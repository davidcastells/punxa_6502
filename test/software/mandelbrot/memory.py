import py4hw


class wrapped_alt_sync_ram(py4hw.Logic):
    
    def __init__(self, parent, name, port, init_file):
        super().__init__(parent, name)
        
        self.addInterfaceSink('', port)
        
        from py4hw.external.altera.ip.alt import alt_sync_ram
        
        memory = alt_sync_ram(self, 'main_memory', port.address, port.write_data, 
                  port.write, port.read_data, init_file=init_file)
        
        transaction = self.wire('transaction')
        py4hw.Or2(self, 'transaction', port.write, port.read, transaction)
        py4hw.Reg(self, 'reg', d=transaction, q=port.resp)
