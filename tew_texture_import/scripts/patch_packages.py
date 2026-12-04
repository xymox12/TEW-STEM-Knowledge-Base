#!/usr/bin/env python3
"""Patch the clothes material decl inside the shipped ``.tangoresource`` files.

Eight variants are supported, all written **in place** at the old payload
offset:

    b1   ``usevirtualmapping 1.000000`` -> ``0.000000``
    b2   b1 plus ``virtualpagefilename ""`` -> ``"none"``
    b8   b2 plus redirect the six unshipped maps to shipped textures
    b8b  b8 but the diffuse is BC1 ``hand_p_ng`` instead of the R8 materialmap
    b8c  b8b but ``virtualpagefilename`` stays ``""`` (only b1's edit)
    b8d  b8c plus the R8 ``materialmap`` redirected to a BC1 2D image
    b8e  b8c plus ``usematerialmap 0`` (stop requesting the materialmap)
    b8f  b8c with the ``materialmap`` and ``usematerialmap`` lines removed

b1 keeps the 2405 B text and shrinks the deflate stream by ~75 B.  b2 adds four
bytes (2409 B); b8/b8b replace six image names; b8f deletes two complete lines
and shrinks the text to 2,314 B.  All streams still fit the old slot, so the
entry's ``compSize`` **and** ``uncompSize`` are updated and no other bytes in
the file change.

b8 is a diagnostic, not the final look: it keeps ``usevirtualmapping 0`` but
points ``diffusemap``/``bumpmap``/``specularmap``/``powermap``/``diffusemap2``/
``bumpmap2`` at textures that are already shipped and already used by the
player.  If the batch then completes, the hang was the six unshipped names; if
it still hangs, the non-virtual material path itself is the problem.

b8b changes only b8's diffuse target.  b8 used the materialmap
``pl0000_clothes_i_ng`` (R8, 1024^2, one mip) as the diffuse and that image
request was the only new failure in the B8 diagnostic.  b8b uses
``hand_p_ng``, a BC1 2048^2 full-mip image already in the player batch, and
leaves ``materialmap`` on ``pl0000_clothes_i_ng``.

b8c is b8b with ``virtualpagefilename`` left at the original ``""``: it applies
only b1's ``usevirtualmapping 0`` edit plus b8b's six redirects.  B8/B8b always
also set ``"none"``, and B1 (no ``"none"``) still had the six unshipped names,
so ``"none"`` was never tested on its own.

b8d is b8c with the last unshipped image removed: ``materialmap`` is redirected
from the R8 ``pl0000_clothes_i_ng`` to the BC1 ``hand_sss_mask_ng``.  The B8c
diagnostic showed the unchanged materialmap is still the only new failed
resource in the non-virtual path, and the virtual baseline never even creates
that image resource.

b8e keeps b8c's maps and turns ``usematerialmap`` off instead.  B8d showed the
materialmap slot fails with both the original R8 image and a valid BC1
substitute, so the stop is the request, not the image.  ``usematerialmap 0``
should stop the non-virtual material from asking for it at all.

b8f removes both the ``materialmap`` and ``usematerialmap`` lines.  B8e showed
``usematerialmap`` does not gate the request, so the only way to remove the
request with a decl edit is to remove the materialmap key itself.  The six
ordinary image keys stay, redirected as in b8c.

Why the package and not a loose file: ``productionMode`` is 3, so the resource
loader tries the package first and only falls back to a loose file when the
package has no such entry (``FUN_140084d90``).  A loose ``.decl`` therefore
never overrides a shipped one.

Which copy wins: the loader keeps an 8-slot package array and searches it from
the last slot down (``FUN_1400866d0``).  The current map's ``.tangoresource``
is slot 6 and the ``p1`` patch package is slot 7; ``p1`` has no clothes entries,
so the map package's copy is the one used.  Every package that holds the entry
is patched by default, so the result does not depend on which chapter is
loaded or on a decl still cached from an earlier map.

Usage:
    python scripts/patch_packages.py install --dry-run --variant b8
    python scripts/patch_packages.py install --variant b8
    python scripts/patch_packages.py status
    python scripts/patch_packages.py uninstall
    python scripts/patch_packages.py self-test --variant b8
    python scripts/patch_packages.py install --replace-bimage <entry> \
        --payload <file> [--stack]

Payload mode replaces one image entry in every package that holds it.  With
``--stack`` it installs on top of a variant that is already installed and
keeps that variant's original backup, so a single ``uninstall`` restores the
pristine packages (used by the magenta decl-binding probe).

Safety:
    * the game root must be the retail install named in ALLOWED_GAME_ROOT;
    * ``EvilWithin.exe`` must match EXPECTED_EXE_SHA256;
    * each original package is copied to the backup folder and hashed first;
    * a patched file is written to a temp name, verified, then swapped in;
    * ``uninstall`` refuses unless the installed file hashes to what install
      wrote, and then checks the restored file against the original hash.
"""
import argparse
import hashlib
import json
import os
import shutil
import struct
import sys
import time
import zlib
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

MAGIC = b"\x23\x94\xab\xcd"
ALLOWED_GAME_ROOTS = [str(config.LIVE_GAME)]  # from TEW_LIVE_GAME, not hardcoded
EXPECTED_EXE_SHA256 = "6310988039db58fc27dca9c8e6ac00cb45c898da38bfccbb00898fa56dd414db"

TARGET_NAME = ("generated/decls/material/characters/pl/pl0000/model/texture/"
               "pl00_clothes_c_ng.decl")
LINE_OLD = b"usevirtualmapping\t1.000000"
LINE_NEW = b"usevirtualmapping\t0.000000"
PAGE_OLD = b'virtualpagefilename\t""'
PAGE_NEW = b'virtualpagefilename\t"none"'
USEMM_OLD = b"usematerialmap\t1.000000"
USEMM_NEW = b"usematerialmap\t0.000000"
USEMM_LINE = USEMM_OLD + b"\n"
MATERIALMAP_LINE = (b"materialmap\tcharacters/pl/pl0000/model/texture/"
                    b"pl0000_clothes_i_ng\n")

# b8: six unshipped map names -> shipped textures that the player already
# loads.  The first four targets are already referenced by this decl, so they
# are definitely in the player batch; the two head maps are shipped in every
# chapter package.  The look is wrong on purpose - this test only asks whether
# the load completes when the six names are no longer unshipped.
#
# b8b keeps the same six redirects but fixes the diffuse target: b8 used the
# materialmap (`pl0000_clothes_i_ng`, R8 1024^2, one mip) as the diffuse and
# that image request was the only new failure.  b8b uses `hand_p_ng`, a BC1
# 2048^2 full-mip image that is already in the player batch.
B8_MAPS = [
    (b"characters/pl/pl0000/model/texture/pl0000_Clothes_C_NG",
     b"characters/pl/pl0000/model/texture/pl0000_clothes_i_ng"),
    (b"characters/pl/pl0000/model/texture/pl0000_Clothes_N_NG",
     b"characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng"),
    (b"characters/pl/pl0000/model/texture/pl0000_Clothes_S_NG",
     b"characters/pl/pl0000/model/texture/pl00_clothes_m"),
    (b"characters/pl/pl0000/model/texture/pl0000_Clothes_P_ng",
     b"characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng"),
    (b"characters/pl/pl0000/model/texture/pl00_Clothes_N2",
     b"characters/pl/pl0000/model/texture/pl0000_head_p_ng"),
    (b"characters/pl/pl0000/model/texture/pl00_Clothes_N3",
     b"characters/pl/pl0000/model/texture/pl0000_head_s_ng"),
]

