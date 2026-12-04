#!/usr/bin/env python3
"""Loose-file mode v2: make the loose-first branch actually open loose files.

Why v2 exists (static REA reading, 2026-11-26, build 631098...):

The resource open wrapper ``FUN_140084d90`` takes its loose-first branch only
when ``resource_loadLooseFiles != 0`` and ``productionMode <= 2`` (retail: 3).
The 2026-11-20 gate patch A (NOP the ``JGE`` at ``+0x84DB2``) enabled that
branch, but the branch does NOT open the loose file directly: it calls
``fs->OpenFileRead`` (vtable slot +0x150, ``FUN_140d53dc0``), which

  1. during a background batch is intercepted by the ``GetFile`` override
     (``fs+0x4cc``), which serves package lumps for any name in the batch
     slice, and
  2. outside a batch searches the packages before its own final direct loose
     open (``FUN_140d54240``).

So with patch A alone the loose attempt always resolved to package data -
this is the explanation for the failed TEX-T37 test (loose blue hair, no
visible change, 2026-11-20).

Current hook design (vtable clone; no code bytes replaced):

- **Patch A** (position-safe 2-byte swap): NOP the ``JGE`` at ``+0x84DB2`` so
  the wrapper's loose-first branch runs.
- **Patch B**: clone the fs object's vtable (0x400 bytes) into the stub's
  RWX memory, patch slot ``+0x150`` in the clone, and repoint the fs
  object's vptr (the object lives in writable ``.data``; a plain qword
  write - no read-only pages are touched).
- The stub has the exact ``OpenFileRead`` ABI and dispatches on its
  **return address**: from the wrapper's two loose-branch call sites
  (``+0x84DF8``, ``+0x84E8E``) with mode 1, it tries the direct loose
  opener ``FUN_140d54240`` first (no productionMode gate; bypasses
  ``GetFile`` and the package search); on miss it RESTORES OpenFileRead's
  argument registers (rcx/rdx/r8/r9 - the 2026-11-26 load crashes were the
  miss path jumping with the direct call's arguments still live) and
  tail-jumps to the real ``OpenFileRead``.  Every other caller and mode 0
  pass through unchanged.
- The stub self-registers its unwind data with ``RtlAddFunctionTable`` on
  its first loose attempt (inside the game; no remote thread - the
  CreateRemoteThread route crashed the game twice).  Without registered
  unwind info, any exception unwinding through the stub frame is fatal.
- Modes (byte at stub+0): 0 = off (pure pass-through), 1 = loose-first,
  2 = dry (counts attempts, skips the direct open - bisection).
  Counters (qwords): stub+8 attempts, stub+0x10 direct-open successes.

ASLR: the runtime module base differs from the preferred base
``0x140000000``.  Every module address is rebased (``mod_base + rva``); the
stub is allocated with a hint right after the image so rel32 stays in range.

Usage (game running, at the main menu, no load in progress):
    python scripts\\loose_mode.py status
    python scripts\\loose_mode.py check          # byte-level verify
    python scripts\\loose_mode.py enable         # patch A + hook + mode 1
    python scripts\\loose_mode.py enable --dry   # mode 2 (bisection)
    python scripts\\loose_mode.py disable        # mode 0 (pass-through)
    python scripts\\loose_mode.py restore        # vptr + gate back to retail
    python scripts\\loose_mode.py selftest       # assemble + verify, no game

Test: put a modified ``.bimage``/``.decl`` under
``<install>\\base\\generated\\...`` (internal name), enable, then load a save.
Log markers: ``Loose file missing from package`` (fallback path),
``BGL: GetFile`` (needs resourceLoader_verbose; console-locked).

The saved state (``config.WORK/loose_mode.json``) is only valid for the game
session it was enabled in: after the game exits (or restarts) everything is
back to retail anyway, and ``restore`` against a stale session will fail
loudly - that is safe, not a corruption.
"""
import argparse
import ctypes
import hashlib
import json
import os
import struct
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.dirname(REPO))  # Command_console
import config  # noqa: E402

# ew_layer_log.py is in lib/.
sys.path.insert(0, str(config.LIB))

try:
    import ew_layer_log as ell  # noqa: E402
except Exception as exc:  # pragma: no cover - reported to the user
    raise SystemExit("cannot import ew_layer_log.py: %s" % exc)

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
wt = ctypes.wintypes

GAME = str(config.LIVE_GAME)
EXE_SHA256 = "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db"

# --- static addresses (preferred-base VAs; rebase at runtime!) --------------
# EvilWithin.exe is ASLR'd: the runtime module base differs from the preferred
# image base 0x140000000.  All module reads use RVA = VA - IMAGE_BASE via the
# Target helpers; the stub encodes its targets as mod_base + rva at patch
# time.  Never use a preferred-base VA directly against the live process.
IMAGE_BASE = 0x140000000

VA_WRAPPER = 0x140084D90        # FUN_140084d90, resource open wrapper
VA_SITE_LOOSE = 0x140084DF8     # return addr after CALL [vtbl+0x150] (loose branch)
VA_SITE_FALLBACK = 0x140084E8E  # return addr after CALL [vtbl+0x150] (fallback branch)
VA_EPILOGUE = 0x140084E15       # (documentation) success path inside the wrapper
VA_FAIL_CONT = 0x140084E2B      # (documentation) package lookup after a loose miss
VA_FS_PTR = 0x141E906D8         # global holding the idFileSystemLocal object
VA_DIRECT_LOOSE = 0x140D54240   # (documentation) search-based loose opener - NOT used any more
VA_FILE_OPEN = 0x140D7B740      # idFile_Permanent constructor (obj, name, os_path, mode, gd)
VA_OPERATOR_NEW = 0x1403D6108   # operator new(size)
VA_ALLOC_GET = 0x140D48CD0      # (documentation) allocator getter
VA_ALLOC_FREE = 0x140D48430     # (documentation) allocator free
VA_VTABLE_SLOT = 0x1417B49F8    # fs vtable base 0x1417B48A8 + 0x150
VTABLE_SLOT_ORIG = 0x140D53DC0  # OpenFileRead (expected slot value)

RVA_GATE = 0x00084DB2           # patch A site (JGE, skips the loose branch)
GATE_ORIG = b"\x7d\x74"
GATE_NOP = b"\x90\x90"
RVA_LOOSE = 0x028CD4D8          # cached resource_loadLooseFiles
RVA_PRODUCTION = 0x09C9EE40     # productionMode global
RVA_FS_GATE = 0x09C9FD18        # DAT_149c9fd18: direct-loose/package-table gate
RVA_FS_PTR = VA_FS_PTR - IMAGE_BASE
RVA_OPENFILE_READ = VTABLE_SLOT_ORIG - IMAGE_BASE

