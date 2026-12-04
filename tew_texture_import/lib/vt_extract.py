#!/usr/bin/env python3
"""Batch, resumable extractor for The Evil Within virtual textures (.pages).

Decodes pages with the game's own JPEG-XR page decoder (FUN_1402DD2C0) run under
Unicorn (the exe is never executed natively), stitches them per material and
writes <name>_d.png (diffuse), _n.png (normal), _s.png (TENTATIVE specular/gloss).

See README_vt_extract.md.
"""
import argparse
import json
import math
import multiprocessing as mp
import os
import signal
import struct
import sys
import time

try:
    import numpy as np
    import pefile  # noqa: F401
    import unicorn  # noqa: F401
    from PIL import Image
except ImportError as _e:  # pragma: no cover
    sys.stderr.write("Missing dependency (%s).\nInstall with:\n    pip install unicorn pefile numpy pillow\n" % _e)
    sys.exit(2)

# ----------------------------------------------------------------------------
# constants / index (vendored + streaming version of pages_index.scan)
# ----------------------------------------------------------------------------
RECORD_MAGIC = 0xCABFED04
HEADER_SIZE = 0x80
PAGE_CORE = 120
PAGE_PX = 128
BORDER = 4
SLOT = 0x10000
CHUNK = 64 * 1024 * 1024
INDEX_VERSION = 1
MS_PER_PAGE = 25.0


def scan_pages(path, progress=True):
    """Streaming scan of a .pages file. Returns dict of numpy arrays
    off(u8), size(u4), x,y,mip (u2) sorted by offset. Records are 0x40-aligned."""
    fsize = os.path.getsize(path)
    pat = struct.pack("<I", RECORD_MAGIC)
    found = []
    t0 = time.time()
    with open(path, "rb") as f:
        pos = 0            # file offset of next unread byte
        carry = b""
        evaluated = 0      # all match offsets < evaluated were already decided
        while pos < fsize:
            blob = f.read(CHUNK)
            if not blob:
                break
            data = carry + blob
            base = pos - len(carry)
            pos += len(blob)
            final = pos >= fsize
            limit = base + len(data) - 0x30 + 1       # offsets < limit have full header in buffer
            if final:
                limit = base + len(data) + 1
            i = max(0, evaluated - base)
            while True:
                i = data.find(pat, i)
                if i < 0:
                    break
                off = base + i
                if off >= limit:
                    break
                if off >= HEADER_SIZE and off % 0x40 == 0 and i + 0x28 <= len(data):
                    ver = struct.unpack_from("<I", data, i + 4)[0]
                    x, y, mip, _z = struct.unpack_from("<4H", data, i + 0x20)
                    if ver == 4 and mip < 16 and x < 4096 and y < 4096:
                        found.append((off, x, y, mip))
                i += 1
            evaluated = max(evaluated, limit)
            carry = data[-0x40:]
            if progress:
                el = time.time() - t0
                done = pos / fsize
                eta = el / done * (1 - done) if done > 0 else 0
                sys.stdout.write("\r  indexing %s: %5.1f%%  %d records  ETA %ds   " %
                                 (os.path.basename(path), 100 * done, len(found), eta))
                sys.stdout.flush()
    if progress:
        sys.stdout.write("\n")
    found.sort()
    n = len(found)
    off = np.array([r[0] for r in found], dtype=np.uint64)
    size = np.zeros(n, dtype=np.uint32)
    if n:
        size[:-1] = (off[1:] - off[:-1]).astype(np.uint32)
        size[-1] = fsize - int(off[-1])
    return {
        "off": off, "size": size,
        "x": np.array([r[1] for r in found], dtype=np.uint16),
        "y": np.array([r[2] for r in found], dtype=np.uint16),
        "mip": np.array([r[3] for r in found], dtype=np.uint16),
    }


def index_path(index_dir, atlas):
    return os.path.join(index_dir, atlas + "_vmtr.index.npz")


