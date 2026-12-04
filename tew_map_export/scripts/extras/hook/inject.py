import ctypes, ctypes.wintypes as wt, sys, os, time

PID = int(sys.argv[1]) if len(sys.argv) > 1 else None
DLL = os.path.abspath(os.path.join(os.path.dirname(__file__), "tew_capture.dll"))

if PID is None:
    print("usage: inject.py <pid>")
    sys.exit(1)

k = ctypes.WinDLL("kernel32", use_last_error=True)
k.OpenProcess.restype = wt.HANDLE
k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k.VirtualAllocEx.restype = ctypes.c_void_p
k.VirtualAllocEx.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, wt.DWORD, wt.DWORD]
k.WriteProcessMemory.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_size_t)]
k.GetModuleHandleW.restype = wt.HMODULE
k.GetProcAddress.restype = ctypes.c_void_p
k.GetProcAddress.argtypes = [wt.HMODULE, wt.LPCSTR]
k.CreateRemoteThread.restype = wt.HANDLE
k.CreateRemoteThread.argtypes = [wt.HANDLE, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD)]
k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]

PROCESS_ALL_ACCESS = 0x1F0FFF
MEM_COMMIT = 0x1000
MEM_RESERVE = 0x2000
PAGE_READWRITE = 0x04

h = k.OpenProcess(PROCESS_ALL_ACCESS, False, PID)
if not h:
    print("OpenProcess failed", ctypes.get_last_error())
    sys.exit(1)

path = DLL
buf = (path + "\0").encode("utf-16le")
addr = k.VirtualAllocEx(h, None, len(buf), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)
if not addr:
    print("VirtualAllocEx failed", ctypes.get_last_error())
    sys.exit(1)
wrote = ctypes.c_size_t(0)
if not k.WriteProcessMemory(h, addr, buf, len(buf), ctypes.byref(wrote)):
    print("WriteProcessMemory failed", ctypes.get_last_error())
    sys.exit(1)

kernel32 = k.GetModuleHandleW("kernel32.dll")
loadlib = k.GetProcAddress(kernel32, b"LoadLibraryW")
print("LoadLibraryW", hex(loadlib), "addr", hex(addr))
tid = wt.DWORD(0)
th = k.CreateRemoteThread(h, None, 0, loadlib, ctypes.c_void_p(addr), 0, ctypes.byref(tid))
if not th:
    print("CreateRemoteThread failed", ctypes.get_last_error())
    sys.exit(1)
k.WaitForSingleObject(th, 10000)
print("injected (thread", tid.value, ")")