STATE = config.WORK / "loose_mode.json"
STUB_SIZE = 0x2000    # code/meta 0x0..0xFFF, vtable clone at 0x1000..0x17FF
VT_CLONE_OFF = 0x1000   # clone starts at vptr-8 (includes the RTTI locator)
VT_VPTR_OFF = 8         # the cloned vptr value (object points here)
VT_CLONE_SIZE = 0x800
SLOT_NAME = 0x500       # last requested name (96 B)
SLOT_BASEPATH = 0x560   # base dir string (128 B; actual ~33 B used)
SLOT_OKNAME = 0x5E0     # last successfully opened loose name (96 B)
SLOT_PATHBUF = 0x660    # built absolute path (512 B)
UNWIND_OFF = 0x900      # UNWIND_INFO
RT_OFF = 0x920          # RUNTIME_FUNCTION
SLOT_RING = 0x928       # ring of last 32 requested names (32 * 48 B)

PAGE_EXECUTE_READWRITE = 0x40
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
MEM_RELEASE = 0x8000

k32.VirtualAllocEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
                               wt.DWORD, wt.DWORD]
k32.VirtualAllocEx.restype = ctypes.c_void_p
k32.VirtualFreeEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
                              wt.DWORD]
k32.VirtualFreeEx.restype = wt.BOOL
k32.FlushInstructionCache.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t]
k32.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k32.GetModuleHandleW.restype = ctypes.c_void_p     # avoid 32-bit truncation
k32.GetModuleHandleW.argtypes = [wt.LPCWSTR]


# --- process helpers (absolute addresses, outside the module) ---------------
def write_abs(t, addr, data):
    buf = ctypes.create_string_buffer(data, len(data))
    got = ctypes.c_size_t(0)
    if not k32.WriteProcessMemory(t.handle, ctypes.c_void_p(addr),
                                  ctypes.byref(buf), len(data),
                                  ctypes.byref(got)):
        raise OSError(ctypes.get_last_error(),
                      "WriteProcessMemory @ %#x" % addr)
    if got.value != len(data):
        raise OSError("short write @ %#x: %d/%d" % (addr, got.value, len(data)))
    k32.FlushInstructionCache(t.handle, ctypes.c_void_p(addr), len(data))


def read_abs(t, addr, size):
    return t.read_abs(addr, size)


def alloc_stub(t, mod_base, mod_size):
    """Allocate the stub as close to the module as possible: the stub's
    rel32/rip calls into the module need |delta| < 2 GB, so prefer a hint
    right after the image and walk upward; fall back to a hintless alloc."""
    start = (mod_base + mod_size + 0xFFFF) & ~0xFFFF
    for delta in [0] + [0x100000 * i for i in range(1, 512)]:
        addr = k32.VirtualAllocEx(t.handle, ctypes.c_void_p(start + delta),
                                  STUB_SIZE, MEM_COMMIT | MEM_RESERVE,
                                  PAGE_EXECUTE_READWRITE)
        if addr:
            return int(addr)
    addr = k32.VirtualAllocEx(t.handle, None, STUB_SIZE,
                              MEM_COMMIT | MEM_RESERVE,
                              PAGE_EXECUTE_READWRITE)
    if not addr:
        raise OSError(ctypes.get_last_error(), "VirtualAllocEx (stub)")
    return int(addr)


def free_stub(t, addr):
    if not k32.VirtualFreeEx(t.handle, ctypes.c_void_p(addr), 0, MEM_RELEASE):
        raise OSError(ctypes.get_last_error(), "VirtualFreeEx (stub)")


# --- mini assembler ---------------------------------------------------------
class Asm:
    """Byte builder with named labels (rel fixups) and base-aware absolute
    targets (rel/rip/abs64 computed immediately, since the load VA is known)."""

    def __init__(self, base):
        self.base = base
        self.buf = bytearray()
        self.labels = {}
        self.fixups = []    # (offset, size, label)

    def label(self, name):
        self.labels[name] = len(self.buf)

    def raw(self, data):
        self.buf += data

    def abs64(self, opcode, target):
        """opcode (e.g. movabs r10, imm64 = 49 BA) + 8-byte absolute target."""
        self.buf += opcode + struct.pack("<Q", target)

    def _emit_rel(self, opcode, size, target_addr, label=None):
        if label is not None:
            self.fixups.append((len(self.buf) + len(opcode), size, label))
            self.buf += opcode + (b"\x00" * size)
        else:
            here = self.base + len(self.buf) + len(opcode) + size
            self.buf += opcode + self._rel(size, target_addr, here)

    @staticmethod
    def _rel(size, target, here):
        delta = target - here
        if size == 1:
            if not -128 <= delta <= 127:
                raise ValueError("rel8 out of range: %d" % delta)
            return struct.pack("<b", delta)
        if not -(1 << 31) <= delta < (1 << 31):
            raise ValueError("rel32 out of range: %d" % delta)
        return struct.pack("<i", delta)

    def jmp32(self, target=None, label=None):
        self._emit_rel(b"\xe9", 4, target, label)

    def jz32(self, target=None, label=None):
        self._emit_rel(b"\x0f\x84", 4, target, label)

    def jz8(self, target=None, label=None):
        self._emit_rel(b"\x74", 1, target, label)

    def jb8(self, target=None, label=None):
        self._emit_rel(b"\x72", 1, target, label)

    def jnz8(self, target=None, label=None):
        self._emit_rel(b"\x75", 1, target, label)

    def loop8(self, target=None, label=None):
        self._emit_rel(b"\xe2", 1, target, label)

    def js8(self, target=None, label=None):
        self._emit_rel(b"\x78", 1, target, label)

    def call32(self, target=None, label=None):
        self._emit_rel(b"\xe8", 4, target, label)

    def rip32(self, opcode, target, trailer=b""):
        """opcode + rip-relative disp32 (+ trailing operand bytes); rip is
        the address after the whole instruction."""
        disp_off = len(self.buf) + len(opcode)
        disp = target - (self.base + disp_off + 4 + len(trailer))
        if not -(1 << 31) <= disp < (1 << 31):
            raise ValueError("rip-rel out of range: %d" % disp)
        self.buf += opcode + struct.pack("<i", disp) + trailer

    def resolve(self, base):
        """Return the final bytes with all label fixups applied."""
        buf = bytearray(self.buf)
        for off, size, label in self.fixups:
            if label not in self.labels:
                raise KeyError("unresolved label %s" % label)
            delta = (base + self.labels[label]) - (base + off + size)
            if size == 1:
                if not -128 <= delta <= 127:
                    raise ValueError("rel8 fixup out of range at %d" % off)
                buf[off:off + 1] = struct.pack("<b", delta)
            else:
                if not -(1 << 31) <= delta < (1 << 31):
                    raise ValueError("rel32 fixup out of range at %d" % off)
                buf[off:off + size] = struct.pack("<i", delta)
        return bytes(buf)