def load_or_build_index(pages_path, index_dir, atlas, progress=True):
    """Cached index (npz) keyed on the .pages size+mtime. Returns (arrays, built_now)."""
    os.makedirs(index_dir, exist_ok=True)
    cp = index_path(index_dir, atlas)
    st = os.stat(pages_path)
    stamp = np.array([INDEX_VERSION, st.st_size, int(st.st_mtime)], dtype=np.int64)
    if os.path.exists(cp):
        try:
            with np.load(cp) as z:
                if np.array_equal(z["stamp"], stamp):
                    return {k: z[k] for k in ("off", "size", "x", "y", "mip")}, False
        except Exception:
            pass
    idx = scan_pages(pages_path, progress)
    tmp = cp + ".tmp.npz"
    np.savez(tmp, stamp=stamp, **idx)
    os.replace(tmp, cp)
    return idx, True


def mip_lookup(idx, mip):
    sel = np.nonzero(idx["mip"] == mip)[0]
    d = {}
    xs, ys, offs, sizes = idx["x"][sel], idx["y"][sel], idx["off"][sel], idx["size"][sel]
    for x, y, o, s in zip(xs.tolist(), ys.tolist(), offs.tolist(), sizes.tolist()):
        d[(x, y)] = (o, s)
    return d


# ----------------------------------------------------------------------------
# geometry / naming
# ----------------------------------------------------------------------------
def page_range(rx, ry, rw, rh, mip):
    s = PAGE_CORE << mip
    return rx // s, (rx + rw - 1) // s, ry // s, (ry + rh - 1) // s


def safe_name(material):
    n = material.replace("\\", "/").strip("/").replace("/", "__")
    out = []
    for ch in n:
        if ch in '<>:"|?*%' or ord(ch) < 32:
            out.append("%%%02X" % ord(ch))
        else:
            out.append(ch)
    n = "".join(out).rstrip(". ")
    return n or "_"


def unique_names(mats):
    """material -> safe name, unique case-insensitively (Windows)."""
    seen, res = {}, {}
    for m in mats:
        n = safe_name(m)
        k, c = n.lower(), 1
        while k in seen:
            c += 1
            n2 = "%s~%d" % (safe_name(m), c)
            k = n2.lower()
            n = n2
        seen[k] = m
        res[m] = n
    return res


def out_files(out_dir, name, maps):
    return {m: os.path.join(out_dir, "%s_%s.png" % (name, m)) for m in maps}


# ----------------------------------------------------------------------------
# channel decoding
# ----------------------------------------------------------------------------
def make_diffuse(s1):
    """slot1 YCoCg-DXT5: R=Co, G=Cg, A=Y."""
    Co = s1[..., 0].astype(np.int16) - 128
    Cg = s1[..., 1].astype(np.int16) - 128
    Y = s1[..., 3].astype(np.int16)
    t = Y - Cg
    return np.stack([t + Co, Y + Cg, t - Co], -1).clip(0, 255).astype(np.uint8)


NORMAL_DX = False


def make_normal(s2, rows=512):
    """slot2 DXT5nm: X=A, Y=G (processed in row bands to bound memory).

    The source is DirectX-style (green = Y down); the PNG is written in the
    OpenGL/glTF convention (green = Y up) by inverting G.  Evidence: R/G vs
    diffuse luminance gradient on ye_floor_02 and hg_plaster_colored_02
    (R +0.51/+0.46, G -0.56/-0.35).  Use --normal-dx to keep the DX convention.
    """
    out = np.empty(s2.shape[:2] + (3,), np.uint8)
    for r in range(0, s2.shape[0], rows):
        out[r:r + rows] = _normal_band(s2[r:r + rows])
    return out


def _normal_band(s2):
    q = s2.astype(np.float64)
    nx = q[..., 3] / 255 * 2 - 1
    ny = q[..., 1] / 255 * 2 - 1
    nz = np.sqrt((1 - nx ** 2 - ny ** 2).clip(0))
    g = q[..., 1] if NORMAL_DX else 255 - q[..., 1]
    return np.stack([q[..., 3], g, (nz * 0.5 + 0.5) * 255], -1).astype(np.uint8)


