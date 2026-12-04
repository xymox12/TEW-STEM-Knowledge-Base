#!/usr/bin/env python3
"""Leather shoes on the default Sebastian model (pl0000), in every package that has it.

This is the install that was first made by hand on 2026-12-02/03 (KB TEX-T61, TEX-OI-56):

  1. pl0000_ng.bmd6model in each package: the boot submesh record and its four draws name
     pl0000_shoes_c_ng instead of pl0000_tools_c_ng (same length, nothing else changes).
  2. loose files under base\\generated: the shoes material decl, its sheet, and the matte
     program lppalbedocharacterwithspec_sebkit. The copies come from local\\shoes
     (git-ignored: they are derived from the game).

No separate install record is needed: every write is recognised by comparing a package's
model entry with the states composed from the stock reference, so remove also undoes the
hand-made patch, including its chapter 1 part in pl0020_ng.bmd6model.

    .\\stem shoes status
    .\\stem shoes apply  [--packages all|ch1|a,b] [--surfaces boots]
    .\\stem shoes remove [--packages all|ch1|a,b]

Game closed for apply and remove.
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import patch_packages as PP  # noqa: E402
import pl0020_route as R  # noqa: E402
import boots_route as BR  # noqa: E402
import shader_route as SR  # noqa: E402

MODEL = "generated/nextgen/characters/pl/pl0000/model/pl0000_ng.bmd6model"
TOOLS = R.TOOLS_MAT
SHOES = b"characters/pl/pl0000/model/texture/pl0000_shoes_c_ng"
# The chapter 1 part of the hand-made patch: m_boots1 record and the four boot and lace draws.
# Only recognised so that it can be removed; the current route for that model is `stem longcoat`.
OLD_CH1_OFFSETS = (0x442B, 0x17E8E3, 0x17E927, 0x17E96B, 0x17E9AF)

SOURCE = config.LOCAL / "shoes"
GEN = Path("base") / "generated"
FILES = (  # (file name in local\shoes, path under the game's base\generated)
    ("pl0000_shoes_c_ng.decl", "decls/material/characters/pl/pl0000/model/texture/pl0000_shoes_c_ng.decl"),
    ("pl0000_shoes.bimage", "textures/characters/pl/pl0000/model/texture/pl0000_shoes.bimage"),
    ("lppalbedocharacterwithspec_sebkit.pd3d", "shader_retail/hlsl_pc/lppalbedocharacterwithspec_sebkit.pd3d"),
    ("lppalbedocharacterwithspec_sebkit.vd3d", "shader_retail/hlsl_pc/lppalbedocharacterwithspec_sebkit.vd3d"),
    ("lppalbedocharacterwithspec_sebkit.decl", "decls/renderprog/lppalbedocharacterwithspec_sebkit.decl"),
    ("lppalbedocharacterwithspec_sebkit.shaderbin2",
     "renderprogs/shader_retail/pc_d3d/lppalbedocharacterwithspec_sebkit.shaderbin2"),
)


def rename(stock: bytes, offsets) -> bytes:
    out = bytearray(stock)
    for off in offsets:
        if stock[off:off + len(TOOLS)] != TOOLS or len(SHOES) != len(TOOLS):
            raise R.Refused("no tools material name at 0x%X in the stock model" % off)
        out[off:off + len(TOOLS)] = SHOES
    return bytes(out)


def states(stock: bytes) -> dict:
    """payload sha -> frozenset of surfaces, for every state of the pl0000 entry."""
    out = {}
    names = list(BR.SURFACES)
    for n in range(len(names) + 1):
        for combo in itertools.combinations(names, n):
            offs = [o for s in combo for o in BR.SURFACES[s]]
            out[R.sha(rename(stock, offs))] = frozenset(combo)
    return out


def label(have) -> str:
    if have is None:
        return "UNKNOWN (not a state this route writes)"
    return "shoes: " + ", ".join(sorted(have)) if have else "stock"


def entry(path: Path, internal: str) -> dict:
    view = PP.PackageView(str(path))
    try:
        idx = view.find(internal)
        if idx < 0:
            return None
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


def planned(stock: dict, live: dict, payload: bytes) -> tuple:
    """(slot bytes, comp size) that writes `payload` into the live entry, in place."""
    if payload == stock["payload"] and (stock["off"], stock["room"]) == (live["off"], live["room"]):
        return stock["slot"], stock["comp"]          # byte for byte the stock slot
    stream = stock["slot"][:stock["comp"]] if payload == stock["payload"] else PP.deflate(payload)
    if len(stream) > live["room"]:
        raise R.Refused("new entry does not fit in place (%d > %d)" % (len(stream), live["room"]))
    return stream + live["slot"][len(stream):], len(stream)


def packages(ctx, which: str) -> list:
    names = []
    for p in sorted((ctx.stock_root / "base").glob("*.tangoresource")):
        view = PP.PackageView(str(p))
        try:
            if view.find(MODEL) >= 0:
                names.append(p.stem)
        finally:
            view.close()
    if ctx.scratch:
        names = [n for n in names if (ctx.root / "base" / (n + ".tangoresource")).is_file()]
    if which == "all":
        return names
    wanted = [R.CHAPTER1 if w.strip() == "ch1" else w.strip() for w in which.split(",") if w.strip()]
    bad = [w for w in wanted if w not in names]
    if bad or not wanted:
        raise R.Refused("unknown package(s) %s; choose ch1, all, or from %s" % (bad, ", ".join(names)))
    return wanted


def look(ctx, name: str):
    """(stock entry, live entry, surfaces or None) for the pl0000 model."""
    stock = entry(ctx.stock_root / "base" / (name + ".tangoresource"), MODEL)
    live = entry(ctx.root / "base" / (name + ".tangoresource"), MODEL)
    return stock, live, states(stock["payload"]).get(R.sha(live["payload"]))


def look_old_ch1(ctx, name: str):
    """The hand-made chapter 1 patch in the pl0020 entry: (stock, live, wanted payload) or None."""
    stock = entry(ctx.stock_root / "base" / (name + ".tangoresource"), R.MODEL)
    if stock is None:
        return None
    live = entry(ctx.root / "base" / (name + ".tangoresource"), R.MODEL)
    for base in (stock["payload"], R.compose(stock["payload"], {"coat"})):
        if live["payload"] == rename(base, OLD_CH1_OFFSETS):
            return stock, live, base
    return None


def other_route_active(ctx) -> str:
    """The older boots test and ship routes use the same loose names and keep their own records."""
    if ctx.scratch:
        return ""
    for folder in ("boots_route", "boots_ship"):
        m = config.WORK / folder / "manifest.json"
        if m.is_file() and json.loads(m.read_text(encoding="utf-8")).get("entries"):
            return folder
    return ""


def write(ctx, name: str, internal: str, live: dict, payload: bytes, slot: bytes, comp: int, stamp: str):
    path = ctx.root / "base" / (name + ".tangoresource")
    if not ctx.scratch:
        R.ensure_pristine(ctx, name)
    saved = ctx.work_shoes / "backup" / stamp / ("%s.%s.json" % (name, internal.rsplit("/", 1)[-1]))
    saved.parent.mkdir(parents=True, exist_ok=True)
    saved.write_text(json.dumps(dict(off=live["off"], row=live["row"], comp=live["comp"],
                                     uncomp=live["uncomp"], slot_hex=live["slot"].hex())))
    try:
        R.write_slot(path, live, slot, comp, len(payload))
        if entry(path, internal)["payload"] != payload:
            raise R.Refused("%s: read-back mismatch" % name)
    except BaseException:
        R.write_slot(path, live, live["slot"], live["comp"], live["uncomp"])
        print("%s: write failed; the previous entry was put back" % name)
        raise
    if not ctx.scratch:
        PP.record_companion(path.name, PP.sha256_file(str(path)))


def context(game_root):
    ctx = R.Ctx(game_root)
    ctx.work_shoes = (ctx.root / "shoes_route_work") if ctx.scratch else SOURCE
    return ctx


def cmd_status(a):
    ctx = context(a.game_root)
    rc = 0
    print("game root: %s" % ctx.root)
    for name in packages(ctx, "all"):
        have = look(ctx, name)[2]
        old = look_old_ch1(ctx, name)
        rc |= have is None
        print("%-28s %s%s" % (name, label(have), "  + old chapter 1 shoe patch (pl0020)" if old else ""))
    for src, rel in FILES:
        p = ctx.root / GEN / rel
        s = SOURCE / src
        if not p.is_file():
            text = "not installed"
        elif s.is_file() and p.read_bytes() == s.read_bytes():
            text = "installed"
        else:
            text = "present, differs from local\\shoes"
        print("%-48s %s" % (src, text))
    return int(rc)


def cmd_apply(a):
    ctx = context(a.game_root)
    ctx.running_check()
    owner = other_route_active(ctx)
    if owner:
        raise R.Refused("the %s route is installed; run .\\stem uninstall first" % owner)
    surfaces = frozenset(BR.parse_surfaces(a.surfaces))
    missing = [src for src, _ in FILES if not (SOURCE / src).is_file()]
    if missing:
        raise R.Refused("missing in %s: %s" % (SOURCE, ", ".join(missing)))
    jobs = []
    for name in packages(ctx, a.packages):          # everything is planned before the first write
        stock, live, have = look(ctx, name)
        if have is None:
            raise R.Refused("%s: the model entry is in an unknown state; nothing written" % name)
        if have == surfaces:
            print("%-28s already %s" % (name, label(have)))
            continue
        payload = rename(stock["payload"], [o for s in surfaces for o in BR.SURFACES[s]])
        jobs.append((name, live, payload) + planned(stock, live, payload))
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for src, rel in FILES:                          # loose files first, so no model names a missing one
        R.put_file(ctx.root / GEN / rel, (SOURCE / src).read_bytes(), ctx.work_shoes / "backup" / stamp)
    for name, live, payload, slot, comp in jobs:
        write(ctx, name, MODEL, live, payload, slot, comp, stamp)
        print("%-28s now %s" % (name, label(surfaces)))
    return 0


def cmd_remove(a):
    ctx = context(a.game_root)
    ctx.running_check()
    owner = other_route_active(ctx)
    if owner:
        print("shoes: the %s route is installed and removes its own patch; nothing done here" % owner)
        return 0
    stamp = time.strftime("%Y%m%d_%H%M%S")
    rc = changed = 0
    for name in packages(ctx, a.packages):
        stock, live, have = look(ctx, name)
        if have is None:
            print("%-28s REFUSED: unknown pl0000 model entry; left alone" % name)
            rc = 1
        elif have:
            slot, comp = planned(stock, live, stock["payload"])
            write(ctx, name, MODEL, live, stock["payload"], slot, comp, stamp)
            print("%-28s pl0000 restored to stock" % name)
            changed += 1
        old = look_old_ch1(ctx, name)
        if old:
            stock20, live20, payload = old
            slot, comp = planned(stock20, live20, payload)
            write(ctx, name, R.MODEL, live20, payload, slot, comp, stamp)
            print("%-28s old chapter 1 shoe patch removed from pl0020" % name)
            changed += 1
    still = [n for n in packages(ctx, "all") if look(ctx, n)[2] != frozenset() or look_old_ch1(ctx, n)]
    if still:
        print("shoes loose files kept; still used or unknown in: %s" % ", ".join(still))
        return rc
    keep = ctx.work_shoes / "backup" / ("removed_" + stamp)
    for src, rel in FILES:
        p = ctx.root / GEN / rel
        if p.is_file():
            keep.mkdir(parents=True, exist_ok=True)
            (keep / p.name).write_bytes(p.read_bytes())
            p.unlink()
            print("removed  : %s" % p)
            changed += 1
    if not changed and not rc:
        print("shoes: nothing to remove")
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-root", help="test only: a scratch copy of the game folder")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(func=cmd_status)
    p = sub.add_parser("apply")
    p.add_argument("--packages", default="all")
    p.add_argument("--surfaces", default="boots")
    p.set_defaults(func=cmd_apply)
    p = sub.add_parser("remove")
    p.add_argument("--packages", default="all")
    p.set_defaults(func=cmd_remove)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