# frame layout of the loose path (offsets from rsp after SUB RSP,0x288):
FRAME_SUB = 0x288
OFF_NAME = 0x260      # saved rdx (the name)
OFF_FS = 0x268        # saved rcx (fs)
OFF_FIX = 0x270       # saved r8 (OpenFileRead's fixCase)
OFF_ARG4 = 0x278      # saved r9
OFF_B = 0x30          # the idStr scratch (0x30..0x25F)


def build_stub(stub_base, mod_base, openfile_runtime):
    """Assemble the OpenFileRead vtable hook; returns (bytes, mode_off,
    prolog_end, unwind_ops).

    mod_base  : runtime load address of EvilWithin.exe (ASLR)
    openfile_runtime : runtime address of the real FUN_140d53dc0 (read from
                the live fs vtable slot; expected mod_base + RVA_OPENFILE_READ).

    ABI of the hook == OpenFileRead:
        rcx=fs, rdx=name, r8=fixCase(byte), r9=arg4, [rsp+0x28]=arg5.
    Behaviour (mode byte at base+0: 0=off, 1=loose, 2=dry, 3=discard):
        mode 1/3 -> try the direct loose opener first; on miss RESTORE
                    OpenFileRead's arg registers and tail-jump to it.
        mode 2   -> count the attempt, then fall through (dry run).
        mode 0   -> tail-jump to the real OpenFileRead (retail).
    ALL callers of the fs vtable slot +0x150 are hooked (the earlier
    return-address filter was dropped once the minimal open proved
    side-effect-free); unwind data is registered once at enable time via
    CreateRemoteThread into RtlAddFunctionTable.
    Counters (qwords): base+8 attempts, base+0x10 direct-open successes.
    """
    a = Asm(stub_base)
    M = lambda va: mod_base + (va - IMAGE_BASE)
    unwind_ops = []   # (op_offset_end, op, info, extra_word)

    a.raw(b"\x00" * 0x20)   # mode@+0, flags@+1, attempts@+8, ok@+0x10, reg@+0x18
    mode_off = 0
    # --- entry: mode dispatch (ALL callers of slot +0x150) ----------------
    # The minimal open is proven side-effect-free (textures render
    # correctly, no crashes), so the earlier return-address filter
    # (wrapper loose/fallback sites only) is dropped: any thread, incl.
    # the VT streaming path, now gets the loose-first attempt.
    a.label("entry")
    a.rip32(b"\x80\x3d", stub_base + mode_off, trailer=b"\x00")  # cmp [mode],0
    a.jz8(label="retail")
    a.jmp32(label="do_loose")
    a.label("retail")
    a.abs64(b"\x49\xba", openfile_runtime)    # movabs r10, OpenFileRead
    a.raw(b"\x41\xff\xe2")                    # jmp r10   (mode 0 = retail)

    # --- loose-first attempt (direct open, bypass GetFile + packages) -----
    a.label("do_loose")
    a.raw(b"\x48\x81\xec" + struct.pack("<I", FRAME_SUB))  # sub rsp,FRAME_SUB
    sub288_end = len(a.buf)
    unwind_ops.append((sub288_end, 1, 0, FRAME_SUB // 8))  # UWOP_ALLOC_LARGE
    a.raw(b"\x48\x89\x94\x24" + struct.pack("<I", OFF_NAME))  # mov [name],rdx
    a.raw(b"\x48\x89\x8c\x24" + struct.pack("<I", OFF_FS))    # mov [fs],rcx
    a.raw(b"\x4c\x89\x84\x24" + struct.pack("<I", OFF_FIX))   # mov [fix],r8
    a.raw(b"\x4c\x89\x8c\x24" + struct.pack("<I", OFF_ARG4))  # mov [arg4],r9
    a.rip32(b"\xf0\x48\xff\x05", stub_base + 8)   # lock inc qword [attempts]

    # capture the requested name into the static slot at SLOT_NAME (96 B)
    a.abs64(b"\x49\xba", stub_base + SLOT_NAME)   # movabs r10, lastname
    a.raw(bytes.fromhex("4531db"))                # xor r11d,r11d
    a.label("name_copy")
    a.raw(bytes.fromhex("420fb6041a"))            # movzx eax, byte [rdx+r11]
    a.raw(bytes.fromhex("4388041a"))              # mov [r10+r11], al
    a.raw(bytes.fromhex("41ffc3"))                # inc r11d
    a.raw(bytes.fromhex("84c0"))                  # test al,al
    a.jz8(label="name_done")
    a.raw(bytes.fromhex("4181fb60000000"))        # cmp r11d,96
    a.jb8(label="name_copy")
    a.label("name_done")

    # ring capture: entry = RING + (attempts & 31) * 48  (diagnostics only;
    # name truncated to 47 chars + NUL, no register state carried forward)
    a.rip32(b"\x8b\x05", stub_base + 8)            # mov eax,[attempts]
    a.raw(bytes.fromhex("83e01f"))                 # and eax,31
    a.raw(bytes.fromhex("89c2"))                   # mov edx,eax
    a.raw(bytes.fromhex("c1e205"))                 # shl edx,5   (x32)
    a.raw(bytes.fromhex("c1e004"))                 # shl eax,4   (x16)
    a.raw(bytes.fromhex("01c2"))                   # add edx,eax (x48)
    a.abs64(b"\x48\xb8", stub_base + SLOT_RING)    # movabs rax, RING
    a.raw(bytes.fromhex("4801d0"))                 # add rax,rdx
    a.raw(bytes.fromhex("4989c2"))                 # mov r10,rax
    a.raw(b"\x48\x8b\x94\x24" + struct.pack("<I", OFF_NAME))   # mov rdx,[name]
    a.raw(bytes.fromhex("4531db"))                 # xor r11d,r11d
    a.label("ring_copy")
    a.raw(bytes.fromhex("420fb6041a"))             # movzx eax, byte [rdx+r11]
    a.raw(bytes.fromhex("4388041a"))               # mov [r10+r11], al
    a.raw(bytes.fromhex("41ffc3"))                 # inc r11d
    a.raw(bytes.fromhex("84c0"))                   # test al,al
    a.jz8(label="ring_done")
    a.raw(bytes.fromhex("4181fb2f000000"))         # cmp r11d,47
    a.jb8(label="ring_copy")
    a.raw(bytes.fromhex("30c0"))                   # xor al,al
    a.raw(bytes.fromhex("4388041a"))               # mov [r10+r11], al (NUL)
    a.label("ring_done")

    # mode 2 = dry: fall through to the retail path (args restored below)
    a.rip32(b"\x80\x3d", stub_base + mode_off, trailer=b"\x02")
    a.jz32(label="miss_restore")

    # ---- minimal side-effect-free loose open -----------------------------
    # execution markers at stub+0x870 (AA=concat entered, BB=concat done,
    # CC=open returned) - readable from status
    a.rip32(b"\xc6\x05", stub_base + 0x870, trailer=b"\xaa")
    # path = basepath (static) + name (frame); NO search machinery.
    a.abs64(b"\x49\xba", stub_base + SLOT_BASEPATH)   # movabs r10, basepath
    a.abs64(b"\x49\xb9", stub_base + SLOT_PATHBUF + 0x200)  # movabs r9, buffer end cap
    a.abs64(b"\x49\xbb", stub_base + SLOT_PATHBUF)    # movabs r11, dest (was missing!)
    a.raw(bytes.fromhex("31c0"))                      # xor eax,eax
    a.label("concat_base")
    a.raw(bytes.fromhex("410fb612"))                  # movzx edx, byte [r10]
    a.raw(bytes.fromhex("418813"))                    # mov [r11], dl  (memory: [r11])
    a.raw(bytes.fromhex("49ffc2"))                    # inc r10
    a.raw(bytes.fromhex("49ffc3"))                    # inc r11
    a.raw(bytes.fromhex("84d2"))                      # test dl,dl
    a.jz8(label="concat_name")
    a.raw(bytes.fromhex("4c39cb"))                    # cmp r11,r9 (cap)
    a.jb8(label="concat_base")
    a.label("concat_name")
    a.raw(bytes.fromhex("49ffcb"))                    # dec r11 (overwrite NUL)
    a.raw(bytes.fromhex("488b9424") + struct.pack("<I", OFF_NAME))  # mov rdx,[name]
    # probe: first byte of the saved name, at copy2 entry
    a.raw(bytes.fromhex("0fb602"))                    # movzx eax, byte [rdx]
    a.rip32(b"\x88\x05", stub_base + 0x873)           # mov [rip+0x873], al
    a.label("concat_name2")
    a.raw(bytes.fromhex("0fb602"))                    # movzx eax, byte [rdx]
    a.raw(bytes.fromhex("418803"))                    # mov [r11], al
    a.raw(bytes.fromhex("48ffc2"))                    # inc rdx
    a.raw(bytes.fromhex("49ffc3"))                    # inc r11
    a.raw(bytes.fromhex("84c0"))                      # test al,al
    a.jz8(label="concat_done")
    a.raw(bytes.fromhex("4c39cb"))                    # cmp r11,r9 (cap)
    a.jb8(label="concat_name2")
    a.label("concat_done")
    a.rip32(b"\xc6\x05", stub_base + 0x871, trailer=b"\xbb")

    # obj = operator_new(0x78); FUN_140d7b740(obj, name, path, 0, 0)
    a.raw(bytes.fromhex("b978000000"))                # mov ecx,0x78
    a.call32(target=M(VA_OPERATOR_NEW))
    a.raw(bytes.fromhex("4989c3"))                    # mov r11,rax   (obj)
    a.raw(bytes.fromhex("4c89d9"))                    # mov rcx,r11
    a.raw(bytes.fromhex("488b9424") + struct.pack("<I", OFF_NAME))  # mov rdx,[name]
    a.abs64(b"\x49\xb8", stub_base + SLOT_PATHBUF)    # movabs r8, path
    a.raw(bytes.fromhex("4531c9"))                    # xor r9d,r9d   (mode 0 = read)
    a.raw(bytes.fromhex("48c744242000000000"))        # mov qword [rsp+0x20],0
    a.call32(target=M(VA_FILE_OPEN))
    a.raw(bytes.fromhex("4989c3"))                    # mov r11,rax   (obj)
    a.rip32(b"\xc6\x05", stub_base + 0x872, trailer=b"\xcc")

    # if ([obj+0x70] == -1) -> open failed: destroy, miss
    a.raw(bytes.fromhex("498b4370"))                  # mov rax,[r11+0x70]
    a.raw(bytes.fromhex("4883f8ff"))                  # cmp rax,-1
    a.jnz8(label="open_ok")
    a.label("destroy_obj")
    a.raw(bytes.fromhex("ba01000000"))                # mov edx,1
    a.raw(bytes.fromhex("4c89d9"))                    # mov rcx,r11
    a.raw(bytes.fromhex("498b03"))                    # mov rax,[r11]  (vtable)
    a.raw(b"\xff\x10")                                # call [rax]  (dtor; frees)
    a.jmp32(label="miss_restore")
    a.label("open_ok")
    a.rip32(b"\x80\x3d", stub_base + mode_off, trailer=b"\x03")
    a.jz32(label="destroy_obj")               # mode 3: discard the result
    # record the success name (diagnostics; obj stashed in the fix slot,
    # which the success path never restores)
    a.raw(b"\x4c\x89\x9c\x24" + struct.pack("<I", OFF_FIX))     # mov [fix],r11
    a.raw(b"\x48\x8b\x94\x24" + struct.pack("<I", OFF_NAME))   # mov rdx,[name]
    a.abs64(b"\x49\xba", stub_base + SLOT_OKNAME)  # movabs r10, okname
    a.raw(bytes.fromhex("4531db"))                 # xor r11d,r11d
    a.label("okname_copy")
    a.raw(bytes.fromhex("420fb6041a"))             # movzx eax, byte [rdx+r11]
    a.raw(bytes.fromhex("4388041a"))               # mov [r10+r11], al
    a.raw(bytes.fromhex("41ffc3"))                 # inc r11d
    a.raw(bytes.fromhex("84c0"))                   # test al,al
    a.jz8(label="okname_done")
    a.raw(bytes.fromhex("4181fb60000000"))         # cmp r11d,96
    a.jb8(label="okname_copy")
    a.label("okname_done")
    a.raw(b"\x4c\x8b\x9c\x24" + struct.pack("<I", OFF_FIX))     # mov r11,[fix]
    a.raw(bytes.fromhex("4c89d8"))            # mov rax,r11  (file)
    a.rip32(b"\xf0\x48\xff\x05", stub_base + 0x10)  # lock inc qword [ok]
    a.raw(b"\x48\x81\xc4" + struct.pack("<I", FRAME_SUB))  # add rsp,FRAME_SUB
    a.raw(b"\xc3")                            # ret  -> wrapper, rax = file

    # --- miss: restore OpenFileRead's args, tail-jump to it ---------------
    a.label("miss_restore")
    a.raw(bytes.fromhex("488b8c24") + struct.pack("<I", OFF_FS))     # mov rcx,[fs]
    a.raw(bytes.fromhex("488b9424") + struct.pack("<I", OFF_NAME))   # mov rdx,[name]
    a.raw(bytes.fromhex("4c8b8424") + struct.pack("<I", OFF_FIX))    # mov r8,[fixCase]
    a.raw(bytes.fromhex("4c8b8c24") + struct.pack("<I", OFF_ARG4))   # mov r9,[arg4]
    a.raw(b"\x48\x81\xc4" + struct.pack("<I", FRAME_SUB))  # add rsp,FRAME_SUB
    a.abs64(b"\x49\xba", openfile_runtime)    # movabs r10, OpenFileRead
    a.raw(b"\x41\xff\xe2")                    # jmp r10   (retail flow)

    code = a.resolve(stub_base)
    assert len(code) <= 0x300, "stub too large: %d" % len(code)
    return code, mode_off, sub288_end, unwind_ops


_RTL_ADD_FN = None


def _rtl_add_fn_addr():
    """Address of RtlAddFunctionTable in our process; system DLLs share the
    same per-boot base in every process, so it is valid in the game too."""
    global _RTL_ADD_FN
    if _RTL_ADD_FN is None:
        _RTL_ADD_FN = ctypes.cast(k32.RtlAddFunctionTable,
                                  ctypes.c_void_p).value
    return _RTL_ADD_FN


def build_unwind(code_len, prolog_end, unwind_ops):
    """UNWIND_INFO + RUNTIME_FUNCTION for the stub, RVAs relative to the
    stub base.  unwind_ops: (op_end_offset, op, info, extra) in execution
    order; the codes must be emitted in reverse order."""
    hdr = bytearray()
    hdr += bytes([0x01])                      # version 1, no flags
    hdr += bytes([prolog_end & 0xFF])         # size of prologue
    slots = sum(2 if op == 1 else 1 for _e, op, _i, _x in unwind_ops)
    hdr += bytes([slots])
    hdr += bytes([0x00])                      # frame register/offset: none
    codes = bytearray()
    for op_end, op, info, extra in reversed(unwind_ops):
        codes += bytes([op_end & 0xFF, (op << 4) | info])
        if op == 1:                            # ALLOC_LARGE: size/8 word
            codes += struct.pack("<H", extra)
    while len(hdr) + len(codes) < 4 * ((len(hdr) + len(codes) + 3) // 4):
        codes += b"\x00\x00"                  # pad to 4-byte boundary
    assert len(hdr) + len(codes) <= RT_OFF - UNWIND_OFF
    assert code_len < UNWIND_OFF
    info = bytes(hdr + codes)
    rt = struct.pack("<III", 0, code_len, UNWIND_OFF)
    return info, rt


# Remote unwind registration: RtlAddFunctionTable is process-local, so it
# must run INSIDE the game.  We write a call thunk + arg blob into the
# stub's scratch area and CreateRemoteThread into the thunk.  The function
# address comes from our own kernel32 (a forwarder to ntdll) - system DLLs
# share the same per-boot base in every process, so it is valid there.
# (The thunk must balance the stack: sub 0x28 / call / add 0x28 / ret.)
THUNK_OFF = 0x460
BLOB_OFF = 0x4A0

k32.CreateRemoteThread.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t,
                                   ctypes.c_void_p, ctypes.c_void_p, wt.DWORD,
                                   ctypes.POINTER(wt.DWORD)]
k32.CreateRemoteThread.restype = wt.HANDLE
k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
k32.WaitForSingleObject.restype = wt.DWORD


def remote_rtl_add_function_table(t, stub_addr):
    """Register the stub's unwind data inside the game process."""
    fn = ctypes.cast(k32.RtlAddFunctionTable, ctypes.c_void_p).value
    if not fn:
        raise OSError("cannot resolve RtlAddFunctionTable")
    thunk = (
        b"\x48\x8b\x01"                 # mov rax,[rcx]        (table)
        b"\x48\x8b\x51\x08"             # mov rdx,[rcx+8]      (count)
        b"\x4c\x8b\x41\x10"             # mov r8,[rcx+0x10]    (base)
        b"\x48\x89\xc1"                 # mov rcx,rax          (arg1 = table)
        b"\x48\xb8"                     # movabs rax, fn
        b"\x48\x83\xec\x28"             # sub rsp,0x28
        b"\xff\xd0"                     # call rax
        b"\x48\x83\xc4\x28"             # add rsp,0x28  (restore!)
        b"\xc3"                         # ret
    )
    thunk = thunk[:16] + struct.pack("<Q", fn) + thunk[16:]  # imm64 slot
    blob = struct.pack("<QQQ", stub_addr + RT_OFF, 1, stub_addr)
    write_abs(t, stub_addr + THUNK_OFF, thunk)
    write_abs(t, stub_addr + BLOB_OFF, blob)
    h = k32.CreateRemoteThread(t.handle, None, 0,
                               ctypes.c_void_p(stub_addr + THUNK_OFF),
                               ctypes.c_void_p(stub_addr + BLOB_OFF), 0, None)
    if not h:
        raise OSError(ctypes.get_last_error(), "CreateRemoteThread")
    try:
        k32.WaitForSingleObject(h, 5000)
    finally:
        k32.CloseHandle(h)


# --- state / target ---------------------------------------------------------
def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def target():
    pid = ell.find_pid("EvilWithin.exe")
    if not pid:
        raise SystemExit("EvilWithin.exe is not running")
    base, size, path = ell.module_base(pid, "EvilWithin.exe")
    if sha256_file(path) != EXE_SHA256:
        raise SystemExit("unexpected EvilWithin.exe build: %s" % path)
    t = ell.Target(pid, base)
    t.size = size   # SizeOfImage, for near-module stub allocation
    return t, path


def save_state(state):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    with open(STATE, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1, sort_keys=True)


def load_state():
    if not STATE.is_file():
        return {}
    with open(STATE, encoding="utf-8") as f:
        return json.load(f)


def fs_object_ptr(t):
    """The global fs pointer: [0x141E906D8] = idFileSystemLocal object."""
    return t.u64(RVA_FS_PTR)


def fs_vptr(t):
    """The fs object's vtable pointer: [object+0]."""
    return t.u64_abs(fs_object_ptr(t))


RVA_VTABLE_BASE = 0x017B48A8   # fs vtable base (VA 0x1417B48A8)


def slot_is_hook(t, state):
    """True when the fs object's vptr points at our cloned vtable."""
    if not state.get("stub_addr"):
        return False
    return fs_vptr(t) == int(state["stub_addr"]) + VT_CLONE_OFF + VT_VPTR_OFF


# --- commands ---------------------------------------------------------------
def M_expect(mod, va):
    return mod + (va - IMAGE_BASE)


def cmd_selftest(a):
    stub = 0x142000000
    mod = IMAGE_BASE                      # fake module base: preferred VAs
    orig = mod + RVA_OPENFILE_READ
    code, mode_off, prolog_end, ops = build_stub(stub, mod, orig)
    print("stub base (fake) : %#x" % stub)
    print("module base      : %#x (fake = preferred base)" % mod)
    print("mode offset      : %d" % mode_off)
    print("prolog end       : %#x" % prolog_end)
    print("stub size        : %d bytes" % len(code))
    ok = True
    entry = 0x20                                   # data area is 0x20 bytes
    # entry is now: cmp byte [rip+mode],0 / jz8 retail / jmp32 do_loose
    cmp_off = code.find(b"\x80\x3d", entry)
    if cmp_off < 0:
        print("mode CMP not found"); ok = False
    else:
        disp = struct.unpack("<i", code[cmp_off + 2:cmp_off + 6])[0]
        got = stub + cmp_off + 2 + 4 + 1 + disp
        if got != stub + mode_off:
            ok = False
            print("  mode CMP -> %#x (want %#x) BAD" % (got, stub + mode_off))
        else:
            print("  mode CMP -> mode @%#x  OK" % got)
    want_targets = {orig, M_expect(mod, VA_FS_PTR),
                    stub + RT_OFF, stub, _rtl_add_fn_addr(), stub + SLOT_NAME,
                    stub + SLOT_BASEPATH, stub + SLOT_PATHBUF,
                    stub + SLOT_OKNAME, stub + SLOT_RING}
    call_want = {M_expect(mod, VA_OPERATOR_NEW), M_expect(mod, VA_FILE_OPEN)}
    found = {"abs": [], "call": []}
    for i in range(len(code) - 10):
        if code[i:i + 2] == b"\x49\xba" or code[i:i + 2] == b"\x48\xb9" \
                or code[i:i + 2] == b"\x48\xb8" or code[i:i + 2] == b"\x49\xb8":
            found["abs"].append(struct.unpack("<Q", code[i + 2:i + 10])[0])
        if code[i] == 0xE8:
            rel = struct.unpack("<i", code[i + 1:i + 5])[0]
            found["call"].append(stub + i + 5 + rel)
    for t_ in found["abs"]:
        if t_ not in want_targets:
            ok = False
            print("  unexpected abs64 target %#x" % t_)
    for t_ in found["call"]:
        if t_ not in call_want:
            ok = False
            print("  unexpected call target %#x" % t_)
    print("  abs64 targets   : %d (all expected: %s)"
          % (len(found["abs"]), all(t_ in want_targets for t_ in found["abs"])))
    print("  call targets    : %d (all expected: %s)"
          % (len(found["call"]), all(t_ in call_want for t_ in found["call"])))
    if not found["call"]:
        ok = False
    unw, rt = build_unwind(len(code), prolog_end, ops)
    print("  unwind info     : version=%d prolog=%d slots=%d; RTF=%s"
          % (unw[0], unw[1], unw[2], rt.hex()))
    if unw[1] != prolog_end:
        ok = False
        print("  unwind info BAD")
    if not ok:
        return 1
    print("\nfull stub hex:")
    print(code.hex())
    return 0


def dump_status(t, label):
    print("  module base     : %#x (preferred %#x; ASLR rebased)"
          % (t.base, IMAGE_BASE))
    try:
        our_ntdll = ctypes.cast(k32.GetModuleHandleW("ntdll.dll"),
                                ctypes.c_void_p).value
        game_ntdll = ell.module_base(t.pid, "ntdll.dll")[0]
        match = "MATCH (fn pointer valid)" if our_ntdll == game_ntdll \
            else "DIFFER (RtlAddFunctionTable address invalid in game!)"
        print("  ntdll bases     : ours=%#x game=%#x -> %s"
              % (our_ntdll or 0, game_ntdll, match))
    except Exception as exc:
        print("  ntdll bases     : check failed (%s)" % exc)
    prod = t.u32(RVA_PRODUCTION)
    loose = t.u32(RVA_LOOSE)
    fs_gate = t.u32(RVA_FS_GATE)
    gate = t.read(RVA_GATE, 2).hex()
    vptr = t.u64(RVA_FS_PTR)
    state = load_state()
    hooked = slot_is_hook(t, state)
    mode = attempts = ok = 0
    if hooked and state.get("stub_addr"):
        head = read_abs(t, int(state["stub_addr"]), 0x20)
        mode = head[0]
        attempts, ok = struct.unpack("<QQ", head[8:0x18])
    print("%s: production=%d resource_loadLooseFiles=%d fs_direct_gate=%d"
          % (label, prod, loose, fs_gate))
    print("  gate bytes      : %s (7d74=retail, 9090=patch A)" % gate)
    print("  fs object       : %#x" % fs_object_ptr(t))
    print("  fs object vptr  : %#x" % fs_vptr(t))
    print("  hook            : %s"
          % ("STUB ACTIVE (cloned vtable)" if hooked else "retail vptr"))
    if hooked:
        print("  stub mode       : %d (%s)"
              % (mode, {0: "off (retail)", 1: "LOOSE-FIRST ACTIVE",
                        2: "dry run (counts only)",
                        3: "call-only (result discarded)"}.get(mode, "?")))
        flags = head[1]
        print("  stub flags      : %#x (%s)"
              % (flags, "no-selfreg" if flags & 1 else "selfreg on"))
        print("  stub counters   : attempts=%d direct-open successes=%d"
              % (attempts, ok))
        try:
            marks = read_abs(t, int(state["stub_addr"]) + 0x870, 4)
            print("  exec markers    : concat=%s concat_done=%s open_returned=%s name2byte=%s"
                  % (hex(marks[0]), hex(marks[1]), hex(marks[2]), hex(marks[3])))
        except Exception:
            pass
        try:
            nm = read_abs(t, int(state["stub_addr"]) + SLOT_NAME, 96)
            nm = nm.split(b"\x00")[0].decode("utf-8", "replace")
            print("  last requested  : %s" % (nm or "(none yet)"))
        except Exception:
            pass
        try:
            okn = read_abs(t, int(state["stub_addr"]) + SLOT_OKNAME, 96)
            okn = okn.split(b"\x00")[0].decode("utf-8", "replace")
            print("  last loose hit  : %s" % (okn or "(none yet)"))
        except Exception:
            pass
        try:
            ring = read_abs(t, int(state["stub_addr"]) + SLOT_RING, 32 * 48)
            names = [ring[i * 48:(i + 1) * 48].split(b"\x00")[0]
                     .decode("utf-8", "replace") for i in range(32)]
            shown = [n for n in names if n]
            if shown:
                print("  ring (last %d of %d attempts):" % (len(shown), attempts))
                for n in shown:
                    print("    %s" % n)
        except Exception:
            pass
        print("  stub address    : %#x" % int(state["stub_addr"]))
    return state


def cmd_status(a):
    t, path = target()
    try:
        print("target : %s" % path)
        dump_status(t, "current")
    finally:
        t.close()
    return 0


def cmd_check(a):
    t, path = target()
    try:
        state = load_state()
        if slot_is_hook(t, state):
            stub_addr = int(state["stub_addr"])
            stub = read_abs(t, stub_addr, 0x300)
            want, _, _, _ = build_stub(stub_addr, t.base,
                                       t.base + RVA_OPENFILE_READ)
            print("stub bytes    : %s" % ("MATCH" if stub == want else "DIFFER"))
            if stub != want:
                print("  expected  : %s" % want.hex())
                print("  in memory : %s" % stub.hex())
            # the slot must point at the ENTRY (stub+0x20), not the base
            obj = fs_object_ptr(t)
            vptr = fs_vptr(t)
            slot = t.u64_abs(vptr + 0x150)
            ok = slot == stub_addr + 0x20
            print("slot -> entry : %s (%#x, want %#x = stub+0x20)"
                  % ("OK" if ok else "WRONG", slot, stub_addr + 0x20))
        else:
            print("fs object vptr : %#x (retail state, nothing hooked)" % fs_vptr(t))
        dump_status(t, "current")
    finally:
        t.close()
    return 0


def cmd_enable(a):
    t, path = target()
    try:
        dump_status(t, "before")
        gate = t.read(RVA_GATE, 2)
        if gate not in (GATE_ORIG, GATE_NOP):
            raise SystemExit("unexpected gate bytes %s" % gate.hex())
        if a.dry_run:
            print("dry run: no writes performed")
            return 0
        state = load_state()
        # 1. read the real pointer chain, clone the true vtable, patch slot
        #    +0x150 in the clone, and repoint the OBJECT's vptr (a plain
        #    write into writable .data; no read-only pages touched)
        if not slot_is_hook(t, state):
            stub_addr = alloc_stub(t, t.base, t.size)
            obj = fs_object_ptr(t)
            vptr = fs_vptr(t)
            if vptr != t.base + RVA_VTABLE_BASE:
                raise SystemExit("unexpected fs vtable pointer %#x "
                                 "(want %#x)" % (vptr, t.base + RVA_VTABLE_BASE))
            code, _mode_off, prolog_end, ops = build_stub(
                stub_addr, t.base, t.u64_abs(vptr + 0x150))
            write_abs(t, stub_addr, code)
            unwind, rt = build_unwind(len(code), prolog_end, ops)
            write_abs(t, stub_addr + UNWIND_OFF, unwind)
            write_abs(t, stub_addr + RT_OFF, rt)
            try:
                remote_rtl_add_function_table(t, stub_addr)
                print("unwind data registered (remote RtlAddFunctionTable)")
            except OSError as exc:
                print("WARNING: remote unwind registration failed (%s); "
                      "exceptions unwinding through the hook may crash" % exc)
            # the stub's base dir: <install>\base\ (the constructor converts
            # / to \ itself; keep the trailing separator)
            base_dir = os.path.join(os.path.dirname(path), "base").replace("\\", "/") + "/"
            write_abs(t, stub_addr + SLOT_BASEPATH, base_dir.encode("ascii") + b"\x00")
            # diagnostics slots start empty
            write_abs(t, stub_addr + SLOT_OKNAME, b"\x00" * 96)
            write_abs(t, stub_addr + SLOT_RING, b"\x00" * 32 * 48)
            vt = bytearray(t.read_abs(vptr - 8, VT_CLONE_SIZE))   # incl. RTTI ptr
            vt[8 + 0x150:8 + 0x158] = struct.pack("<Q", stub_addr + 0x20)
            write_abs(t, stub_addr + VT_CLONE_OFF, bytes(vt))
            state["stub_addr"] = stub_addr
            state["vptr_orig"] = hex(vptr)
            state["gate_orig"] = GATE_ORIG.hex()
            save_state(state)
            print("stub installed at %#x (%d bytes)" % (stub_addr, len(code)))
            print("vtable cloned to %#x (RTTI ptr included); slot +0x150 -> stub"
                  % (stub_addr + VT_CLONE_OFF))
            write_abs(t, obj, struct.pack("<Q",
                                          stub_addr + VT_CLONE_OFF + VT_VPTR_OFF))
            got = fs_vptr(t)
            if got != stub_addr + VT_CLONE_OFF + VT_VPTR_OFF:
                raise SystemExit("vptr repoint verify failed: %#x" % got)
            print("fs object vptr -> cloned vtable")
        else:
            stub_addr = int(state["stub_addr"])
            print("hook already installed at %#x" % stub_addr)
        # 2. patch A (gate NOP) if needed
        if gate == GATE_ORIG:
            write_abs(t, t.base + RVA_GATE, GATE_NOP)
            print("patch A applied (gate NOP at EvilWithin.exe+%X)" % RVA_GATE)
        # 3. loose cvar
        if t.u32(RVA_LOOSE) == 0:
            t.write(RVA_LOOSE, struct.pack("<I", 1))
            print("resource_loadLooseFiles 0 -> 1")
        # 4. the internal fs gate (runtime 1 in this build; see CON-20)
        if t.u32(RVA_FS_GATE) == 0:
            if a.force_fs_gate:
                t.write(RVA_FS_GATE, struct.pack("<I", 1))
                print("WARNING: fs_direct_gate was 0; forced to 1 "
                      "(--force-fs-gate).")
            else:
                print("WARNING: fs_direct_gate (DAT_149c9fd18) reads 0; the "
                      "direct loose open will return 0. Re-check with status; "
                      "pass --force-fs-gate to write 1 if it stays 0 in game.")
        # 5. mode on (1 = loose-first, 2 = dry, 3 = call-only) + flags
        mode = 1
        if a.dry:
            mode = 2
        elif a.call_only:
            mode = 3
        write_abs(t, stub_addr, bytes([mode]))
        if a.no_selfreg:
            write_abs(t, stub_addr + 1, b"\x01")
            print("flags: no-selfreg")
        dump_status(t, "after")
        print("loose-first is active for new resource opens; load the save "
              "AFTER this. Run at the main menu, no load in progress.")
        return 0
    finally:
        t.close()


def cmd_disable(a):
    t, path = target()
    try:
        state = load_state()
        if not state.get("stub_addr"):
            raise SystemExit("no enable state recorded")
        stub_addr = int(state["stub_addr"])
        write_abs(t, stub_addr, b"\x00")
        print("stub mode -> 0 (hook stays; pass-through = retail)")
        dump_status(t, "after")
        return 0
    finally:
        t.close()


def cmd_restore(a):
    t, path = target()
    try:
        state = load_state()
        if a.dry_run:
            print("would restore gate=%s vptr=%s (stub %s)"
                  % (state.get("gate_orig", GATE_ORIG.hex()),
                     state.get("vptr_orig", "?"),
                     "freed" if a.free else "kept"))
            return 0
        gate = bytes.fromhex(state.get("gate_orig", GATE_ORIG.hex()))
        write_abs(t, t.base + RVA_GATE, gate)
        vptr_orig = int(state.get("vptr_orig", "0"), 16)
        if state.get("stub_addr"):
            stub_addr = int(state["stub_addr"])
            write_abs(t, stub_addr, b"\x00")       # mode off first
            if not vptr_orig:
                vptr_orig = fs_vptr(t)
            write_abs(t, fs_object_ptr(t), struct.pack("<Q", vptr_orig))
            got = fs_vptr(t)
            if got != vptr_orig:
                raise SystemExit("vptr restore verify failed: %#x" % got)
            if a.free:
                free_stub(t, stub_addr)
                print("stub memory freed")
            state.pop("stub_addr", None)
            state.pop("vptr_orig", None)
            save_state(state)
        print_state_line(t, "restored")
        return 0
    finally:
        t.close()


def print_state_line(t, label):
    print("%s: gate=%s production=%d loose=%d fs_gate=%d"
          % (label, t.read(RVA_GATE, 2).hex(), t.u32(RVA_PRODUCTION),
             t.u32(RVA_LOOSE), t.u32(RVA_FS_GATE)))


RVA_SEARCH_ARRAY = 0x0008        # fs+0x08: search-path array
RVA_SEARCH_COUNT = 0x0010        # fs+0x10: search-path count
RVA_DIRNODE_HEAD = 0x2638        # fs+0x2638: open dir-node list head


def cmd_paths(a):
    """Dump the fs search paths and the open directory-node cache."""
    t, path = target()
    try:
        obj = fs_object_ptr(t)
        print("fs object: %#x" % obj)
        arr = t.u64_abs(obj + RVA_SEARCH_ARRAY)
        count = t.u32_abs(obj + RVA_SEARCH_COUNT)
        print("search paths: array=%#x count=%d" % (arr, count))
        for i in range(min(count, 32)):
            entry = t.u64_abs(arr + 8 + i * 0x28)
            if not entry:
                print("  [%d] (null)" % i)
                continue
            try:
                ptr = t.u64_abs(entry + 8)      # OpenFileRead passes entry+8
                print("  [%d] entry=%#x -> %#x" % (i, entry, ptr))
                for label, p in (("as idStr", entry), ("at entry+8 ptr", ptr)):
                    try:
                        raw = t.read_abs(p, 0x30)
                        ln = struct.unpack_from("<i", raw, 0)[0]
                        data = struct.unpack_from("<Q", raw, 8)[0]
                        s = ""
                        if 0 <= ln < 0x200:
                            s = t.read_abs(data, min(ln, 200)).decode("utf-8", "replace")
                        rawstr = raw.split(b"\x00")[0]
                        print("      %s: len=%d str=%r raw=%r"
                              % (label, ln, s, rawstr[:48]))
                    except Exception as e:
                        print("      %s: read failed: %s" % (label, e))
            except Exception as e:
                print("  [%d] read failed: %s" % (i, e))
        head = t.u64_abs(obj + RVA_DIRNODE_HEAD)
        print("dir-node cache: head=%#x" % head)
        n = head
        i = 0
        while n and i < 40:
            try:
                ln = t.u32_abs(n + 0x28)
                sptr = t.u64_abs(n + 0x30)
                s = ""
                if 0 <= ln < 0x400 and sptr:
                    s = t.read_abs(sptr, min(ln, 300)).decode("utf-8", "replace")
                print("  node %#x len=%d %r" % (n, ln, s))
                n = t.u64_abs(n + 0x468)
                i += 1
            except Exception as e:
                print("  node walk stopped: %s" % e)
                break
    finally:
        t.close()
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command",
                    choices=["status", "check", "enable", "disable",
                             "restore", "selftest", "paths"])
    ap.add_argument("--dry", action="store_true",
                    help="enable: count loose attempts but skip the direct "
                         "open (mode 2, bisection)")
    ap.add_argument("--call-only", action="store_true",
                    help="enable: run the direct open but discard its "
                         "result (mode 3, bisection)")
    ap.add_argument("--no-selfreg", action="store_true",
                    help="enable: skip the stub's self-registration of "
                         "unwind data (bisection)")
    ap.add_argument("--force-fs-gate", action="store_true",
                    help="write 1 into DAT_149c9fd18 if it reads 0 "
                         "(the direct loose open is dead while it is 0)")
    ap.add_argument("--free", action="store_true",
                    help="restore: also free the allocated stub memory")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    if a.command == "selftest":
        return cmd_selftest(a)
    if a.command == "paths":
        return cmd_paths(a)
    if a.command == "status":
        return cmd_status(a)
    if a.command == "check":
        return cmd_check(a)
    if a.command == "enable":
        return cmd_enable(a)
    if a.command == "disable":
        return cmd_disable(a)
    return cmd_restore(a)


if __name__ == "__main__":
    sys.exit(main())