def save_png(arr, path):
    tmp = path + ".tmp.png"
    Image.fromarray(arr).save(tmp, format="PNG")
    os.replace(tmp, path)


# ----------------------------------------------------------------------------
# worker
# ----------------------------------------------------------------------------
_W = {}


def _worker_init(exe, vt_dir, index_dir, mip, normal_dx=False):
    global NORMAL_DX
    NORMAL_DX = normal_dx
    signal.signal(signal.SIGINT, signal.SIG_IGN)   # main process handles Ctrl+C
    from tew_page_emu import Emu
    t = time.time()
    _W["emu"] = Emu(exe)
    _W["init_s"] = time.time() - t
    _W["vt_dir"] = vt_dir
    _W["index_dir"] = index_dir
    _W["mip"] = mip
    _W["lookup"] = {}
    _W["files"] = {}


def _get_lookup(atlas):
    lk = _W["lookup"].get(atlas)
    if lk is None:
        pages = os.path.join(_W["vt_dir"], atlas + "_vmtr.pages")
        idx, _ = load_or_build_index(pages, _W["index_dir"], atlas, progress=False)
        lk = _W["lookup"][atlas] = mip_lookup(idx, _W["mip"])
        _W["files"][atlas] = open(pages, "rb")
    return lk, _W["files"][atlas]


def process_material(task):
    t0 = time.time()
    mip = _W["mip"]
    emu = _W["emu"]
    res = {"material": task["material"], "atlas": task["atlas"], "rect": task["rect"], "mip": mip}
    try:
        lk, fh = _get_lookup(task["atlas"])
        rx, ry, rw, rh = task["rect"]
        px0, px1, py0, py1 = page_range(rx, ry, rw, rh, mip)
        npx, npy = px1 - px0 + 1, py1 - py0 + 1
        n = PAGE_PX - 2 * BORDER
        mosaic = np.zeros((3, npy * n, npx * n, 4), np.uint8)
        missing_mask = np.zeros((npy, npx), bool)
        s1 = np.zeros((6, 4)); s2 = np.zeros((6, 4)); cnt = 0
        decoded = missing = failed = 0
        errors = []
        for py in range(py0, py1 + 1):
            for px in range(px0, px1 + 1):
                ent = lk.get((px, py))
                if ent is None:
                    missing += 1
                    missing_mask[py - py0, px - px0] = True
                    continue
                off, size = ent
                try:
                    fh.seek(off)
                    rec = fh.read(size)
                    out = emu.decode_page(rec)
                except Exception as e:  # Fault or anything else
                    failed += 1
                    missing_mask[py - py0, px - px0] = True
                    if len(errors) < 5:
                        errors.append("page (%d,%d) off=%d: %s" % (px, py, off, str(e)[:200]))
                    continue
                a = np.frombuffer(out, np.uint8).reshape(6, PAGE_PX, PAGE_PX, 4)
                core = a[:, BORDER:PAGE_PX - BORDER, BORDER:PAGE_PX - BORDER]
                cf = core.astype(np.float64)
                s1 += cf.sum((1, 2)); s2 += (cf ** 2).sum((1, 2)); cnt += n * n
                Y0, X0 = (py - py0) * n, (px - px0) * n
                mosaic[:, Y0:Y0 + n, X0:X0 + n] = core[:3]
                decoded += 1
        std = None
        if cnt:
            mean = s1 / cnt
            std = np.sqrt(np.maximum(s2 / cnt - mean ** 2, 0))
        # exact crop of rect inside the mosaic
        ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
        cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
        sl = (slice(cy, cy + oh), slice(cx, cx + ow))
        mm = np.repeat(np.repeat(missing_mask, n, 0), n, 1)[sl]
        files = {}
        paths = task["paths"]
        for m in task["maps"]:
            if m == "d":
                img = make_diffuse(mosaic[1][sl]); img[mm] = 128
            elif m == "n":
                img = make_normal(mosaic[2][sl]); img[mm] = (128, 128, 255)
            else:
                img = mosaic[0][sl][..., 0].copy(); img[mm] = 128
            save_png(img, paths[m])
            files[m] = os.path.basename(paths[m])
        res.update(status="ok" if not (missing or failed) else ("all_missing" if not decoded and not failed else "partial"),
                   size=[ow, oh], pages_total=npx * npy, pages_decoded=decoded,
                   pages_missing=missing, pages_failed=failed, errors=errors,
                   slot_channel_std=None if std is None else [[round(float(v), 3) for v in row] for row in std],
                   files=files)
    except Exception as e:
        res.update(status="error", error="%s: %s" % (type(e).__name__, e))
    res["seconds"] = round(time.time() - t0, 3)
    return res


