#!/usr/bin/env python3
"""Clothes shader route: custom texture on Sebastian's default clothes (chapter 5).

Proven in game as TEX-T57.  It needs no atlas repack.  The route has three parts:

  1. the clothes decl (``pl00_clothes_c_ng``, ``inner_recesses.tangoresource``) is
     pointed at the otherwise unused ``lppalbedocharacterwithspec_onlyvmtrs``
     albedo program and gets a ``transmissionmap`` line naming the tweed image;
  2. the pixel shader ``..._onlyvmtrs_outputseparatespecular.pd3d`` is replaced by
     ``shaders/albedo_tweed_oss.hlsl`` (this repo) compiled on YOUR machine with
     the game's own ``D3DCompiler_43.dll``;
  3. a loose ``pl00_clothes_tweed.bimage`` built from your PNG is written next to
     the game's generated textures.  The game serves it only after
     ``loose_mode.py enable`` at the main menu.

Nothing from the game ships with STEM.  The shader id header is read from your
install, and the originals of the two package entries are backed up from your
install into the work folder (``TEW_WORK\\shader_route``).

Commands (run from the repo root with env.ps1 loaded, ``.venv\\Scripts\\python``):

    python scripts\\shader_route.py test                 read-only check + build
    python scripts\\shader_route.py test --roundtrip     also apply/uninstall on COPIES
    python scripts\\shader_route.py build --png sheet.png
    python scripts\\shader_route.py apply --png sheet.png      writes the live install
    python scripts\\shader_route.py update-texture --png new.png
    python scripts\\shader_route.py status
    python scripts\\shader_route.py uninstall

``apply``, ``update-texture`` and ``uninstall`` need the game closed.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

SHADER_SOURCE = REPO / "shaders" / "albedo_tweed_oss.hlsl"
PROGRAM = "lppalbedocharacterwithspec_onlyvmtrs_outputseparatespecular"
DECL_ENTRY = ("generated/decls/material/characters/pl/pl0000/model/texture/"
              "pl00_clothes_c_ng.decl")
SHADER_ENTRY = "generated/shader_retail/hlsl_pc/%s.pd3d" % PROGRAM
DECL_PACKAGE = "inner_recesses.tangoresource"
IMAGE_KEY = "transmissionmap"
IMAGE_REF = "characters/pl/pl0000/model/texture/pl00_clothes_tweed"
LOOSE_REL = Path("base/generated/textures/characters/pl/pl0000/model/texture/"
                 "pl00_clothes_tweed.bimage")
STATE_DIR = config.WORK / "shader_route"

# Materials the route can drive.  "clothes" is the proven one; "head" is a probe
# (same program family and SSS program, per the face_skin survey).
MATERIALS = {
    "clothes": {
        "decl": DECL_ENTRY,
        "image": IMAGE_REF,
        "loose": LOOSE_REL,
        "state": STATE_DIR,
    },
    "head": {
        "decl": ("generated/decls/material/characters/pl/pl0000/model/texture/"
                 "pl0000_head_c_ng.decl"),
        "image": "characters/pl/pl0000/model/texture/pl0000_head_probe",
        "loose": Path("base/generated/textures/characters/pl/pl0000/model/texture/"
                      "pl0000_head_probe.bimage"),
        "state": STATE_DIR / "head",
    },
}


def set_material(name):
    """Point the module-level targets at one material."""
    global DECL_ENTRY, IMAGE_REF, LOOSE_REL, STATE_DIR
    m = MATERIALS[name]
    DECL_ENTRY, IMAGE_REF, LOOSE_REL, STATE_DIR = m["decl"], m["image"], m["loose"], m["state"]

DECL_OLD_RE = re.compile(rb"(lppalbedoprogram[ \t]+lppalbedocharacterwithspec)(?=\r?\n)")
DECL_NEW_RE = re.compile(rb"lppalbedoprogram[ \t]+lppalbedocharacterwithspec_onlyvmtrs(?=\r?\n)")


class RouteError(SystemExit):
    pass


def fail(msg):
    raise RouteError("shader_route: " + msg)


# --------------------------------------------------------------------------
# Pure helpers (no game, no Windows)
# --------------------------------------------------------------------------
def rewrite_decl(text: bytes, image: str = IMAGE_REF, sss_strength=None) -> bytes:
    """Point the clothes decl at the private albedo program and the tweed image.

    Idempotent: a decl that already carries the change comes back unchanged
    (apart from an optional ssssstrength override).
    """
    if DECL_NEW_RE.search(text):
        out = text
    else:
        matches = DECL_OLD_RE.findall(text)
        if len(matches) != 1:
            fail("expected exactly one 'lppalbedoprogram lppalbedocharacterwithspec' "
                 "line in the clothes decl, found %d" % len(matches))
        out = DECL_OLD_RE.sub(lambda m: m.group(1) + b"_onlyvmtrs", text, count=1)
    key = IMAGE_KEY.encode("ascii")
    if not re.search(rb"(?m)^[ \t]*" + key + rb"[ \t]", out):
        m = DECL_NEW_RE.search(out)
        nl = b"\r\n" if out[m.end():m.end() + 2] == b"\r\n" else b"\n"
        line = nl + b"\t" + key + b'\t"' + image.encode("ascii") + b'"'
        out = out[:m.end()] + line + out[m.end():]
    if sss_strength is not None:
        out, n = re.subn(rb"ssssstrength\t[0-9.]+",
                         b"ssssstrength\t%.6f" % sss_strength, out, count=1)
        if n != 1:
            fail("ssssstrength line not found in the clothes decl")
    return out


def apply_spec_gain(source: str, gain) -> str:
    """Override SPEC_GAIN in the shader source (0 = matte cloth)."""
    if gain is None:
        return source
    new, n = re.subn(r"static const float SPEC_GAIN\s*=\s*[0-9.]+;",
                     "static const float SPEC_GAIN   = %s;" % repr(float(gain)), source)
    if n != 1:
        fail("SPEC_GAIN line not found in %s" % SHADER_SOURCE.name)
    return new


def program_payload(shipped: bytes, dxbc: bytes) -> bytes:
    """[4-byte shipped id][4-byte big-endian DXBC size][DXBC]."""
    if len(shipped) < 8:
        fail("shipped program too short for its 8-byte header")
    if not dxbc.startswith(b"DXBC"):
        fail("compiler output is not DXBC")
    return shipped[:4] + len(dxbc).to_bytes(4, "big") + dxbc


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


# --------------------------------------------------------------------------
# Windows-only: compile with the game's own compiler
# --------------------------------------------------------------------------
def _blob_bytes(blob) -> bytes:
    if not blob:
        return b""
    vtbl = ctypes.cast(blob, ctypes.POINTER(ctypes.c_void_p))[0]
    arr = ctypes.cast(vtbl, ctypes.POINTER(ctypes.c_void_p))
    get_buf = ctypes.WINFUNCTYPE(ctypes.c_void_p, ctypes.c_void_p)(arr[3])
    get_size = ctypes.WINFUNCTYPE(ctypes.c_size_t, ctypes.c_void_p)(arr[4])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(arr[2])
    data = ctypes.string_at(get_buf(blob), get_size(blob))
    release(blob)
    return data


def compile_dxbc(game_root: Path, source: bytes, entry="main", target="ps_5_0") -> bytes:
    if sys.platform != "win32":
        fail("compiling needs Windows (the game's D3DCompiler_43.dll)")
    dll = game_root / "D3DCompiler_43.dll"
    if not dll.is_file():
        fail("D3DCompiler_43.dll not found: %s" % dll)
    lib = ctypes.WinDLL(str(dll))
    fn = lib.D3DCompile
    fn.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint,
                   ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p),
                   ctypes.POINTER(ctypes.c_void_p)]
    fn.restype = ctypes.c_long
    flags = 0x8000 | 0x1000   # optimisation level 3 | backwards compatibility
    code, err = ctypes.c_void_p(), ctypes.c_void_p()
    src = ctypes.create_string_buffer(source)
    hr = fn(ctypes.cast(src, ctypes.c_void_p), len(source), b"albedo_tweed_oss.hlsl",
            None, None, entry.encode("ascii"), target.encode("ascii"), flags, 0,
            ctypes.byref(code), ctypes.byref(err))
    if hr < 0:
        fail("D3DCompile failed 0x%08x\n%s"
             % (hr & 0xFFFFFFFF, _blob_bytes(err).decode("utf-8", "replace")))
    return _blob_bytes(code)


# --------------------------------------------------------------------------
# Game / package access
# --------------------------------------------------------------------------
def game_running() -> bool:
    if sys.platform != "win32":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq EvilWithin.exe", "/NH"],
                             capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "EvilWithin.exe" in out


def check_root(root: Path, scratch: bool) -> Path:
    """Live installs must be the allowed retail build; scratch copies skip that."""
    import patch_packages as PP
    root = Path(root).resolve()
    if not (root / "base").is_dir():
        fail("not a game root (no base\\): %s" % root)
    if scratch:
        return root
    PP.check_game_root(str(root))
    return root


class Entry:
    """Location of one package entry, read without loading the whole package."""

    def __init__(self, path: Path, internal: str):
        import patch_packages as PP
        self.path, self.internal = Path(path), internal
        view = PP.PackageView(str(path))
        try:
            self.idx = view.find(internal)
            if self.idx < 0:
                fail("%s: %s not found" % (path.name, internal))
            self.name_idx, self.off, self.comp, self.uncomp = view.entries[self.idx]
            self.table = view.dir_off + view.entry_off + self.idx * 16
            self.payload = view.read_payload(self.idx)
        finally:
            view.close()


def packages_with(root: Path, internal: str, only=None):
    import patch_packages as PP
    names = []
    for p in sorted((root / "base").glob("*.tangoresource")):
        if only and p.name != only:
            continue
        try:
            view = PP.PackageView(str(p))
        except Exception:
            continue
        try:
            if view.find(internal) >= 0:
                names.append(p.name)
        finally:
            view.close()
    return names


def fits_in_place(entry: Entry, new_payload: bytes):
    import patch_packages as PP
    new_comp = PP.deflate(new_payload)
    return len(new_comp) <= entry.comp, new_comp


def patch_entry(entry: Entry, new_payload: bytes) -> dict:
    """Overwrite one entry in place.  Returns the backup record (not yet saved)."""
    import patch_packages as PP
    ok, new_comp = fits_in_place(entry, new_payload)
    if not ok:
        fail("%s in %s does not fit in place (%d > %d bytes); refusing a package rewrite"
             % (entry.internal, entry.path.name, len(new_comp), entry.comp))
    with open(entry.path, "rb") as f:
        f.seek(entry.off)
        old_payload = f.read(entry.comp)
        f.seek(entry.table)
        old_table = f.read(16)
    if struct.unpack(">IIII", old_table) != (entry.name_idx, entry.off, entry.comp, entry.uncomp):
        fail("%s: entry table does not match" % entry.path.name)
    return {
        "package": entry.path.name, "internal": entry.internal, "entry": entry.idx,
        "offset": entry.off, "table_offset": entry.table,
        "comp": entry.comp, "uncomp": entry.uncomp,
        "orig_payload_sha256": sha256_bytes(entry.payload),
        "payload_hex": old_payload.hex(), "table_hex": old_table.hex(),
        "patched_comp": len(new_comp), "patched_uncomp": len(new_payload),
        "patched_sha256": sha256_bytes(new_payload),
        "_new_comp": new_comp,
    }


def write_entry(rec: dict, path: Path):
    new_comp = rec.pop("_new_comp")
    with open(path, "r+b") as f:
        f.seek(rec["offset"])
        f.write(new_comp)
        f.seek(rec["table_offset"] + 8)
        f.write(struct.pack(">II", rec["patched_comp"], rec["patched_uncomp"]))


def restore_entry(rec: dict, path: Path):
    payload = bytes.fromhex(rec["payload_hex"])
    table = bytes.fromhex(rec["table_hex"])
    with open(path, "r+b") as f:
        f.seek(rec["offset"])
        f.write(payload)
        f.seek(rec["table_offset"])
        f.write(table)


# --------------------------------------------------------------------------
# State
# --------------------------------------------------------------------------
def load_state(state: Path) -> dict:
    p = state / "manifest.json"
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return {"game_root": "", "entries": [], "loose": None}


def save_state(state: Path, m: dict):
    state.mkdir(parents=True, exist_ok=True)
    tmp = state / "manifest.json.tmp"
    tmp.write_text(json.dumps(m, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, state / "manifest.json")


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def make_tint_png(spec: str, path: Path) -> Path:
    from PIL import Image
    tints = {"magenta": (255, 0, 255), "red": (255, 0, 0), "blue": (0, 0, 255),
             "white": (255, 255, 255), "yellow": (255, 255, 0)}
    try:
        rgb = tints[spec] if spec in tints else tuple(int(x) for x in spec.split(","))
        assert len(rgb) == 3 and all(0 <= c <= 255 for c in rgb)
    except Exception:
        fail("--tint: use one of %s or R,G,B" % ", ".join(sorted(tints)))
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (2048, 2048), rgb).save(path)
    return path


def build_bimage(png: Path, out: Path, size: str):
    out.parent.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(REPO / "scripts" / "bimage_writer.py"), "--in", str(png),
           "--out", str(out), "--role", "diffuse", "--top-size", size, "--mips", "auto"]
    r = subprocess.run(cmd)
    if r.returncode != 0 or not out.is_file():
        fail("bimage_writer failed")
    return out


def build_shader(root: Path, spec_gain):
    """Compile STEM's HLSL against the shipped program header from this install."""
    names = packages_with(root, SHADER_ENTRY)
    if not names:
        fail("%s not found in any package under %s" % (PROGRAM, root))
    source = apply_spec_gain(SHADER_SOURCE.read_text(encoding="ascii"), spec_gain)
    dxbc = compile_dxbc(root, source.encode("ascii"))
    payloads = {}
    for n in names:
        shipped = Entry(root / "base" / n, SHADER_ENTRY).payload
        payloads[n] = program_payload(shipped, dxbc)
    return payloads, len(dxbc)


