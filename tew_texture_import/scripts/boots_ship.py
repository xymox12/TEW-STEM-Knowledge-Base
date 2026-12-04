"""Ship route for the leather boots and belt (copy of the proven K test).

apply   : (1) the model and shader package patches, with no loose files (boots_route --no-loose)
          (2) p1.tangoresource replaced with a copy that adds the shoes decl and an opaque
              sheet as entries in the _PATCH_COMMON_ group (add_p1_entry_v2 layout)
uninstall: reverses (1) through boots_route, and restores the stock p1 from the backup
           with a hash check.

Nothing is written to the game until every step before it has passed.
  python scripts\\boots_ship.py apply --png <look boots.png> --game-root <game>
  python scripts\\boots_ship.py status --game-root <game>
  python scripts\\boots_ship.py uninstall --game-root <game>
"""
import argparse
import hashlib
import os
import shutil
import struct
import sys
import zlib
from pathlib import Path

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402
import shader_route as SR  # noqa: E402
import boots_probe as BP  # noqa: E402
import boots_route as BR  # noqa: E402
import add_p1_entry_v2 as V2  # noqa: E402

WORK = config.WORK / "boots_ship"
P1 = "p1.tangoresource"
STOCK_P1_SHA = "8d2b8f9613bf3de33076" + "4311213a1073fdc8bcf945eab1b64f1898a5b40fe208"
GROUP = "_PATCH_COMMON_"
DECL_ENTRY = "generated/decls/material/characters/pl/pl0000/model/texture/pl0000_shoes_c_ng.decl"
DECL_OBJECT = "characters/pl/pl0000/model/texture/pl0000_shoes_c_ng"
SHEET_ENTRY = "generated/textures/characters/pl/pl0000/model/texture/pl0000_shoes.bimage"
SHEET_OBJECT = "characters/pl/pl0000/model/texture/pl0000_shoes"


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def opaque_sheet(png):
    """Strip alpha (the first sheet had alpha 0 pixels and rendered transparent) and build the bimage."""
    from PIL import Image
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = WORK / "boots_opaque.png"
    Image.open(png).convert("RGB").save(tmp)
    return BR.build_sheet(tmp)


def build_p1(src: bytes, decl: bytes, sheet: bytes) -> bytes:
    dir_field, dir_off, dir_size = V2.parse_header(src)
    P = V2.parse_dir(src[dir_off:dir_off + dir_size])
    payload_area = src[dir_field + 8:dir_off]
    cur = dir_off
    newp = bytearray()
    new_obj = []
    for entry, obj, typ, blob in [(DECL_ENTRY, DECL_OBJECT, "material", decl),
                                  (SHEET_ENTRY, SHEET_OBJECT, "image", sheet)]:
        ni = V2.pool_index(P, entry)
        oi = V2.pool_index(P, obj)
        ti = V2.pool_index(P, typ)
        co = zlib.compressobj(9, zlib.DEFLATED, -15)
        stored = co.compress(blob) + co.flush(zlib.Z_SYNC_FLUSH)
        P["ent"].append([ni, cur, len(stored), len(blob)])
        newp += stored
        cur += len(stored)
        first = len(P["A"])
        P["A"].append(len(P["ent"]) - 1)
        P["objs"].append([oi, ti, 1, first])
        new_obj.append(len(P["objs"]) - 1)
    gi = [i for i, g in enumerate(P["grps"]) if P["pool"][g[0]] == GROUP.encode("latin-1")]
    if len(gi) != 1:
        raise SystemExit("group %s not found in p1" % GROUP)
    g = P["grps"][gi[0]]
    members = P["B"][g[3]:g[3] + g[1]]
    newfirst = len(P["B"])
    P["B"] = P["B"] + members + new_obj
    P["grps"][gi[0]] = [g[0], g[1] + len(new_obj), g[2], newfirst]
    newdir = V2.build_dir(P)
    head = bytearray(src[:dir_field]) + struct.pack(">II", dir_off + len(newp), len(newdir))
    out = bytes(head) + payload_area + bytes(newp) + newdir
    # self-check: the new entries must be found with the right payloads
    f3, o3, s3 = V2.parse_header(out)
    P3 = V2.parse_dir(out[o3:o3 + s3])
    for name, blob in ((DECL_ENTRY, decl), (SHEET_ENTRY, sheet)):
        hits = [e for e in P3["ent"] if P3["pool"][e[0]] == name.encode("latin-1")]
        if not hits:
            raise SystemExit("self-check: %s missing" % name)
        off, comp = hits[0][1], hits[0][2]
        got = zlib.decompressobj(-15).decompress(out[off:off + comp])
        if got != blob:
            raise SystemExit("self-check: %s does not decompress to its payload" % name)
    return out


