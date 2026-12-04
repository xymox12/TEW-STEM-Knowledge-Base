"""STEM (Shader, Topology and Environment Modding) entry point: one command for each step of the workflow.

Run from the repository root (tew_texture_import) with the project venv, after
loading env.ps1 so TEW_LIVE_GAME and TEW_STEM are set:

    .\\stem doctor
    .\\stem new my_look
    .\\stem check my_look
    .\\stem build my_look
    .\\stem test my_look [--parts clothes,hair,beard]
    .\\stem ship my_look [--yes]
    .\\stem status
    .\\stem templates [--force]
    .\\stem uninstall

This file holds no game logic. It checks the look folder, then calls the
existing scripts: stem_doctor.py, shader_route.py, loose_texture.py,
loose_mode.py and install_mod.py. Only test, ship and uninstall write to the
live game, and only through those scripts.
"""
import argparse
import json
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent          # tew_texture_import
SCRIPTS = REPO / "scripts"


def load_env_ps1():
    """Fill in any TEW_* variables that env.ps1 sets and this shell doesn't have.

    Means `.\\stem` works without dot-sourcing env.ps1 first. Variables already
    set in the shell win. Child scripts inherit the result.
    """
    env_ps1 = REPO / "env.local.ps1"
    if not env_ps1.is_file():
        return
    pat = re.compile(r"^\$env:(\w+)\s*=\s*'([^']*)'")
    for line in env_ps1.read_text(encoding="utf-8", errors="replace").splitlines():
        m = pat.match(line.strip())
        if m and not os.environ.get(m.group(1)):
            os.environ[m.group(1)] = m.group(2)


load_env_ps1()
STEM_DIR = Path(os.environ.get("TEW_STEM") or REPO / "local" / "stem")
LOOKS = STEM_DIR / "looks"
TEMPLATE = LOOKS / "_template"
BUILD = STEM_DIR / "build"
LIVE_GAME = os.environ.get("TEW_LIVE_GAME")

# One sheet per part, named <part>.png inside the look folder. Every part is
# optional: a look can leave any of them out.
# clothes and face use the shader route (face is the head material);
# hair and beard use loose files.
PARTS = ("clothes", "hair", "beard", "face", "boots")
SHADER_MATERIAL = {"clothes": "clothes", "face": "head"}
# Shader route texture size per part, unless --size is given.
# clothes: the full rect size, tested in game. face: the size of the head probe.
SHADER_SIZE = {"clothes": "3840x3840", "face": "2048x2048"}
PNG_SIG = b"\x89PNG\r\n\x1a\n"
PACKAGE_PARTS = ("hair", "beard")          # permanent route: package payloads
STEM = {"hair": "pl0010_hair_c_ng", "beard": "pl0010_beard_c_ng"}
RES = {p: f"generated/textures/characters/pl/pl0010/model/texture/{STEM[p]}.bimage"
       for p in PACKAGE_PARTS}


def fail(msg):
    print("ERROR:", msg, file=sys.stderr)
    return 2


def run(script, *args):
    """Run one of the existing scripts with the same Python. Return its exit code."""
    cmd = [sys.executable, str(SCRIPTS / script), *map(str, args)]
    print("\n> " + " ".join(["python", script, *map(str, args)]), flush=True)
    return subprocess.call(cmd)


def need_game():
    if not LIVE_GAME:
        raise SystemExit("ERROR: TEW_LIVE_GAME is not set. Load env.ps1 first.")
    return ["--game-root", LIVE_GAME]


def look_dir(name):
    d = LOOKS / name
    if not d.is_dir():
        raise SystemExit(f"ERROR: no look called '{name}' in {LOOKS}. "
                         f"Start one with: .\\stem new {name}")
    return d


def png_size(path):
    """(width, height) from the PNG header, or None if the file is not a PNG."""
    with open(path, "rb") as f:
        head = f.read(24)
    if len(head) < 24 or head[:8] != PNG_SIG:
        return None
    return struct.unpack(">II", head[16:24])


def sheets(d):
    """Part -> sheet path, for each part that has a sheet in the look folder."""
    return {p: d / f"{p}.png" for p in PARTS if (d / f"{p}.png").is_file()}


# ---- commands -------------------------------------------------------------

def cmd_doctor(_a):
    return run("stem_doctor.py")