def make_artifacts(root: Path, state: Path, png, size, spec_gain, sss_strength):
    """Everything apply needs, built from this install.  Returns a plan dict."""
    plan = {"size": size}
    decl_entry = Entry(root / "base" / DECL_PACKAGE, DECL_ENTRY)
    plan["decl_entry"] = decl_entry
    plan["decl_new"] = rewrite_decl(decl_entry.payload, IMAGE_REF, sss_strength)
    plan["shader_payloads"], plan["dxbc_len"] = build_shader(root, spec_gain)
    bim = state / "build" / "pl00_clothes_tweed.bimage"
    if png:
        build_bimage(Path(png), bim, size)
    elif not bim.is_file():
        fail("no texture: pass --png (no earlier build in %s)" % bim.parent)
    plan["bimage"] = bim
    return plan


# --------------------------------------------------------------------------
# Commands
# --------------------------------------------------------------------------
def plan_for(root, state, args):
    if getattr(args, "tint", None):
        args.png = str(make_tint_png(args.tint, state / "tint.png"))
        print("test sheet: flat %s" % args.tint)
    return make_artifacts(root, state, args.png, args.size, args.spec_gain, args.sss_strength)


def report_plan(plan):
    d = plan["decl_entry"]
    ok, comp = fits_in_place(d, plan["decl_new"])
    print("decl     : %s  %d -> %d bytes, compressed %d (slot %d) %s"
          % (d.path.name, d.uncomp, len(plan["decl_new"]), len(comp), d.comp,
             "fits" if ok else "DOES NOT FIT"))
    allok = ok
    for pkg, payload in plan["shader_payloads"].items():
        e = Entry(d.path.parent / pkg, SHADER_ENTRY)
        ok2, comp2 = fits_in_place(e, payload)
        allok = allok and ok2
        print("shader   : %s  %d -> %d bytes, compressed %d (slot %d) %s"
              % (pkg, e.uncomp, len(payload), len(comp2), e.comp,
                 "fits" if ok2 else "DOES NOT FIT"))
    print("texture  : %s (%d bytes)" % (plan["bimage"], plan["bimage"].stat().st_size))
    return allok


