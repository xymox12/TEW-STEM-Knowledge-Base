// tew_capture.dll (v6) -- data-only D3D11 capture, safe creation hook.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <d3d11.h>
#include <d3d11_1.h>
#include <dxgi.h>
#include <stdint.h>
#include <stddef.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>

#define SHM_NAME L"Local\\TEW_OVERLAY_SHM"
#define SHM_MAGIC 0x4F574554u

#pragma pack(push, 1)
typedef struct {
    volatile LONG  seq;
    unsigned int   magic;
    unsigned int   proj_count;
    unsigned int   dump_size;
    unsigned int   map_calls;
    unsigned int   unmap_calls;
    unsigned int   update_calls;
    unsigned int   bufs_scanned;
    unsigned int   tables_patched;
    unsigned int   reserved;
    float          proj[16];
    float          view[16];
    float          inv_view[16];
    float          origin[4];
    unsigned char  dump[8192];
} Shm;
#pragma pack(pop)

static HANDLE g_map = NULL;
static Shm*   g_shm = NULL;
static FILE*  g_log = NULL;

static void logmsg(const char* s) {
    if (!g_log) {                       /* %TEMP%\\tew_capture.log */
        char path[MAX_PATH]; DWORD n = GetTempPathA(MAX_PATH, path);
        if (n > 0 && n < MAX_PATH - 20) { strcat(path, "tew_capture.log"); g_log = fopen(path, "a"); }
    }
    if (g_log) { fprintf(g_log, "%s\n", s); fflush(g_log); }
}
static void logf(const char* fmt, ...) {
    char buf[512]; va_list ap; va_start(ap, fmt); vsnprintf(buf, sizeof(buf), fmt, ap); va_end(ap); logmsg(buf);
}

typedef HRESULT (STDMETHODCALLTYPE *Map_t)(ID3D11DeviceContext*, ID3D11Resource*, UINT, D3D11_MAP, UINT, D3D11_MAPPED_SUBRESOURCE*);
typedef HRESULT (STDMETHODCALLTYPE *Unmap_t)(ID3D11DeviceContext*, ID3D11Resource*, UINT);
typedef void    (STDMETHODCALLTYPE *UpdateSub_t)(ID3D11DeviceContext*, ID3D11Resource*, UINT, const void*, UINT, UINT);
typedef HRESULT (STDMETHODCALLTYPE *Map1_t)(ID3D11DeviceContext1*, ID3D11Resource*, UINT, D3D11_MAP, UINT, D3D11_MAPPED_SUBRESOURCE*);
typedef HRESULT (STDMETHODCALLTYPE *Unmap1_t)(ID3D11DeviceContext1*, ID3D11Resource*, UINT);
typedef void    (STDMETHODCALLTYPE *UpdateSub1_t)(ID3D11DeviceContext1*, ID3D11Resource*, UINT, const void*, UINT, UINT, UINT);

static Map_t g_orig_map = NULL;
static Unmap_t g_orig_unmap = NULL;
static UpdateSub_t g_orig_update = NULL;
static Map1_t g_orig_map1 = NULL;
static Unmap1_t g_orig_unmap1 = NULL;
static UpdateSub1_t g_orig_update1 = NULL;

#define MAX_MAPS 128
typedef struct { ID3D11Resource* res; void* ptr; UINT size; } MapEnt;
static MapEnt g_maps[MAX_MAPS];
static CRITICAL_SECTION g_map_lock;

static void record_map(ID3D11Resource* res, void* ptr, UINT size) {
    EnterCriticalSection(&g_map_lock);
    for (int i = 0; i < MAX_MAPS; i++) {
        if (!g_maps[i].res || g_maps[i].res == res) { g_maps[i].res = res; g_maps[i].ptr = ptr; g_maps[i].size = size; break; }
    }
    LeaveCriticalSection(&g_map_lock);
}
static int take_map(ID3D11Resource* res, void** ptr, UINT* size) {
    int found = 0;
    EnterCriticalSection(&g_map_lock);
    for (int i = 0; i < MAX_MAPS; i++) {
        if (g_maps[i].res == res) { *ptr = g_maps[i].ptr; *size = g_maps[i].size; g_maps[i].res = NULL; g_maps[i].ptr = NULL; g_maps[i].size = 0; found = 1; break; }
    }
    LeaveCriticalSection(&g_map_lock);
    return found;
}

