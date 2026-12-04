"""Coat model (pl0020_ng.bmd6model) route: chapter 1 boots, belt and buttons on your own sheet, plus
the coat.

Two features, composed from the stock entry so that neither overwrites the other:

  boots  The coat model draws boots, laces, belt and vest buttons as ONE submesh (m_boots1) with
         one material, pl0000_tools_c_ng. All seven names in it (the submesh record and its six
         draws) become pl0020_tools_k_ng. That material is a loose copy of the stock tools decl
         whose program, lppalbedocharacterwithspec_sebtools, is the stock character shader with
         the colour read from a loose sheet. Lighting, shine mask, normals and the material map
         stay stock. No geometry changes and the file keeps its length.
  coat   The ten pl0020_coat_c_ng names become pl0020_coat_k_ng (coat_route.py owns the coat's
         loose files).

Commands (run through .\\stem longcoat <command>):
  status                                   read-only
  build   [--packages ch1|all|a,b]         builds and checks files and entries in memory; no writes
  apply   --feature boots|coat [--packages ...] [--sheet <png>]
  remove  --feature boots|coat [--packages ...]
  sheet   --png <png>                      replace only the boots, belt and buttons sheet

Writes need the game closed. A package is only written when its model entry is exactly one of
the four known states (stock, boots, coat, both). Only that entry and its directory row change.
Full stock copies stay in TEW_WORK\\package_backup; each write also saves the entry it replaced.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import patch_packages as PP  # noqa: E402
import shader_route as SR  # noqa: E402

WORK = REPO / "local" / "pl0020"
MODEL = "generated/nextgen/characters/pl/pl0020/model/pl0020_ng.bmd6model"
# Stock payloads of the model: the 14 chapter packages, and modelviewer.
STOCK_PAYLOADS = ("44e22cfcd8df", "33cb8bde2c54")
CHAPTER1 = "an_emergency_call"
FEATURES = ("boots", "coat")

TOOLS_MAT = b"characters/pl/pl0000/model/texture/pl0000_tools_c_ng"
BOOTS_MAT = b"characters/pl/pl0020/model/texture/pl0020_tools_k_ng"   # same length on purpose
COAT_OLD, COAT_NEW, COAT_COUNT = b"pl0020_coat_c_ng", b"pl0020_coat_k_ng", 10
BOOT_SUB = b"m_boots1"
M_BOOTS1_DRAWS = [(0, 197), (198, 395), (396, 501), (502, 695), (696, 945), (946, 1149)]

GEN = Path("base") / "generated"
DECL_REL = GEN / "decls/material/characters/pl/pl0020/model/texture/pl0020_tools_k_ng.decl"
SHEET_REL = GEN / "textures/characters/pl/pl0020/model/texture/pl0020_tools_k.bimage"
SHEET_REF = b"characters/pl/pl0020/model/texture/pl0020_tools_k"
# The decl key that carries the sheet. transmissionmap was tried first (boots looked self-lit).
SHEET_KEY = b"translucencymask"
STOCK_DECL = "generated/decls/material/characters/pl/pl0000/model/texture/pl0000_tools_c_ng.decl"
# pl0000_tools_c_ng's record in common_vmtr.vmtr is 23040,26880 (/245760). A loose decl's rect is
# used as written, and the shine mask and the normals are read through it. (The rect written in the
# packaged decl is stale; the record overrides it there.)
TOOLS_RECT = b"virtualmapping\t{ 0.007812500, 0.007812500, 0.093750000, 0.109375000 }"
STOCK_PROG, NEW_PROG = "lppalbedocharacterwithspec", "lppalbedocharacterwithspec_sebtools"
# The shader source is a port of the game's own program, so it lives outside the repo.
SHADER_SOURCE = WORK / "sebtools_port" / (NEW_PROG + ".hlsl")
DEFAULT_SHEET = WORK / "sheet" / "pl0020_tools_start.png"
PROGRAM_PARTS = (("generated/decls/renderprog/%s.decl", "common"),
                 ("generated/renderprogs/shader_retail/pc_d3d/%s.shaderbin2", "common"),
                 ("generated/shader_retail/hlsl_pc/%s.vd3d", "common"),
                 ("generated/shader_retail/hlsl_pc/%s.pd3d", "common"))
PROGRAM_FILES = tuple(Path("base") / (t % NEW_PROG) for t, _ in PROGRAM_PARTS)
COAT_FILES = (
    GEN / "decls/material/characters/pl/pl0020/model/texture/pl0020_coat_k_ng.decl",
    GEN / "textures/characters/pl/pl0020/model/texture/pl0020_coat_k.bimage",
    GEN / "textures/characters/pl/pl0020/model/texture/pl0020_coat_wet_k.bimage",
    GEN / "decls/renderprog/lppalbedocharacterwithspec_sebcoat.decl",
    GEN / "shader_retail/hlsl_pc/lppalbedocharacterwithspec_sebcoat.pd3d",
)


class Refused(SystemExit):
    def __init__(self, text):
        super().__init__("REFUSED: " + text)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------
# MD6 model (KB formats/models.md s.2)
# --------------------------------------------------------------------------
def _str(d, p):
    n = struct.unpack_from("<I", d, p)[0]
    return d[p + 4:p + 4 + n], p + 4 + n


def _pstr(s):
    return struct.pack("<I", len(s)) + s


def parse(d: bytes) -> dict:
    joints = d[0x30]
    p = struct.unpack_from(">I", d, 0x29)[0] + 0x2D
    for _ in range(joints):
        _, p = _str(d, p)
    count_at = p + 424 * ((joints + 7) // 8) - 4 * joints + 24
    nsub = struct.unpack_from(">I", d, count_at)[0]
    p = count_at + 4
    subs = []
    for _ in range(nsub):
        name, p = _str(d, p)
        mat, p = _str(d, p)
        flag = d[p]
        vc, tri = struct.unpack_from(">II", d, p + 1)
        box = d[p + 9:p + 33]
        p += 33
        verts = d[p:p + 32 * vc]
        p += 32 * vc
        idx = list(struct.unpack_from(">%dH" % (3 * tri), d, p))
        p += 6 * tri
        tail = d[p:p + 11]
        p += 11
        subs.append(dict(name=name, mat=mat, flag=flag, box=box, verts=verts, idx=idx, tail=tail))
    count = struct.unpack_from(">I", d, p)[0]
    p += 4
    draws = []
    for _ in range(count):
        mat, p = _str(d, p)
        si, first, last = struct.unpack_from(">III", d, p)
        p += 12
        draws.append([mat, si, first, last])
    if p + 4 != len(d):
        raise Refused("model does not parse to its end (%d of %d)" % (p + 4, len(d)))
    return dict(head=d[:count_at], subs=subs, draws=draws, magic=d[p:])


def build_sub(s: dict) -> bytes:
    return (_pstr(s["name"]) + _pstr(s["mat"]) + bytes([s["flag"]])
            + struct.pack(">II", len(s["verts"]) // 32, len(s["idx"]) // 3) + s["box"] + s["verts"]
            + struct.pack(">%dH" % len(s["idx"]), *s["idx"]) + s["tail"])


def build(m: dict) -> bytes:
    out = [m["head"], struct.pack(">I", len(m["subs"]))]
    out += [build_sub(s) for s in m["subs"]]
    out.append(struct.pack(">I", len(m["draws"])))
    out += [_pstr(mat) + struct.pack(">III", si, a, b) for mat, si, a, b in m["draws"]]
    out.append(m["magic"])
    return b"".join(out)


def rename_boots(d: bytes) -> bytes:
    """Point the m_boots1 record and its six draws at BOOTS_MAT. Nothing else changes."""
    m = parse(d)
    if build(m) != d:
        raise Refused("model does not rebuild byte for byte")
    s = m["subs"][0]
    mine = [dr for dr in m["draws"] if dr[1] == 0]
    if s["name"] != BOOT_SUB or s["mat"] != TOOLS_MAT:
        raise Refused("submesh 0 is not m_boots1 on the tools material")
    if sorted((a, b) for _, _, a, b in mine) != M_BOOTS1_DRAWS or any(dr[0] != TOOLS_MAT for dr in mine):
        raise Refused("m_boots1 draws are not the expected six on the tools material")
    if len(BOOTS_MAT) != len(TOOLS_MAT) or d.count(TOOLS_MAT) != 7 or BOOTS_MAT in d:
        raise Refused("expected exactly the seven m_boots1 tools names, found %d" % d.count(TOOLS_MAT))
    s["mat"] = BOOTS_MAT
    for dr in mine:
        dr[0] = BOOTS_MAT
    return build(m)


def rename_coat(d: bytes) -> bytes:
    n = d.count(COAT_OLD)
    if n != COAT_COUNT or COAT_NEW in d:
        raise Refused("expected %d %s names, found %d" % (COAT_COUNT, COAT_OLD.decode(), n))
    return d.replace(COAT_OLD, COAT_NEW)


def compose(stock: bytes, features) -> bytes:
    out = stock
    if "coat" in features:
        out = rename_coat(out)
    if "boots" in features:
        out = rename_boots(out)
    return out


def states(stock: bytes) -> dict:
    """payload sha -> frozenset of features, for the four states this route can write."""
    combos = [frozenset(), frozenset({"boots"}), frozenset({"coat"}), frozenset(FEATURES)]
    return {sha(compose(stock, c)): c for c in combos}


# --------------------------------------------------------------------------
# Packages
# --------------------------------------------------------------------------
def read_entry(path: Path) -> dict:
    view = PP.PackageView(str(path))
    try:
        idx = view.find(MODEL)
        if idx < 0:
            raise Refused("%s has no %s" % (path.name, MODEL))
        name_idx, off, comp, uncomp = view.entries[idx]
        later = [e[1] for e in view.entries if e[1] > off]
        room = (min(later) if later else view.dir_off) - off
        row = view.dir_off + view.entry_off + idx * 16
        payload = view.read_payload(idx)
    finally:
        view.close()
    with open(path, "rb") as f:
        f.seek(off)
        slot = f.read(room)
    return dict(off=off, comp=comp, uncomp=uncomp, room=room, row=row, name_idx=name_idx,
                payload=payload, slot=slot)


def planned(stock: dict, live: dict, features) -> tuple:
    """(slot bytes, comp size, payload) that puts this package's entry into `features`."""
    if (stock["off"], stock["room"]) != (live["off"], live["room"]):
        raise Refused("the model entry moved in this package; another tool rewrote it")
    if not features:
        return stock["slot"], stock["comp"], stock["payload"]
    payload = compose(stock["payload"], features)
    stream = PP.deflate(payload)
    if len(stream) > stock["room"]:
        raise Refused("new entry does not fit in place (%d > %d)" % (len(stream), stock["room"]))
    # Bytes after the stream stay stock. comp is the real stream length: no padding inside it.
    return stream + stock["slot"][len(stream):], len(stream), payload