def cmd_new(a):
    if not re.fullmatch(r"[a-z0-9_-]+", a.name):
        return fail("look names use lowercase letters, digits, '_' and '-' only")
    dest = LOOKS / a.name
    if dest.exists():
        return fail(f"{dest} already exists")
    if not TEMPLATE.is_dir():
        return fail(f"{TEMPLATE} is missing. Copy the stem folder from STEM setup.")
    shutil.copytree(TEMPLATE, dest)
    have = sheets(dest)
    print(f"Created {dest}")
    if not have:
        print("The template has no sheets yet. Templates are made from your stock install "
              "by a step that is not built yet (stem templates).")
    else:
        print("Paint over these sheets: " + ", ".join(f"{p}.png" for p in have))
    return 0


def check(name):
    """Validate the sheets in a look. Return (ok, sheets)."""
    d = look_dir(name)
    found = sheets(d)
    if not found:
        print(f"FAIL no sheets in {d}. Expected any of clothes.png, hair.png, beard.png, face.png, boots.png.")
        return False, found
    ok = True
    for part, path in found.items():
        size = png_size(path)
        if size is None:
            print(f"FAIL {part}.png is not a PNG file")
            ok = False
            continue
        tpl = TEMPLATE / f"{part}.png"
        tsize = png_size(tpl) if tpl.is_file() else None
        if tsize is None:
            print(f"OK   {part}.png {size[0]}x{size[1]} (no template to compare)")
        elif size[0] != size[1]:
            print(f"FAIL {part}.png is not square ({size[0]}x{size[1]})")
            ok = False
        elif size != tsize:
            # build and the loose route resample to the game's size; not an error.
            print(f"WARN {part}.png is {size[0]}x{size[1]}, template is {tsize[0]}x{tsize[1]} "
                  "(resampled when built)")
        else:
            print(f"OK   {part}.png {size[0]}x{size[1]}")
    return ok, found


def cmd_check(a):
    ok, _ = check(a.name)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


def page_index_path(override=None):
    """The stock atlas page index used by make_b7_tiles.py."""
    if override:
        return Path(override)
    work = os.environ.get("TEW_WORK")
    if not work:
        return None
    return Path(work).parent / "pages_index" / "common_vmtr.index.json"


def build_page_index(index: Path, stock: str) -> int:
    """Make common_vmtr.index.json with the map pipeline's pages_index.py.

    Reads the stock atlas only; writes the index to the work folder. Takes a few
    minutes. pages_index.py --build needs a second positional (the vmtr) to get
    past its early return; --build never reads it, so the atlas path is passed.
    """
    mapdir = os.environ.get("TEW_MAP_SCRIPTS")
    if not mapdir or not (Path(mapdir) / "pages_index.py").is_file():
        print("TEW_MAP_SCRIPTS does not point at tew_map_export\\scripts (pages_index.py).")
        return 2
    atlas = Path(stock) / "virtualtextures" / "common_vmtr.pages"
    index.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(Path(mapdir) / "pages_index.py"), str(atlas), str(atlas),
           "--build", "--cache", str(index)]
    print("\n> python pages_index.py common_vmtr.pages --build (one time, reads the stock atlas)",
          flush=True)
    return subprocess.call(cmd)


def cmd_build(a):
    ok, found = check(a.name)
    if not ok:
        return 1
    out = BUILD / a.name
    out.mkdir(parents=True, exist_ok=True)
    for part, path in found.items():
        shutil.copy2(path, out / path.name)
    print(f"\nCopied sheets to {out}")
    rc = 0
    if "clothes" in found:
        rc = run("shader_route.py", "build", "--material", "clothes",
                 "--png", found["clothes"], *need_game())
        if rc == 0:
            # Ship tiles: read-only against the stock atlas, slow (about 9 minutes).
            stock = os.environ.get("TEW_GAME_ROOT")
            if not stock:
                return fail("TEW_GAME_ROOT is not set; load env.ps1 first")
            index = page_index_path(a.index)
            if index is None:
                return fail("TEW_WORK is not set; load env.ps1 first")
            if not index.is_file():
                if a.index:
                    return fail(f"--index file not found: {index}")
                rc = build_page_index(index, stock)
                if rc != 0 or not index.is_file():
                    return fail("could not build the page index (see above). "
                                "The fast-route build above is fine; only ship tiles are missing.")
            atlas = Path(stock) / "virtualtextures" / "common_vmtr.pages"
            rc = run("make_b7_tiles.py", "--source", found["clothes"],
                     "--atlas", atlas, "--index", index, "--out", out / "tiles",
                     "--qp", "100", "--manifest", out / "tiles_manifest.json")
    if rc == 0 and "face" in found:
        rc = run("shader_route.py", "build", "--material", "head",
                 "--png", found["face"], *need_game())
    stock = os.environ.get("TEW_GAME_ROOT")
    for part in PACKAGE_PARTS:
        if rc == 0 and part in found:
            if not stock:
                return fail("TEW_GAME_ROOT is not set; load env.ps1 first")
            cmd = ["make_hair_from_image.py", "--image", found[part], "--out", out / part,
                   "--game-root", stock, "--alpha", "shipped"]
            if part == "beard":
                cmd.append("--beard")
            rc = run(*cmd)
    return rc


