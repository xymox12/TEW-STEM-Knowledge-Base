#!/usr/bin/env python3
"""Read-only live snapshot of the Evil Within resource loader while it hangs.

Run this while the game is stuck on the loading screen, from a normal prompt:

    cd tew_texture_import
    .venv\\Scripts\\python scripts\\diag_batch.py
    .venv\\Scripts\\python scripts\\diag_batch.py --json > dump\\texture_import\\batch_diag.json

The script only opens the process with PROCESS_VM_READ and reads memory.  It
never writes to the process, the install or the save.  It prints:

  * the stuck background batch: completed / decompressed / current index and
    the batch file name at that index;
  * the current resource and its file list;
  * every resource that is still in state 2 (pending) in the resource type
    lists, with its type and state;
  * what idBackgroundLoader::GetFile has been sleeping on: the foreground
    sleep counter, the batch indices and the next file names.

All addresses are RVAs from EvilWithin.exe and are checked against the retail
build hash first.  The field names follow the decompiled functions in
docs/vt_wait_analysis.md.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import io
import json
import os
import struct
import sys
from ctypes import wintypes as wt

EXPECTED_EXE_SHA256 = (
    "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db")
EXE_NAME = "EvilWithin.exe"

# RVAs (absolute address - 0x140000000)
RVA_LOADER = 0x01D42110          # DAT_141d42110, the idBackgroundLoader object
RVA_TYPE_LIST = 0x028CC880       # DAT_1428cc880, idResourceList type head
RVA_PENDING = 0x028CCF50         # DAT_1428ccf50, pending resource list
RVA_IMAGE_TYPE = 0x0294CC60      # DAT_14294cc60, idTypedResourceList<idImage>
RVA_SENTINEL = 0x01D3DFA8        # DAT_141d3dfa8, resource list nil pointer
RVA_BG_LOG = 0x028CD688          # per-file BGL logging flag
RVA_BG_LOG2 = 0x028CD728         # Begin/End logging flag

# idBackgroundLoader fields (longlong* param_1 in FUN_14008a7a0)
L_PACKAGE = 0x00
L_FILE_LIST = 0x08
L_TABLE = 0x10
L_COUNT = 0x18
L_DECOMPRESSED = 0x2C
L_NEXT_INDEX = 0x30
L_RESOURCE_START = 0x34
L_RESOURCE_DESC = 0x38
L_RESOURCE = 0x40
L_ABORT = 0x48
L_SAVED_CB = 0x50
L_FG_SLEEP = 0x58
L_READ = 0x60
L_READ_SLEEP = 0x64
L_DECOMPRESS = 0x6C
L_DECOMP_SLEEP = 0x70
L_THREAD = 0xE8

# idResourceList / idResource fields
T_NAME = 0x10
T_NEXT = 0x18
T_BUCKETS = 0x68
R_NAME = 0x08
R_STATE = 0x18
R_NEXT = 0x30
R_FLAGS = 0x44

# idBackgroundLoaderThread field
TH_BUSY = 0xC0

TH32CS_SNAPPROCESS = 0x00000002
TH32CS_SNAPMODULE = 0x00000008
TH32CS_SNAPMODULE32 = 0x00000010
PROCESS_QUERY_INFORMATION = 0x0400
PROCESS_VM_READ = 0x0010
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

k32 = ctypes.WinDLL("kernel32", use_last_error=True)


class PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD), ("cntUsage", wt.DWORD),
        ("th32ProcessID", wt.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wt.DWORD), ("cntThreads", wt.DWORD),
        ("th32ParentProcessID", wt.DWORD), ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wt.DWORD), ("szExeFile", wt.WCHAR * 260),
    ]


class MODULEENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wt.DWORD), ("th32ModuleID", wt.DWORD),
        ("th32ProcessID", wt.DWORD), ("GlblcntUsage", wt.DWORD),
        ("ProccntUsage", wt.DWORD), ("modBaseAddr", ctypes.c_void_p),
        ("modBaseSize", wt.DWORD), ("hModule", wt.HMODULE),
        ("szModule", wt.WCHAR * 256), ("szExePath", wt.WCHAR * 260),
    ]


k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32FirstW.restype = wt.BOOL
k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
k32.Process32NextW.restype = wt.BOOL
k32.Module32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
k32.Module32FirstW.restype = wt.BOOL
k32.Module32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(MODULEENTRY32W)]
k32.Module32NextW.restype = wt.BOOL
k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k32.OpenProcess.restype = wt.HANDLE
k32.CloseHandle.argtypes = [wt.HANDLE]
k32.CloseHandle.restype = wt.BOOL
k32.ReadProcessMemory.argtypes = [
    wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_size_t),
]
k32.ReadProcessMemory.restype = wt.BOOL


def close(handle):
    if handle and handle != INVALID_HANDLE_VALUE:
        k32.CloseHandle(handle)


def find_pid(exe_name):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == INVALID_HANDLE_VALUE:
        raise OSError(ctypes.get_last_error(), "CreateToolhelp32Snapshot")
    pids = []
    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == exe_name.lower():
                pids.append(int(entry.th32ProcessID))
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
    finally:
        close(snap)
    return pids


def module_base(pid, exe_name):
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid)
    if snap == INVALID_HANDLE_VALUE:
        raise OSError(ctypes.get_last_error(), "module snapshot")
    try:
        entry = MODULEENTRY32W()
        entry.dwSize = ctypes.sizeof(entry)
        ok = k32.Module32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szModule.lower() == exe_name.lower():
                return int(entry.modBaseAddr or 0), int(entry.modBaseSize), entry.szExePath
            ok = k32.Module32NextW(snap, ctypes.byref(entry))
    finally:
        close(snap)
    raise RuntimeError("%s module not found in pid %d" % (exe_name, pid))


class Mem:
    """Read-only process reader with safe, non-raising helpers."""

    def __init__(self, pid, base):
        self.pid = pid
        self.base = base
        self.handle = k32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ,
                                      False, pid)
        if not self.handle:
            raise OSError(ctypes.get_last_error(),
                          "OpenProcess(PROCESS_VM_READ) failed; try an elevated prompt")

    def close(self):
        close(self.handle)

    def read(self, addr, size):
        if not addr or size <= 0:
            return None
        buf = ctypes.create_string_buffer(size)
        got = ctypes.c_size_t(0)
        if not k32.ReadProcessMemory(self.handle, ctypes.c_void_p(addr),
                                     ctypes.byref(buf), size, ctypes.byref(got)):
            return None
        if got.value != size:
            return None
        return buf.raw

    def u8(self, addr):
        b = self.read(addr, 1)
        return b[0] if b else None

    def u16(self, addr):
        b = self.read(addr, 2)
        return struct.unpack("<H", b)[0] if b else None

    def u32(self, addr):
        b = self.read(addr, 4)
        return struct.unpack("<I", b)[0] if b else None

    def u64(self, addr):
        b = self.read(addr, 8)
        return struct.unpack("<Q", b)[0] if b else None

    def cstr(self, addr, limit=260):
        if not addr:
            return None
        b = self.read(addr, limit)
        if not b:
            return None
        end = b.find(b"\0")
        if end >= 0:
            b = b[:end]
        return b.decode("latin-1", "replace")

    def rva(self, rva):
        return self.base + rva


def plausible(value):
    return value is not None and 0x10000 < value < 0x7FFFFFFFFFFF


def pkg_file(mem, loader, fidx):
    """Return (name, offset, uncomp) for a package file index."""
    if fidx is None or fidx > 0x100000:
        return None
    pkg = mem.u64(loader + L_PACKAGE)
    if not plausible(pkg):
        return None
    info = mem.u64(pkg + 8)
    if not plausible(info):
        return None
    rec = info + fidx * 0x18
    name = mem.cstr(mem.u64(rec))
    off = mem.u32(rec + 8)
    uncomp = mem.u32(rec + 0x10)
    return {"file_index": fidx, "name": name, "offset": off, "uncomp": uncomp}


def file_at(mem, loader, index):
    """Return the batch entry at a batch index."""
    pkg = mem.u64(loader + L_PACKAGE)
    lst = mem.u64(loader + L_FILE_LIST)
    if not (plausible(pkg) and plausible(lst)):
        return None
    arr = mem.u64(lst)
    total = mem.u32(lst + 8)
    if arr is None or total is None or not (0 <= index < total):
        return None
    fidx = mem.u32(arr + index * 4)
    if fidx is None:
        return None
    info = pkg_file(mem, loader, fidx)
    if info is None:
        return None
    info["index"] = index
    return info


def walk_type(mem, type_addr, sentinel, max_resources=20000):
    """Yield resources from one idResourceList type object."""
    buckets = type_addr + T_BUCKETS
    seen = set()
    count = 0
    for b in range(256):
        res = mem.u64(buckets + b * 8)
        guard = 0
        while plausible(res) and res != sentinel and res not in seen and guard < 4096:
            seen.add(res)
            guard += 1
            name = mem.cstr(mem.u64(res + R_NAME))
            state = mem.u32(res + R_STATE)
            flags = mem.u8(res + R_FLAGS)
            yield {"addr": res, "name": name, "state": state, "flags": flags}
            count += 1
            if count >= max_resources:
                return
            res = mem.u64(res + R_NEXT)


def scan_types(mem):
    head = mem.u64(mem.rva(RVA_TYPE_LIST))
    sentinel = mem.u64(mem.rva(RVA_SENTINEL))
    types = []
    seen = set()
    while plausible(head) and head not in seen:
        seen.add(head)
        name = mem.cstr(mem.u64(head + T_NAME))
        resources = list(walk_type(mem, head, sentinel))
        types.append({"name": name, "addr": head, "resources": resources})
        head = mem.u64(head + T_NEXT)
        if len(types) > 256:
            break
    return types


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pid", type=int, default=None)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    sink = io.StringIO() if a.json else None
    real_stdout = sys.stdout
    if sink:
        sys.stdout = sink

    pids = [a.pid] if a.pid else find_pid(EXE_NAME)
    if not pids:
        if sink:
            sys.stdout = real_stdout
            print(json.dumps({"error": "%s is not running" % EXE_NAME}))
        else:
            print("%s is not running" % EXE_NAME)
        return 2
    pid = pids[0]
    base, size, path = module_base(pid, EXE_NAME)
    print("pid       : %d" % pid)
    print("module    : %s" % path)
    print("base      : 0x%x  size 0x%x" % (base, size))
    try:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                h.update(b)
        digest = h.hexdigest()
    except OSError as exc:
        print("exe hash  : unreadable (%s)" % exc)
        digest = None
    print("exe sha256: %s" % (digest or "unknown"))
    if digest and digest != EXPECTED_EXE_SHA256:
        if sink:
            sys.stdout = real_stdout
            print(json.dumps({"error": "unexpected EvilWithin.exe build",
                              "sha256": digest}))
        else:
            print("refusing: this is not the expected EvilWithin.exe build")
        return 2

    mem = Mem(pid, base)
    report = None
    try:
        loader = base + RVA_LOADER
        package = mem.u64(loader + L_PACKAGE)
        lst = mem.u64(loader + L_FILE_LIST)
        count = mem.u32(loader + L_COUNT)
        total = mem.u32(lst + 8) if plausible(lst) else None
        next_index = mem.u32(loader + L_NEXT_INDEX)
        decomp = mem.u32(loader + L_DECOMPRESSED)
        start = mem.u32(loader + L_RESOURCE_START)
        desc = mem.u64(loader + L_RESOURCE_DESC)
        current = mem.u64(loader + L_RESOURCE)
        fg_sleep = mem.u32(loader + L_FG_SLEEP)
        abort = mem.u8(loader + L_ABORT)
        thread = mem.u64(loader + L_THREAD)
        busy = mem.u8(thread + TH_BUSY) if plausible(thread) else None
        bg_log = mem.u8(mem.rva(RVA_BG_LOG))
        bg_log2 = mem.u8(mem.rva(RVA_BG_LOG2))

        active = plausible(package) and plausible(lst)
        report = {
            "pid": pid, "base": base, "exe_sha256": digest,
            "loader": loader, "active": active,
            "package": package, "file_list": lst,
            "batch_count": count, "batch_total": total,
            "next_index": next_index, "decompressed": decomp,
            "resource_start": start, "foreground_sleep_ms": fg_sleep,
            "abort": abort, "thread": thread, "thread_busy": busy,
            "bgl_log": bg_log, "begin_end_log": bg_log2,
        }

        print("\nbackground batch")
        print("  active          : %s" % active)
        print("  package         : 0x%x" % (package or 0))
        print("  file list       : 0x%x" % (lst or 0))
        print("  batch count     : %s" % count)
        print("  file list count : %s" % total)
        print("  next index      : %s" % next_index)
        print("  decompressed    : %s" % decomp)
        print("  resource start  : %s" % start)
        print("  foreground sleep: %s ms" % fg_sleep)
        print("  abort           : %s" % abort)
        print("  thread          : 0x%x busy=%s" % (thread or 0, busy))
        print("  BGL logging     : %s / Begin-End %s" % (bg_log, bg_log2))

        if active and next_index is not None:
            report["next_files"] = []
            for n in range(next_index, min(next_index + 8,
                                           total if total is not None else next_index)):
                info = file_at(mem, loader, n)
                if info:
                    report["next_files"].append(info)
            if report["next_files"]:
                print("\n  next batch files:")
                for info in report["next_files"]:
                    print("    #%-6d pkgidx %-6d %s"
                          % (info["index"], info["file_index"], info["name"]))
            else:
                print("\n  next batch files: unreadable")

        if plausible(desc):
            rname = mem.cstr(mem.u64(desc))
            rtype = mem.cstr(mem.u64(desc + 8))
            flist = mem.u64(desc + 0x10)
            fcount = mem.u16(desc + 0x18)
            report["current_resource"] = {
                "addr": desc, "name": rname, "type": rtype,
                "file_count": fcount,
            }
            print("\ncurrent resource")
            print("  name            : %s" % (rname or "?"))
            print("  type            : %s" % (rtype or "?"))
            if report["current_resource"].get("state") is not None:
                print("  state           : %s (6=loaded, 7=failed)"
                      % report["current_resource"]["state"])
            print("  file count      : %s" % fcount)
            if plausible(flist) and fcount:
                files = []
                for i in range(min(fcount, 32)):
                    fidx = mem.u16(flist + i * 2)
                    if fidx is None:
                        break
                    files.append(fidx)
                report["current_resource"]["file_indices"] = files
                print("  file indices    : %s%s"
                      % (files, " ..." if fcount > len(files) else ""))
                named = []
                for fidx in files[:32]:
                    info = pkg_file(mem, loader, fidx)
                    if info:
                        named.append(info["name"])
                if named:
                    print("  files           :")
                    for n in named:
                        print("    %s" % n)
        else:
            print("\ncurrent resource: none (loader not in a resource load)")

        types = scan_types(mem)
        pending = []
        failed = []
        summary = []
        for t in types:
            states = {}
            for r in t["resources"]:
                states[r["state"]] = states.get(r["state"], 0) + 1
                if r["state"] not in (6, 7):
                    pending.append({
                        "type": t["name"], "name": r["name"],
                        "state": r["state"], "flags": r["flags"],
                        "addr": r["addr"],
                    })
                elif r["state"] == 7:
                    failed.append({
                        "type": t["name"], "name": r["name"],
                        "state": r["state"], "flags": r["flags"],
                        "addr": r["addr"],
                    })
            summary.append({"type": t["name"], "total": len(t["resources"]),
                            "states": states})
        report["type_summary"] = summary
        report["pending"] = pending
        report["failed"] = failed

        cr = report.get("current_resource")
        if cr:
            for t in types:
                if t["name"] != cr.get("type"):
                    continue
                for r in t["resources"]:
                    if r["name"] == cr.get("name"):
                        cr["state"] = r["state"]
                        cr["flags"] = r["flags"]
                        cr["resource_addr"] = r["addr"]
                        break

        print("\nresource types")
        for s in summary:
            if s["total"] == 0:
                continue
            print("  %-28s total %-5d states %s"
                  % (s["type"], s["total"], s["states"]))
        print("\nnon-retired resources (state 6=loaded, 7=failed;"
              " anything else is still in flight)")
        if not pending:
            print("  none")
        for r in pending[:80]:
            print("  type %-20s state %-3s flags 0x%02x  %s"
                  % (r["type"], r["state"], r["flags"] or 0, r["name"]))
        if len(pending) > 80:
            print("  ... %d more" % (len(pending) - 80))

        print("\nfailed resources (state 7)")
        if not failed:
            print("  none")
        for r in failed[:80]:
            print("  type %-20s flags 0x%02x  %s"
                  % (r["type"], r["flags"] or 0, r["name"]))
        if len(failed) > 80:
            print("  ... %d more" % (len(failed) - 80))

        print("\nGetFile sleep")
        if fg_sleep:
            print("  foreground sleep counter is %d ms; GetFile has slept" % fg_sleep)
        else:
            print("  foreground sleep counter is 0")
        if next_index is not None and decomp is not None:
            if next_index >= decomp:
                print("  next index %d >= decompressed %d: waiting for the"
                      " decompressor to reach the current file" % (next_index, decomp))
            else:
                print("  next index %d < decompressed %d: the decompressor is"
                      " ahead; the wait is not in the decompressor" % (next_index, decomp))
        if report.get("next_files"):
            print("  file at the next index: %s" % report["next_files"][0]["name"])
        else:
            print("  no readable batch file at the next index")

    finally:
        mem.close()
        if sink:
            sys.stdout = real_stdout
    if a.json and report is not None:
        print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