def write_slot(path: Path, entry: dict, slot: bytes, comp: int, uncomp: int):
    with open(path, "r+b") as f:
        f.seek(entry["off"])
        f.write(slot)
        f.seek(entry["row"] + 8)
        f.write(struct.pack(">II", comp, uncomp))
        f.flush()
        os.fsync(f.fileno())


class Ctx:
    def __init__(self, game_root):
        live = Path(config.LIVE_GAME).resolve()
        self.root = Path(game_root).resolve() if game_root else live
        self.scratch = self.root != live
        self.stock_root = Path(config.GAME_ROOT).resolve()
        if self.stock_root == self.root:
            raise Refused("the stock reference and the target are the same folder")
        self.work = self.root / "pl0020_route_work" if self.scratch else WORK

    def packages(self, which: str):
        names = []
        for p in sorted((self.stock_root / "base").glob("*.tangoresource")):
            view = PP.PackageView(str(p))
            try:
                if view.find(MODEL) >= 0:
                    names.append(p.stem)
            finally:
                view.close()
        if self.scratch:
            names = [n for n in names if (self.root / "base" / (n + ".tangoresource")).is_file()]
        if which == "all":
            return names
        wanted = [CHAPTER1 if w.strip() == "ch1" else w.strip() for w in which.split(",") if w.strip()]
        bad = [w for w in wanted if w not in names]
        if bad or not wanted:
            raise Refused("unknown package(s) %s; choose ch1, all, or from %s" % (bad, ", ".join(names)))
        return wanted

    def look(self, name: str):
        stock = read_entry(self.stock_root / "base" / (name + ".tangoresource"))
        if sha(stock["payload"])[:12] not in STOCK_PAYLOADS:
            raise Refused("%s: the reference copy of the model is not stock" % name)
        live = read_entry(self.root / "base" / (name + ".tangoresource"))
        have = states(stock["payload"]).get(sha(live["payload"]))
        return stock, live, have

    def running_check(self):
        if self.scratch:
            return
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EvilWithin.exe", "/NH"],
                             capture_output=True, text=True).stdout
        if "EvilWithin.exe" in out:
            raise Refused("EvilWithin.exe is running. Close the game first. Nothing was changed.")
        PP.check_game_root(str(self.root))


