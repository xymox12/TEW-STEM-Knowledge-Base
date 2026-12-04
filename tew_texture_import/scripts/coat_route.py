r"""Sebastian's raincoat look (pl0020) as loose files plus a model-name patch.

Subcommands:
    status          read-only: source files against their sha256, and the live game
    plan            read-only: lists every file install would write
    build, verify   read-only: build and check the new model entries (pl0020_route.py)
    install         loose files, then the coat names in the chapter 1 model entry
    uninstall       coat names back to stock in every package that has them, then the loose files
    update-texture  replace the dry sheet, wet sheet or normal

The model entry is written by pl0020_route.py, which composes it with the chapter 1 boots, so
neither route overwrites the other.  Other chapters: .\stem longcoat apply --feature coat
--packages all.  Writes need the game closed.

Source files: TEW_COAT_WORK, default local\coat in the repository (git-ignored).
Live game: TEW_LIVE_GAME (from env.ps1).
"""
import argparse
import hashlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent            # tew_texture_import
WORK = Path(os.environ.get("TEW_COAT_WORK")
            or REPO / "local" / "coat")
SRC = WORK / "build" / "coat_sebcoat_set"   # the coat set with the coat-only albedo program (sebcoat)
STOCK_WETBLEND = WORK / "build" / "occluder_flat" / "stock" / "occluderdetail_wetblend.shaderbin2"
LIVE_GAME = os.environ.get("TEW_LIVE_GAME")

GENERATED = "base/generated"
# (source file in SRC, path under the game's base/generated, sha256 of the source)
LOOSE_FILES = [
    ("occluderdetail_sebkit.pd3d",
     "shader_retail/hlsl_pc/occluderdetail_sebkit.pd3d",
     "aa79955749ade4f5d8607049ae2c22f8a6414e0dd70c64beb5df79ba21410146"),
    ("occluderdetail_sebkit.vd3d",
     "shader_retail/hlsl_pc/occluderdetail_sebkit.vd3d",
     "66a4084baf0b34a7aab040c4e55de8afd06025479f5af8f411a0d0c760c999f5"),
    ("occluderdetail_sebkit.decl",
     "decls/renderprog/occluderdetail_sebkit.decl",
     "9752d3186fab288c01a4c029d302b7e1a8abb34773d0a94b5d871b5070555ed3"),
    ("occluderdetail_sebkit.shaderbin2",
     "renderprogs/shader_retail/pc_d3d/occluderdetail_sebkit.shaderbin2",
     "86beea0e8291fb798213172e513f29374aa6546a8b39816fa9cecc91b5b41084"),
    ("pl0020_coat_k_ng.decl",
     "decls/material/characters/pl/pl0020/model/texture/pl0020_coat_k_ng.decl",
     "cbca19e799418beb0288f7f6ebcf649de23aabee0fd266d32ab12be27aa0cd22"),
    ("pl0020_coat_k.bimage",
     "textures/characters/pl/pl0020/model/texture/pl0020_coat_k.bimage",
     "32fa261429388036285ff894039c8030aceae19177f260afb594c5120d7429b5"),
    ("pl0020_coat_test_n.bimage",
     "textures/characters/pl/pl0020/model/texture/pl0020_coat_test_n.bimage",
     "273b36e6064550f9120d1c5d42360a28a5507a8a7ea8672c213cd31119805ce7"),
    # Wet sheet for the coat's translucencymask key (t13). Placeholder copy of the dry sheet until `update-texture --wet` runs.
    ("pl0020_coat_wet_k.bimage",
     "textures/characters/pl/pl0020/model/texture/pl0020_coat_wet_k.bimage",
     "32fa261429388036285ff894039c8030aceae19177f260afb594c5120d7429b5"),
    # Coat-only albedo program (sebcoat): a port of stock wetblend with the sheet at t8.
    ("lppalbedocharacterwithspec_sebcoat.pd3d",
     "shader_retail/hlsl_pc/lppalbedocharacterwithspec_sebcoat.pd3d",
     "7c1030fbea0538a900369cef41c351bc795cabb622f9326b8204ca952350e6b1"),
    ("lppalbedocharacterwithspec_sebcoat.vd3d",
     "shader_retail/hlsl_pc/lppalbedocharacterwithspec_sebcoat.vd3d",
     "528cef5ef6c93aa6754b88121b6f6f1fb90a8338e0d462c992435729120bd76c"),
    ("lppalbedocharacterwithspec_sebcoat.shaderbin2",
     "renderprogs/shader_retail/pc_d3d/lppalbedocharacterwithspec_sebcoat.shaderbin2",
     "039938cc2e1d014a2fd69b387a638304a9550f7465c5d2f0c88fac5fc90e7741"),
    ("lppalbedocharacterwithspec_sebcoat.decl",
     "decls/renderprog/lppalbedocharacterwithspec_sebcoat.decl",
     "43d9bbc39a4ef14d45d1510b19c41236edadc2cc09f32ce208ea2aeb1d00915c"),
]
KEEP_IN_GAME = ("decls/renderprog/lppalbedocharacterwithspec_sebkit.decl",
                "bdea4de57d5fd9c6793c2ee469f7f54cee159ad7bcc36dacfdc46545207c67f3")