def shader_applied(material, game):
    """True/False from `shader_route.py status`, None if the status call failed."""
    cmd = [sys.executable, str(SCRIPTS / "shader_route.py"), "status",
           "--material", material, *map(str, game)]
    print("\n> python shader_route.py status --material " + material, flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    out = (r.stdout or "") + (r.stderr or "")
    print(out.rstrip(), flush=True)
    if r.returncode != 0:
        return None
    return "not applied" not in out


def cmd_test(a):
    ok, found = check(a.name)
    if not ok:
        return 1
    wanted = [p.strip() for p in a.parts.split(",")] if a.parts else list(found)
    missing = [p for p in wanted if p not in found]
    if missing:
        return fail(f"no sheet for: {', '.join(missing)}")
    game = need_game()
    results = {}
    for part in wanted:
        path = found[part]
        print(f"\n== {part}: {path}", flush=True)
        if part == "boots":
            rc = run("boots_route.py", "apply", "--png", path, *game)
        elif part in SHADER_MATERIAL:
            # Decide from the route's own status, not from update-texture's exit code.
            material = SHADER_MATERIAL[part]
            size = a.size or SHADER_SIZE[part]
            applied = shader_applied(material, game)
            if applied is None:
                rc = 1
            elif applied:
                rc = run("shader_route.py", "update-texture", "--material", material,
                         "--png", path, "--size", size, *game)
            else:
                rc = run("shader_route.py", "apply", "--material", material,
                         "--png", path, "--size", size, "--replace-loose", *game)
        else:
            rc = run("loose_texture.py", "apply", "--part", part, "--png", path, *game)
        results[part] = rc
    failed = [p for p, rc in results.items() if rc != 0]
    print("\nTest route summary:")
    for part in wanted:
        print(f"  {'OK    ' if results[part] == 0 else 'FAILED'} {part}"
              + ("" if results[part] == 0 else f" (exit {results[part]})"))
    if failed:
        print("\nNothing is confirmed applied for: " + ", ".join(failed)
              + ". Paste this whole output when asking for help.")
        return 1
    print("\nAll parts reported applied. Check with: .\\stem status")
    print("\nTest route set up for: " + ", ".join(wanted))
    print("Next, in the game:")
    print("  1. Start Evil Within and wait at the main menu.")
    print("  2. Run:  .\\stem loose_mode   (or: .venv\\Scripts\\python scripts\\loose_mode.py enable)")
    print("  3. Load chapter 5, Inner_Recesses. The clothes, hair and beard should show the look.")
    print("If a part shows the stock or a different material, the loose file did not load.")
    return 0


def ship_profile(name, out):
    """The install profile for this look, written under build\\<name> (never by hand)."""
    tiles = out / "tiles"
    return {
        "name": f"{name}",
        "description": f"STEM look '{name}': clothes diffuse only.",
        "chapters": ["common", "an_emergency_call", "modelviewer", "Inner_Recesses"],
        "include_other_characters": False,
        "include_damage_belt": False,
        # Clothes C only. install_mod's clothes_damage_c (also adds damage C) stays off.
        "clothes_tiles_only": True,
        "clothes_damage_c": False,
        "clothes_tiles": str(tiles),
        "allow_overlap": False,
        "overlap_pages": [],
        "qp": 100,
        "backup": {"common": "full", "default": "delta"},
        "edits": [],
    }


def payload_path(name, part):
    return BUILD / name / part / f"{STEM[part]}_new.bimage"


def boots_ship_preflight(png, game):
    # Checks the boots PNG and the game state before anything is written.
    return run("boots_ship.py", "status", *game) == 0 and Path(png).is_file()


def game_running_stop(action):
    # Stop before any step runs; a half-finished install or uninstall is worse than none.
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EvilWithin.exe"],
                             capture_output=True, text=True).stdout
    except OSError:
        return False
    if "EvilWithin.exe" in out:
        print(f"ERROR: EvilWithin.exe is running. Close the game, then run .\\stem {action} again.")
        print("Nothing was changed.")
        return True
    return False


