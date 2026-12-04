#!/usr/bin/env python3
"""One-command accessory mod installer (profile driven).

The profile lists accessory materials, their edited PNGs, the accessory
categories to mask, the chapters to patch and whether non-Sebastian pixels are
included.  The default chapter set is ``common`` + ``Inner_Recesses`` (ch5); the
common repack always carries the clothes + damage C tiles.

All work is done on copies under the work folder.  ``install`` is the only
command that writes the real install, and agents never run it; the user does.
``self-test`` performs a full build/install/status/uninstall cycle on copies,
including the reverse-delta backup restore.

Usage:
    python scripts\\install_mod.py preflight --profile profiles\\accessories_tint.json
    python scripts\\install_mod.py build     --profile ... --out <work>\\accessory_install\\build
    python scripts\\install_mod.py self-test --profile ...
    python scripts\\install_mod.py install   --profile ... --game-root <GAME_ROOT>
    python scripts\\install_mod.py status
    python scripts\\install_mod.py uninstall
"""
import argparse
import json
import os
import shutil
import struct
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402
import atlas_delta  # noqa: E402
import patch_vt_pages as P  # noqa: E402
import raincoat as R  # noqa: E402

from PIL import Image  # noqa: E402

WORK = config.WORK / "accessory_install"
MANIFEST = WORK / "manifest.json"
STOCK = WORK / "stock_shas.json"
DEFAULT_CHAPTERS = ["common", "Inner_Recesses"]
DEFAULT_CLOTHES_TILES = config.WORK / "vt_real" / "tiles"
DEFAULT_DAMAGE_TILES = config.WORK / "damage" / "b7" / "tiles_C"
DEFAULT_CLOTHES_RECT = (26880, 26880, 3840, 3840)
DEFAULT_DAMAGE_RECT = (23040, 19200, 3840, 3840)
ALLOWED_GAME_ROOTS = [str(config.LIVE_GAME)]  # from TEW_LIVE_GAME, not hardcoded
STOCK_OVERRIDE = False
MIB = 1 << 20


class ModError(RuntimeError):
    pass


def norm(name):
    return A.norm(name)


def load_json(path, default=None):
    if not os.path.isfile(path):
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = str(path) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, path)


# ---------------------------------------------------------------------------
def _expand_paths(obj):
    if isinstance(obj, str):
        return (obj.replace("${WORK}", str(config.WORK))
                   .replace("${REPO}", str(REPO))
                   .replace("${LOCAL}", str(config.LOCAL))
                   .replace("${GAME_ROOT}", str(config.GAME_ROOT)))
    if isinstance(obj, list):
        return [_expand_paths(x) for x in obj]
    if isinstance(obj, dict):
        return {k: _expand_paths(v) for k, v in obj.items()}
    return obj


def load_profile(path):
    prof = load_json(path)
    if not prof:
        raise ModError("profile not found: %s" % path)
    prof = _expand_paths(prof)
    prof["_path"] = os.path.abspath(path)
    prof.setdefault("chapters", list(DEFAULT_CHAPTERS))
    prof.setdefault("include_other_characters", False)
    prof.setdefault("include_damage_belt", False)
    # clothes_damage_c (default on) installs clothes C and damage C prebuilt tiles.
    # clothes_tiles_only installs clothes C alone; damage C is then off unless set.
    prof.setdefault("clothes_damage_c", not prof.get("clothes_tiles_only"))
    prof.setdefault("qp", 100)
    prof.setdefault("backup", {"common": "full", "default": "delta"})
    return prof


def atlas_file(root, atlas):
    return Path(root) / "virtualtextures" / (atlas + "_vmtr.pages")


def resolve_material(name):
    name = norm(name)
    if name in A.ACCESSORY_MATERIALS:
        return name
    if name in R.SHEETS:
        return name
    for full in A.ACCESSORY_MATERIALS:
        if full.endswith("/" + name) or A.ACCESSORY_MATERIALS[full]["short"] == name:
            return full
    for full in R.SHEETS:
        if full.endswith("/" + name) or R.SHEETS[full]["short"] == name:
            return full
    return None


def resolve_vmtr_material(name):
    """Exact material present in the .vmtr, for a generic custom-mask edit."""
    want = norm(name)
    for recs in A.load_vmtr().values():
        for full in recs:
            n = norm(full)
            if n == want or n.endswith("/" + want) or n.split("/")[-1] == want:
                return n
    return None


def selected_atlases(prof):
    chapters = list(prof["chapters"])
    if "common" not in chapters and (prof.get("clothes_damage_c")
                                     or prof.get("clothes_tiles_only") or any(
            _is_common_material(e["material"]) for e in prof["edits"])):
        chapters.insert(0, "common")
    return chapters


# The metal fittings have one atlas per chapter (23), about 37.7 GB together.
# An all-chapter install peaks near 124 GB with backups, so it needs an explicit
# request. Any install with more per-chapter atlases than this is refused.
MAX_CHAPTERS_WITHOUT_OVERRIDE = 6


def apply_chapter_args(prof, args):
    """Apply --chapters and enforce the chapter limit. Call right after load_profile."""
    raw = getattr(args, "chapters", None)
    if raw:
        names = [c.strip() for c in raw.split(",") if c.strip()]
        if not names:
            raise ModError("--chapters is empty")
        prof["chapters"] = names
    chapters = selected_atlases(prof)
    per_chapter = [c for c in chapters if c != "common"]
    if len(per_chapter) > MAX_CHAPTERS_WITHOUT_OVERRIDE and not getattr(args, "all_chapters", False):
        raise ModError(
            "refusing %d per-chapter atlases (limit %d). An all-chapter metal install "
            "needs about 124 GB peak. Pass --chapters to pick a smaller list, or "
            "--all-chapters to confirm." % (len(per_chapter), MAX_CHAPTERS_WITHOUT_OVERRIDE))
    return prof


def add_chapter_args(p):
    p.add_argument("--chapters", default=None,
                   help="comma list of atlases to patch, e.g. common,Inner_Recesses")
    p.add_argument("--all-chapters", action="store_true",
                   help="allow more than %d per-chapter atlases (peak disk ~124 GB)"
                   % MAX_CHAPTERS_WITHOUT_OVERRIDE)


def _is_common_material(material):
    mat = resolve_material(material)
    vmtr = A.load_vmtr()
    return bool(mat) and "common" in vmtr and mat in vmtr["common"]