def cmd_build(args, root=None, state=None, scratch=False):
    root = check_root(root or args.game_root, scratch)
    state = state or STATE_DIR
    plan = plan_for(root, state, args)
    ok = report_plan(plan)
    print("built in %s; nothing written to the game" % (state / "build"))
    return 0 if ok else 1


def cmd_apply(args, root=None, state=None, scratch=False):
    root = check_root(root or args.game_root, scratch)
    state = state or STATE_DIR
    if not scratch and game_running():
        fail("EvilWithin.exe is running; close the game first")
    m = load_state(state)
    if m["entries"]:
        fail("already applied; run uninstall first (or update-texture to change the image)")
    plan = plan_for(root, state, args)
    if not report_plan(plan):
        fail("a patch does not fit in place; nothing written")
    loose = root / LOOSE_REL
    loose_backup = None
    if loose.exists():
        if not getattr(args, "replace_loose", False):
            fail("%s already exists and was not written by this tool.\n"
                 "  A leftover from the old shader_swap tests?  Re-run with --replace-loose "
                 "to back it up and restore it on uninstall." % loose)
        loose_backup = state / "loose_original.bimage"
        state.mkdir(parents=True, exist_ok=True)
        shutil.copy2(loose, loose_backup)
        print("backup   : %s -> %s" % (loose, loose_backup))

    decl = plan["decl_entry"]
    recs = []
    jobs = [(decl, plan["decl_new"])]
    for pkg, payload in plan["shader_payloads"].items():
        sh = Entry(root / "base" / pkg, SHADER_ENTRY)
        if sh.payload == payload:
            print("shader   : %s already carries this shader (another material's apply); "
                  "not patching again" % pkg)
            continue
        jobs.append((sh, payload))
    m["game_root"] = str(root)
    for entry, payload in jobs:
        rec = patch_entry(entry, payload)
        saved = {k: v for k, v in rec.items() if k != "_new_comp"}
        m["entries"].append(saved)
        save_state(state, m)          # backup is on disk before the package is touched
        write_entry(rec, entry.path)
        got = Entry(entry.path, entry.internal).payload
        if sha256_bytes(got) != rec["patched_sha256"]:
            restore_entry(saved, entry.path)
            m["entries"].remove(saved)
            save_state(state, m)
            fail("read-back mismatch in %s; entry restored" % entry.path.name)
        print("patched  : %s %s" % (entry.path.name, entry.internal.rsplit("/", 1)[-1]))
        recs.append(saved)

    loose.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(plan["bimage"], loose)
    m["loose"] = {"path": str(loose), "sha256": sha256_bytes(loose.read_bytes()),
                  "backup": str(loose_backup) if loose_backup else None}
    save_state(state, m)
    print("loose    : %s" % loose)
    print("Next: start the game, at the MAIN MENU run  python scripts\\loose_mode.py enable")
    print("      then load chapter 5.  Undo with: python scripts\\shader_route.py uninstall")
    return 0