static int proj_row(const float* f) {
    if (!(f[0] > 0.1f && f[0] < 8.0f)) return 0;
    if (!(f[5] > 0.1f && f[5] < 20.0f)) return 0;
    for (int i = 0; i < 16; i++) {
        if (i == 0 || i == 5 || i == 10 || i == 11 || i == 14 || i == 15) continue;
        if (f[i] != 0.0f) return 0;
    }
    if (!(f[11] == 1.0f || f[11] == -1.0f)) return 0;
    if (f[15] != 0.0f || f[14] == 0.0f) return 0;
    if (!(f[10] > -1.5f && f[10] < 1.5f)) return 0;
    return 1;
}

static void publish(const unsigned char* data, UINT size, UINT off) {
    if (!g_shm) return;
    InterlockedIncrement(&g_shm->seq);
    g_shm->magic = SHM_MAGIC;
    g_shm->proj_count++;
    memcpy(g_shm->proj, data + off, 64);
    if (off + 0x80 <= size) memcpy(g_shm->view, data + off + 0x40, 64);
    UINT start = (off > 2048) ? off - 2048 : 0;
    UINT len = size - start;
    if (len > sizeof(g_shm->dump)) len = sizeof(g_shm->dump);
    memcpy(g_shm->dump, data + start, len);
    g_shm->dump_size = len;
    InterlockedIncrement(&g_shm->seq);
}

static void scan_buffer(const void* p, UINT size) {
    if (!p || size < 64 || size > (1u << 20)) return;
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->bufs_scanned);
    const unsigned char* d = (const unsigned char*)p;
    for (UINT off = 0; off + 64 <= size; off += 4) {
        if (proj_row((const float*)(d + off))) { publish(d, size, off); return; }
    }
}

static void note_buf(ID3D11Resource* res, const void* data) {
    if (!data || !res) return;
    ID3D11Buffer* buf = NULL;
    if (SUCCEEDED(res->lpVtbl->QueryInterface(res, &IID_ID3D11Buffer, (void**)&buf)) && buf) {
        D3D11_BUFFER_DESC desc;
        buf->lpVtbl->GetDesc(buf, &desc);
        scan_buffer(data, desc.ByteWidth);
        buf->lpVtbl->Release(buf);
    }
}

static HRESULT STDMETHODCALLTYPE hook_Map(ID3D11DeviceContext* ctx, ID3D11Resource* res, UINT sub, D3D11_MAP type, UINT flags, D3D11_MAPPED_SUBRESOURCE* mapped) {
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->map_calls);
    HRESULT hr = g_orig_map(ctx, res, sub, type, flags, mapped);
    if (SUCCEEDED(hr) && mapped && mapped->pData && res) {
        ID3D11Buffer* buf = NULL;
        if (SUCCEEDED(res->lpVtbl->QueryInterface(res, &IID_ID3D11Buffer, (void**)&buf)) && buf) {
            D3D11_BUFFER_DESC desc; buf->lpVtbl->GetDesc(buf, &desc);
            record_map(res, mapped->pData, desc.ByteWidth);
            buf->lpVtbl->Release(buf);
        }
    }
    return hr;
}
static HRESULT STDMETHODCALLTYPE hook_Unmap(ID3D11DeviceContext* ctx, ID3D11Resource* res, UINT sub) {
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->unmap_calls);
    void* ptr = NULL; UINT size = 0;
    if (res && take_map(res, &ptr, &size)) scan_buffer(ptr, size);
    return g_orig_unmap(ctx, res, sub);
}
static void STDMETHODCALLTYPE hook_Update(ID3D11DeviceContext* ctx, ID3D11Resource* res, UINT sub, const void* data, UINT rowPitch, UINT depthPitch) {
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->update_calls);
    note_buf(res, data);
    g_orig_update(ctx, res, sub, data, rowPitch, depthPitch);
}
static HRESULT STDMETHODCALLTYPE hook_Map1(ID3D11DeviceContext1* ctx, ID3D11Resource* res, UINT sub, D3D11_MAP type, UINT flags, D3D11_MAPPED_SUBRESOURCE* mapped) {
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->map_calls);
    HRESULT hr = g_orig_map1(ctx, res, sub, type, flags, mapped);
    if (SUCCEEDED(hr) && mapped && mapped->pData && res) {
        ID3D11Buffer* buf = NULL;
        if (SUCCEEDED(res->lpVtbl->QueryInterface(res, &IID_ID3D11Buffer, (void**)&buf)) && buf) {
            D3D11_BUFFER_DESC desc; buf->lpVtbl->GetDesc(buf, &desc);
            record_map(res, mapped->pData, desc.ByteWidth);
            buf->lpVtbl->Release(buf);
        }
    }
    return hr;
}
static HRESULT STDMETHODCALLTYPE hook_Unmap1(ID3D11DeviceContext1* ctx, ID3D11Resource* res, UINT sub) {
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->unmap_calls);
    void* ptr = NULL; UINT size = 0;
    if (res && take_map(res, &ptr, &size)) scan_buffer(ptr, size);
    return g_orig_unmap1(ctx, res, sub);
}
static void STDMETHODCALLTYPE hook_Update1(ID3D11DeviceContext1* ctx, ID3D11Resource* res, UINT sub, const void* data, UINT rowPitch, UINT depthPitch, UINT copyFlags) {
    if (g_shm) InterlockedIncrement((volatile LONG*)&g_shm->update_calls);
    note_buf(res, data);
    g_orig_update1(ctx, res, sub, data, rowPitch, depthPitch, copyFlags);
}