def expand_edits(prof, report=None):
    """Resolve profile edits to per-atlas source/mask edits + prebuilt tiles."""
    vmtr = A.load_vmtr()
    chapters = selected_atlases(prof)
    include_other = bool(prof.get("include_other_characters"))
    qp = int(prof.get("qp", 100))
    edits_by_atlas = defaultdict(list)
    masks_report = {}
    for e in prof["edits"]:
        mat = resolve_material(e["material"])
        if mat is None:
            # a plain .vmtr material (the head sheets) with a custom mask
            mat = resolve_vmtr_material(e["material"])
            if mat is None:
                raise ModError("not an accessory, raincoat or .vmtr material: %s"
                               % e["material"])
            family = "generic"
            info = None
            cats = list(e.get("categories") or [])
        elif mat in R.SHEETS:
            family = "raincoat"
            info = R.SHEETS[mat]
            cats = e.get("categories") or e.get("accessories") or \
                list(info["categories"])
        else:
            family = "accessory"
            info = A.ACCESSORY_MATERIALS[mat]
            cats = e.get("accessories") or list(info["categories"])
        recs = {atlas: r[mat] for atlas, r in vmtr.items() if mat in r}
        if not recs:
            raise ModError("no .vmtr record for %s" % mat)
        # the mask is UV-layout based; one rect size per material
        ref_atlas = "common" if "common" in recs else (
            "Inner_Recesses" if "Inner_Recesses" in recs else sorted(recs)[0])
        r0 = recs[ref_atlas]
        ref_rect = (r0["x"], r0["y"], r0["w"], r0["h"])
        if e.get("mask"):
            mask_img = Image.open(e["mask"]).convert("L")
            if mask_img.size != (ref_rect[2], ref_rect[3]):
                raise ModError("mask %s is %s, expected %dx%d" % (
                    e["mask"], mask_img.size, ref_rect[2], ref_rect[3]))
            mask = np.array(mask_img) >= 128
            minfo = {"custom_mask": os.path.abspath(e["mask"]),
                     "mask_pixels": int(mask.sum())}
        elif family == "raincoat":
            mask, minfo = R.mask_for_rect(mat, ref_rect, cats)
            minfo["family"] = "raincoat"
        elif family == "generic":
            mask = np.ones((ref_rect[3], ref_rect[2]), bool)
            minfo = {"custom_mask": None, "mask_pixels": int(mask.sum()),
                     "family": "generic"}
        else:
            mask, minfo = M.accessory_mask_for_rect(
                mat, ref_rect, cats, include_other=include_other,
                report=report)
        masks_report[mat] = minfo
        minfo.setdefault("family", family)
        source = e.get("source")
        source_dir = e.get("source_dir")
        source2 = e.get("second_source")
        edit_chapters = e.get("chapters")
        for atlas in chapters:
            if edit_chapters and atlas not in edit_chapters:
                continue
            if atlas not in recs:
                continue
            r = recs[atlas]
            rect = (r["x"], r["y"], r["w"], r["h"])
            src_path = source
            if source_dir:
                src_path = os.path.join(source_dir, atlas + ".png")
            if not src_path or not os.path.isfile(src_path):
                raise ModError("source missing for %s/%s: %s" % (mat, atlas, src_path))
            src = np.array(Image.open(src_path).convert("RGB"))
            if src.shape[1] != rect[2] or src.shape[0] != rect[3]:
                raise ModError("source %s is %dx%d, expected %dx%d" % (
                    src_path, src.shape[1], src.shape[0], rect[2], rect[3]))
            src2 = None
            s2_path = None
            if source2:
                s2_path = source2
                if not os.path.isfile(s2_path):
                    raise ModError("second_source missing for %s/%s: %s" % (
                        mat, atlas, s2_path))
                src2 = np.array(Image.open(s2_path).convert("RGB"))
                if src2.shape[1] != rect[2] or src2.shape[0] != rect[3]:
                    raise ModError("second_source %s is %dx%d, expected %dx%d" % (
                        s2_path, src2.shape[1], src2.shape[0], rect[2], rect[3]))
            edits_by_atlas[atlas].append(M.build_edit(
                mat, rect, src, mask, categories=cats,
                report=dict(minfo, source=os.path.abspath(src_path),
                            second_source=(os.path.abspath(s2_path)
                                           if s2_path else None)),
                source2=src2, mask2=mask if src2 is not None else None,
                promote_constant=bool(e.get("promote_constant"))))
    # common prebuilt clothes C, and damage C when clothes_damage_c is on
    if (prof.get("clothes_damage_c") or prof.get("clothes_tiles_only")) and "common" in chapters:
        vmtr = A.load_vmtr()
        wanted = [
            ("clothes_c", prof.get("clothes_tiles") or str(DEFAULT_CLOTHES_TILES),
             tuple(prof.get("clothes_rect") or DEFAULT_CLOTHES_RECT))]
        if prof.get("clothes_damage_c"):
            wanted.append(
                ("damage_c", prof.get("damage_tiles") or str(DEFAULT_DAMAGE_TILES),
                 tuple(prof.get("damage_rect") or DEFAULT_DAMAGE_RECT)))
        for key, tiles, rect in wanted:
            if not os.path.isdir(tiles):
                raise ModError("%s tile dir not found: %s" % (key, tiles))
            edits_by_atlas["common"].append({
                "material": key, "rect": rect, "source": None, "mask": None,
                "mods": None, "masks": None, "tiles": os.path.abspath(tiles),
                "categories": [], "report": {"prebuilt_tiles": os.path.abspath(tiles)},
            })
    # optional damage-kit belt source edit on the clothes rect
    if prof.get("include_damage_belt"):
        belt = prof.get("damage_belt") or {}
        src_path = belt.get("source")
        if not src_path or not os.path.isfile(src_path):
            raise ModError("include_damage_belt needs damage_belt.source")
        mat = A.CLOTHES
        recs = {atlas: r[mat] for atlas, r in A.load_vmtr().items() if mat in r}
        r0 = recs["common"]
        rect = (r0["x"], r0["y"], r0["w"], r0["h"])
        mask, minfo = M.accessory_mask_for_rect(
            mat, rect, ["damage_belt"], include_other=include_other,
            report=report)
        src = np.array(Image.open(src_path).convert("RGB"))
        edits_by_atlas["common"].append(M.build_edit(
            mat, rect, src, mask, categories=["damage_belt"],
            report=dict(minfo, source=os.path.abspath(src_path))))
    return chapters, edits_by_atlas, masks_report


# ---------------------------------------------------------------------------
def check_free_space(atlas_files, plans, backups, margin=1 << 30):
    need = 0
    detail = []
    for atlas, path in atlas_files.items():
        size = os.path.getsize(path)
        new_size = plans[atlas]["new_size"]
        bkind = backups[atlas]
        bsize = size if bkind == "full" else plans[atlas]["delta_estimate"]
        peak = size + bsize + new_size
        need += peak
        detail.append({"atlas": atlas, "current": size, "backup": bsize,
                       "new": new_size, "peak": peak, "kind": bkind})
    free = shutil.disk_usage(str(next(iter(atlas_files.values())))).free
    if free < need + margin:
        raise ModError("not enough free space: need %.2f GB + %.2f GB margin, "
                       "free %.2f GB" % (need / 1e9, margin / 1e9, free / 1e9))
    return {"need": need, "free": free, "margin": margin, "files": detail}


def delta_estimate(recs, replacements, atlas_size):
    replaced = sum(r["size"] for r in recs if r["off"] in replacements)
    layout = len(recs) * 21 + 0x200
    return replaced + layout


def backup_kind(prof, atlas):
    b = prof.get("backup") or {}
    if isinstance(b, str):
        return b
    return b.get(atlas, b.get("default", "delta"))


# ---------------------------------------------------------------------------
GAME_OPEN_MSG = ("The game (or another tool) is holding the atlas open. "
                 "Close The Evil Within and any tool that has "
                 "virtualtextures\\*_vmtr.pages open, then rerun.")