B8B_MAPS = [
    (b"characters/pl/pl0000/model/texture/pl0000_Clothes_C_NG",
     b"characters/pl/pl0000/model/texture/hand_p_ng"),
] + B8_MAPS[1:]

# b8d: the change the B8c diagnostic calls for.  ``materialmap`` is the only
# image resource that is new in the failed list versus the virtual baseline;
# the non-virtual path creates and fails it even though the diffuse was moved
# off it in b8b.  ``hand_sss_mask_ng`` is BC1 2048^2 with 10 mips in all 21
# patched packages and is not otherwise referenced by this decl.
B8D_MAPS = B8B_MAPS + [
    (b"characters/pl/pl0000/model/texture/pl0000_clothes_i_ng",
     b"characters/pl/pl0000/model/texture/hand_sss_mask_ng"),
]

# slot, texture reference, expected kind, note.  The loader's image manager
# checks the bimage format (BC1/BC3) and texture type (2D), not the semantic
# map key; these are load-test stand-ins, so their content is not the slot's
# real kind.  The materialmap is checked as R8 and stays unchanged.
B8B_SLOTS = [
    ("diffusemap", "characters/pl/pl0000/model/texture/hand_p_ng",
     "BC1/BC3 2D", "used as powermap; BC1 2048^2"),
    ("bumpmap", "characters/pl/pl0000/model/texture/pl0000_clothes_sss_mask_ng",
     "BC1/BC3 2D", "used as sssscattermask; BC1 2048^2"),
    ("specularmap", "characters/pl/pl0000/model/texture/pl00_clothes_m",
     "BC1/BC3 2D", "used as spare1map; BC1 256^2 (low-res)"),
    ("powermap", "characters/pl/pl0000/model/texture/pl00_clothes_detail_dt_ng",
     "BC1/BC3 2D", "used as spare2map; BC1 2048^2"),
    ("diffusemap2", "characters/pl/pl0000/model/texture/pl0000_head_p_ng",
     "BC1/BC3 2D", "used as powermap; BC1 2048^2"),
    ("bumpmap2", "characters/pl/pl0000/model/texture/pl0000_head_s_ng",
     "BC1/BC3 2D", "used as specularmap; BC3 2048^2"),
    ("materialmap", "characters/pl/pl0000/model/texture/pl0000_clothes_i_ng",
     "R8 (unchanged)", "the B8 diffuse failure; must stay materialmap"),
]

# b8d redirects the materialmap itself, so it is checked as a normal BC1/BC3
# 2D image instead of as the original R8 slot.
B8D_SLOTS = B8B_SLOTS[:-1] + [
    ("materialmap", "characters/pl/pl0000/model/texture/hand_sss_mask_ng",
     "BC1/BC3 2D", "redirected off the failing R8 materialmap; BC1 2048^2"),
]

# b8e leaves the original materialmap in the decl but sets usematerialmap 0,
# so the image should stay valid but never be requested.
B8E_SLOTS = B8B_SLOTS[:-1] + [
    ("materialmap", "characters/pl/pl0000/model/texture/pl0000_clothes_i_ng",
     "R8 (unchanged)", "unused with usematerialmap 0; kept in the decl"),
]

# b8f removes the materialmap key entirely, so only the six ordinary maps are
# checked.
B8F_SLOTS = B8B_SLOTS[:-1]

VARIANTS = {
    "b1": {
        "label": "usevirtualmapping=0",
        "edits": [(LINE_OLD, LINE_NEW)],
    },
    "b2": {
        "label": "usevirtualmapping=0, virtualpagefilename=none",
        "edits": [(LINE_OLD, LINE_NEW), (PAGE_OLD, PAGE_NEW)],
    },
    "b8": {
        "label": "b2 + six unshipped maps redirected to shipped textures",
        "edits": ([(LINE_OLD, LINE_NEW), (PAGE_OLD, PAGE_NEW)] + B8_MAPS),
    },
    "b8b": {
        "label": "b8 + BC1 hand_p_ng diffuse (materialmap stays R8)",
        "edits": ([(LINE_OLD, LINE_NEW), (PAGE_OLD, PAGE_NEW)] + B8B_MAPS),
    },
    "b8c": {
        "label": "b8b but virtualpagefilename stays \"\" (only usevirtualmapping 0)",
        "edits": ([(LINE_OLD, LINE_NEW)] + B8B_MAPS),
    },
    "b8d": {
        "label": "b8c + materialmap redirected to BC1 hand_sss_mask_ng",
        "edits": ([(LINE_OLD, LINE_NEW)] + B8D_MAPS),
    },
    "b8e": {
        "label": "b8c + usematerialmap 0 (stop requesting the materialmap)",
        "edits": ([(LINE_OLD, LINE_NEW), (USEMM_OLD, USEMM_NEW)] + B8B_MAPS),
    },
    "b8f": {
        "label": "b8c + materialmap and usematerialmap lines removed",
        "edits": ([(LINE_OLD, LINE_NEW)] + B8B_MAPS
                  + [(USEMM_LINE, b""), (MATERIALMAP_LINE, b"")]),
    },
}

BACKUP_DIR = config.WORK / "package_backup"
MANIFEST = BACKUP_DIR / "manifest.json"