def replace_file(dst: Path, data: bytes):
    tmp = dst.with_name(dst.name + ".ship_tmp")
    tmp.write_bytes(data)
    if sha_file(tmp) != sha_bytes(data):
        tmp.unlink()
        SR.fail("write check failed for %s" % dst)
    os.replace(tmp, dst)


def cmd_apply(a):
    root = Path(a.game_root).resolve()
    SR.check_root(root, scratch=False)
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    state = SR.load_state(WORK)
    if state.get("p1"):
        SR.fail("the boots ship route is already applied; uninstall it first")
    p1 = root / "base" / P1
    live = p1.read_bytes()
    WORK.mkdir(parents=True, exist_ok=True)
    backup = WORK / "p1_stock.tangoresource"
    if not backup.is_file():
        if sha_bytes(live) != STOCK_P1_SHA:
            SR.fail("live p1 is not the stock file (hash %s); refusing to back it up as stock"
                    % sha_bytes(live)[:12])
        shutil.copy2(p1, backup)
    if sha_file(backup) != STOCK_P1_SHA:
        SR.fail("backup %s does not match the stock hash" % backup)
    if sha_bytes(live) != STOCK_P1_SHA:
        SR.fail("live p1 is not stock; undo the earlier route first")
    sheet = opaque_sheet(Path(a.png))
    inner = root / "base" / BP.MODEL_PKG
    stock_decl = SR.Entry(inner, BP.STOCK_DECL).payload
    decl = BR.decl_with_sheet(stock_decl)
    new_p1 = build_p1(live, decl, sheet)
    (WORK / "p1_new.tangoresource").write_bytes(new_p1)
    print("p1 built : %d bytes, sha256 %s" % (len(new_p1), sha_bytes(new_p1)[:12]))
    # package patches first (model and shader), no loose files
    ba = argparse.Namespace(png=a.png, surfaces=BR.DEFAULT_SURFACES, game_root=str(root), no_loose=True)
    if BR.cmd_apply(ba) != 0:
        SR.fail("package patches failed; p1 not changed")
    replace_file(p1, new_p1)
    state = SR.load_state(WORK)
    state["p1"] = {"path": str(p1), "stock_sha256": STOCK_P1_SHA, "new_sha256": sha_bytes(new_p1)}
    SR.save_state(WORK, state)
    print("p1       : replaced, sha256 %s" % sha_bytes(new_p1)[:12])
    print("Next: start the game fresh (no loose_mode) and load chapter 5.")
    return 0


def cmd_status(a):
    root = Path(a.game_root).resolve()
    p1 = root / "base" / P1
    state = SR.load_state(WORK)
    print("p1 now : %s" % sha_bytes(p1.read_bytes())[:12])
    print("applied: %s" % ("yes" if state.get("p1") else "no"))
    BR.cmd_status(argparse.Namespace(game_root=str(root)))
    return 0


def cmd_uninstall(a):
    root = Path(a.game_root).resolve()
    if SR.game_running():
        SR.fail("EvilWithin.exe is running; close the game first")
    BR.cmd_uninstall(argparse.Namespace(game_root=str(root)))
    backup = WORK / "p1_stock.tangoresource"
    p1 = root / "base" / P1
    if backup.is_file():
        if sha_file(backup) != STOCK_P1_SHA:
            SR.fail("backup does not match the stock hash; not restoring")
        replace_file(p1, backup.read_bytes())
        print("p1       : restored stock, sha256 %s" % sha_file(p1)[:12])
    state = SR.load_state(WORK)
    state["p1"] = None
    SR.save_state(WORK, state)
    if sha_file(p1) != STOCK_P1_SHA:
        SR.fail("p1 is not stock after uninstall")
    print("uninstall: stock restored and checked")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("apply")
    p.add_argument("--png", required=True)
    p.add_argument("--game-root", default=str(config.LIVE_GAME))
    p.set_defaults(func=cmd_apply)
    for name, fn in (("status", cmd_status), ("uninstall", cmd_uninstall)):
        q = sub.add_parser(name)
        q.add_argument("--game-root", default=str(config.LIVE_GAME))
        q.set_defaults(func=fn)
    a = ap.parse_args(argv)
    return a.func(a)


if __name__ == "__main__":
    sys.exit(main())