def cmd_update_texture(args, root=None, state=None, scratch=False):
    root = check_root(root or args.game_root, scratch)
    state = state or STATE_DIR
    if not scratch and game_running():
        fail("EvilWithin.exe is running; close the game first")
    m = load_state(state)
    if not m["entries"] or not m["loose"]:
        fail("route is not applied; run apply first")
    if getattr(args, "tint", None):
        args.png = str(make_tint_png(args.tint, state / "tint.png"))
    if not args.png:
        fail("--png or --tint is required")
    bim = build_bimage(Path(args.png), state / "build" / "pl00_clothes_tweed.bimage", args.size)
    loose = Path(m["loose"]["path"])
    shutil.copy2(bim, loose)
    m["loose"]["sha256"] = sha256_bytes(loose.read_bytes())
    save_state(state, m)
    print("updated  : %s" % loose)
    return 0


def cmd_status(args, root=None, state=None, scratch=False):
    state = state or STATE_DIR
    m = load_state(state)
    print("game root: %s" % (m["game_root"] or "(none)"))
    if not m["entries"]:
        print("shader route is not applied")
        return 0
    rc = 0
    for rec in m["entries"]:
        p = Path(m["game_root"]) / "base" / rec["package"]
        try:
            e = Entry(p, rec["internal"])
            state_txt = ("PATCHED" if sha256_bytes(e.payload) == rec["patched_sha256"]
                         else "CHANGED since apply")
        except SystemExit as ex:
            state_txt, rc = "unreadable: %s" % ex, 1
        print("%-28s %-8s %s" % (rec["package"], state_txt, rec["internal"].rsplit("/", 1)[-1]))
    loose = m.get("loose")
    if loose:
        lp = Path(loose["path"])
        print("loose texture: %s (%s)" % (lp, "present" if lp.is_file() else "MISSING"))
    return rc