# --------------------------------------------------------------------------
# minimal, directory-only package reader (enough to find and read one entry)
# --------------------------------------------------------------------------
class PackageView:
    def __init__(self, path):
        self.path = path
        self._f = open(path, "rb")
        head = self._f.read(4)
        if head != MAGIC:
            raise ValueError("%s: not a .tangoresource (bad magic)" % path)
        name_count = struct.unpack(">I", self._f.read(4))[0]
        pos = 8
        for _ in range(name_count):
            la = struct.unpack("<I", self._f.read(4))[0]
            self._f.read(la)
            lb = struct.unpack("<I", self._f.read(4))[0]
            self._f.read(lb)
            self._f.read(4)
            pos += 4 + la + 4 + lb + 4
        self.dir_end = pos
        self._f.seek(pos)
        self.dir_off, self.dir_size = struct.unpack(">II", self._f.read(8))
        self._f.seek(self.dir_off)
        self.dir = self._f.read(self.dir_size)
        if len(self.dir) != self.dir_size:
            raise ValueError("%s: short directory" % path)
        self.counts = [struct.unpack_from(">I", self.dir, i * 4)[0] for i in range(6)]
        self.u16_end = 24 + (self.counts[3] + self.counts[4]) * 2
        self.dir_field_off = self.dir_end
        self.payload_start = self.dir_end + 8
        try:
            self.entry_off = self._compute_entry_off()
        except ValueError:
            # Fallback for a directory that does not follow the pool layout.
            self.entry_off, self.entries = self._find_entries()
        else:
            self.entries = [struct.unpack_from(">IIII", self.dir,
                                               self.entry_off + i * 16)
                            for i in range(self.counts[0])]
        pool = self.dir[self.u16_end:self.entry_off]
        n = struct.unpack_from(">I", pool, 0)[0]
        pos = 4
        self.strings = []
        for _ in range(n):
            e = pool.find(b"\0", pos)
            if e < 0:
                raise ValueError("%s: unterminated string pool" % path)
            self.strings.append(pool[pos:e].decode("latin-1"))
            pos = e + 1

    def _compute_entry_off(self):
        """Entry table offset from the string-pool layout (no gap heuristic)."""
        n = self.counts[0]
        if n <= 0 or self.u16_end + 4 > len(self.dir):
            raise ValueError("%s: no entry table" % self.path)
        cnt = struct.unpack_from(">I", self.dir, self.u16_end)[0]
        pos = self.u16_end + 4
        for _ in range(cnt):
            e = self.dir.find(b"\0", pos)
            if e < 0:
                raise ValueError("%s: unterminated string pool" % self.path)
            pos = e + 1
        if pos + n * 16 > len(self.dir):
            raise ValueError("%s: entry table past directory" % self.path)
        lo = self.payload_start
        hi = self.dir_off
        prev = None
        for i in range(n):
            a, b, c, e = struct.unpack_from(">IIII", self.dir, pos + i * 16)
            if c == 0 or c > e or e > 0x40000000 or a > 0x400000:
                raise ValueError("%s: bad entry %d" % (self.path, i))
            if b < lo or b + c > hi:
                raise ValueError("%s: entry %d offset out of range"
                                 % (self.path, i))
            if prev is not None and b < prev:
                raise ValueError("%s: entry table not sorted at %d"
                                 % (self.path, i))
            prev = b + c
        return pos

    def _find_entries(self):
        blk = self.dir
        n = self.counts[0]
        lo = self.dir_end + 8
        hi = self.dir_off
        if n <= 0 or n * 16 > len(blk):
            return 0, []
        last = len(blk) - n * 16
        for off in range(0, last + 1):
            prev = None
            ok = True
            for i in range(n):
                a, b, c, e = struct.unpack_from(">IIII", blk, off + i * 16)
                if c == 0 or c > e or e > 0x40000000 or a > 0x400000:
                    ok = False
                    break
                if not (lo <= b < hi) or b + c > hi + 0x1000:
                    ok = False
                    break
                if prev is not None and (b < prev or b - prev > 0x1000):
                    ok = False
                    break
                prev = b + c
            if ok:
                return off, [struct.unpack_from(">IIII", blk, off + i * 16)
                             for i in range(n)]
        raise ValueError("%s: entry table not found" % self.path)

    def name_of(self, index):
        a = self.entries[index][0]
        return self.strings[a] if a < len(self.strings) else ""

    def find(self, name):
        want = name.lower()
        for i in range(len(self.entries)):
            if self.name_of(i).lower().replace("\\", "/") == want:
                return i
        return -1

    def read_payload(self, index):
        _, off, comp, uncomp = self.entries[index]
        self._f.seek(off)
        raw = self._f.read(comp)
        if len(raw) != comp:
            raise ValueError("short read at 0x%x" % off)
        if comp == uncomp:
            return raw
        out = zlib.decompressobj(-15).decompress(raw)
        if len(out) != uncomp:
            raise ValueError("entry %d: decompressed %d, expected %d"
                             % (index, len(out), uncomp))
        return out

    def close(self):
        self._f.close()


# --------------------------------------------------------------------------
def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def check_game_root(game_root):
    root = os.path.realpath(game_root)
    allowed = {os.path.realpath(p) for p in ALLOWED_GAME_ROOTS}
    if root not in allowed:
        raise SystemExit("refusing game root %s (allowed: %s)"
                         % (game_root, ", ".join(sorted(allowed))))
    exe = os.path.join(root, "EvilWithin.exe")
    if not os.path.isfile(exe):
        raise SystemExit("EvilWithin.exe not found under %s" % root)
    h = sha256_file(exe)
    if h != EXPECTED_EXE_SHA256:
        raise SystemExit("unexpected EvilWithin.exe build: %s (expected %s)"
                         % (h, EXPECTED_EXE_SHA256))
    return root


def discover(game_root, only=None, target=TARGET_NAME):
    base = os.path.join(game_root, "base")
    found = []
    for fn in sorted(os.listdir(base)):
        if not fn.endswith(".tangoresource"):
            continue
        stem = fn[:-len(".tangoresource")]
        if only and stem not in only:
            continue
        path = os.path.join(base, fn)
        view = PackageView(path)
        try:
            idx = view.find(target)
            if idx >= 0:
                data = view.read_payload(idx)
                a, off, comp, uncomp = view.entries[idx]
                found.append({
                    "package": stem,
                    "file": fn,
                    "entry": idx,
                    "offset": off,
                    "comp_size": comp,
                    "uncomp_size": uncomp,
                    "payload_sha256": sha256_bytes(data),
                })
        finally:
            view.close()
    return found


def _image_basename_map(view):
    out = {}
    for i in range(len(view.entries)):
        name = view.name_of(i).lower().replace("\\", "/")
        if name.endswith(".bimage"):
            out.setdefault(name.rsplit("/", 1)[-1], i)
    return out


def check_b8b_images(game_root, found, slots=B8B_SLOTS):
    """Check the b8b/b8c/b8d substitutes.

    The bimage format word at 0x21 decides the codec (10 = BC1, 11 = BC3,
    8 = R8).  The size-only heuristic mislabels the R8 materialmap as BC3, so
    this check uses the header word.  A slot whose expected kind starts with
    ``R8`` is checked as R8; every other slot as a BC1/BC3 2D image.
    Returns (rows, problems).
    """
    config.add_reference_scripts_to_path()
    import bimage_header
    present, parsed = {}, {}
    for info in found:
        path = os.path.join(game_root, "base", info["file"])
        view = PackageView(path)
        try:
            names = _image_basename_map(view)
            for slot, ref, kind, note in slots:
                base = ref.rsplit("/", 1)[-1].lower() + ".bimage"
                i = names.get(base)
                if i is None:
                    continue
                present.setdefault(base, set()).add(info["package"])
                if base not in parsed:
                    payload = view.read_payload(i)
                    parsed[base] = (bimage_header.parse_bytes(payload),
                                    view.entries[i])
        finally:
            view.close()
    rows, problems = [], []
    for slot, ref, kind, note in slots:
        base = ref.rsplit("/", 1)[-1].lower() + ".bimage"
        pkgs = sorted(present.get(base, ()))
        if base not in parsed:
            rows.append({"slot": slot, "ref": ref, "fmt": "-", "w": 0, "h": 0,
                         "mips": 0, "pkgs": 0, "note": note, "warning": "",
                         "ok": False})
            problems.append("%s: %s not found in any package" % (slot, ref))
            continue
        h, ent = parsed[base]
        fmt = bimage_header.FORMAT_CODEC.get(h.get("format"), "?")
        w, hh = h["width"], h["height"]
        mips = h["mip_count"]
        tt, fc = h["texture_type"], h["face_count"]
        if kind.startswith("R8"):
            ok = fmt == "R8" and tt == 0 and fc == 1 and mips >= 1
        else:
            ok = fmt in ("BC1", "BC3") and tt == 0 and fc == 1 and mips >= 1
        warning = ""
        if ok and fmt in ("BC1", "BC3") and (w, hh) != (2048, 2048):
            warning = "LOW-RES %dx%d (the original slot is 2048^2)" % (w, hh)
        row = {"slot": slot, "ref": ref, "fmt": fmt, "w": w, "h": hh,
               "mips": mips, "pkgs": len(pkgs), "note": note,
               "warning": warning, "ok": ok}
        rows.append(row)
        if not ok:
            problems.append("%s: %s is %s/%dx%d/%d mips/type %d/faces %d, "
                            "expected %s" % (slot, ref, fmt, w, hh, mips, tt,
                                             fc, kind))
    return rows, problems


def format_b8b_table(rows, label="b8b"):
    print("%s texture check (header format word, not record-size heuristic):"
          % label)
    print("  %-13s %-34s %-4s %-9s %-4s %-4s %s"
          % ("slot", "texture", "fmt", "size", "mips", "pkgs", "note"))
    for r in rows:
        print("  %-13s %-34s %-4s %-9s %-4d %-4d %s"
              % (r["slot"], r["ref"].rsplit("/", 1)[-1], r["fmt"],
                 "%dx%d" % (r["w"], r["h"]), r["mips"], r["pkgs"],
                 r["note"] + ("" if r["ok"] else "  [INCOMPATIBLE]")))
        if r["warning"]:
            print("      WARNING: " + r["warning"])


