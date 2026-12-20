"""Small 6502 instruction-level harness for the ROM's stage_load subroutine.
Only the opcodes used by stage_load are implemented. Not a NES/PPU emulator.
"""
class StageCPU:
    def __init__(self,outer):
        self.outer=outer;self.ram=bytearray(2048);self.bank=0;self.sel=0
        self.a=self.x=self.y=0;self.n=self.z=self.c=False;self.pc=0;self.stack=[];self.steps=0
    def read(self,a):
        if a<0x2000:return self.ram[a%2048]
        if 0xa000<=a<0xc000:return self.outer[self.bank*8192+a-0xa000]
        if 0xe000<=a<=0xffff:return self.outer[63*8192+a-0xe000]
        raise AssertionError(f"Unexpected read {a:04x}")
    def write(self,a,v):
        v&=255
        if a<0x2000:self.ram[a%2048]=v
        elif a==0x8000:self.sel=v&7
        elif a==0x8001:
            if self.sel!=7:raise AssertionError("Unexpected mapper register")
            self.bank=v
        else:raise AssertionError(f"Unexpected write {a:04x}")
    def get(self):
        x=self.read(self.pc);self.pc=(self.pc+1)&65535;return x
    def word(self):return self.get()|self.get()<<8
    def zn(self,x):
        x&=255;self.n=bool(x&128);self.z=x==0;return x
    def indirect_y(self):
        z=self.get();return (self.read(z)+(self.read((z+1)&255)<<8)+self.y)&65535
    def branch(self,cond):
        d=self.get()
        if cond:self.pc=(self.pc+(d if d<128 else d-256))&65535
    def run(self,addr,group,frame,stage):
        self.pc=addr;self.ram[4]=group;self.ram[3]=frame;self.ram[2]=stage
        self.ram[0x300:0x3f0]=b"\xdd"*240
        for _ in range(20000):
            self.steps+=1;op=self.get()
            if op in (0x78,0x58):pass
            elif op==0xa9:self.a=self.zn(self.get())
            elif op==0xa5:self.a=self.zn(self.read(self.get()))
            elif op==0xbd:self.a=self.zn(self.read((self.word()+self.x)&65535))
            elif op==0xb1:self.a=self.zn(self.read(self.indirect_y()))
            elif op==0xa6:self.x=self.zn(self.read(self.get()))
            elif op==0xa2:self.x=self.zn(self.get())
            elif op==0xa0:self.y=self.zn(self.get())
            elif op==0xa4:self.y=self.zn(self.read(self.get()))
            elif op==0x85:self.write(self.get(),self.a)
            elif op==0x8d:self.write(self.word(),self.a)
            elif op==0x99:self.write((self.word()+self.y)&65535,self.a)
            elif op==0x9d:self.write((self.word()+self.x)&65535,self.a)
            elif op==0xe6:
                z=self.get();self.write(z,self.zn(self.read(z)+1))
            elif op==0xc6:
                z=self.get();self.write(z,self.zn(self.read(z)-1))
            elif op==0x0a:self.c=bool(self.a&128);self.a=self.zn(self.a<<1)
            elif op==0x18:self.c=False
            elif op in (0x65,0x69):
                val=self.read(self.get()) if op==0x65 else self.get();s=self.a+val+int(self.c);self.c=s>255;self.a=self.zn(s)
            elif op==0x29:self.a=self.zn(self.a&self.get())
            elif op==0x09:self.a=self.zn(self.a|self.get())
            elif op==0xc8:self.y=self.zn(self.y+1)
            elif op==0xe8:self.x=self.zn(self.x+1)
            elif op==0xaa:self.x=self.zn(self.a)
            elif op in (0xc9,0xe0,0xc0):
                val=self.get();r={0xc9:self.a,0xe0:self.x,0xc0:self.y}[op];self.c=r>=val;self.zn(r-val)
            elif op==0xd0:self.branch(not self.z)
            elif op==0xf0:self.branch(self.z)
            elif op==0x30:self.branch(self.n)
            elif op==0x4c:self.pc=self.word()
            elif op==0x20:
                target=self.word();self.stack.append(self.pc);self.pc=target
            elif op==0x60:
                if not self.stack:return bytes(self.ram[0x300:0x3f0])
                self.pc=self.stack.pop()
            else:raise AssertionError(f"Unimplemented opcode {op:02x} at {self.pc-1:04x}")
        raise AssertionError("stage_load did not return")