TEST_DIR = WORK / "build" / "coat_apply_test"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def game_running() -> bool:
    if os.name != "nt":
        return False
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EvilWithin.exe"],
                         capture_output=True, text=True).stdout
    return "EvilWithin.exe" in out


GAME_OVERRIDE = None


def need_game():
    if GAME_OVERRIDE:
        return Path(GAME_OVERRIDE)
    if not LIVE_GAME:
        raise SystemExit("ERROR: TEW_LIVE_GAME is not set. Load env.ps1 first.")
    return Path(LIVE_GAME)


def cmd_status(_a) -> int:
    rc = 0
    print(f"Source: {SRC}")
    for name, _rel, want in LOOSE_FILES:
        p = SRC / name
        if not p.is_file():
            print(f"  MISSING  {name}")
            rc = 1
            continue
        ok = sha256(p) == want
        print(f"  {'OK     ' if ok else 'BAD    '} {name}")
        rc |= 0 if ok else 1
    if STOCK_WETBLEND.is_file():
        same = sha256(STOCK_WETBLEND) == LOOSE_FILES[3][2]
        print(f"  {'OK     ' if same else 'BAD    '} shaderbin2 matches stock occluderdetail_wetblend")
        rc |= 0 if same else 1
    else:
        print("  MISSING  stock occluderdetail_wetblend.shaderbin2 (cannot check the shaderbin2)")
        rc = 1

    game = need_game()
    print(f"\nLive game: {game}")
    running = game_running()
    print("  EvilWithin.exe: " + ("RUNNING (close it before any write)" if running else "not running"))
    for name, rel, _want in LOOSE_FILES:
        dest = game / GENERATED / rel
        print(f"  {'installed' if dest.is_file() else 'not installed':14} {rel}")
    keep_rel, keep_hash = KEEP_IN_GAME
    keep = game / GENERATED / keep_rel
    if keep.is_file():
        same = sha256(keep) == keep_hash
        print(f"  {'OK' if same else 'CHANGED'}          {keep_rel} (keep, not touched)")
    else:
        print(f"  not installed  {keep_rel} (belongs to the shoes route)")
    return rc


def cmd_plan(_a) -> int:
    game = need_game()
    print("install would write these loose files under the live game:")
    for name, rel, _want in LOOSE_FILES:
        print(f"  {SRC / name}  ->  {game / GENERATED / rel}")
    print("\nNot written by this route: " + KEEP_IN_GAME[0] + " and the boots files.")
    print("Model: the ten coat names in the chapter 1 pl0020 model entry (pl0020_route.py).")
    return 0


def _model(*args) -> int:
    import pl0020_route
    argv = (["--game-root", GAME_OVERRIDE] if GAME_OVERRIDE else []) + list(args)
    return pl0020_route.main(argv)


def cmd_build(_a) -> int:
    """Build and check the new model entries in memory. Never writes."""
    return _model("build")


STATE = WORK / "build" / "coat_apply_state.json"
BACKUP_ROOT = WORK / "backup"


def _ok(cond, text):
    print(f"  {'OK     ' if cond else 'BAD    '} {text}")
    return cond


def _pd3d_header_ok(p: Path) -> bool:
    """A loose .pd3d must be [4-byte program id][4-byte big-endian size][DXBC].
    A raw DXBC file (starts with b'DXBC') is not loadable and crashed chapter 1."""
    b = p.read_bytes()
    if len(b) < 12 or b[8:12] != b"DXBC":
        return False
    return int.from_bytes(b[4:8], "big") == len(b) - 8


def _check_sources() -> bool:
    good = True
    for name, _rel, want in LOOSE_FILES:
        p = SRC / name
        good &= _ok(p.is_file() and sha256(p) == want, f"source {name}")
        if name.endswith(".pd3d") and p.is_file():
            good &= _ok(_pd3d_header_ok(p), f"header {name} (id + big-endian size + DXBC)")
    return good


def _check_keep(game: Path) -> bool:
    rel, want = KEEP_IN_GAME
    p = game / GENERATED / rel
    # The file belongs to the shoes route; it is absent when the shoes are not installed.
    return _ok(not p.is_file() or sha256(p) == want, f"keep {rel} unchanged")