def deflate(data):
    # The shipped package streams end with a Z_SYNC_FLUSH empty stored block
    # (0000ffff), not Z_FINISH.  The background loader reuses one inflate
    # state across files; a Z_FINISH stream leaves it in Z_STREAM_END
    # (status 1) and the next entry stalls.  Match the shipped flush.
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return c.compress(data) + c.flush(zlib.Z_SYNC_FLUSH)


def build_patched_bytes(path, info, variant="b1"):
    """Return (new_file_bytes, patch_info, original_entries) without writing."""
    if variant not in VARIANTS:
        raise ValueError("unknown variant %r" % variant)
    spec = VARIANTS[variant]
    view = PackageView(path)
    try:
        idx = view.find(TARGET_NAME)
        if idx < 0:
            raise ValueError("%s: entry not found" % path)
        a, off, comp, uncomp = view.entries[idx]
        if (idx != info["entry"] or off != info["offset"]
                or comp != info["comp_size"] or uncomp != info["uncomp_size"]):
            raise ValueError("%s: entry moved since discovery" % path)
        original = view.read_payload(idx)
        original_entries = list(view.entries)
        dir_off, entry_off = view.dir_off, view.entry_off
    finally:
        view.close()
    edited = original
    applied = []
    for old, new in spec["edits"]:
        if edited.count(old) != 1:
            raise ValueError("%s: expected exactly one %r, found %d"
                             % (path, old, edited.count(old)))
        edited = edited.replace(old, new, 1)
        applied.append([old.decode("latin-1"), new.decode("latin-1")])
    if edited == original:
        raise ValueError("%s: edits made no change" % path)
    # A replacement may point at a name the decl already uses (b8 does), so
    # count the expected occurrences instead of requiring exactly one.  An
    # empty replacement is a deletion and has no occurrence count.
    new_counts = {}
    for _, new in spec["edits"]:
        if new:
            new_counts[new.decode("latin-1")] = edited.count(new)
    payload = deflate(edited)
    if len(payload) > comp:
        raise ValueError("%s: recompressed %d > old slot %d (append not implemented)"
                         % (path, len(payload), comp))
    table = dir_off + entry_off + idx * 16
    raw = bytearray(open(path, "rb").read())
    original_size = len(raw)
    if bytes(raw[table:table + 16]) != struct.pack(">IIII", a, off, comp, uncomp):
        raise ValueError("%s: entry table does not match at 0x%x" % (path, table))
    raw[off:off + len(payload)] = payload
    struct.pack_into(">I", raw, table + 8, len(payload))
    struct.pack_into(">I", raw, table + 12, len(edited))
    new_file = bytes(raw)
    return new_file, {
        "entry": idx,
        "offset": off,
        "old_comp_size": comp,
        "new_comp_size": len(payload),
        "old_uncomp_size": uncomp,
        "uncomp_size": len(edited),
        "new_payload_sha256": sha256_bytes(payload),
        "table_offset": table,
        "changed_ranges": [[off, off + len(payload)], [table + 8, table + 16]],
        "edited_text_sha256": sha256_bytes(edited),
        "variant": variant,
        "variant_label": spec["label"],
        "applied_edits": applied,
        "new_counts": sorted(new_counts.items()),
        "original_size": original_size,
    }, original_entries


def verify_patch(tmp_path, patch, original_entries):
    """Open a patched temp file and check the edits and every other table record."""
    view = PackageView(tmp_path)
    try:
        idx = view.find(TARGET_NAME)
        if idx != patch["entry"]:
            raise ValueError("entry index changed")
        text = view.read_payload(idx)
        if sha256_bytes(text) != patch["edited_text_sha256"]:
            raise ValueError("edited text hash mismatch")
        expected = dict(patch["new_counts"])
        seen = set()
        for old, new in patch["applied_edits"]:
            old_b, new_b = old.encode("latin-1"), new.encode("latin-1")
            if text.count(old_b) != 0:
                raise ValueError("old text still present: %r" % old)
            if not new:
                continue
            if new in seen:
                continue
            seen.add(new)
            if text.count(new_b) != expected[new]:
                raise ValueError("new text count %d != %d: %r"
                                 % (text.count(new_b), expected[new], new))
        if view.entries[idx][2] != patch["new_comp_size"]:
            raise ValueError("entry compSize not updated")
        if view.entries[idx][3] != patch["uncomp_size"]:
            raise ValueError("entry uncompSize not updated")
        if len(view.entries) != len(original_entries):
            raise ValueError("entry count changed")
        for i in range(len(view.entries)):
            if i != idx and view.entries[i] != original_entries[i]:
                raise ValueError("entry %d table record changed" % i)
    finally:
        view.close()
    return True


def plan_replacement(path, name, new_comp, pad_to_old=False):
    """Return the entry layout and in-place/insert/padded decision."""
    view = PackageView(path)
    try:
        idx = view.find(name)
        if idx < 0:
            raise ValueError("%s: %s not found" % (path, name))
        a, off, comp, uncomp = view.entries[idx]
    finally:
        view.close()
    if pad_to_old and len(new_comp) <= comp:
        mode = "padded"
        stored = comp
        delta = 0
    elif len(new_comp) > comp:
        mode = "insert"
        stored = len(new_comp)
        delta = len(new_comp) - comp
    else:
        mode = "in-place"
        stored = len(new_comp)
        delta = 0
    return {
        "entry": idx,
        "offset": off,
        "old_comp_size": comp,
        "new_comp_size": stored,
        "stream_size": len(new_comp),
        "old_uncomp_size": uncomp,
        "mode": mode,
        "file_delta": delta,
    }