static int patch_slot(void** slot, void* hook, void** orig) {
    if (*slot == hook) return 1;
    DWORD old;
    if (!VirtualProtect(slot, sizeof(void*), PAGE_READWRITE, &old)) return 0;
    *orig = *slot; *slot = hook;
    VirtualProtect(slot, sizeof(void*), old, &old);
    return 1;
}

static void patch_context(ID3D11DeviceContext* ctx) {
    if (!ctx) return;
    ID3D11DeviceContextVtbl* vt = ctx->lpVtbl;
    int a = patch_slot((void**)&vt->Map, (void*)hook_Map, (void**)&g_orig_map);
    int b = patch_slot((void**)&vt->Unmap, (void*)hook_Unmap, (void**)&g_orig_unmap);
    int c = patch_slot((void**)&vt->UpdateSubresource, (void*)hook_Update, (void**)&g_orig_update);
    logf("base vtable %p patched %d%d%d", (void*)vt, a, b, c);
    ID3D11DeviceContext1* ctx1 = NULL;
    if (SUCCEEDED(ctx->lpVtbl->QueryInterface(ctx, &IID_ID3D11DeviceContext1, (void**)&ctx1)) && ctx1) {
        ID3D11DeviceContext1Vtbl* v1 = ctx1->lpVtbl;
        int x = patch_slot((void**)&v1->Map, (void*)hook_Map1, (void**)&g_orig_map1);
        int y = patch_slot((void**)&v1->Unmap, (void*)hook_Unmap1, (void**)&g_orig_unmap1);
        int z = patch_slot((void**)&v1->UpdateSubresource1, (void*)hook_Update1, (void**)&g_orig_update1);
        logf("ctx1 vtable %p patched %d%d%d", (void*)v1, x, y, z);
        ctx1->lpVtbl->Release(ctx1);
    }
}

typedef HRESULT (WINAPI *CreateSwap_t)(IDXGIAdapter*, D3D_DRIVER_TYPE, HMODULE, UINT, const D3D_FEATURE_LEVEL*,
                                       UINT, UINT, const DXGI_SWAP_CHAIN_DESC*, IDXGISwapChain**,
                                       ID3D11Device**, D3D_FEATURE_LEVEL*, ID3D11DeviceContext**);
static CreateSwap_t g_orig_create = NULL;