def cmd_uninstall(args, root=None, state=None, scratch=False):
    state = state or STATE_DIR
    m = load_state(state)
    if not m["entries"] and not m["loose"]:
        print("nothing to uninstall")
        return 0
    root = check_root(root or args.game_root, scratch)
    if m["game_root"] and Path(m["game_root"]).resolve() != root:
        fail("manifest belongs to another game root: %s" % m["game_root"])
    if not scratch and game_running():
        fail("EvilWithin.exe is running; close the game first")
    for rec in reversed(m["entries"]):
        p = root / "base" / rec["package"]
        e = Entry(p, rec["internal"])
        if (e.off, e.comp, e.uncomp) != (rec["offset"], rec["patched_comp"], rec["patched_uncomp"]):
            fail("%s: entry is not the one this tool patched; refusing" % rec["package"])
        restore_entry(rec, p)
        back = Entry(p, rec["internal"])
        if sha256_bytes(back.payload) != rec["orig_payload_sha256"] or \
                (back.comp, back.uncomp) != (rec["comp"], rec["uncomp"]):
            fail("%s: restore did not reproduce the original entry" % rec["package"])
        print("restored : %s %s" % (rec["package"], rec["internal"].rsplit("/", 1)[-1]))
    m["entries"] = []
    save_state(state, m)
    if m["loose"]:
        lp = Path(m["loose"]["path"])
        bk = m["loose"].get("backup")
        if bk and Path(bk).is_file():
            shutil.copy2(bk, lp)
            print("restored : %s (the file that was there before)" % lp)
        elif lp.is_file():
            lp.unlink()
            print("removed  : %s" % lp)
        m["loose"] = None
    save_state(state, m)
    print("uninstalled; backups stay in %s" % state)
    return 0