def build_replaced_bytes(path, name, new_payload, force_insert=False,
                         pad_to_old=False):
    """Replace one entry payload; grow the file when the compressed bytes do not fit.

    Returns ``(new_file_bytes, patch_info, original_entries)``.  In-place leaves
    the old payload tail as an ignored gap.  Insert-at-position writes the new
    payload, shifts every later byte, moves ``dataDirOffset`` and rewrites every
    later entry offset; the entry table stays sorted.  ``pad_to_old`` instead
    keeps the old ``compSize`` and zero-fills the rest of the slot, so the file
    size, every entry offset, the directory and ``dataDirOffset`` are unchanged.
    """
    view = PackageView(path)
    try:
        idx = view.find(name)
        if idx < 0:
            raise ValueError("%s: %s not found" % (path, name))
        a, off, comp, uncomp = view.entries[idx]
        original_entries = list(view.entries)
        dir_off, entry_off = view.dir_off, view.entry_off
        dir_size, dir_field_off = view.dir_size, view.dir_field_off
        payload_start = view.payload_start
        original_size = os.path.getsize(path)
    finally:
        view.close()
    original = open(path, "rb").read()
    if len(original) != original_size:
        raise ValueError("%s: size changed while reading" % path)
    new_comp = deflate(new_payload)
    use_pad = pad_to_old and len(new_comp) <= comp
    insert = (not use_pad) and (force_insert or len(new_comp) > comp)
    stored = new_comp
    table = dir_off + entry_off + idx * 16
    if bytes(original[table:table + 16]) != struct.pack(">IIII", a, off, comp, uncomp):
        raise ValueError("%s: entry table does not match at 0x%x" % (path, table))
    if use_pad:
        stored = new_comp + b"\0" * (comp - len(new_comp))
        new_file = bytearray(original)
        new_file[off:off + comp] = stored
        struct.pack_into(">I", new_file, table + 12, len(new_payload))
        new_dir_off = dir_off
        delta = 0
    elif not insert:
        new_file = bytearray(original)
        new_file[off:off + len(new_comp)] = new_comp
        struct.pack_into(">I", new_file, table + 8, len(new_comp))
        struct.pack_into(">I", new_file, table + 12, len(new_payload))
        new_dir_off = dir_off
        delta = 0
    else:
        delta = len(new_comp) - comp
        new_dir_off = dir_off + delta
        new_file = bytearray(original[:off] + new_comp + original[off + comp:])
        dir_bytes = bytearray(original[dir_off:dir_off + dir_size])
        for i in range(len(original_entries)):
            e_off = struct.unpack_from(">I", dir_bytes, entry_off + i * 16 + 4)[0]
            if e_off > off:
                struct.pack_into(">I", dir_bytes, entry_off + i * 16 + 4,
                                 e_off + delta)
        struct.pack_into(">II", dir_bytes, entry_off + idx * 16 + 8,
                         len(new_comp), len(new_payload))
        new_file[new_dir_off:new_dir_off + dir_size] = dir_bytes
        struct.pack_into(">I", new_file, dir_field_off, new_dir_off)
        if len(new_file) != original_size + delta:
            raise ValueError("%s: insert size %d != %d"
                             % (path, len(new_file), original_size + delta))
    return bytes(new_file), {
        "entry": idx,
        "entry_name": name,
        "offset": off,
        "old_comp_size": comp,
        "new_comp_size": comp if use_pad else len(new_comp),
        "stream_size": len(new_comp),
        "old_uncomp_size": uncomp,
        "new_uncomp_size": len(new_payload),
        "mode": "padded" if use_pad else ("insert" if insert else "in-place"),
        "delta": delta,
        "table_offset": table,
        "old_dir_off": dir_off,
        "new_dir_off": new_dir_off,
        "dir_field_off": dir_field_off,
        "dir_size": dir_size,
        "entry_off": entry_off,
        "payload_start": payload_start,
        "new_payload_sha256": sha256_bytes(new_payload),
        "compressed_sha256": sha256_bytes(stored),
        "original_size": original_size,
    }, original_entries


def verify_replaced_patch(tmp_path, patch, original_path, original_entries):
    """Check a temp file: new payload, all later payload bytes unchanged."""
    new = open(tmp_path, "rb").read()
    orig = open(original_path, "rb").read()
    view = PackageView(tmp_path)
    try:
        idx = view.find(patch["entry_name"])
        if idx != patch["entry"]:
            raise ValueError("entry index changed")
        a, off, comp, uncomp = view.entries[idx]
        if off != patch["offset"]:
            raise ValueError("patched entry offset changed")
        if comp != patch["new_comp_size"] or uncomp != patch["new_uncomp_size"]:
            raise ValueError("patched entry sizes not updated")
        payload = view.read_payload(idx)
        if sha256_bytes(payload) != patch["new_payload_sha256"]:
            raise ValueError("new payload hash mismatch")
        if len(view.entries) != len(original_entries):
            raise ValueError("entry count changed")
        delta = patch["delta"]
        off0 = patch["offset"]
        if len(new) != len(orig) + delta:
            raise ValueError("file size %d != %d + %d" % (len(new), len(orig), delta))
        for i, (a0, b0, c0, e0) in enumerate(original_entries):
            a1, b1, c1, e1 = view.entries[i]
            if a1 != a0:
                raise ValueError("entry %d name index changed" % i)
            if i == idx:
                if b1 != b0 or c1 != patch["new_comp_size"] \
                        or e1 != patch["new_uncomp_size"]:
                    raise ValueError("patched entry record is wrong")
            else:
                if c1 != c0 or e1 != e0:
                    raise ValueError("entry %d sizes changed" % i)
                want = b0 + (delta if b0 > off0 else 0)
                if b1 != want:
                    raise ValueError("entry %d offset %d != %d" % (i, b1, want))
    finally:
        view.close()
    # Header/name table (up to the dataDirOffset field) is unchanged.
    if orig[:patch["dir_field_off"]] != new[:patch["dir_field_off"]]:
        raise ValueError("header/name table changed")
    # Payloads before the entry are unchanged.
    if orig[patch["payload_start"]:off0] != new[patch["payload_start"]:off0]:
        raise ValueError("payload before the entry changed")
    # The padded mode leaves the old compSize and zero-fills the unused slot.
    if patch["mode"] == "padded":
        s = patch["stream_size"]
        oc = patch["old_comp_size"]
        if new[off0 + s:off0 + oc] != b"\x00" * (oc - s):
            raise ValueError("padded tail is not zero")
    # Payloads after the entry are unchanged.  In-place/padded keep their
    # offsets; insert relocates the whole tail by delta.
    if patch["mode"] in ("in-place", "padded"):
        if orig[off0 + patch["old_comp_size"]:patch["old_dir_off"]] != \
                new[off0 + patch["old_comp_size"]:patch["new_dir_off"]]:
            raise ValueError("payload after the entry changed")
    else:
        if orig[off0 + patch["old_comp_size"]:patch["old_dir_off"]] != \
                new[off0 + patch["new_comp_size"]:patch["new_dir_off"]]:
            raise ValueError("payload after the entry changed")
    # Directory prefix (counts/u16/string pool) and any suffix are unchanged.
    pre = patch["entry_off"]
    old_dir = patch["old_dir_off"]
    new_dir = patch["new_dir_off"]
    if orig[old_dir:old_dir + pre] != new[new_dir:new_dir + pre]:
        raise ValueError("directory prefix changed")
    tail = patch["dir_size"] - pre - len(original_entries) * 16
    if tail:
        if orig[old_dir + pre + len(original_entries) * 16:old_dir + patch["dir_size"]] != \
                new[new_dir + pre + len(original_entries) * 16:new_dir + patch["dir_size"]]:
            raise ValueError("directory suffix changed")
    return True


def load_manifest():
    if MANIFEST.is_file():
        with open(MANIFEST, encoding="utf-8") as f:
            return json.load(f)
    return {"installed": []}


def save_manifest(m):
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    tmp = str(MANIFEST) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(m, f, indent=1, sort_keys=True)
    os.replace(tmp, MANIFEST)


# --------------------------------------------------------------------------
def read_payload_arg(args):
    """Read the --payload bytes, failing clearly on placeholders or typos."""
    path = args.payload
    if not path:
        raise SystemExit("--replace-bimage needs --payload <file>")
    if "<" in path or ">" in path:
        raise SystemExit(
            "--payload contains a <placeholder>, not a real path: %r\n"
            "Replace <out> (or similar) with the folder the payload builder "
            "wrote to, e.g. %s"
            % (path, os.path.join(str(config.WORK), "hair_new")))
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as exc:
        raise SystemExit("cannot read --payload %r: %s" % (path, exc))


def accepted_shas(entry):
    """Package hashes this tool accepts as its own: what it wrote, plus companion writes.

    A companion is another route that changed the same package after this tool
    (boots_route records its new hash with record_companion). The pristine backup is
    still the original, so restoring it removes both.
    """
    return [entry.get("patched_sha256")] + list(entry.get("companion_sha256", []))


def record_companion(package, sha):
    """Called by another route after it writes a package this tool installed."""
    m = load_manifest()
    changed = False
    for e in m.get("installed", []):
        if e.get("package") == package and e.get("state") == "installed":
            rest = [s for s in e.get("companion_sha256", []) if s != sha]
            e["companion_sha256"] = ([sha] + rest)[:8]
            changed = True
    if changed:
        save_manifest(m)
    return changed