def cmd_ship(a):
    if game_running_stop("ship"):
        return 1
    d = look_dir(a.name)
    have = sheets(d)
    if "face" in have:
        print("Not shipped: face (no ship route yet; test it with .\\stem test).")
    if not any(p in have for p in ("clothes", "hair", "beard", "boots")):
        return fail("nothing to ship: need clothes.png, hair.png, beard.png or boots.png")
    game = need_game()
    out = BUILD / a.name
    out.mkdir(parents=True, exist_ok=True)
    package_parts = [p for p in PACKAGE_PARTS if p in have]
    for part in package_parts:
        if not payload_path(a.name, part).is_file():
            return fail(f"{payload_path(a.name, part)} is missing. "
                        f"Run .\\stem build {a.name} first.")
    profile = out / "profile.json"
    if "clothes" in have:
        if not (out / "tiles").is_dir():
            return fail(f"{out / 'tiles'} is missing. Run .\\stem build {a.name} first.")
        profile.write_text(json.dumps(ship_profile(a.name, out), indent=2), encoding="utf-8")
        print(f"Wrote {profile}")
        if run("install_mod.py", "preflight", "--profile", profile, *game) != 0:
            return fail("clothes preflight failed; nothing was installed")
    for part in package_parts:
        if run("patch_packages.py", "install", "--dry-run", *game,
               "--replace-bimage", RES[part], "--payload", payload_path(a.name, part),
               *(["--stack"] if part != package_parts[0] else [])) != 0:
            return fail(f"{part} preflight failed; nothing was installed")
    if "boots" in have and not boots_ship_preflight(have["boots"], game):
        return fail("boots preflight failed; nothing was installed")
    if not a.yes:
        answer = input(f"\nInstall '{a.name}' into {LIVE_GAME}? Type ship to continue: ")
        if answer.strip() != "ship":
            print("Cancelled. Nothing was installed.")
            return 0
    if "boots" in have:
        # Boots live in p1, so they go in before any package-part patches touch p1.
        if run("boots_ship.py", "apply", "--png", have["boots"], *game) != 0:
            return fail("boots install failed; run .\\stem uninstall to restore stock")
    if "clothes" in have:
        if run("install_mod.py", "install", "--profile", profile, *game) != 0:
            return fail("clothes install failed; run .\\stem uninstall to restore stock")
    for part in package_parts:
        if run("patch_packages.py", "install", *game,
               "--replace-bimage", RES[part], "--payload", payload_path(a.name, part),
               *(["--stack"] if part != package_parts[0] else [])) != 0:
            return fail(f"{part} install failed; run .\\stem uninstall to restore stock")
    run("install_mod.py", "status")
    run("patch_packages.py", "status", *game)
    return 0


def cmd_status(_a):
    rc = 0
    rc |= run("boots_route.py", "status", *need_game())
    rc |= run("pl0020_route.py", "status")
    rc |= run("install_mod.py", "status")
    rc |= run("shader_route.py", "status", "--material", "clothes", *need_game())
    rc |= run("shader_route.py", "status", "--material", "head", *need_game())
    rc |= run("loose_texture.py", "status")
    rc |= run("patch_packages.py", "status", *need_game())
    return rc


def _same_file(a: Path, b: Path) -> bool:
    x, y = a.stat(), b.stat()
    if x.st_size != y.st_size:
        return False
    if abs(x.st_mtime - y.st_mtime) < 2:
        return True
    digests = []
    for p in (a, b):
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        digests.append(h.digest())
    return digests[0] == digests[1]


def report_not_stock() -> int:
    """Compare every package and atlas with the stock reference, whatever wrote it.
    Loose files that the stock reference lacks are listed too; they do not fail the check."""
    stock, live = os.environ.get("TEW_GAME_ROOT"), os.environ.get("TEW_LIVE_GAME")
    if not stock or not live or Path(stock).resolve() == Path(live).resolve():
        print("\nstock check: not run (needs separate TEW_GAME_ROOT and TEW_LIVE_GAME)")
        return 0
    stock, live = Path(stock), Path(live)
    print("\nstock check: comparing packages and atlases (this can take a minute) ...", flush=True)
    differ = []
    for pattern in ("base/*.tangoresource", "virtualtextures/*.pages"):
        for ref in sorted(stock.glob(pattern)):
            mine = live / ref.relative_to(stock)
            if not mine.is_file() or not _same_file(ref, mine):
                differ.append(str(ref.relative_to(stock)))
    for name in differ:
        print("  STILL NOT STOCK  %s" % name)
    if not differ:
        print("  all match")
    gen = live / "base" / "generated"
    extra = [p for p in gen.rglob("*") if p.is_file() and not (stock / p.relative_to(live)).is_file()] \
        if gen.is_dir() else []
    if extra:
        print("  loose files in the live game that the stock reference lacks (%d):" % len(extra))
        for p in sorted(extra):
            print("    %s" % p.relative_to(live))
    return 1 if differ else 0