def _write_atomic(src: Path, dest: Path):
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".coat_tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dest)


def _blocked_if_running(game: Path) -> bool:
    # Test roots are plain folders, so only the real install needs the game closed.
    if GAME_OVERRIDE is None and game_running():
        print("ERROR: EvilWithin.exe is running. Close the game, then run again. Nothing was changed.")
        return True
    return False


def cmd_apply(_a) -> int:
    """Back up, then install the patched package and the 5 loose coat files. Checks each hash."""
    import json
    game = need_game()
    if _blocked_if_running(game):
        return 1
    print("Preflight:")
    good = _check_sources() and _check_keep(game)
    if STATE.is_file():
        print("ERROR: a coat apply is already recorded in " + str(STATE) + ". Run uninstall first.")
        return 1
    if not good:
        print("Preflight failed. Nothing was changed.")
        return 1
    if _model("build") != 0:
        return 1

    bdir = BACKUP_ROOT / ("before_coat_apply_" + time.strftime("%Y%m%d_%H%M%S"))
    loose_state = []
    for name, rel, _want in LOOSE_FILES:
        dest = game / GENERATED / rel
        existed = dest.is_file()
        loose_state.append({"rel": rel, "existed": existed})
        if existed:
            b = bdir / "loose" / rel
            b.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dest, b)

    print("Writing:")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps({"loose_backup": str(bdir / "loose"), "loose": loose_state}, indent=2),
                     encoding="utf-8")
    for name, rel, _want in LOOSE_FILES:
        _write_atomic(SRC / name, game / GENERATED / rel)
    print("Checking:")
    ok = True
    for name, rel, want in LOOSE_FILES:
        ok &= _ok(sha256(game / GENERATED / rel) == want, f"installed {rel}")
    if not ok:
        print("A hash check failed. Run .\\stem coat uninstall to restore the stock files.")
        return 1
    if _model("apply", "--feature", "coat", "--packages", "ch1") != 0:
        return 1
    print("Coat applied. Run .\\stem coat status to confirm.")
    return 0


def cmd_uninstall(_a) -> int:
    """Coat names back to stock in every package, then remove the loose files this route added."""
    import json
    game = need_game()
    if _blocked_if_running(game):
        return 1
    if not STATE.is_file():
        print("Nothing to uninstall: no coat apply is recorded.")
        return 0
    st = json.loads(STATE.read_text(encoding="utf-8"))
    # Records written before 2026-12-03 name the whole-package backup; the loose copies sit beside it.
    loose_backup = Path(st["loose_backup"]) if "loose_backup" in st else Path(st["backup"]).parent / "loose"
    for item in st["loose"]:
        if item["existed"] and not (loose_backup / item["rel"]).is_file():
            print(f"Backup of {item['rel']} is missing. Nothing was restored.")
            return 1
    # The model first: the stock names must be back before the coat decl goes away.
    if _model("remove", "--feature", "coat", "--packages", "all") != 0:
        return 1
    ok = True
    for item in st["loose"]:
        dest = game / GENERATED / item["rel"]
        if item["existed"]:
            _write_atomic(loose_backup / item["rel"], dest)
            ok &= _ok(dest.is_file(), f"restored {item['rel']}")
        elif dest.is_file():
            dest.unlink()
            ok &= _ok(not dest.exists(), f"removed {item['rel']}")
    if ok:
        STATE.unlink()
        print("Coat route removed. Stock files are back.")
        return 0
    print("Some steps failed. Check the lines above; the state file is kept.")
    return 1


def _size_ok(size: str) -> bool:
    """Both sides a power of two, square. The approved sheet is 2048x2048; other sizes change the format code."""
    try:
        w, h = (int(x) for x in size.lower().split("x"))
    except ValueError:
        return False
    pow2 = lambda n: n > 0 and (n & (n - 1)) == 0
    return w == h and pow2(w)


def _format_byte(path: Path) -> int:
    # The codec selector is the u32 at 0x21 (10 = BC1_UNORM, linear). Read as the writer does.
    import struct
    return struct.unpack_from(">I", path.read_bytes(), 0x21)[0]


TEX_REL = "textures/characters/pl/pl0020/model/texture"


def _bimage(png: Path, out: Path, role: str, size: str) -> Path:
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(REPO / "scripts" / "bimage_writer.py"), "--in", str(png),
           "--out", str(out), "--role", role, "--top-size", size, "--mips", "auto"]
    if subprocess.run(cmd).returncode != 0 or not out.is_file():
        raise SystemExit(f"ERROR: bimage_writer failed for {png} ({role})")
    return out