def cmd_install_payload(args, root):
    """Replace one image entry payload in every package that contains it."""
    resource = args.replace_bimage
    stack = bool(getattr(args, "stack", False))
    new_payload = read_payload_arg(args)
    new_comp = deflate(new_payload)
    pad_to_old = bool(getattr(args, "pad_to_old", False))
    if pad_to_old:
        raise SystemExit(
            "--pad-to-old is superseded: the padded control froze the load "
            "(the shipped streams end with Z_SYNC_FLUSH, and the padding is "
            "not a valid stream tail).  Use the default in-place replacement; "
            "--stack is available for a probe on top of an installed variant.")
    only = set(args.package) if args.package else None
    print("game root : %s" % root)
    print("exe       : %s" % EXPECTED_EXE_SHA256)
    print("resource  : %s" % resource)
    print("payload   : %s  %d B  sha %s"
          % (args.payload, len(new_payload), sha256_bytes(new_payload)[:16]))
    print("backup    : %s" % BACKUP_DIR)
    found = discover(root, only, target=resource)
    if not found:
        raise SystemExit("no package contains %s" % resource)
    print("packages  : %d contain the entry" % len(found))
    total_backup = sum(os.path.getsize(os.path.join(root, "base", p["file"]))
                       for p in found)
    print("backup GB : %.2f" % (total_backup / (1024.0 ** 3)))
    manifest = load_manifest()
    by_pkg = {e["package"]: e for e in manifest["installed"]}
    plan = []
    refused = []
    total_delta = 0
    for info in found:
        path = os.path.join(root, "base", info["file"])
        cur = sha256_file(path)
        prev = by_pkg.get(info["package"])
        original = {"stacked": False}
        if prev and prev.get("state") == "installed":
            # A refusal skips this package only; the others still go on, and the
            # command exits 1 at the end so the caller stops.
            if cur not in accepted_shas(prev):
                refused.append("%s: installed file is not the one this tool wrote; "
                               "run status/uninstall first" % info["package"])
                continue
            if not stack:
                if (prev.get("variant") == "payload"
                        and prev.get("payload_sha256")
                        == sha256_bytes(new_payload)):
                    print("  %-28s already patched, skipping"
                          % info["package"])
                    continue
                refused.append("%s: %s is already installed; use --stack to install "
                               "this payload on top of it, or run uninstall first"
                               % (info["package"], prev.get("variant", "a patch")))
                continue
            backup = Path(prev["backup"])
            if (not backup.is_file()
                    or sha256_file(str(backup)) != prev["original_sha256"]):
                refused.append("%s: the recorded original backup is missing or does "
                               "not match; refusing to stack" % info["package"])
                continue
            original = {
                "stacked": True,
                "sha256": prev["original_sha256"],
                "size": prev.get("original_size",
                                 os.path.getsize(str(backup))),
                "backup": str(backup),
                "on_variant": prev.get("variant", ""),
            }
        p = plan_replacement(path, resource, new_comp, pad_to_old=pad_to_old)
        total_delta += p["file_delta"]
        extra = (" stream %d" % p["stream_size"]) if p["mode"] == "padded" else ""
        note = (" stacked on %s" % original["on_variant"]
                if original["stacked"] else "")
        print("  %-28s entry %-6d comp %8d -> %8d  %-8s%s  file %+d%s"
              % (info["package"], p["entry"], p["old_comp_size"],
                 p["new_comp_size"], p["mode"], extra, p["file_delta"], note))
        plan.append((info, path, p, original))
    print("total file delta: %+d bytes" % total_delta)
    for msg in refused:
        print("REFUSED  %s" % msg)
    if args.dry_run:
        print("\nDRY RUN: %d package(s) would be backed up and patched; nothing written."
              % len(plan))
        return 1 if refused else 0

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    installed = []
    for info, path, p, original in plan:
        if original["stacked"]:
            original_sha = original["sha256"]
            original_size = original["size"]
            backup = Path(original["backup"])
            if (not backup.is_file()
                    or sha256_file(str(backup)) != original_sha):
                raise SystemExit("%s: original backup changed during install"
                                 % info["package"])
        else:
            backup = BACKUP_DIR / info["file"]
            if not backup.is_file():
                print("  backup %s" % backup)
                shutil.copy2(path, backup)
            # The backup is the original. The live file may already carry another
            # route's bytes (boots_route checks the backup is stock before it writes).
            original_sha = sha256_file(str(backup))
            original_size = os.path.getsize(str(backup))
            if original_sha != sha256_file(path):
                print("  note: %s differs from its backup (another route changed it); "
                      "the backup stays the original" % info["package"])
        new_bytes, patch, orig_entries = build_replaced_bytes(
            path, resource, new_payload, pad_to_old=pad_to_old)
        if patch["new_comp_size"] != p["new_comp_size"]:
            raise SystemExit("%s: compressed size changed during install"
                             % info["package"])
        tmp = path + ".patch.tmp"
        with open(tmp, "wb") as f:
            f.write(new_bytes)
        if sha256_file(tmp) != sha256_bytes(new_bytes):
            os.remove(tmp)
            raise SystemExit("%s: temp write mismatch" % info["package"])
        verify_replaced_patch(tmp, patch, path, orig_entries)
        os.replace(tmp, path)
        if sha256_file(path) != sha256_bytes(new_bytes):
            raise SystemExit("%s: swap did not land" % info["package"])
        rec = dict(info)
        rec.update(patch)
        rec.update({
            "state": "installed",
            "variant": "payload",
            "original_sha256": original_sha,
            "original_size": original_size,
            "patched_sha256": sha256_bytes(new_bytes),
            "backup": str(backup),
            "exe_sha256": EXPECTED_EXE_SHA256,
            "payload_sha256": sha256_bytes(new_payload),
            "payload_file": os.path.abspath(args.payload),
            "payload_size": len(new_payload),
            "stacked": bool(original["stacked"]),
            "time": int(time.time()),
        })
        if original["stacked"]:
            rec["stacked_on_variant"] = original["on_variant"]
        installed.append(rec)
        manifest = load_manifest()
        manifest["installed"] = [e for e in manifest["installed"]
                                 if e["package"] != info["package"]] + [rec]
        manifest["target"] = resource
        manifest["variant"] = "payload"
        manifest["payload_sha256"] = sha256_bytes(new_payload)
        manifest["payload_file"] = os.path.abspath(args.payload)
        save_manifest(manifest)
        print("  %-28s patched %s (sha %s)"
              % (info["package"], rec["mode"], rec["patched_sha256"][:16]))
    print("\ninstalled %d package(s). Manifest: %s" % (len(plan), MANIFEST))
    if refused:
        print("%d package(s) refused (left as they were). See REFUSED lines above."
              % len(refused))
        return 1
    return 0