# ----------------------------------------------------------------------------
# main
# ----------------------------------------------------------------------------
def fmt_t(s):
    s = int(s)
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--exe", required=True, help="path to EvilWithin.exe")
    ap.add_argument("--vt-dir", required=True, help="virtualtextures directory (<atlas>_vmtr.pages)")
    ap.add_argument("--materials", required=True, help="materials.json")
    ap.add_argument("--out", required=True, help="output directory")
    ap.add_argument("--mip", type=int, default=0)
    ap.add_argument("--only", default=None, help="comma separated substrings (case-insensitive)")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument("--maps", default="d,n,s", help="subset of d,n,s")
    ap.add_argument("--index-dir", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--force", action="store_true", help="redo materials whose PNGs already exist")
    ap.add_argument("--normal-dx", action="store_true",
                    help="write normal maps in DirectX convention (default: OpenGL/glTF, green inverted)")
    a = ap.parse_args(argv)

    maps = [m for m in a.maps.replace(" ", "").split(",") if m]
    if not maps or any(m not in ("d", "n", "s") for m in maps):
        ap.error("--maps must be a subset of d,n,s")
    if a.mip < 0:
        ap.error("--mip must be >= 0")
    out_dir = a.out
    index_dir = a.index_dir or os.path.join(out_dir, "_index")
    if not os.path.isfile(a.exe) and not a.dry_run:
        ap.error("exe not found: %s" % a.exe)

    with open(a.materials, encoding="utf-8") as f:
        allmats = json.load(f)["materials"]
    sel = [(n, v["vmtr"]) for n, v in allmats.items() if v.get("vmtr")]
    if a.only:
        keys = [k.lower() for k in a.only.split(",") if k]
        sel = [(n, v) for n, v in sel if any(k in n.lower() for k in keys)]
    if a.limit:
        sel = sel[:a.limit]
    if not sel:
        print("No materials selected.")
        return 1
    names = unique_names([n for n, _ in sel])

    # indices (main process, streaming, cached)
    lookups, missing_atlas = {}, set()
    for atlas in sorted({v["atlas"] for _, v in sel}):
        pages = os.path.join(a.vt_dir, atlas + "_vmtr.pages")
        if not os.path.isfile(pages):
            print("WARNING: atlas file not found: %s (its materials are skipped)" % pages)
            missing_atlas.add(atlas)
            continue
        idx, built = load_or_build_index(pages, index_dir, atlas)
        print("index %s: %d records (%s)" % (atlas, len(idx["off"]), "built" if built else "cached"))
        lookups[atlas] = mip_lookup(idx, a.mip)

    os.makedirs(out_dir, exist_ok=True)
    tasks, total_pages, present_pages, skipped = [], 0, 0, 0
    for n, v in sel:
        if v["atlas"] in missing_atlas:
            continue
        paths = out_files(out_dir, names[n], maps)
        rect = [v["x"], v["y"], v["w"], v["h"]]
        px0, px1, py0, py1 = page_range(*rect, a.mip)
        np_ = (px1 - px0 + 1) * (py1 - py0 + 1)
        total_pages += np_
        lk = lookups[v["atlas"]]
        present_pages += sum(1 for py in range(py0, py1 + 1) for px in range(px0, px1 + 1) if (px, py) in lk)
        if not a.force and all(os.path.exists(p) for p in paths.values()):
            skipped += 1
            continue
        tasks.append({"material": n, "atlas": v["atlas"], "rect": rect, "paths": paths, "maps": maps,
                      "npages": sum(1 for py in range(py0, py1 + 1) for px in range(px0, px1 + 1) if (px, py) in lk)})
    todo_dec = sum(t["npages"] for t in tasks)
    est = todo_dec * MS_PER_PAGE / 1000.0 / max(1, a.workers)
    print("materials selected: %d   already done: %d   to do: %d" % (len(sel), skipped, len(tasks)))
    print("pages at mip %d: %d total in rects, %d present in index, %d to decode now" %
          (a.mip, total_pages, present_pages, todo_dec))
    print("estimated time at %.0f ms/page, %d worker(s): %s (+ ~3 s startup per worker)" %
          (MS_PER_PAGE, a.workers, fmt_t(est)))
    if a.dry_run:
        return 0
    if not tasks:
        print("Nothing to do.")
        return 0

    # name mapping (reversible record)
    with open(os.path.join(out_dir, "name_map.jsonl"), "a", encoding="utf-8") as f:
        for t in tasks:
            f.write(json.dumps({"material": t["material"], "safe_name": names[t["material"]]}) + "\n")

    tasks.sort(key=lambda t: -t["npages"])    # big first -> better load balance
    manifest = open(os.path.join(out_dir, "manifest.jsonl"), "a", encoding="utf-8")
    ctx = mp.get_context("spawn")
    old = signal.signal(signal.SIGINT, signal.SIG_IGN)   # workers inherit "ignore" from the start
    try:
        pool = ctx.Pool(max(1, a.workers), initializer=_worker_init,
                        initargs=(a.exe, a.vt_dir, index_dir, a.mip, a.normal_dx))
    finally:
        signal.signal(signal.SIGINT, old)
    t_start = time.time()
    done_m = done_p = bad = 0
    last = 0
    try:
        for r in pool.imap_unordered(process_material, tasks, chunksize=1):
            r["name"] = names[r["material"]]
            r["maps"] = maps
            r["time"] = time.strftime("%Y-%m-%dT%H:%M:%S")
            manifest.write(json.dumps(r) + "\n")
            manifest.flush()
            done_m += 1
            done_p += r.get("pages_total", 0) - r.get("pages_missing", 0)
            if r["status"] == "error" or r.get("pages_failed"):
                bad += 1
                print("\n  !! %s: %s" % (r["material"], r.get("error") or r.get("errors")))
            now = time.time()
            if done_m == len(tasks) or now - last >= 2 or done_m % 5 == 0:
                last = now
                el = now - t_start
                rem = max(0, todo_dec - done_p)
                eta = el / done_p * rem if done_p else 0
                print("[%d/%d] materials, %d/%d pages, %d with problems, elapsed %s, ETA %s  (%s)" %
                      (done_m, len(tasks), done_p, todo_dec, bad, fmt_t(el), fmt_t(eta), r["material"]))
                sys.stdout.flush()
        pool.close()
        pool.join()
    except KeyboardInterrupt:
        print("\nInterrupted. Completed materials are kept; re-run the same command to resume.")
        pool.terminate()
        pool.join()
        return 130
    finally:
        manifest.close()
    print("Done: %d materials in %s. Manifest: %s" %
          (done_m, fmt_t(time.time() - t_start), os.path.join(out_dir, "manifest.jsonl")))
    return 0


if __name__ == "__main__":
    mp.freeze_support()
    sys.exit(main())