static HRESULT WINAPI hook_create(IDXGIAdapter* adapter, D3D_DRIVER_TYPE type, HMODULE sw, UINT flags,
                                  const D3D_FEATURE_LEVEL* levels, UINT nlevels, UINT sdk,
                                  const DXGI_SWAP_CHAIN_DESC* desc, IDXGISwapChain** ppSwap,
                                  ID3D11Device** ppDev, D3D_FEATURE_LEVEL* pFL, ID3D11DeviceContext** ppCtx) {
    if (!g_orig_create) {
        HMODULE d3d = GetModuleHandleW(L"d3d11.dll");
        g_orig_create = (CreateSwap_t)GetProcAddress(d3d, "D3D11CreateDeviceAndSwapChain");
    }
    HRESULT hr = g_orig_create(adapter, type, sw, flags, levels, nlevels, sdk, desc, ppSwap, ppDev, pFL, ppCtx);
    logf("D3D11CreateDeviceAndSwapChain hr=%08lx dev=%p ctx=%p", (unsigned long)hr,
         ppDev ? (void*)*ppDev : NULL, ppCtx ? (void*)*ppCtx : NULL);
    if (SUCCEEDED(hr) && ppCtx && *ppCtx) patch_context(*ppCtx);
    return hr;
}

static void hook_iat(void) {
    HMODULE base = GetModuleHandleW(NULL);
    IMAGE_DOS_HEADER* dos = (IMAGE_DOS_HEADER*)base;
    IMAGE_NT_HEADERS* nt = (IMAGE_NT_HEADERS*)((char*)base + dos->e_lfanew);
    IMAGE_DATA_DIRECTORY dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!dir.VirtualAddress) { logmsg("no import dir"); return; }
    IMAGE_IMPORT_DESCRIPTOR* imp = (IMAGE_IMPORT_DESCRIPTOR*)((char*)base + dir.VirtualAddress);
    for (; imp->Name; imp++) {
        const char* dll = (const char*)base + imp->Name;
        if (_stricmp(dll, "d3d11.dll") != 0) continue;
        IMAGE_THUNK_DATA* oft = (IMAGE_THUNK_DATA*)((char*)base + (imp->OriginalFirstThunk ? imp->OriginalFirstThunk : imp->FirstThunk));
        IMAGE_THUNK_DATA* ft = (IMAGE_THUNK_DATA*)((char*)base + imp->FirstThunk);
        for (; oft->u1.AddressOfData; oft++, ft++) {
            if (oft->u1.Ordinal & IMAGE_ORDINAL_FLAG) continue;
            IMAGE_IMPORT_BY_NAME* nm = (IMAGE_IMPORT_BY_NAME*)((char*)base + oft->u1.AddressOfData);
            if (strcmp((const char*)nm->Name, "D3D11CreateDeviceAndSwapChain") == 0) {
                DWORD old;
                g_orig_create = (CreateSwap_t)ft->u1.Function;
                VirtualProtect(&ft->u1.Function, sizeof(void*), PAGE_READWRITE, &old);
                ft->u1.Function = (ULONG_PTR)hook_create;
                VirtualProtect(&ft->u1.Function, sizeof(void*), old, &old);
                logf("IAT hooked D3D11CreateDeviceAndSwapChain orig=%p", (void*)g_orig_create);
                return;
            }
        }
    }
    logmsg("IAT entry not found");
}

static DWORD WINAPI init_thread(LPVOID unused) {
    (void)unused;
    InitializeCriticalSection(&g_map_lock);
    g_map = CreateFileMappingW(INVALID_HANDLE_VALUE, NULL, PAGE_READWRITE, 0, sizeof(Shm), SHM_NAME);
    if (!g_map) { logf("CreateFileMapping failed %lu", GetLastError()); return 1; }
    g_shm = (Shm*)MapViewOfFile(g_map, FILE_MAP_ALL_ACCESS, 0, 0, sizeof(Shm));
    if (!g_shm) { logf("MapViewOfFile failed %lu", GetLastError()); return 1; }
    memset(g_shm, 0, sizeof(Shm));
    g_shm->magic = SHM_MAGIC;
    logmsg("tew_capture v6 init");
    hook_iat();
    return 0;
}

BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID reserved) {
    (void)reserved;
    if (reason == DLL_PROCESS_ATTACH) { DisableThreadLibraryCalls(h); CreateThread(NULL, 0, init_thread, NULL, 0, NULL); }
    return TRUE;
}