def make_test_png(path: Path):
    """Procedural twill so the test needs no art and nothing from the game."""
    import numpy as np
    from PIL import Image
    n = 1024
    y, x = np.mgrid[0:n, 0:n]
    twill = (((x + y) // 4) % 2).astype(np.float32)
    weave = 0.55 + 0.25 * twill + 0.1 * np.sin(x / 3.0) * np.sin(y / 3.0)
    rgb = np.stack([weave * 0.55, weave * 0.42, weave * 0.30], axis=-1)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(rgb, 0, 1) * 255).astype("uint8")).save(path)
    return path


def cmd_test(args):
    root = check_root(args.game_root, scratch=False)
    print("== read-only check against %s" % root)
    if game_running():
        print("note: EvilWithin.exe is running; fine for test, not for apply")
    if not args.png:
        args.png = str(make_test_png(STATE_DIR / "test" / "test_tweed.png"))
        print("texture  : generated test pattern %s" % args.png)
    rc = cmd_build(args, root=root, state=STATE_DIR / "test_build")
    if rc != 0:
        return rc
    if not args.roundtrip:
        print("PASS: build and fit checks; the game was not written.")
        print("Add --roundtrip to also apply and uninstall on copies of the two packages.")
        return 0

    print("== roundtrip on copies")
    work = STATE_DIR / "roundtrip"
    fake = work / "game"
    st = work / "state"
    for d in (fake, st):
        if d.exists():
            shutil.rmtree(d)
    (fake / "base").mkdir(parents=True)
    pkgs = {DECL_PACKAGE} | set(packages_with(root, SHADER_ENTRY))
    total = sum((root / "base" / p).stat().st_size for p in pkgs)
    print("copying  : %s (%.1f GB) into %s" % (", ".join(sorted(pkgs)), total / 1e9, fake))
    for p in pkgs:
        shutil.copy2(root / "base" / p, fake / "base" / p)
    shutil.copy2(root / "D3DCompiler_43.dll", fake / "D3DCompiler_43.dll")
    before = {p: sha256_file(fake / "base" / p) for p in pkgs}
    a = argparse.Namespace(**vars(args))
    cmd_apply(a, root=fake, state=st, scratch=True)
    if cmd_status(a, root=fake, state=st, scratch=True) != 0:
        fail("roundtrip: status reports a problem after apply")
    after_apply = {p: sha256_file(fake / "base" / p) for p in pkgs}
    if after_apply == before:
        fail("roundtrip: apply changed nothing")
    cmd_uninstall(a, root=fake, state=st, scratch=True)
    for p in pkgs:
        if sha256_file(fake / "base" / p) != before[p]:
            fail("roundtrip: %s differs from the original after uninstall" % p)
    print("roundtrip: uninstall restored every package byte for byte")
    if not args.keep:
        def _rw(func, path, exc):
            os.chmod(path, 0o700)   # the copied compiler keeps the game's read-only flag
            func(path)
        shutil.rmtree(work, onexc=_rw) if sys.version_info >= (3, 12) else \
            shutil.rmtree(work, onerror=lambda f, p_, e: _rw(f, p_, e))
        print("removed  : %s" % work)
    print("PASS: roundtrip on copies; the live install was not written.")
    return 0


