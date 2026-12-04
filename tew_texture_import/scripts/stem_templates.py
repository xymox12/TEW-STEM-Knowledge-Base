"""Generate the STEM templates from your stock install.

    .venv\\Scripts\\python scripts\\stem_templates.py [--force]

Run from the repository root after loading env.ps1. It reads the stock game
only (TEW_GAME_ROOT) and writes only under stem\\templates and
stem\\looks\\_template. Nothing is shipped or committed: the output is
game-derived and stays on your machine.

For each part it decodes the stock texture to PNG, writes
templates\\<part>\\<part>.png and templates\\<part>\\info.json, and copies the
PNG to looks\\_template\\<part>.png, which `stem new` copies.

Parts:
  hair, beard   plain .bimage payloads in the stock packages
  clothes       the stock clothes rect, decoded from common_vmtr.pages with
                the game's page decoder (vt_rect_planes.py)

Refuses to overwrite existing templates unless --force is given.
"""
import argparse
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPTS = REPO / "scripts"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(SCRIPTS))

import config  # noqa: E402

config.add_reference_scripts_to_path()  # bimage_header needs the map pipeline's bimage module
import bimage_header  # noqa: E402
import stem_doctor  # noqa: E402
from patch_packages import PackageView  # noqa: E402
from PIL import Image  # noqa: E402

TEXTURE_DIR = "generated/textures/characters/pl/pl0010/model/texture"
PARTS = {
    "hair": "pl0010_hair_c_ng",
    "beard": "pl0010_beard_c_ng",
}
STEM_DIR = Path(os.environ.get("TEW_STEM") or REPO / "local" / "stem")


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stock_exe_ok(root: Path) -> bool:
    exe = root / "EvilWithin.exe"
    if not exe.is_file():
        return False
    return stem_doctor.sha256_file(exe) == stem_doctor.EXPECTED_EXE_SHA256


def read_stock_payloads(root: Path, resource: str):
    """Yield (package name, payload bytes) for every stock package holding the resource."""
    base = root / "base"
    for pkg in sorted(base.glob("*.tangoresource")):
        try:
            view = PackageView(str(pkg))
        except Exception:
            continue
        try:
            idx = view.find(resource)
            if idx >= 0:
                yield pkg.name, view.read_payload(idx)
        finally:
            view.close()


def decode_top(payload: bytes):
    h = bimage_header.parse_bytes(payload)
    rgba = bimage_header.decode_rgba(payload, h)
    return h, rgba


def make_template(root: Path, part: str, force: bool, want_pkg=None):
    stem = PARTS[part]
    resource = f"{TEXTURE_DIR}/{stem}.bimage"
    dest_dir = STEM_DIR / "templates" / part
    if dest_dir.exists() and not force:
        print(f"skip {part}: {dest_dir} exists (use --force to regenerate)")
        return True

    found = list(read_stock_payloads(root, resource))
    if not found:
        print(f"FAIL {part}: {resource} not found in any stock package under {root / 'base'}")
        return False

    # Decode every copy. Same bytes is not the only way to be the same picture,
    # so group by decoded pixels too.
    decoded = {}
    for name, payload in found:
        h, rgba = decode_top(payload)
        decoded[name] = (sha256(payload), h, rgba, hashlib.sha256(rgba.tobytes()).hexdigest())
    groups = {}
    for name, (_, _, _, pix) in decoded.items():
        groups.setdefault(pix, []).append(name)
    variants = {pix[:16]: sorted(names) for pix, names in groups.items()}

    if want_pkg:
        chosen = want_pkg + ".tangoresource"
        if chosen not in decoded:
            print(f"FAIL {part}: {chosen} does not hold {resource}")
            return False
        why = "chosen with --package"
    elif "inner_recesses.tangoresource" in decoded:
        chosen = "inner_recesses.tangoresource"
        why = "chapter 5 package (inner_recesses)"
    else:
        chosen = max(groups.values(), key=len)[0]
        why = "most common picture across packages"

    payload_sha, h, rgba, pix = decoded[chosen]
    if len(groups) > 1:
        print(f"WARN {part}: {len(found)} packages hold {len(groups)} different pictures; "
              f"using {chosen} ({why}). See variants in info.json.")
    else:
        print(f"OK   {part}: all {len(found)} packages decode to the same picture")

    dest_dir.mkdir(parents=True, exist_ok=True)
    png = dest_dir / f"{part}.png"
    Image.fromarray(rgba, "RGBA").save(png)
    info = {
        "part": part,
        "resource": resource,
        "width": int(h["width"]),
        "height": int(h["height"]),
        "codec": str(h["top_codec"]),
        "source_package": chosen,
        "choice": why,
        "payload_sha256": payload_sha,
        "packages_with_resource": [n for n, _ in found],
        "picture_variants": variants,
        "stock_exe_checked": stock_exe_ok(root),
        "uv_check": "not run (needs the in-game UV mask; see stem_inventory)",
    }
    (dest_dir / "info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")

    tpl = STEM_DIR / "looks" / "_template"
    tpl.mkdir(parents=True, exist_ok=True)
    shutil.copy2(png, tpl / f"{part}.png")
    print(f"      {info['width']}x{info['height']} from {chosen} -> {png}")
    return True


CLOTHES_ATLAS = "common"              # the clothes rect lives in common_vmtr.pages
CLOTHES_RECT = (26880, 26880, 3840, 3840)


