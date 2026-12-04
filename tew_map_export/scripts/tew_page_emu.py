import struct, pefile, sys
from unicorn import *
from unicorn.x86_const import *

DECODER = 0x1402DD2C0
SWAP = 0x1402D9060
STACK_BASE, STACK_SIZE = 0x7000_0000_0000, 8 << 20
STUB_BASE = 0x7ff0_0000_0000
SENTINEL = 0x7ff1_0000_0000
HDR, CS, OUT = 0x7002_0000_0000, 0x7003_0000_0000, 0x7004_0000_0000
TEB = 0x7005_0000_0000

class Fault(Exception): pass

def swap_header(h):
    h = bytearray(h)
    for o in (8, 0xa, 0xc, 0xe, 0x10):
        h[o], h[o+1] = h[o+1], h[o]
    for o in (0x14, 0x18, 0x1c):
        h[o:o+4] = h[o:o+4][::-1]
    return bytes(h)

class Emu:
    def __init__(self, exe_path, verbose=False):
        self.exe_path = exe_path
        self.pe = pe = pefile.PE(exe_path, fast_load=False)
        self.base = pe.OPTIONAL_HEADER.ImageBase
        size = (pe.OPTIONAL_HEADER.SizeOfImage + 0xFFF) & ~0xFFF
        mu = self.mu = Uc(UC_ARCH_X86, UC_MODE_64)
        mu.mem_map(self.base, size)
        mu.mem_write(self.base, pe.header[:pe.OPTIONAL_HEADER.SizeOfHeaders])
        for s in pe.sections:
            d = s.get_data()[:s.SizeOfRawData]
            mu.mem_write(self.base + s.VirtualAddress, d)
        mu.mem_map(STACK_BASE, STACK_SIZE)
        mu.mem_map(HDR, 0x1000); mu.mem_map(CS, 0x20000); mu.mem_map(OUT, 0x60000)
        mu.mem_map(TEB, 0x1000)
        mu.mem_map(STUB_BASE, 0x100000)
        mu.mem_map(SENTINEL, 0x1000)
        mu.mem_write(STUB_BASE, b'\xc3' * 0x100000)
        mu.mem_write(SENTINEL, b'\xc3')
        mu.mem_write(TEB + 0x30, struct.pack('<Q', TEB))
        mu.mem_write(TEB + 0x8, struct.pack('<Q', STACK_BASE + STACK_SIZE))
        mu.mem_write(TEB + 0x10, struct.pack('<Q', STACK_BASE))
        mu.reg_write(UC_X86_REG_GS_BASE, TEB) if False else mu.msr_write(0xC0000101, TEB)
        # IAT -> stubs
        self.imports = {}
        i = 0
        for ent in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
            for imp in ent.imports:
                a = STUB_BASE + 0x10 * i
                name = (ent.dll.decode() + '!' + (imp.name.decode() if imp.name else 'ord%d' % imp.ordinal))
                self.imports[a] = name
                mu.mem_write(imp.address, struct.pack('<Q', a))
                i += 1
        self._cs = None  # capstone is optional; created lazily for fault diagnostics only
        mu.hook_add(UC_HOOK_CODE, self._stub_hook, begin=STUB_BASE, end=STUB_BASE + 0x100000)
        mu.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        self.icount = 0
        self.count = False
        self.log = []
        self.verbose = verbose
        self._snap = None
        self.init_statics()

    def init_statics(self, lo=0x141539af0, hi=0x14154aa00, max_ins=2000000):
        """Run the exe's C++ static initializers (CRT .CRT$XCU table) so that SSE constant
        tables used by the JXR helpers are filled. Initializers that need an unimplemented
        import fault and are skipped."""
        n = ok = 0
        for a in range(lo, hi, 8):
            f = struct.unpack('<Q', bytes(self.mu.mem_read(a, 8)))[0]
            if not f: continue
            n += 1
            try: self.call(f, max_ins=max_ins); ok += 1
            except Fault: pass
        return n, ok

    def disasm(self, addr):
        try:
            if self._cs is None:
                from capstone import Cs, CS_ARCH_X86, CS_MODE_64
                self._cs = Cs(CS_ARCH_X86, CS_MODE_64)
        except Exception:
            return '(capstone unavailable) rip=%#x' % addr
        try:
            code = bytes(self.mu.mem_read(addr, 16))
            for ins in self._cs.disasm(code, addr):
                return '%x: %s %s' % (ins.address, ins.mnemonic, ins.op_str)
        except Exception as e:
            return '?? %s' % e
        return '??'

    def _stub_hook(self, mu, addr, size, ud):
        name = self.imports.get(addr, 'unknown_stub_%x' % addr)
        self.log.append(name)
        rsp = mu.reg_read(UC_X86_REG_RSP)
        ret = struct.unpack('<Q', mu.mem_read(rsp, 8))[0]
        rcx, rdx, r8 = (mu.reg_read(r) for r in (UC_X86_REG_RCX, UC_X86_REG_RDX, UC_X86_REG_R8))
        short = name.split('!')[-1].lower()
        if short == 'memset':
            mu.mem_write(rcx, bytes([rdx & 0xff]) * r8); mu.reg_write(UC_X86_REG_RAX, rcx)
        elif short in ('memcpy', 'memmove'):
            mu.mem_write(rcx, bytes(mu.mem_read(rdx, r8))); mu.reg_write(UC_X86_REG_RAX, rcx)
        else:
            self.fault = 'import called: ' + name
            mu.emu_stop()
        # fallthrough: stub contains RET

    def _unmapped(self, mu, access, addr, size, value, ud):
        rip = mu.reg_read(UC_X86_REG_RIP)
        self.fault = 'unmapped access type=%d addr=%#x size=%d at %s' % (access, addr, size, self.disasm(rip))
        return False

    def _count(self, mu, addr, size, ud):
        self.icount += 1

    def call(self, fn, rcx=0, rdx=0, r8=0, r9=0, max_ins=0):
        mu = self.mu
        self.fault = None
        self.log = []
        sp = STACK_BASE + STACK_SIZE - 0x1000
        mu.mem_write(sp, struct.pack('<Q', SENTINEL))
        for r, v in ((UC_X86_REG_RSP, sp), (UC_X86_REG_RCX, rcx), (UC_X86_REG_RDX, rdx),
                     (UC_X86_REG_R8, r8), (UC_X86_REG_R9, r9), (UC_X86_REG_RAX, 0)):
            mu.reg_write(r, v)
        mu.reg_write(UC_X86_REG_EFLAGS, 0x202)
        h = None
        if self.count:
            self.icount = 0
            h = mu.hook_add(UC_HOOK_CODE, self._count, begin=self.base, end=self.base + 0x2000000)
        try:
            mu.emu_start(fn, SENTINEL, count=max_ins)
        except UcError as e:
            if not self.fault:
                rip = mu.reg_read(UC_X86_REG_RIP)
                self.fault = 'UcError %s at %s' % (e, self.disasm(rip))
        finally:
            if h is not None: mu.hook_del(h)
        if self.fault:
            raise Fault(self.fault)
        return mu.reg_read(UC_X86_REG_RAX)

    def swap_emulated(self, hdr64):
        self.mu.mem_write(HDR, bytes(hdr64))
        self.call(SWAP, rcx=HDR)
        return bytes(self.mu.mem_read(HDR, 0x40))

    def decode_page(self, rec, use_emulated_swap=False):
        hdr = bytes(rec[0x28:0x68])
        cs = bytes(rec[0x68:])
        hdr = self.swap_emulated(hdr) if use_emulated_swap else swap_header(hdr)
        mu = self.mu
        mu.mem_write(HDR, hdr)
        mu.mem_write(CS, cs + b'\0' * 64)  # small pad for over-reads
        mu.mem_write(OUT, b'\0' * 0x60000)
        self.call(DECODER, rcx=HDR, rdx=CS, r8=len(cs), r9=OUT)
        return bytes(mu.mem_read(OUT, 0x60000))

if __name__ == '__main__':
    import json, time
    # self-test: python tew_page_emu.py EvilWithin.exe PAGES.records PAGES.json   (the pipeline uses vt_extract.py)
    if len(sys.argv) < 4:
        sys.exit("usage: tew_page_emu.py EvilWithin.exe PAGES.records PAGES.json")
    recs = open(sys.argv[2], 'rb').read()
    meta = json.load(open(sys.argv[3]))['pages']
    e = Emu(sys.argv[1])
    p = meta[0]
    rec = recs[p['offset_in_records']:p['offset_in_records'] + p['size']]
    # compare swaps
    sw_e = e.swap_emulated(rec[0x28:0x68]); assert sw_e == swap_header(rec[0x28:0x68]); print('swap matches')
    e.count = True
    t = time.time(); out = e.decode_page(rec); print('t', time.time() - t, 'ins', e.icount, 'imports', e.log)
    import numpy as np
    a = np.frombuffer(out, np.uint8)
    for i in range(6): print(i, a[i*0x10000:(i+1)*0x10000].min(), a[i*0x10000:(i+1)*0x10000].max(), a[i*0x10000:(i+1)*0x10000].mean())