def cmd_update_texture(a) -> int:
    """Swap the coat sheet (and optionally the coat normal) for new PNGs. Only those two bimages change."""
    import json
    game = need_game()
    if _blocked_if_running(game):
        return 1
    if not STATE.is_file():
        print("ERROR: the coat route is not applied; run .\\stem coat install first.")
        return 1
    if not (a.png or a.normal or a.wet or a.bimage or a.restore_approved):
        print("ERROR: give --png, --normal, --wet, --bimage, or --restore-approved.")
        return 1
    if (a.png or a.wet) and not _size_ok(a.size):
        print(f"ERROR: --size {a.size} is refused. Use a square power of two, such as 2048x2048.")
        print("A size like 1920x1920 writes a different format code, which renders dark in game.")
        return 1
    stamp = time.strftime("%Y%m%d_%H%M%S")
    work = WORK / "build" / "coat_texture" / stamp
    jobs = []   # (game file, built file)
    if a.restore_approved:
        # The approved sheet and normal, straight from the work folder (hash-checked below).
        jobs.append(("pl0020_coat_k.bimage", SRC / "pl0020_coat_k.bimage"))
        jobs.append(("pl0020_coat_test_n.bimage", SRC / "pl0020_coat_test_n.bimage"))
    if a.bimage:
        jobs.append(("pl0020_coat_k.bimage", Path(a.bimage)))
    if a.png:
        jobs.append(("pl0020_coat_k.bimage", _bimage(Path(a.png), work / "pl0020_coat_k.bimage", "diffuse", a.size)))
    if a.normal:
        jobs.append(("pl0020_coat_test_n.bimage", _bimage(Path(a.normal), work / "pl0020_coat_test_n.bimage", "normal", a.size)))
    if a.wet:
        # Wet sheet, read by the coat-only shader through the translucencymask key (t13).
        jobs.append(("pl0020_coat_wet_k.bimage", _bimage(Path(a.wet), work / "pl0020_coat_wet_k.bimage", "diffuse", a.size)))
    bdir = BACKUP_ROOT / f"before_coat_texture_{stamp}"
    ok = True
    for name, built in jobs:
        dest = game / GENERATED / TEX_REL / name
        if dest.is_file():
            (bdir / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dest, bdir / name)
        ok &= _ok(dest.is_file() and (bdir / name).is_file() or not dest.is_file(), f"backed up {name}")
    if not ok:
        print("Backup failed. Nothing was replaced.")
        return 1
    for name, built in jobs:
        approved = SRC / name
        if _format_byte(built) != _format_byte(approved):
            print(f"ERROR: {name} would use format {_format_byte(built)}, the approved file uses {_format_byte(approved)}.")
            print("Nothing was replaced. Use a size such as 2048x2048.")
            return 1
    for name, built in jobs:
        _write_atomic(built, game / GENERATED / TEX_REL / name)
    print("Checking:")
    for name, built in jobs:
        ok &= _ok(sha256(game / GENERATED / TEX_REL / name) == sha256(built), f"installed {name}")
    print(f"Backup of the replaced files: {bdir}")
    if not ok:
        print("A hash check failed. Put the backup files back, or run .\\stem coat uninstall.")
        return 1
    print("Coat texture updated. Load chapter 1 to check it.")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status").set_defaults(func=cmd_status)
    sub.add_parser("plan").set_defaults(func=cmd_plan)
    sub.add_parser("build").set_defaults(func=cmd_build)
    sub.add_parser("verify").set_defaults(func=cmd_build)
    sub.add_parser("install").set_defaults(func=cmd_apply)
    sub.add_parser("uninstall").set_defaults(func=cmd_uninstall)
    p = sub.add_parser("update-texture")
    p.add_argument("--png", help="new coat sheet (diffuse)")
    p.add_argument("--normal", help="new coat normal map")
    p.add_argument("--wet", help="new wet sheet for the coat-only shader (translucencymask, t13)")
    p.add_argument("--size", default="2048x2048", help="top size of the built bimage")
    p.add_argument("--bimage", help="install a prebuilt sheet bimage as-is (format must match the approved sheet)")
    p.add_argument("--restore-approved", action="store_true", help="put back the approved sheet and normal")
    p.set_defaults(func=cmd_update_texture)
    ap.add_argument("--game-root", help="test only: a copy of the game folder to write to")
    a = ap.parse_args(argv)
    global GAME_OVERRIDE, STATE, BACKUP_ROOT
    GAME_OVERRIDE = a.game_root
    if GAME_OVERRIDE:
        # Test runs keep their own state and backups, away from the live ones.
        STATE = TEST_DIR / "coat_apply_state.json"
        BACKUP_ROOT = TEST_DIR / "backup"
    try:
        return a.func(a)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