# --------------------------------------------------------------------------
def cmd_install(args):
    root = check_game_root(args.game_root)
    if getattr(args, "replace_bimage", None):
        return cmd_install_payload(args, root)
    only = set(args.package) if args.package else None
    variant = args.variant
    print("game root : %s" % root)
    print("exe       : %s" % EXPECTED_EXE_SHA256)
    print("variant   : %s (%s)" % (variant, VARIANTS[variant]["label"]))
    print("backup    : %s" % BACKUP_DIR)
    found = discover(root, only)
    if not found:
        raise SystemExit("no package contains %s" % TARGET_NAME)
    print("packages  : %d contain the decl" % len(found))
    if variant in ("b8b", "b8c", "b8d", "b8e", "b8f"):
        slots = {"b8d": B8D_SLOTS, "b8e": B8E_SLOTS,
                 "b8f": B8F_SLOTS}.get(variant, B8B_SLOTS)
        rows, problems = check_b8b_images(root, found, slots)
        format_b8b_table(rows, variant)
        if problems:
            raise SystemExit("%s compatibility check failed: %s"
                             % (variant, "; ".join(problems)))
    total = sum(os.path.getsize(os.path.join(root, "base", p["file"])) for p in found)
    print("backup GB : %.2f" % (total / (1024.0 ** 3)))
    manifest = load_manifest()
    by_pkg = {e["package"]: e for e in manifest["installed"]}

    plan = []
    for info in found:
        path = os.path.join(root, "base", info["file"])
        cur = sha256_file(path)
        prev = by_pkg.get(info["package"])
        if prev and prev.get("state") == "installed":
            if cur == prev["patched_sha256"]:
                print("  %-28s already patched, skipping" % info["package"])
                continue
            raise SystemExit("%s: installed file is not the one this tool wrote; "
                             "run status/uninstall first" % info["package"])
        print("  %-28s entry %-6d off 0x%08x comp %d -> building"
              % (info["package"], info["entry"], info["offset"], info["comp_size"]))
        new_bytes, patch, original_entries = build_patched_bytes(path, info, variant)
        print("  %-28s new comp %d, uncomp %d, edited sha %s"
              % (info["package"], patch["new_comp_size"], patch["uncomp_size"],
                 patch["edited_text_sha256"][:16]))
        plan.append((info, path, new_bytes, patch, original_entries))

    if args.dry_run:
        print("\nDRY RUN: %d package(s) would be backed up and patched; nothing written."
              % len(plan))
        return 0

    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    installed = []
    for info, path, new_bytes, patch, original_entries in plan:
        original_sha = sha256_file(path)
        backup = BACKUP_DIR / info["file"]
        if not backup.is_file():
            print("  backup %s" % backup)
            shutil.copy2(path, backup)
        if sha256_file(str(backup)) != original_sha:
            raise SystemExit("%s: backup hash mismatch" % info["package"])
        tmp = path + ".patch.tmp"
        with open(tmp, "wb") as f:
            f.write(new_bytes)
        if sha256_file(tmp) != sha256_bytes(new_bytes):
            os.remove(tmp)
            raise SystemExit("%s: temp write mismatch" % info["package"])
        # verify the temp file itself: edit present, no other record changed
        verify_patch(tmp, patch, original_entries)
        os.replace(tmp, path)
        if sha256_file(path) != sha256_bytes(new_bytes):
            raise SystemExit("%s: swap did not land" % info["package"])
        rec = dict(info)
        rec.update(patch)
        rec.update({
            "state": "installed",
            "original_sha256": original_sha,
            "original_size": os.path.getsize(str(backup)),
            "patched_sha256": sha256_bytes(new_bytes),
            "backup": str(backup),
            "exe_sha256": EXPECTED_EXE_SHA256,
            "time": int(time.time()),
        })
        installed.append(rec)
        manifest = load_manifest()
        manifest["installed"] = [e for e in manifest["installed"]
                                 if e["package"] != info["package"]] + [rec]
        manifest["target"] = TARGET_NAME
        manifest["variant"] = variant
        manifest["variant_label"] = VARIANTS[variant]["label"]
        manifest["edits"] = [[o.decode("latin-1"), n.decode("latin-1")]
                             for o, n in VARIANTS[variant]["edits"]]
        save_manifest(manifest)
        print("  %-28s patched (sha %s)" % (info["package"], rec["patched_sha256"][:16]))
    print("\ninstalled %d package(s). Manifest: %s" % (len(plan), MANIFEST))
    return 0


def cmd_status(args):
    root = check_game_root(args.game_root)
    manifest = load_manifest()
    rows = manifest.get("installed", [])
    if not rows:
        print("no packages installed by this tool")
        return 0
    for e in rows:
        path = os.path.join(root, "base", e["file"])
        cur = sha256_file(path) if os.path.isfile(path) else "MISSING"
        if cur == e["patched_sha256"] and e.get("state") == "installed":
            state = "patched"
        elif cur == e["original_sha256"]:
            state = "original"
        else:
            state = "UNKNOWN (%s)" % cur[:16]
        print("%-28s %-10s entry %-6d variant %-3s backup %s"
              % (e["package"], state, e["entry"], e.get("variant", "?"),
                 "ok" if os.path.isfile(e["backup"]) else "MISSING"))
    return 0


def cmd_uninstall(args):
    root = check_game_root(args.game_root)
    manifest = load_manifest()
    rows = manifest.get("installed", [])
    if not rows:
        print("nothing to uninstall")
        return 0
    problems = []
    for e in rows:
        if e.get("state") != "installed":
            continue
        path = os.path.join(root, "base", e["file"])
        try:
            cur = sha256_file(path)
            backup = e["backup"]
            if (cur == e["original_sha256"] and os.path.isfile(backup)
                    and sha256_file(backup) == e["original_sha256"]):
                # Already stock (restored by hand or by another route): nothing to write.
                e["state"] = "uninstalled"
                save_manifest(manifest)
                print("%-28s already original (sha %s)" % (e["package"], cur[:16]))
                continue
            if cur not in accepted_shas(e):
                raise SystemExit("%s: installed file is not the one this tool wrote "
                                 "(sha %s); refusing" % (e["package"], cur[:16]))
            if not os.path.isfile(backup):
                raise SystemExit("%s: backup missing: %s" % (e["package"], backup))
            if sha256_file(backup) != e["original_sha256"]:
                raise SystemExit("%s: backup hash mismatch" % e["package"])
            tmp = path + ".restore.tmp"
            shutil.copy2(backup, tmp)
            if sha256_file(tmp) != e["original_sha256"]:
                os.remove(tmp)
                raise SystemExit("%s: restore temp hash mismatch" % e["package"])
            os.replace(tmp, path)
            if sha256_file(path) != e["original_sha256"]:
                raise SystemExit("%s: restored file hash mismatch" % e["package"])
        except SystemExit as ex:
            problems.append(str(ex))
            print("REFUSED  %s" % ex)
            continue
        e["state"] = "uninstalled"
        save_manifest(manifest)
        print("%-28s restored (sha %s)" % (e["package"], e["original_sha256"][:16]))
    if problems:
        print("\n%d package(s) not restored; the others were. Fix the REFUSED ones "
              "and run uninstall again." % len(problems))
        return 1
    print("uninstall complete")
    return 0