def _can_replace(path):
    """(True, 0) if this process can atomically replace ``path`` now.

    On Windows ``os.replace`` needs DELETE access to the target and the target
    must have been opened with FILE_SHARE_DELETE.  Opening the target with
    GENERIC_WRITE|DELETE and all share flags tests exactly that; a game holding
    the file without delete sharing fails with a sharing/access error instead of
    failing halfway through a swap.
    """
    path = str(path)
    if not os.path.isfile(path):
        return False, "missing"
    parent = os.path.dirname(path) or "."
    if not os.access(parent, os.W_OK):
        return False, "directory not writable"
    if os.name != "nt":
        return (True, 0) if os.access(path, os.W_OK) else (False, "not writable")
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create = k32.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                       wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    close = k32.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    generic_write = 0x40000000
    delete = 0x00010000
    share_all = 0x1 | 0x2 | 0x4
    open_existing = 3
    normal = 0x80
    invalid = ctypes.c_void_p(-1).value
    h = create(path, generic_write | delete, share_all, None,
               open_existing, normal, None)
    if h == invalid:
        return False, int(ctypes.get_last_error())
    close(h)
    return True, 0


def preflight_writable(paths, action="continue"):
    """Refuse before any swap when a target cannot be replaced now."""
    bad = []
    for p in paths:
        ok, why = _can_replace(p)
        if not ok:
            bad.append((str(p), why))
    if bad:
        detail = "\n  ".join("%s (%s)" % (p, why) for p, why in bad)
        raise ModError(
            "cannot %s: %d target file(s) are locked or read-only.\n  %s\n%s"
            % (action, len(bad), detail, GAME_OPEN_MSG))


def cleanup_own_temps(path):
    """Remove only this tool's transient files next to ``path``."""
    for suffix in (".acc.tmp", ".acc.rollback.tmp", ".acc.restore.tmp",
                   ".accdelta.check"):
        q = Path(str(path) + suffix)
        try:
            if q.exists():
                q.unlink()
        except OSError:
            pass