def make_clothes_template(root: Path, force: bool) -> bool:
    """Stock clothes diffuse, decoded through the game's page decoder (read only).

    The clothes rect is decoded from the stock atlas (config.VT_DIR) at its
    native size and saved unchanged. Same decoder as
    vt_rect_planes.py, which the accessory exports already use.
    """
    dest_dir = STEM_DIR / "templates" / "clothes"
    if dest_dir.exists() and not force:
        print(f"skip clothes: {dest_dir} exists (use --force to regenerate)")
        return True
    import numpy as np
    import vt_rect_planes
    work = dest_dir / "_decode"
    work.mkdir(parents=True, exist_ok=True)
    try:
        vt_rect_planes.decode_rect(CLOTHES_ATLAS, CLOTHES_RECT, 0, str(work), progress=False)
        rgb = np.asarray(Image.open(work / "slot1_diffuse.png").convert("RGB"))
    except Exception as ex:
        print(f"FAIL clothes: could not decode the stock clothes rect: {ex!r}")
        return False
    finally:
        shutil.rmtree(work, ignore_errors=True)
    # Save the decoder's native size: no resampling here. The build resamples.
    img = Image.fromarray(rgb, "RGB")
    decoded = img.size
    dest_dir.mkdir(parents=True, exist_ok=True)
    png = dest_dir / "clothes.png"
    img.save(png)
    info = {
        "part": "clothes",
        "source": "stock common atlas, clothes rect, slot 1 (diffuse), decoded",
        "atlas": CLOTHES_ATLAS,
        "rect": list(CLOTHES_RECT),
        "width": decoded[0],
        "height": decoded[1],
        "stock_exe_checked": stock_exe_ok(root),
        "uv_check": "not run (needs the in-game UV mask; see stem_inventory)",
    }
    (dest_dir / "info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    tpl = STEM_DIR / "looks" / "_template"
    tpl.mkdir(parents=True, exist_ok=True)
    shutil.copy2(png, tpl / "clothes.png")
    print(f"OK   clothes: saved at native {decoded[0]}x{decoded[1]} -> {png}")
    return True


BOOTS_SEED = config.WORK / "survey" / "shoes" / "pl0000_boots_template_seed_2048.png"
TOOLS_ATLAS = "common"                 # the tools sheet lives in common_vmtr.pages
TOOLS_RECT = (23040, 26880, 1920, 1920)


def make_boots_template(root: Path, force: bool) -> bool:
    """Tools-sheet template for the boots, belt, holster and buttons (one sheet).

    Default: the stock tools sheet, decoded from the common atlas with the game's
    page decoder (read only). It has the belt, holster, pouches, straps and vest
    buttons, which all sample this sheet once the route is on, so they keep their art.
    TEW_BOOTS_SEED (or the survey seed) gives the boots-only seed instead: transparent
    everywhere else, so the other surfaces would render black. Game-derived, written only
    under stem, never into the repo.
    """
    dest_dir = STEM_DIR / "templates" / "boots"
    if dest_dir.exists() and not force:
        print(f"skip boots: {dest_dir} exists (use --force to regenerate)")
        return True
    dest_dir.mkdir(parents=True, exist_ok=True)
    png = dest_dir / "boots.png"
    seed_env = os.environ.get("TEW_BOOTS_SEED")
    if seed_env:
        seed = Path(seed_env)
        if not seed.is_file():
            print(f"FAIL boots: TEW_BOOTS_SEED not found: {seed}")
            return False
        img = Image.open(seed).convert("RGBA")
        source = f"boots-only seed {seed} (TEW_BOOTS_SEED)"
    else:
        import numpy as np
        import vt_rect_planes
        work = dest_dir / "_decode"
        work.mkdir(parents=True, exist_ok=True)
        try:
            vt_rect_planes.decode_rect(TOOLS_ATLAS, TOOLS_RECT, 0, str(work), progress=False)
            rgb = np.asarray(Image.open(work / "slot1_diffuse.png").convert("RGB"))
        except Exception as ex:
            print(f"FAIL boots: could not decode the stock tools sheet: {ex!r}")
            return False
        finally:
            shutil.rmtree(work, ignore_errors=True)
        img = Image.fromarray(rgb, "RGB").convert("RGBA")
        source = "stock common atlas, tools sheet (boots, belt, holster, buttons), decoded"
    img.save(png)
    info = {
        "part": "boots",
        "source": source,
        "ref_sheet": "characters/pl/pl0000/model/texture/pl0000_shoes",
        "width": img.size[0],
        "height": img.size[1],
        "stock_exe_checked": stock_exe_ok(root),
        "uv_check": "not run (the boot mask is the survey's boot mask; the sheet layout is the tools sheet)",
    }
    (dest_dir / "info.json").write_text(json.dumps(info, indent=2), encoding="utf-8")
    tpl = STEM_DIR / "looks" / "_template"
    tpl.mkdir(parents=True, exist_ok=True)
    shutil.copy2(png, tpl / "boots.png")
    print(f"OK   boots: {img.size[0]}x{img.size[1]} from {source} -> {png}")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-root", default=str(config.GAME_ROOT),
                    help="stock install (default: TEW_GAME_ROOT). Read only.")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--package", default=None,
                    help="use this stock package for hair and beard, e.g. inner_recesses")
    a = ap.parse_args(argv)
    root = Path(a.game_root)
    print(f"stock game : {root}")
    print(f"stock exe  : {'matches the known build' if stock_exe_ok(root) else 'NOT the known build (templates may not match)'}")
    print(f"output     : {STEM_DIR}")
    ok = all([make_template(root, p, a.force, a.package) for p in PARTS])
    ok = make_clothes_template(root, a.force) and ok
    ok = make_boots_template(root, a.force) and ok
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