# --------------------------------------------------------------------------
# Loose files for the boots, belt and buttons
# --------------------------------------------------------------------------
def stock_file(ctx, package: str, internal: str) -> bytes:
    view = PP.PackageView(str(ctx.stock_root / "base" / (package + ".tangoresource")))
    try:
        idx = view.find(internal)
        if idx < 0:
            raise Refused("%s.tangoresource has no %s" % (package, internal))
        return view.read_payload(idx)
    finally:
        view.close()


def boots_decl(stock: bytes) -> bytes:
    """The stock tools decl with our program, the sheet, and the rect of the tools atlas record."""
    nl = b"\r\n" if b"\r\n" in stock else b"\n"
    line = rb"(?m)^(lppalbedoprogram[ \t]+)" + STOCK_PROG.encode() + rb"(?=\r?$)"
    text, n = re.subn(line, lambda m: m.group(1) + NEW_PROG.encode() + nl + SHEET_KEY + b'\t"'
                      + SHEET_REF + b'"', stock)
    if n != 1 or SHEET_KEY in stock or b"transmissionmap" in stock:
        raise Refused("the stock tools decl is not the expected plain character decl")
    text, n = re.subn(rb"(?<![a-z])virtualmapping\s*\{[^}]*\}", TOOLS_RECT, text)
    if n != 1:
        raise Refused("expected one virtualmapping line in the tools decl, found %d" % n)
    return text