def _hold_no_delete_lock(path):
    """Sandbox-only test helper: hold the file without delete sharing."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create = k32.CreateFileW
    create.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                       wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD,
                       wintypes.HANDLE]
    create.restype = wintypes.HANDLE
    generic_read = 0x80000000
    share_read_write = 0x1 | 0x2
    open_existing = 3
    normal = 0x80
    invalid = ctypes.c_void_p(-1).value
    h = create(str(path), generic_read, share_read_write, None,
               open_existing, normal, None)
    if h == invalid:
        raise ModError("self-test could not lock %s (WinError %d)"
                       % (path, int(ctypes.get_last_error())))
    return h


def _release_lock(h):
    if not h or os.name != "nt":
        return
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    close = k32.CloseHandle
    close.argtypes = [wintypes.HANDLE]
    close.restype = wintypes.BOOL
    close(h)


# ---------------------------------------------------------------------------
def parse_overlap_pages(prof, atlas):
    """Profile ``overlap_pages`` -> [(mip, px, py)] for one atlas.

    Entries are ``"mip:px:py"`` or ``"atlas:mip:px:py"``.
    """
    out = []
    for s in prof.get("overlap_pages") or []:
        parts = str(s).split(":")
        if len(parts) == 4:
            if parts[0] != atlas:
                continue
            parts = parts[1:]
        if len(parts) != 3:
            raise ModError("bad overlap page %r (want mip:px:py)" % s)
        out.append(tuple(int(x) for x in parts))
    return out


def plan_atlas(prof, atlas, edits, huff, base_tables, emu):
    path = Path(config.VT_DIR) / (atlas + "_vmtr.pages")
    if not path.is_file():
        raise ModError("atlas not found: %s" % path)
    overlap = parse_overlap_pages(prof, atlas)
    repl, recs, stats = M.build_atlas(
        atlas, edits, int(prof.get("qp", 100)), huff, base_tables, emu=emu,
        allow_overlap=bool(prof.get("allow_overlap", False)),
        overlap_pages=overlap)
    seg = P.segment_report(str(path), recs, repl, {},
                           allow_changed=(4,) if any(
                               e.get("source2") is not None for e in edits)
                           else ())
    new_off, new_size, total = P.build_plan(recs, repl)
    stats.update({"original": str(path), "original_size": os.path.getsize(path),
                  "new_size": total, "growth": total - os.path.getsize(path),
                  "records": len(recs), "replacements": len(repl),
                  "segments": seg,
                  "overlap_page_list": ["%s:%d:%d:%d" % (atlas, m, x, y)
                                        for (m, x, y) in sorted(overlap)],
                  "delta_estimate": delta_estimate(recs, repl,
                                                   os.path.getsize(path))})
    return {"path": str(path), "recs": recs, "repl": repl,
            "new_off": new_off, "new_size": new_size, "total": total,
            "stats": stats}


# ---------------------------------------------------------------------------
def verify_rects(atlas, plan, edits, original_sha, patched_path, emu):
    """PSNR inside/outside masks and per-neighbour checks at mip 0."""
    import patch_vt_pages as P
    out = {"edits": {}, "neighbours": {}, "shared": {}}
    patched = Path(patched_path)
    orig_path = Path(plan["path"])
    recs = plan["recs"]
    by = P.page_map(recs)
    new_by = {}
    for r in recs:
        new_by[(r["mip"], r["x"], r["y"])] = {"off": plan["new_off"][r["off"]],
                                               "size": plan["new_size"][r["off"]]}

    def read_patched(r):
        with open(patched, "rb") as f:
            nr = new_by[(r["mip"], r["x"], r["y"])]
            f.seek(nr["off"])
            return f.read(nr["size"])

    for e in edits:
        if e.get("source") is None:
            continue
        rect = e["rect"]
        orig_rgb, _ = M.decode_rect_rgb(atlas, rect, 0, emu=emu)
        pat = _decode_rect_from_reader(rect, 0, by, read_patched, emu)
        target = e["source"]
        mask = e["mask"]
        p_in, m_in = _psnr(pat, target, mask)
        p_out, m_out = _psnr(pat, orig_rgb, ~mask)
        near = _dilate_mask(mask, 4)
        band = near & ~mask
        rest = ~near
        p_band, m_band = _psnr(pat, orig_rgb, band)
        p_rest, m_rest = _psnr(pat, orig_rgb, rest)
        # the seam metric compares page-boundary steps in the patched image;
        # the source art has no stock sheet outside the mask, so compare with
        # the intended composite too (art inside the mask, stock outside)
        composite = orig_rgb.copy()
        composite[mask] = target[mask]
        out["edits"]["%s@%s" % (e["material"], atlas)] = {
            "rect": list(rect), "mask_pixels": int(mask.sum()),
            "inside_mask_target": {"psnr": round(p_in, 3), "max_abs": m_in},
            "outside_mask_original": {"psnr": round(p_out, 3), "max_abs": m_out},
            "outside_band_0_4": {"psnr": round(p_band, 3), "max_abs": m_band,
                                 "pixels": int(band.sum())},
            "outside_rest": {"psnr": round(p_rest, 3), "max_abs": m_rest,
                             "pixels": int(rest.sum())},
            "seams_patched": _seam_steps(pat),
            "seams_target": _seam_steps(target),
            "seams_composite": _seam_steps(composite),
        }
        if e.get("source2") is not None:
            # second albedo (segment 4 / slot 3): compare the re-decoded slot 3
            # with the RGB target inside the mask and the original outside
            orig3, _ = R.decode_rect_slot(atlas, rect, 0, 3, emu=emu)
            pat3 = M.stitch_slot3_from_replacements(atlas, recs, plan["repl"],
                                                    rect, 0, emu=emu)
            target3 = np.asarray(e["source2"], dtype=np.uint8)
            p2_in, m2_in = _psnr(pat3, target3, mask)
            p2_out, m2_out = _psnr(pat3, orig3[..., :3], ~mask)
            p2_band, m2_band = _psnr(pat3, orig3[..., :3], band)
            p2_rest, m2_rest = _psnr(pat3, orig3[..., :3], rest)
            composite2 = orig3[..., :3].copy()
            composite2[mask] = target3[mask]
            out["edits"]["%s@%s" % (e["material"], atlas)]["second_layer"] = {
                "inside_mask_target": {"psnr": round(p2_in, 3), "max_abs": m2_in},
                "outside_mask_original": {"psnr": round(p2_out, 3), "max_abs": m2_out},
                "outside_band_0_4": {"psnr": round(p2_band, 3), "max_abs": m2_band},
                "outside_rest": {"psnr": round(p2_rest, 3), "max_abs": m2_rest},
                "seams_patched": _seam_steps(pat3),
                "seams_target": _seam_steps(target3),
                "seams_composite": _seam_steps(composite2),
                "qp_byte": 5,
            }
    # neighbours: all rects that share a page at any mip with an edited rect,
    # excluding rects that are themselves edited
    src_edits = [e for e in edits if e.get("source") is not None]
    edited_rects = {tuple(e["rect"]) for e in edits}
    vmtr = A.load_vmtr()
    if edited_rects:
        for name, r in vmtr.get(atlas, {}).items():
            nrect = (r["x"], r["y"], r["w"], r["h"])
            if nrect in edited_rects:
                continue
            shared_mips = []
            for mip in range(7):
                for key in [k for e in edits for k in M.vb.pages(e["rect"])
                            if k[0] == mip]:
                    x0, x1, y0, y1 = M.vb.page_range_mip(mip, nrect)
                    if x0 <= key[1] <= x1 and y0 <= key[2] <= y1:
                        shared_mips.append(mip)
                        break
            if not shared_mips:
                continue
            try:
                rows = {}
                for mip in sorted(set(shared_mips)):
                    orig_rgb, _ = M.decode_rect_rgb(atlas, nrect, mip, emu=emu)
                    pat = _decode_rect_from_reader(nrect, mip, by,
                                                   read_patched, emu)
                    p, mx = _psnr(pat, orig_rgb, None)
                    d = np.abs(pat.astype(np.int16) -
                               orig_rgb.astype(np.int16))
                    ny, nx = nrect[1] >> mip, nrect[0] >> mip
                    yy, xx = np.mgrid[0:d.shape[0], 0:d.shape[1]]
                    in_rect = np.zeros(d.shape[:2], bool)
                    for e in src_edits:
                        ox = e["rect"][0] >> mip
                        oy = e["rect"][1] >> mip
                        rw = -(-e["rect"][2] // (1 << mip))
                        rh = -(-e["rect"][3] // (1 << mip))
                        in_rect |= (((ny + yy) >= oy) &
                                    ((ny + yy) < oy + rh) &
                                    ((nx + xx) >= ox) &
                                    ((nx + xx) < ox + rw))
                    own = d[~in_rect]
                    sh = d[in_rect]
                    rows[str(mip)] = {
                        "psnr": round(p, 3), "max_abs": mx,
                        "max_abs_own_art": int(own.max()) if own.size else 0,
                        "max_abs_shared": int(sh.max()) if sh.size else 0,
                        "changed_pixels": int((d.max(2) > 0).sum()),
                    }
                out["neighbours"][name] = {
                    "rect": list(nrect), "mips": rows,
                    "max_abs": max(v["max_abs"] for v in rows.values()),
                    "max_abs_own_art": max(v["max_abs_own_art"]
                                           for v in rows.values()),
                }
            except Exception as ex:
                out["neighbours"][name] = {"error": str(ex)}
    # co-tenant on a shared page that is itself an edit (clothes + tools mip 6)
    for e in edits:
        if e.get("source") is None:
            continue
        for e2 in edits:
            if e2.get("tiles") is None:
                continue
            for key in M.vb.pages(e["rect"]):
                if key[0] not in (6,):
                    continue
                x0, x1, y0, y1 = M.vb.page_range_mip(key[0], e2["rect"])
                if not (x0 <= key[1] <= x1 and y0 <= key[2] <= y1):
                    continue
                # compare the patched page with the prebuilt-tile-only page,
                # outside the source edit's mask
                rec = by.get(key)
                if rec is None:
                    continue
                tile = M.load_tile(e2["tiles"], key[0], key[1], key[2])
                if tile is None:
                    continue
                base = M.page_slot_from_tile(atlas, M.read_record(
                    atlas, rec), tile, 100, emu)
                patched_rec = read_patched(rec)
                pat_slot = np.frombuffer(emu.decode_page(patched_rec),
                                         np.uint8).reshape(6, M.vb.PAGE,
                                                           M.vb.PAGE, 4)[1]
                x0w, y0w = M._page_window(e["rect"], key[0], key[1], key[2])
                H, W = e["masks"][key[0]].shape
                xs = np.arange(M.vb.PAGE)
                ys = np.arange(M.vb.PAGE)
                lx, ly = x0w + xs, y0w + ys
                vx = (lx >= 0) & (lx < W)
                vy = (ly >= 0) & (ly < H)
                m = np.zeros((M.vb.PAGE, M.vb.PAGE), bool)
                if vx.any() and vy.any():
                    m[np.ix_(ys[vy], xs[vx])] = e["masks"][key[0]][
                        np.ix_(ly[vy], lx[vx])]
                d = np.abs(pat_slot.astype(np.int16) - base.astype(np.int16))
                # split: co-tenant rect (its own art) vs the tools rect near
                # the edit (encoder lapping) vs the rest of the page
                x0c, y0c = M._page_window(e2["rect"], key[0], key[1], key[2])
                rwc = -(-e2["rect"][2] // (1 << key[0]))
                rhc = -(-e2["rect"][3] // (1 << key[0]))
                cl = np.zeros((M.vb.PAGE, M.vb.PAGE), bool)
                cl[np.clip(-y0c, 0, M.vb.PAGE):np.clip(-y0c + rhc, 0, M.vb.PAGE),
                   np.clip(-x0c, 0, M.vb.PAGE):np.clip(-x0c + rwc, 0, M.vb.PAGE)] = True
                x0t, y0t = M._page_window(e["rect"], key[0], key[1], key[2])
                rwt = -(-e["rect"][2] // (1 << key[0]))
                rht = -(-e["rect"][3] // (1 << key[0]))
                tr = np.zeros((M.vb.PAGE, M.vb.PAGE), bool)
                tr[np.clip(-y0t, 0, M.vb.PAGE):np.clip(-y0t + rht, 0, M.vb.PAGE),
                   np.clip(-x0t, 0, M.vb.PAGE):np.clip(-x0t + rwt, 0, M.vb.PAGE)] = True

                def _mx(region):
                    v = d[region & ~m]
                    return (int(v.max()) if v.size else 0,
                            round(float(v.mean()), 4) if v.size else 0.0)

                own_max, own_mean = _mx(cl)
                near_max, near_mean = _mx(tr & ~cl)
                rest_max, rest_mean = _mx(~tr & ~cl)
                dm = d[~m]
                out["shared"]["%s+%s@%s" % (
                    e["material"], e2["material"], key)] = {
                    "mip": key[0], "page": [key[1], key[2]],
                    "outside_mask_max_abs": int(dm.max()) if dm.size else 0,
                    "outside_mask_mean_abs": round(float(dm.mean()), 4) if dm.size else 0,
                    "own_art_max": own_max,
                    "own_art_mean": own_mean,
                    "tools_near_edit_max": near_max,
                    "tools_near_edit_mean": near_mean,
                    "page_other_max": rest_max,
                    "page_other_mean": rest_mean,
                }
    return out


def _dilate_mask(mask, radius):
    """Binary dilation by a Chebyshev radius (numpy only)."""
    out = mask.copy()
    for _ in range(radius):
        d = out.copy()
        d[1:, :] |= out[:-1, :]
        d[:-1, :] |= out[1:, :]
        d[:, 1:] |= out[:, :-1]
        d[:, :-1] |= out[:, 1:]
        d[1:, 1:] |= out[:-1, :-1]
        d[:-1, :-1] |= out[1:, 1:]
        d[1:, :-1] |= out[:-1, 1:]
        d[:-1, 1:] |= out[1:, :-1]
        out = d
    return out


def _psnr(a, b, sel=None):
    d = a.astype(np.float64) - b.astype(np.float64)
    if sel is not None:
        if not sel.any():
            return 99.0, 0
        d = d[sel]
    mse = (d * d).mean()
    return (99.0 if mse == 0 else 10.0 * np.log10(255.0 * 255.0 / mse),
            int(np.abs(d).max()) if d.size else 0)


def _seam_steps(rgb, step=120):
    h, w = rgb.shape[:2]
    vmax = vmean = hmax = hmean = 0.0
    for x in range(step, w, step):
        d = np.abs(rgb[:, x - 1].astype(np.int16) - rgb[:, x].astype(np.int16))
        vmax = max(vmax, float(d.max()))
        vmean = max(vmean, float(d.mean()))
    for y in range(step, h, step):
        d = np.abs(rgb[y - 1, :].astype(np.int16) - rgb[y, :].astype(np.int16))
        hmax = max(hmax, float(d.max()))
        hmean = max(hmean, float(d.mean()))
    return {"v_max": vmax, "v_mean": round(vmean, 3),
            "h_max": hmax, "h_mean": round(hmean, 3)}


def _decode_rect_from_reader(rect, mip, by, reader, emu):
    import vt_page_builder as vb
    rx, ry, rw, rh = rect
    px0, px1, py0, py1 = vb.page_range_mip(mip, rect)
    n = vb.CORE
    mosaic = np.zeros(((py1 - py0 + 1) * n, (px1 - px0 + 1) * n, 4), np.uint8)
    for py in range(py0, py1 + 1):
        for px in range(px0, px1 + 1):
            r = by.get((mip, px, py))
            if r is None:
                continue
            out = emu.decode_page(reader(r))
            a = np.frombuffer(out, np.uint8).reshape(6, vb.PAGE, vb.PAGE, 4)
            core = a[1, vb.BORDER:vb.PAGE - vb.BORDER,
                     vb.BORDER:vb.PAGE - vb.BORDER]
            Y0, X0 = (py - py0) * n, (px - px0) * n
            mosaic[Y0:Y0 + n, X0:X0 + n] = core
    ow, oh = -(-rw // (1 << mip)), -(-rh // (1 << mip))
    cx, cy = (rx >> mip) - px0 * n, (ry >> mip) - py0 * n
    import vt_extract
    return vt_extract.make_diffuse(mosaic[cy:cy + oh, cx:cx + ow])


# ---------------------------------------------------------------------------
def build_profile(prof, out_dir, stock=None):
    report = A.load_mesh_report()
    chapters, edits_by_atlas, masks = expand_edits(prof, report=report)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    import tew_page_emu
    import tew_page_encoder as enc
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    huff, base_tables = enc.load_game_tables(str(config.EXE))
    result = {"profile": prof.get("name") or Path(prof["_path"]).stem,
              "chapters": chapters, "atlases": {}, "masks": masks,
              "created": time.strftime("%Y-%m-%dT%H:%M:%S")}
    plans = {}
    atlas_files = {}
    backups = {}
    for atlas in chapters:
        if atlas not in edits_by_atlas:
            continue
        path = Path(config.VT_DIR) / (atlas + "_vmtr.pages")
        if not path.is_file():
            raise ModError("atlas not found: %s" % path)
        print("[%s] planning ..." % atlas, flush=True)
        plan = plan_atlas(prof, atlas, edits_by_atlas[atlas], huff, base_tables,
                          emu)
        plans[atlas] = plan
        atlas_files[atlas] = str(path)
        backups[atlas] = backup_kind(prof, atlas)
    space = check_free_space(atlas_files, {a: {"new_size": plans[a]["total"],
                                              "delta_estimate": plans[a]["stats"]["delta_estimate"]}
                                           for a in plans}, backups)
    result["space"] = space
    for atlas, plan in plans.items():
        print("[%s] writing patched copy ..." % atlas, flush=True)
        patched = out_dir / (atlas + "_vmtr.pages")
        P.write_repacked(plan["path"], str(patched), plan["recs"],
                         plan["new_off"], plan["new_size"], plan["repl"], set())
        P.verify_repacked(str(patched), plan["recs"], plan["new_off"],
                          plan["new_size"])
        sha = M.sha256_file(patched)
        ver = verify_rects(atlas, plan, edits_by_atlas[atlas],
                           None, str(patched), emu)
        entry = dict(plan["stats"])
        entry["patched"] = str(patched)
        entry["patched_sha256"] = sha
        entry["verify"] = ver
        entry["edit_summary"] = [
            {"material": e["material"], "rect": list(e["rect"]),
             "tiles": e.get("tiles"), "source": (e.get("report") or {}).get("source"),
             "mask_pixels": int(e["mask"].sum()) if e.get("mask") is not None else None,
             "mask_report": e.get("report")}
            for e in edits_by_atlas[atlas]]
        result["atlases"][atlas] = entry
        print("[%s] %d records, %+d bytes, sha %s" % (
            atlas, entry["replacements"], entry["growth"], sha[:12]), flush=True)
    save_json(out_dir / "build_report.json", result)
    print("build report:", out_dir / "build_report.json")
    return result


# ---------------------------------------------------------------------------
def _require_stock_atlases(action):
    """Refuse a stock-relative action while a real atlas install exists.

    ``build``/``self-test``/``preflight`` read the live atlases as the original.
    If a real install is present they would build on top of it, and preflight
    would record the patched shas as "stock".  Uninstall first.
    """
    if STOCK_OVERRIDE:
        return
    m = load_json(MANIFEST)
    state = str((m or {}).get("state") or "")
    if state.startswith(("installed", "partial")):
        raise ModError(
            "%s needs stock atlases, but an install is present (%s). Run "
            "uninstall first, then preflight." % (action, state))


def cmd_preflight(args):
    _require_stock_atlases("preflight")
    prof = apply_chapter_args(load_profile(args.profile), args)
    chapters = selected_atlases(prof)
    root = Path(args.game_root or config.GAME_ROOT)
    rows = {}
    for atlas in chapters:
        p = atlas_file(root, atlas)
        if not p.is_file():
            raise ModError("missing atlas: %s" % p)
        h = M.sha256_file(p)
        rows[atlas] = {"sha256": h, "size": os.path.getsize(p),
                       "path": str(p)}
        print("%-28s %s %d" % (atlas, h[:16], os.path.getsize(p)))
    save_json(STOCK, {"game_root": str(root), "atlases": rows,
                      "created": time.strftime("%Y-%m-%dT%H:%M:%S")})
    print("wrote", STOCK)
    return 0


def cmd_build(args):
    _require_stock_atlases("build")
    prof = apply_chapter_args(load_profile(args.profile), args)
    stock = load_json(STOCK)
    if stock is None:
        raise ModError("run preflight first (%s)" % STOCK)
    result = build_profile(prof, args.out, stock)
    return 0


def _manifest_entry(atlas, plan, original_sha, original_size, patched_sha,
                    backup_path, backup_kind, edits, masks, ver):
    return {
        "atlas": atlas,
        "path": plan["path"],
        "original_sha256": original_sha,
        "original_size": original_size,
        "patched_sha256": patched_sha,
        "patched_size": plan["total"],
        "backup": str(backup_path),
        "backup_kind": backup_kind,
        "records": len(plan["recs"]),
        "replacements": len(plan["repl"]),
        "overlap_pages": plan["stats"].get("overlap_page_list", []),
        "edits": edits,
        "masks": masks,
        "verify": ver,
    }


# ---------------------------------------------------------------------------
def cmd_install(args):
    prof = apply_chapter_args(load_profile(args.profile), args)
    stock = load_json(args.stock or STOCK)
    if stock is None:
        raise ModError("no stock shas; run preflight first")
    root = Path(args.game_root or config.GAME_ROOT)
    exe = root / "EvilWithin.exe"
    if not exe.is_file():
        raise ModError("EvilWithin.exe not found under %s" % root)
    exe_sha = M.sha256_file(exe)
    if exe_sha != P.EXPECTED_EXE_SHA256:
        raise ModError("unexpected exe build: %s" % exe_sha)
    report = A.load_mesh_report()
    chapters, edits_by_atlas, masks = expand_edits(prof, report=report)
    import tew_page_emu
    import tew_page_encoder as enc
    emu = tew_page_emu.Emu(str(config.EXE))
    emu.init_statics()
    huff, base_tables = enc.load_game_tables(str(config.EXE))
    old_vt = config.VT_DIR
    config.VT_DIR = root / "virtualtextures"
    plans = {}
    backups = {}
    originals = {}
    patched_shas = {}
    vers = {}
    existing = load_json(MANIFEST)
    existing_files = (existing or {}).get("files", {})
    try:
        for atlas in chapters:
            if atlas not in edits_by_atlas:
                continue
            p = atlas_file(root, atlas)
            if not p.is_file():
                raise ModError("missing atlas: %s" % p)
            got = M.sha256_file(p)
            ent = existing_files.get(atlas)
            want = stock["atlases"].get(atlas, {}).get("sha256")
            orig_sha = want or (ent or {}).get("original_sha256")
            if orig_sha and got == orig_sha:
                originals[atlas] = {"sha256": orig_sha,
                                    "size": os.path.getsize(p)}
                plan = plan_atlas(prof, atlas, edits_by_atlas[atlas], huff,
                                  base_tables, emu)
                plan["path"] = str(p)
                plans[atlas] = plan
                backups[atlas] = backup_kind(prof, atlas)
            elif ent and got == ent.get("patched_sha256"):
                # resume: this atlas is already patched by this install
                originals[atlas] = {
                    "sha256": ent.get("original_sha256") or orig_sha,
                    "size": ent.get("original_size") or os.path.getsize(p)}
                patched_shas[atlas] = got
                vers[atlas] = ent.get("verify")
                backups[atlas] = ent.get("backup_kind") or backup_kind(prof, atlas)
            elif want and got != want:
                raise ModError("%s is not original (%s != %s); run uninstall first"
                               % (atlas, got, want))
            else:
                raise ModError("%s is neither original nor this install's "
                               "patched file (%s); run uninstall first"
                               % (atlas, got))
        space = check_free_space({a: plans[a]["path"] for a in plans},
                                 {a: {"new_size": plans[a]["total"],
                                      "delta_estimate": plans[a]["stats"]["delta_estimate"]}
                                  for a in plans}, backups)
        print("free space: need %.2f GB, free %.2f GB" % (
            space["need"] / 1e9, space["free"] / 1e9))
        preflight_writable([str(atlas_file(root, a)) for a in chapters
                            if a in edits_by_atlas], "install")
        if existing and existing.get("installed") is False:
            raise ModError("a manifest from a previous uninstall exists (%s); "
                           "run status or remove it" % MANIFEST)
        if args.dry_run:
            print("DRY RUN: nothing written")
            return 0
        # write every new temp before touching a single target
        try:
            for atlas, plan in plans.items():
                p = Path(plan["path"])
                tmp = Path(str(p) + ".acc.tmp")
                cleanup_own_temps(p)
                print("[%s] writing temp ..." % atlas, flush=True)
                P.write_repacked(str(p), str(tmp), plan["recs"], plan["new_off"],
                                 plan["new_size"], plan["repl"], set())
                P.verify_repacked(str(tmp), plan["recs"], plan["new_off"],
                                  plan["new_size"])
                patched_shas[atlas] = M.sha256_file(tmp)
                vers[atlas] = verify_rects(atlas, plan, edits_by_atlas[atlas],
                                           None, str(tmp), emu)
        except Exception:
            for plan in plans.values():
                cleanup_own_temps(plan["path"])
            raise
        if not plans:
            print("already installed")
            return 0
        m = existing if (existing and existing.get("installed")) else {
            "installed": True, "profile": prof.get("name"),
            "created": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "game_root": str(root), "files": {}, "masks": masks}
        m["state"] = "partial"
        m["installed"] = True
        m["profile"] = prof.get("name") or m.get("profile")
        m["masks"] = masks
        save_json(MANIFEST, m)
        patched_this_run = []
        try:
            for atlas in sorted(plans):
                plan = plans[atlas]
                p = Path(plan["path"])
                tmp = Path(str(p) + ".acc.tmp")
                bpath = Path(str(p) + (".acc.bak" if backups[atlas] == "full"
                                       else ".accdelta"))
                if bpath.exists():
                    if backups[atlas] == "full" and \
                            M.sha256_file(bpath) != originals[atlas]["sha256"]:
                        raise ModError("existing backup %s is not the original"
                                       % bpath)
                elif backups[atlas] == "full":
                    print("[%s] backup (full) ..." % atlas, flush=True)
                    shutil.copy2(p, bpath)
                    if M.sha256_file(bpath) != originals[atlas]["sha256"]:
                        raise ModError("full backup hash mismatch")
                else:
                    print("[%s] backup (reverse delta) ..." % atlas, flush=True)
                    info = atlas_delta.make_delta(
                        str(p), plan["recs"], plan["new_off"],
                        plan["new_size"], plan["repl"], str(bpath),
                        original_sha=originals[atlas]["sha256"],
                        patched_sha=patched_shas[atlas])
                    print("[%s] delta %d bytes (full would be %d)" % (
                        atlas, info["delta_bytes"], info["full_bytes"]))
                    check = Path(str(p) + ".accdelta.check")
                    if check.exists():
                        check.unlink()
                    atlas_delta.restore_delta(str(tmp), str(bpath), str(check))
                    if M.sha256_file(check) != originals[atlas]["sha256"]:
                        raise ModError("delta restore self-check failed")
                    check.unlink()
                os.replace(tmp, p)
                patched_this_run.append((atlas, bpath, backups[atlas]))
                if M.sha256_file(p) != patched_shas[atlas]:
                    raise ModError("swap did not land for %s" % atlas)
                entry = _manifest_entry(
                    atlas, plan, originals[atlas]["sha256"],
                    originals[atlas]["size"], patched_shas[atlas], bpath,
                    backups[atlas], [
                        {"material": e["material"], "rect": list(e["rect"]),
                         "tiles": e.get("tiles"),
                         "source": (e.get("report") or {}).get("source"),
                         "mask_pixels": int(e["mask"].sum())
                         if e.get("mask") is not None else None,
                         "mask_report": e.get("report")}
                        for e in edits_by_atlas[atlas]],
                    masks, vers[atlas])
                m["files"][atlas] = entry
                save_json(MANIFEST, m)
                print("[%s] installed, sha %s" % (
                    atlas, patched_shas[atlas][:12]), flush=True)
            m["state"] = "installed"
            save_json(MANIFEST, m)
            print("installed:", ", ".join(sorted(m["files"])))
            return 0
        except Exception:
            print("install failed; rolling back this run", file=sys.stderr)
            for atlas, b, kind in reversed(patched_this_run):
                p = Path(plans[atlas]["path"])
                try:
                    preflight_writable([str(p)], "roll back")
                    rb = Path(str(p) + ".acc.rollback.tmp")
                    if b.exists():
                        if kind == "full":
                            shutil.copy2(b, rb)
                        else:
                            atlas_delta.restore_delta(str(p), str(b), str(rb))
                        os.replace(rb, p)
                    if M.sha256_file(p) != originals[atlas]["sha256"]:
                        raise ModError("rollback did not land")
                    if b.exists():
                        b.unlink()
                    m["files"].pop(atlas, None)
                except Exception as ex:
                    print("rollback failed for %s: %s (target left patched, "
                          "backup and manifest kept)" % (p, ex), file=sys.stderr)
            for atlas, plan in plans.items():
                cleanup_own_temps(plan["path"])
                if atlas in m.get("files", {}):
                    continue
                # no manifest entry: target must be original; drop an orphan backup
                p = Path(plan["path"])
                if M.sha256_file(p) != originals[atlas]["sha256"]:
                    continue
                b = Path(str(p) + (".acc.bak" if backups[atlas] == "full"
                                   else ".accdelta"))
                if b.exists():
                    b.unlink()
            if m.get("files"):
                m["installed"] = True
                m["state"] = "partial"
                save_json(MANIFEST, m)
                print("install incomplete: each target is fully original or "
                      "fully patched; close the game and rerun install.",
                      file=sys.stderr)
            else:
                m["installed"] = False
                m["state"] = "rolled-back"
                save_json(MANIFEST, m)
                try:
                    os.remove(MANIFEST)
                except OSError:
                    pass
                print("install rolled back to original", file=sys.stderr)
            raise
    finally:
        config.VT_DIR = old_vt


# ---------------------------------------------------------------------------
def cmd_status(args):
    mpath = Path(args.manifest or MANIFEST)
    m = load_json(mpath)
    if not m:
        stray = sorted(Path(config.VT_DIR).glob("*.acc*"))
        if stray:
            print("status: no manifest, but stray files exist:")
            for p in stray:
                print("  ", p)
            print("   check the atlases are stock before removing them")
            return 1
        print("status: not installed")
        return 0
    files = m.get("files") or {}
    if not files:
        print("status: manifest has no files (state %s)" % m.get("state"))
        return 0
    ok = True
    states = []
    for atlas, e in sorted(files.items()):
        p = Path(e["path"])
        cur = M.sha256_file(p) if p.is_file() else None
        if cur == e.get("original_sha256"):
            state = "original"
        elif cur == e.get("patched_sha256"):
            state = "installed"
        else:
            state = "MISMATCH"
            ok = False
        b = Path(e["backup"])
        bok = b.is_file()
        if state == "installed" and not bok:
            ok = False
        extra = []
        rt = Path(str(p) + ".acc.restore.tmp")
        if rt.exists():
            rs = M.sha256_file(rt)
            if rs == e.get("original_sha256"):
                extra.append("restore-tmp=original")
            elif rs == e.get("patched_sha256"):
                extra.append("restore-tmp=patched")
            else:
                extra.append("restore-tmp=UNKNOWN")
            ok = False
        for suffix in (".acc.tmp", ".acc.rollback.tmp", ".accdelta.check"):
            if Path(str(p) + suffix).exists():
                extra.append(suffix[1:] + "=present")
                ok = False
        print("%-28s %-10s backup %-7s %s" % (
            atlas, state, "ok" if bok else "MISSING", " ".join(extra)))
        states.append(state)
    if all(s == "original" for s in states):
        print("result: original (rerun uninstall to clean the backups)")
    elif all(s == "installed" for s in states):
        print("result:", "ok" if ok else "BROKEN")
    else:
        print("result: partial (rerun uninstall to finish)")
    print("manifest state:", m.get("state") or m.get("installed"))
    return 0 if ok else 1


def cmd_uninstall(args):
    mpath = Path(args.manifest or MANIFEST)
    m = load_json(mpath)
    if not m or not (m.get("files") or {}):
        print("uninstall: not installed")
        return 0
    entries = m["files"]
    need = []
    for atlas, e in sorted(entries.items()):
        p = Path(e["path"])
        if not p.is_file():
            raise ModError("atlas missing: %s" % p)
        cur = M.sha256_file(p)
        if cur == e.get("original_sha256"):
            continue
        if cur != e.get("patched_sha256"):
            raise ModError("%s is neither original nor patched (%s); refusing"
                           % (atlas, cur))
        b = Path(e["backup"])
        tmp = Path(str(p) + ".acc.restore.tmp")
        valid_tmp = tmp.is_file() and M.sha256_file(tmp) == e["original_sha256"]
        if not b.is_file() and not valid_tmp:
            raise ModError("backup missing for %s; cannot restore (no valid "
                           "leftover restore temp)" % atlas)
        need.append(atlas)
    try:
        if need:
            preflight_writable([entries[a]["path"] for a in need], "uninstall")
        for atlas in need:
            e = entries[atlas]
            p = Path(e["path"])
            tmp = Path(str(p) + ".acc.restore.tmp")
            if tmp.is_file() and M.sha256_file(tmp) == e["original_sha256"]:
                print("[%s] using leftover restore temp" % atlas, flush=True)
            else:
                cleanup_own_temps(p)
                if e["backup_kind"] == "full":
                    shutil.copy2(e["backup"], tmp)
                    if M.sha256_file(tmp) != e["original_sha256"]:
                        tmp.unlink()
                        raise ModError("restore temp hash mismatch for %s" % atlas)
                else:
                    atlas_delta.restore_delta(str(p), e["backup"], str(tmp))
            os.replace(tmp, p)
            if M.sha256_file(p) != e["original_sha256"]:
                raise ModError("restore did not land for %s" % atlas)
            print("[%s] restored %s" % (atlas, e["original_sha256"][:12]))
        # all targets are verified original; only now drop the backups
        if args.keep_backup:
            m["state"] = "uninstalled-keep"
            save_json(mpath, m)
            print("uninstalled; backups kept (--keep-backup)")
            return 0
        for atlas, e in entries.items():
            b = Path(e["backup"])
            if b.exists():
                b.unlink()
            cleanup_own_temps(e["path"])
        m["installed"] = False
        m["state"] = "uninstalled"
        save_json(mpath, m)
        try:
            os.remove(mpath)
        except OSError:
            pass
        print("uninstall complete")
        return 0
    except Exception:
        for atlas, e in entries.items():
            cleanup_own_temps(e["path"])
        m["installed"] = True
        m["state"] = "partial"
        save_json(mpath, m)
        print("uninstall incomplete: each target is fully original or fully "
              "patched; close the game and rerun uninstall.", file=sys.stderr)
        raise


# ---------------------------------------------------------------------------
def cmd_self_test(args):
    _require_stock_atlases("self-test")
    prof = apply_chapter_args(load_profile(args.profile), args)
    chapters = selected_atlases(prof)
    root = WORK / "selftest"
    stock = root / "stock"
    build = root / "build"
    sandbox = root / "sandbox"
    for d in (stock, build, sandbox):
        if d.exists():
            shutil.rmtree(d)
        d.mkdir(parents=True)
    # the installer's exe build check needs a copy of the retail exe
    shutil.copy2(Path(config.GAME_ROOT) / "EvilWithin.exe",
                 sandbox / "EvilWithin.exe")
    rows = {}
    for atlas in chapters:
        src = Path(config.VT_DIR) / (atlas + "_vmtr.pages")
        if not src.is_file():
            raise ModError("source atlas missing: %s" % src)
        dst = sandbox / "virtualtextures" / (atlas + "_vmtr.pages")
        dst.parent.mkdir(parents=True, exist_ok=True)
        print("copy %s -> %s" % (src, dst), flush=True)
        shutil.copy2(src, dst)
        rows[atlas] = {"sha256": M.sha256_file(dst),
                       "size": os.path.getsize(dst), "path": str(dst)}
    for vm in Path(config.VT_DIR).glob("*.vmtr"):
        shutil.copy2(vm, sandbox / "virtualtextures" / vm.name)
    save_json(STOCK.with_suffix(".selftest.json"),
              {"game_root": str(sandbox), "atlases": rows})
    # build from the copies: point the profile's atlas root at the sandbox
    old_vt = config.VT_DIR
    config.VT_DIR = sandbox / "virtualtextures"
    try:
        result = build_profile(prof, build)
        # sandbox install
        args2 = argparse.Namespace(profile=args.profile, game_root=str(sandbox),
                                   stock=str(STOCK.with_suffix(".selftest.json")),
                                   dry_run=False)
        # swap the manifest path into the sandbox
        global MANIFEST
        old_manifest = MANIFEST
        MANIFEST = root / "manifest.json"
        try:
            cmd_install(args2)
            cmd_status(argparse.Namespace(manifest=str(MANIFEST)))
            # leftover restore temp: status flags it, uninstall completes
            man = load_json(MANIFEST)
            ce = man["files"]["common"]
            lt = Path(ce["path"] + ".acc.restore.tmp")
            try:
                os.link(ce["backup"], lt)
            except OSError:
                shutil.copy2(ce["backup"], lt)
            print("self-test: leftover restore temp", lt, flush=True)
            if cmd_status(argparse.Namespace(manifest=str(MANIFEST))) == 0:
                raise ModError("status did not flag the leftover restore temp")
            cmd_uninstall(argparse.Namespace(manifest=str(MANIFEST),
                                             keep_backup=False))
            for atlas, row in rows.items():
                got = M.sha256_file(sandbox / "virtualtextures" /
                                    (atlas + "_vmtr.pages"))
                if got != row["sha256"]:
                    raise ModError("leftover-temp restore mismatch for %s" % atlas)
            # reinstall, then lock one target and prove uninstall refuses up front
            cmd_install(args2)
            man = load_json(MANIFEST)
            lock_atlas = ("Inner_Recesses" if "Inner_Recesses" in man["files"]
                          else sorted(man["files"])[0])
            lock = _hold_no_delete_lock(man["files"][lock_atlas]["path"])
            refused = False
            try:
                cmd_uninstall(argparse.Namespace(manifest=str(MANIFEST),
                                                 keep_backup=False))
            except ModError as ex:
                refused = True
                print("self-test: locked uninstall refused:", ex, flush=True)
            finally:
                _release_lock(lock)
            if not refused:
                raise ModError("uninstall did not refuse a locked target")
            for atlas, e in man["files"].items():
                if M.sha256_file(e["path"]) != e["patched_sha256"]:
                    raise ModError("locked uninstall changed %s" % atlas)
            cmd_uninstall(argparse.Namespace(manifest=str(MANIFEST),
                                             keep_backup=False))
        finally:
            MANIFEST = old_manifest
        # verify original shas
        for atlas, row in rows.items():
            got = M.sha256_file(sandbox / "virtualtextures" / (atlas + "_vmtr.pages"))
            if got != row["sha256"]:
                raise ModError("self-test restore mismatch for %s" % atlas)
        # a passing self-test removes its large temporary atlas copies; the small
        # manifests and reports stay for inspection
        freed = 0
        for pattern in ("*.pages", "*.acc.tmp", "*.acc.restore.tmp",
                        "*.accdelta.check", "EvilWithin.exe"):
            for p in root.rglob(pattern):
                try:
                    freed += p.stat().st_size
                    p.unlink()
                except OSError:
                    pass
        print("self-test: removed %.2f GB of temporary atlas copies"
              % (freed / (1 << 30)))
        print("SELF-TEST PASS: build, install, status, leftover temp, locked "
              "refusal, uninstall, restore shas")
        return 0
    finally:
        config.VT_DIR = old_vt


# ---------------------------------------------------------------------------
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("preflight")
    p.add_argument("--profile", required=True)
    p.add_argument("--game-root", default=None)
    add_chapter_args(p)
    p.set_defaults(func=cmd_preflight)
    p = sub.add_parser("build")
    p.add_argument("--profile", required=True)
    p.add_argument("--out", required=True)
    add_chapter_args(p)
    p.add_argument("--stock-dir", default=None,
                   help="virtualtextures folder with the stock atlases "
                        "(build while a real install exists, without touching it)")
    p.set_defaults(func=cmd_build)
    p = sub.add_parser("install")
    p.add_argument("--profile", required=True)
    p.add_argument("--game-root", default=None)
    p.add_argument("--stock", default=None)
    p.add_argument("--dry-run", action="store_true")
    add_chapter_args(p)
    p.set_defaults(func=cmd_install)
    p = sub.add_parser("status")
    p.add_argument("--manifest", default=None)
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("uninstall")
    p.add_argument("--manifest", default=None)
    p.add_argument("--keep-backup", action="store_true")
    p.set_defaults(func=cmd_uninstall)
    p = sub.add_parser("self-test")
    p.add_argument("--profile", required=True)
    add_chapter_args(p)
    p.add_argument("--stock-dir", default=None,
                   help="virtualtextures folder with the stock atlases "
                        "(self-test while a real install exists, without touching it)")
    p.set_defaults(func=cmd_self_test)
    a = ap.parse_args(argv)
    global STOCK_OVERRIDE
    if getattr(a, "stock_dir", None):
        config.VT_DIR = Path(a.stock_dir)
        STOCK_OVERRIDE = True
        print("using stock reference", config.VT_DIR, flush=True)
    try:
        return a.func(a)
    except ModError as e:
        print("ERROR:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