def sha256_file(path, chunk=1 << 22):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, texture=True):
        p.add_argument("--game-root", default=str(config.LIVE_GAME),
                       help="live install (default: TEW_LIVE_GAME)")
        p.add_argument("--material", choices=sorted(MATERIALS), default="clothes",
                       help="clothes (proven, default) or head (probe)")
        if texture:
            p.add_argument("--png", help="texture sheet (UV layout of the chosen material)")
            p.add_argument("--tint", help="no art: flat test sheet (magenta, red, blue, white, "
                           "yellow or R,G,B)")
            p.add_argument("--size", default="2048x2048", help="loose texture size")
            p.add_argument("--spec-gain", type=float, default=None,
                           help="override SPEC_GAIN in the shader (0 = matte, the proven value)")
            p.add_argument("--sss-strength", type=float, default=None,
                           help="override the decl's ssssstrength (stock 3.75)")

    for name in ("build", "apply", "update-texture"):
        sp = sub.add_parser(name)
        common(sp)
        if name == "apply":
            sp.add_argument("--replace-loose", action="store_true",
                            help="back up an existing pl00_clothes_tweed.bimage and restore it on uninstall")
    common(sub.add_parser("status"), texture=False)
    common(sub.add_parser("uninstall"), texture=False)
    t = sub.add_parser("test")
    common(t)
    t.add_argument("--roundtrip", action="store_true",
                   help="apply and uninstall on copies of the two packages")
    t.add_argument("--keep", action="store_true", help="keep the roundtrip copies")
    args = ap.parse_args(argv)
    set_material(getattr(args, "material", "clothes"))
    fn = {"build": cmd_build, "apply": cmd_apply, "update-texture": cmd_update_texture,
          "status": cmd_status, "uninstall": cmd_uninstall, "test": cmd_test}[args.cmd]
    return fn(args)


if __name__ == "__main__":
    raise SystemExit(main())