def program_files(ctx) -> list:
    """The renderprog set: stock decl, binding table and vertex program under the new name, and
    our pixel program behind the stock 8-byte header."""
    if not SHADER_SOURCE.is_file():
        raise Refused("missing %s" % SHADER_SOURCE)
    dxbc = SR.compile_dxbc(ctx.stock_root, SHADER_SOURCE.read_bytes())
    out = []
    for (template, package), rel in zip(PROGRAM_PARTS, PROGRAM_FILES):
        data = stock_file(ctx, package, template % STOCK_PROG)
        if rel.suffix == ".pd3d":
            data = SR.program_payload(data, dxbc)
        elif rel.suffix == ".shaderbin2" and SHEET_KEY not in data:
            raise Refused("the stock binding table does not list %s" % SHEET_KEY.decode())
        out.append((ctx.root / rel, data))
    return out


def build_sheet(png: Path, out: Path) -> bytes:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(REPO / "scripts" / "bimage_writer.py"), "--in", str(png), "--out", str(out),
           "--role", "diffuse", "--top-size", "2048x2048", "--mips", "auto"]
    if subprocess.run(cmd).returncode != 0 or not out.is_file():
        raise Refused("bimage_writer failed for %s" % png)
    return out.read_bytes()


def put_file(path: Path, data: bytes, backup_dir: Path):
    if path.is_file():
        if path.read_bytes() == data:
            return
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / path.name).write_bytes(path.read_bytes())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)
    if path.read_bytes() != data:
        raise Refused("read-back mismatch: %s" % path)
    print("wrote    : %s" % path)