def cmd_uninstall(_a):
    if game_running_stop("uninstall"):
        return 1
    game = need_game()
    rc = 0
    # Shoes first: patch_packages refuses a package that carries bytes it did not write.
    rc |= run("shoes_route.py", "remove", "--packages", "all")
    # Reverse of ship order. Ship ran boots, then clothes, then hair, so hair comes off
    # first: patch_packages restores its packages from its own backups and checks each
    # file it wrote. Boots goes last; its own steps then find stock bytes and say so.
    rc |= run("patch_packages.py", "uninstall", *game)
    # Ship route: clothes, restored from its manifest and backups.
    rc |= run("install_mod.py", "uninstall")
    # Test routes: clothes shader, head shader probe, hair and beard loose files.
    rc |= run("shader_route.py", "uninstall", "--material", "clothes", *game)
    rc |= run("shader_route.py", "uninstall", "--material", "head", *game)
    rc |= run("loose_texture.py", "remove", "--part", "all")
    # Boots: p1 and the model/shader entries. Last, so it sees the stock bytes.
    rc |= run("boots_ship.py", "uninstall", *game)
    # Coat model (pl0020): the coat names and loose files, then the chapter 1 boots, belt and buttons.
    rc |= run("coat_route.py", "uninstall")
    rc |= run("pl0020_route.py", "remove", "--feature", "boots", "--packages", "all")
    rc |= report_not_stock()
    print("\nDone. The game's packages and atlases match the stock reference." if rc == 0
          else "\nSome steps reported errors or files still differ; see above. Each step was still tried.")
    return rc


def cmd_coat(a):
    # Chapter 1 raincoat loose route: status, plan, build, verify, install
    # (apply), uninstall, update-texture. The work is in coat_route.py.
    return run("coat_route.py", a.action, *a.rest)


def cmd_longcoat(a):
    # Coat model (pl0020): chapter 1 boots, belt and buttons on your sheet, and the coat in other chapters.
    return run("pl0020_route.py", a.action, *a.rest)


def cmd_shoes(a):
    # Leather shoes on the default Sebastian model, in every package that has it.
    return run("shoes_route.py", a.action, *a.rest)


def cmd_templates(a):
    return run("stem_templates.py", *(["--force"] if a.force else []))


def cmd_loose_mode(_a):
    return run("loose_mode.py", "enable")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor").set_defaults(func=cmd_doctor)
    p = sub.add_parser("new"); p.add_argument("name"); p.set_defaults(func=cmd_new)
    p = sub.add_parser("check"); p.add_argument("name"); p.set_defaults(func=cmd_check)
    p = sub.add_parser("build"); p.add_argument("name")
    p.add_argument("--index", default=None,
                   help="existing common_vmtr.index.json to use (default: build it once "
                        "into TEW_WORK\\..\\pages_index)")
    p.set_defaults(func=cmd_build)
    p = sub.add_parser("test"); p.add_argument("name")
    p.add_argument("--parts", default=None, help="comma list: clothes,hair,beard,face,boots (default all)")
    p.add_argument("--size", default=None,
                   help="shader route texture size for clothes and face. Default: "
                        "clothes 3840x3840, face 2048x2048. Hair and beard keep the game's size.")
    p.set_defaults(func=cmd_test)
    p = sub.add_parser("ship"); p.add_argument("name")
    p.add_argument("--yes", action="store_true", help="skip the typed confirmation")
    p.set_defaults(func=cmd_ship)
    sub.add_parser("status").set_defaults(func=cmd_status)
    sub.add_parser("uninstall").set_defaults(func=cmd_uninstall)
    sub.add_parser("loose_mode").set_defaults(func=cmd_loose_mode)
    p = sub.add_parser("templates"); p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_templates)
    p = sub.add_parser("coat")
    p.add_argument("action", choices=["status", "plan", "build", "verify", "install", "uninstall", "update-texture"])
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_coat)
    p = sub.add_parser("shoes")
    p.add_argument("action", choices=["status", "apply", "remove"])
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_shoes)
    p = sub.add_parser("longcoat")
    p.add_argument("action", choices=["status", "build", "apply", "remove", "sheet"])
    p.add_argument("rest", nargs=argparse.REMAINDER)
    p.set_defaults(func=cmd_longcoat)
    a = ap.parse_args(argv)
    try:
        return a.func(a)
    except SystemExit as e:
        if isinstance(e.code, str):
            print(e.code, file=sys.stderr)
            return 2
        raise


if __name__ == "__main__":
    sys.exit(main())