def cmd_self_test_payload(args, root):
    """Exercise the payload replacement on copies, including the insert path."""
    resource = args.replace_bimage
    new_payload = read_payload_arg(args)
    stem = os.path.splitext(os.path.basename(resource))[0] or "payload"
    out = config.WORK / ("package_selftest_" + stem)
    out.mkdir(parents=True, exist_ok=True)
    print("resource: %s" % resource)
    print("payload : %s  %d B  sha %s"
          % (args.payload, len(new_payload), sha256_bytes(new_payload)[:16]))
    found = discover(root, target=resource)
    if not found:
        raise SystemExit("no package contains %s" % resource)
    seen = {}
    for info in found:
        seen.setdefault(info["payload_sha256"], info)
    print("distinct copies: %d" % len(seen))
    report = []

    def sample_check(orig_path, patch_path, idx):
        v = PackageView(patch_path)
        o = PackageView(orig_path)
        try:
            n = len(v.entries)
            sample = sorted(set([0, 1, 2, idx - 1, idx + 1, n - 2, n - 1]
                                + [int(n * k / 16.0) for k in range(16)]))
            sample = [i for i in sample if 0 <= i < n and i != idx]
            for i in sample:
                if v.read_payload(i) != o.read_payload(i):
                    return False
        finally:
            v.close()
            o.close()
        return True

    for payload_sha, info in sorted(seen.items()):
        src = os.path.join(root, "base", info["file"])
        dst = out / info["file"]
        print("copy %s -> %s" % (info["file"], dst))
        shutil.copy2(src, dst)
        new_bytes, patch, original_entries = build_replaced_bytes(
            dst, resource, new_payload)
        with open(dst, "wb") as f:
            f.write(new_bytes)
        verify_replaced_patch(str(dst), patch, src, original_entries)
        other = sample_check(src, str(dst), patch["entry"])
        if not other:
            raise SystemExit("%s: another entry changed" % info["package"])
        report.append({
            "package": info["package"],
            "source_payload_sha256": payload_sha,
            "mode": patch["mode"],
            "new_comp_size": patch["new_comp_size"],
            "file_delta": patch["delta"],
            "other_entries_identical": other,
            "case": "automatic",
        })
        print("  %-8s comp %d -> %d  file %+d  other entries identical"
              % (patch["mode"], patch["old_comp_size"],
                 patch["new_comp_size"], patch["delta"]))

        # Force the insert path with a payload that cannot fit the old slot.
        synthetic = new_payload + os.urandom(700000)
        dst2 = out / (info["package"] + "_insert.tangoresource")
        new2, patch2, orig2 = build_replaced_bytes(
            src, resource, synthetic, force_insert=True)
        with open(dst2, "wb") as f:
            f.write(new2)
        verify_replaced_patch(str(dst2), patch2, src, orig2)
        other2 = sample_check(src, str(dst2), patch2["entry"])
        if not other2:
            raise SystemExit("%s: insert changed another entry" % info["package"])
        v = PackageView(str(dst2))
        try:
            if v.read_payload(patch2["entry"]) != synthetic:
                raise SystemExit("%s: insert payload mismatch" % info["package"])
        finally:
            v.close()
        report.append({
            "package": info["package"],
            "source_payload_sha256": payload_sha,
            "mode": patch2["mode"],
            "new_comp_size": patch2["new_comp_size"],
            "file_delta": patch2["delta"],
            "other_entries_identical": other2,
            "case": "forced-insert",
        })
        print("  %-8s comp %d -> %d  file %+d  other entries identical"
              % (patch2["mode"], patch2["old_comp_size"],
                 patch2["new_comp_size"], patch2["delta"]))
    rp = out / "self_test.json"
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, sort_keys=True)
    print("wrote", rp)
    return 0


def cmd_self_test(args):
    """Patch copies in the work folder, verify, and never touch the install."""
    root = check_game_root(args.game_root)
    if getattr(args, "replace_bimage", None):
        return cmd_self_test_payload(args, root)
    variant = args.variant
    out = config.WORK / ("package_selftest_" + variant)
    out.mkdir(parents=True, exist_ok=True)
    print("variant: %s (%s)" % (variant, VARIANTS[variant]["label"]))
    found = discover(root)
    if variant in ("b8b", "b8c", "b8d", "b8e", "b8f"):
        slots = {"b8d": B8D_SLOTS, "b8e": B8E_SLOTS,
                 "b8f": B8F_SLOTS}.get(variant, B8B_SLOTS)
        rows, problems = check_b8b_images(root, found, slots)
        format_b8b_table(rows, variant)
        if problems:
            raise SystemExit("%s compatibility check failed: %s"
                             % (variant, "; ".join(problems)))
    # one package per distinct payload variant
    seen = {}
    for info in found:
        seen.setdefault(info["payload_sha256"], info)
    report = []
    for payload_sha, info in sorted(seen.items()):
        src = os.path.join(root, "base", info["file"])
        dst = out / info["file"]
        print("copy %s -> %s" % (info["file"], dst))
        shutil.copy2(src, dst)
        original_bytes = open(dst, "rb").read()
        new_bytes, patch, original_entries = build_patched_bytes(str(dst), info, variant)
        # second, independent verification of "everything else unchanged"
        diff = [i for i, (a, b) in enumerate(zip(original_bytes, new_bytes)) if a != b]
        allowed = set()
        for lo, hi in patch["changed_ranges"]:
            allowed.update(range(lo, hi))
        bad = [i for i in diff if i not in allowed]
        if bad:
            raise SystemExit("%s: bytes changed outside the patch: %s"
                             % (info["package"], bad[:8]))
        if len(original_bytes) != len(new_bytes):
            raise SystemExit("%s: file size changed" % info["package"])
        with open(dst, "wb") as f:
            f.write(new_bytes)
        verify_patch(str(dst), patch, original_entries)
        v = PackageView(str(dst))
        o = PackageView(src)
        try:
            idx = v.find(TARGET_NAME)
            text = v.read_payload(idx)
            other_ok = True
            # Verify a spread of untouched entries still decode identically.
            n = len(v.entries)
            sample = sorted(set([0, 1, 2, idx - 1, idx + 1, n - 2, n - 1]
                                + [int(n * k / 16.0) for k in range(16)]))
            sample = [i for i in sample if 0 <= i < n and i != idx]
            for i in sample:
                if v.read_payload(i) != o.read_payload(i):
                    other_ok = False
                    break
        finally:
            v.close()
            o.close()
        report.append({
            "package": info["package"],
            "payload_sha256": payload_sha,
            "variant": variant,
            "changed_bytes": len(diff),
            "allowed_bytes": len(allowed),
            "new_comp_size": patch["new_comp_size"],
            "uncomp_size": patch["uncomp_size"],
            "edited_text_sha256": patch["edited_text_sha256"],
            "other_entries_identical": other_ok,
        })
        print("  ok: changed %d bytes, all inside the patch, other entries %s"
              % (len(diff), "identical" if other_ok else "DIFFER"))
    rp = out / "self_test.json"
    with open(rp, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1, sort_keys=True)
    print("wrote", rp)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["install", "status", "uninstall", "self-test"])
    ap.add_argument("--game-root", default=str(config.GAME_ROOT))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--variant", default="b1", choices=sorted(VARIANTS),
                    help="b1 = usevirtualmapping 0; b2 = b1 + virtualpagefilename none; "
                         "b8 = b2 + six map names redirected to shipped textures; "
                         "b8b = b8 with a BC1 hand_p_ng diffuse; "
                         "b8c = b8b with virtualpagefilename left at \"\"; "
                         "b8d = b8c with a BC1 hand_sss_mask_ng materialmap; "
                         "b8e = b8c with usematerialmap 0; "
                         "b8f = b8c with materialmap and usematerialmap removed")
    ap.add_argument("--package", action="append", default=None,
                    help="only this package stem (repeatable); default all")
    ap.add_argument("--replace-bimage", default=None,
                    help="replace this image entry payload in every package that "
                         "contains it (payload mode; --variant is ignored)")
    ap.add_argument("--payload", default=None,
                    help="new .bimage payload for --replace-bimage")
    ap.add_argument("--stack", action="store_true",
                    help="payload mode: install on top of the currently "
                         "installed variant and keep its original backup, so "
                         "one uninstall restores the original files")
    ap.add_argument("--pad-to-old", action="store_true",
                    help="refused: the padded control froze the load; use the "
                         "default in-place stream")
    a = ap.parse_args(argv)
    if a.command == "install":
        return cmd_install(a)
    if a.command == "status":
        return cmd_status(a)
    if a.command == "uninstall":
        return cmd_uninstall(a)
    return cmd_self_test(a)


if __name__ == "__main__":
    raise SystemExit(main())