def boots_loose(ctx: Ctx, sheet_png):
    """(path, bytes) pairs for the loose files, all built before anything is written."""
    files = program_files(ctx)
    files.append((ctx.root / DECL_REL, boots_decl(stock_file(ctx, CHAPTER1, STOCK_DECL))))
    dest = ctx.root / SHEET_REL
    png = Path(sheet_png) if sheet_png else (None if dest.is_file() else DEFAULT_SHEET)
    if png:
        if not png.is_file():
            raise Refused("missing sheet %s; give --sheet <png>" % png)
        files.append((dest, build_sheet(png, ctx.work / "build" / SHEET_REL.name)))
    return files


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def label(features) -> str:
    if features is None:
        return "UNKNOWN (not a state this route writes)"
    return "+".join(sorted(features)) or "stock"


def cmd_status(a):
    ctx = Ctx(a.game_root)
    rc = 0
    print("game root: %s" % ctx.root)
    for name in ctx.packages("all"):
        _, _, have = ctx.look(name)
        rc |= have is None
        print("%-28s %s" % (name, label(have)))
    for rel in (DECL_REL, SHEET_REL) + PROGRAM_FILES:
        p = ctx.root / rel
        print("%-48s %s" % (p.name, sha(p.read_bytes())[:12] if p.is_file() else "not installed"))
    return int(rc)


def cmd_build(a):
    ctx = Ctx(a.game_root)
    for path, data in program_files(ctx) + [(ctx.root / DECL_REL, boots_decl(stock_file(ctx, CHAPTER1, STOCK_DECL)))]:
        print("built    : %-48s %6d bytes %s" % (path.name, len(data), sha(data)[:12]))
    for name in ctx.packages(a.packages):
        stock, live, have = ctx.look(name)
        for features in ({"boots"}, {"coat"}, set(FEATURES)):
            _, comp, payload = planned(stock, live, features)
            parse(payload)
            print("%-28s %-11s fits: %d of %d bytes" % (name, label(features), comp, stock["room"]))
        print("%-28s now        %s" % (name, label(have)))
    return 0


def change(ctx: Ctx, names, feature: str, add: bool):
    """Move each package to the new state.  Everything is planned before the first write."""
    jobs = []
    for name in names:
        stock, live, have = ctx.look(name)
        if have is None:
            raise Refused("%s: the model entry is in an unknown state; nothing written" % name)
        want = have | {feature} if add else have - {feature}
        if want == have:
            print("%-28s already %s" % (name, label(have)))
            continue
        jobs.append((name, live, want, planned(stock, live, want)))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for name, live, want, (slot, comp, payload) in jobs:
        path = ctx.root / "base" / (name + ".tangoresource")
        if not ctx.scratch:
            ensure_pristine(ctx, name)
        saved = ctx.work / "backup" / stamp / (name + ".entry.json")
        saved.parent.mkdir(parents=True, exist_ok=True)
        saved.write_text(json.dumps(dict(off=live["off"], row=live["row"], comp=live["comp"],
                                         uncomp=live["uncomp"], slot_hex=live["slot"].hex())))
        try:
            write_slot(path, live, slot, comp, len(payload))
            if sha(read_entry(path)["payload"]) != sha(payload):
                raise Refused("%s: read-back mismatch" % name)
        except BaseException:
            write_slot(path, live, live["slot"], live["comp"], live["uncomp"])
            print("%s: write failed; the previous entry was put back" % name)
            raise
        if not ctx.scratch:
            PP.record_companion(path.name, PP.sha256_file(str(path)))
        print("%-28s now %s" % (name, label(want)))
    return 0


def ensure_pristine(ctx: Ctx, name: str):
    """The full stock copy must be in TEW_WORK\\package_backup before a package is touched."""
    pkg = name + ".tangoresource"
    ref = ctx.stock_root / "base" / pkg
    kept = PP.BACKUP_DIR / pkg
    want = PP.sha256_file(str(ref))
    if not kept.is_file():
        PP.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        import shutil
        shutil.copyfile(ref, kept)
        print("backup   : %s" % kept)
    if PP.sha256_file(str(kept)) != want:
        raise Refused("%s: the copy in %s is not the stock file" % (pkg, PP.BACKUP_DIR))


def cmd_apply(a):
    ctx = Ctx(a.game_root)
    ctx.running_check()
    names = ctx.packages(a.packages)
    if a.feature == "boots":
        backup = ctx.work / "backup" / ("loose_" + time.strftime("%Y%m%d_%H%M%S"))
        files = boots_loose(ctx, a.sheet)
        # Every package must be writable before the loose files go in.
        for name in names:
            stock, live, have = ctx.look(name)
            if have is None:
                raise Refused("%s: the model entry is in an unknown state; nothing written" % name)
            planned(stock, live, have | {"boots"})
        for path, data in files:
            put_file(path, data, backup)
    else:
        if a.sheet:
            raise Refused("--sheet is for the boots; use .\\stem coat update-texture for the coat")
        missing = [str(r) for r in COAT_FILES if not (ctx.root / r).is_file()]
        if missing:
            raise Refused("coat loose files are not installed (run .\\stem coat install): %s" % missing)
    return change(ctx, names, a.feature, True)


def cmd_remove(a):
    ctx = Ctx(a.game_root)
    ctx.running_check()
    change(ctx, ctx.packages(a.packages), a.feature, False)
    if a.feature == "boots":
        seen = [(n, ctx.look(n)[2]) for n in ctx.packages("all")]
        still = [n for n, have in seen if have is None or "boots" in have]
        if still:
            print("boots loose files kept; still used by: %s" % ", ".join(still))
            return 0
        for rel in (DECL_REL, SHEET_REL) + PROGRAM_FILES:
            p = ctx.root / rel
            if p.is_file():
                keep = ctx.work / "backup" / ("removed_" + time.strftime("%Y%m%d_%H%M%S"))
                keep.mkdir(parents=True, exist_ok=True)
                (keep / p.name).write_bytes(p.read_bytes())
                p.unlink()
                print("removed  : %s" % p)
    return 0


def cmd_sheet(a):
    ctx = Ctx(a.game_root)
    ctx.running_check()
    dest = ctx.root / SHEET_REL
    if not dest.is_file():
        raise Refused("the boots feature is not applied; run apply --feature boots first")
    data = build_sheet(Path(a.png), ctx.work / "build" / SHEET_REL.name)
    put_file(dest, data, ctx.work / "backup" / ("sheet_" + time.strftime("%Y%m%d_%H%M%S")))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-root", help="test only: a scratch copy of the game folder")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(func=cmd_status)
    p = sub.add_parser("build")
    p.add_argument("--packages", default="ch1")
    p.set_defaults(func=cmd_build)
    for verb, fn in (("apply", cmd_apply), ("remove", cmd_remove)):
        p = sub.add_parser(verb)
        p.add_argument("--feature", required=True, choices=FEATURES)
        p.add_argument("--packages", default="ch1", help="ch1 (default), all, or comma list")
        if verb == "apply":
            p.add_argument("--sheet", help="boots, belt and buttons PNG; default is the starting sheet in TEW_WORK")
        p.set_defaults(func=fn)
    p = sub.add_parser("sheet")
    p.add_argument("--png", required=True)
    p.set_defaults(func=cmd_sheet)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
