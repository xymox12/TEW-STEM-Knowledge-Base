"""Command line for the body-swap tool."""
import argparse
import sys
from pathlib import Path

from . import (builder, checker, decls, inputs, installer, mapcmd, package,
               render, scan)
from . import profile as prof_mod
from .util import (Fail, PROFILES, out_dir, read_bytes, read_json,
                   sha256_bytes, sha256_file, sha16, write_bytes, write_json)

# artifact, filename pattern, regression key, command that writes it
VERIFY = (
    ("mesh (scaled)", "{p}.bmd6model", "scaled_mesh_sha256", "build"),
    ("mesh (no scale)", "{p}.nowarp.bmd6model", "nowarp_mesh_sha256", "build"),
    ("player decl", "{p}.decl.nocloth", "decl_sha256", "decl"),
    ("player decl (prop far)", "{p}.decl.nocloth.propfar", "decl_far_sha256",
     "decl"),
    ("prop decl (clean)", "prop.decl.nocloth.clean", "propdecl_sha256", "decl"),
)


def _resolve(spec):
    p = Path(spec)
    if p.is_file():
        return p
    for cand in (PROFILES / (spec + ".json"), PROFILES / spec):
        if cand.is_file():
            return cand
    raise Fail("profile not found: %s" % spec)


def _profile(args, required=True):
    if getattr(args, "profile", None):
        return prof_mod.load(_resolve(args.profile))
    files = sorted(PROFILES.glob("*.json"))
    if len(files) == 1:
        return prof_mod.load(files[0])
    if required:
        raise Fail("choose a profile with --profile (found %d)" % len(files))
    return None


def _built(profile, variant):
    n = profile["profile"]
    out = out_dir(n)
    return {"mesh": out / (n + ".bmd6model"),
            "decl": out / (n + (".decl.nocloth.propfar" if variant == "far"
                               else ".decl.nocloth")),
            "propdecl": out / "prop.decl.nocloth.clean"}


def _payloads(profile, args):
    """Resolve --mesh/--decl/--propdecl, or --built for the chosen variant."""
    if getattr(args, "built", False):
        variant = getattr(args, "variant", "normal") or "normal"
        p = _built(profile, variant)
        for key, hint in (("mesh", "run `build` first"),
                          ("decl", "run `decl` first"),
                          ("propdecl", "run `decl` first")):
            if not p[key].is_file():
                raise Fail("%s not found: %s (%s)" % (key, p[key], hint))
        print("using --built (%s variant):" % variant)
        for key in ("mesh", "decl", "propdecl"):
            print("  %-8s %s" % (key, p[key]))
        args.mesh = str(p["mesh"])
        args.decl = str(p["decl"])
        args.propdecl = str(p["propdecl"])
    if not args.mesh or not args.decl:
        raise Fail("give --mesh and --decl, or --built "
                   "(optionally with --variant normal|far)", code=2)
    for attr, hint in (("mesh", "run `build` first"),
                       ("decl", "run `decl` first"),
                       ("propdecl", "run `decl` first")):
        path = getattr(args, attr, None)
        if path and not Path(path).is_file():
            raise Fail("%s not found: %s (%s)" % (attr, path, hint))


def _reg(profile, key, blob):
    want = (profile.get("regression") or {}).get(key)
    got = sha256_bytes(blob)
    if not want:
        return "  sha256 %s" % got[:16]
    return "  sha256 %s  %s" % (got[:16],
                                "MATCH" if got == want else
                                "MISMATCH expected " + want[:16])


def cmd_scan(args):
    scan.run(_profile(args), args)
    return 0


def cmd_map(args):
    r = mapcmd.run(_profile(args), args)
    return 4 if r["review"] else 0


def cmd_build(args):
    profile = _profile(args)
    scan_file = out_dir(profile["profile"]) / "scan.json"
    if not scan_file.is_file():
        raise Fail("no scan report for this profile; run `scan` first", code=2)
    verdict = read_json(scan_file).get("verdict") or {}
    if verdict.get("value") == "poor":
        if not args.accept_poor:
            print("verdict: POOR")
            for r in verdict.get("reasons", []):
                print("  -", r)
            raise Fail("refusing to build on a poor verdict "
                       "(pass --accept-poor to build anyway)", code=8)
        print("verdict: POOR (accepted with --accept-poor)")
    elif verdict.get("value") == "risky":
        print("verdict: RISKY")
        for r in verdict.get("reasons", []):
            print("  -", r)
    paths = inputs.ensure(profile, args)
    stock = read_bytes(paths["body"])
    nowarp, rep = builder.build(stock, str(paths["src"]), profile)
    out = out_dir(profile["profile"])
    write_bytes(out / ("%s.nowarp.bmd6model" % profile["profile"]), nowarp)
    print("built %d submeshes, %d draws, skeleton %d joints"
          % (rep["submeshes"], rep["draws"], rep["joints"]))
    print("nowarp %s B" % "{:,}".format(len(nowarp)), _reg(profile,
                                                           "nowarp_mesh_sha256",
                                                           nowarp))
    factor = profile["scale"].get("factor")
    warp = profile.get("warp")
    if factor:
        mesh, srep = builder.scale(nowarp, float(factor))
        print("scaled by %.6f  mesh bbox %s" % (float(factor),
                                                srep["mesh_bbox"]))
    else:
        mesh = nowarp
    if warp:
        mesh, wrep = builder.warp(mesh, read_bytes(paths["src"]),
                                  float(factor or 1.0), warp)
        print("warp (%s): %d joints, %d vertices moved, max %.3f"
              % (wrep["mode"], wrep["joints"], wrep["moved_verts"],
                 wrep["max_offset"]))
    tspec = (profile.get("weights") or {}).get("transfer")
    if tspec:
        mesh, trep = builder.transfer(mesh, stock, tspec)
        print("weights transferred from the target body: %d vertices, "
              "nearest median %.3f max %.3f"
              % (trep["transferred"], trep["nearest_median"],
                 trep["nearest_max"]))
    if rep.get("added_from_target"):
        mesh, frep = builder.fit_added(mesh, stock, read_bytes(paths["src"]),
                                       float(factor or 1.0), profile)
        print("added from the target body: %s; %d vertices fitted, offset "
              "median %.3f max %.3f" % (", ".join(frep["submeshes"]),
                                        frep["vertices"], frep["offset_median"],
                                        frep["offset_max"]))
        if frep.get("push_out"):
            print("push-out: %(moved)d vertices moved (median %(push_median).3f,"
                  " max %(push_max).3f); inside the body after: %(inside_after_pct)"
                  ".1f%% (deeper than 0.5: %(deep_after_pct).1f%%)"
                  % frep["push_out"])
    write_bytes(out / ("%s.bmd6model" % profile["profile"]), mesh)
    if factor or warp or tspec or rep.get("added_from_target"):
        print("mesh   %s B" % "{:,}".format(len(mesh)),
              _reg(profile, "scaled_mesh_sha256", mesh))
    else:
        print("mesh   %s B (no scale)" % "{:,}".format(len(nowarp)))
    return 0


def cmd_check(args):
    profile = _profile(args)
    paths = inputs.ensure(profile, args)
    mesh_path = Path(args.mesh) if args.mesh else \
        out_dir(profile["profile"]) / ("%s.bmd6model" % profile["profile"])
    if not mesh_path.is_file():
        raise Fail("mesh not found: %s (run `build` first, or pass --mesh)"
                   % mesh_path)
    rep = checker.check(profile, mesh_path.read_bytes(),
                        read_bytes(paths["src"]), read_bytes(paths["body"]))
    fmt = "%-18s %6s %4s %5s %5s %6s %6s %6s %5s %7s %7s"
    print(fmt % ("submesh", "verts", "inv", "a_p1", "a_p99", "nrmMed",
                 "srcMed", "bbox", "wMax", "rigMed", "rigP90"))
    for r in rep["submeshes"]:
        print(fmt % (r["name"], r["verts"],
                     "-" if r.get("inverted") is None else r["inverted"],
                     "-" if r.get("area_p1") is None else "%.2f" % r["area_p1"],
                     "-" if r.get("area_p99") is None else "%.2f" % r["area_p99"],
                     "-" if r.get("nrm_med") is None else "%.1f" % r["nrm_med"],
                     "-" if r.get("nrm_src_med") is None else "%.2f" % r["nrm_src_med"],
                     "%.3f" % r["bbox_err"],
                     "-" if r.get("w_max") is None else "%.4f" % r["w_max"],
                     "-" if r.get("rigid_seb_med") is None else "%.2f" % r["rigid_seb_med"],
                     "-" if r.get("rigid_seb_p90") is None else "%.2f" % r["rigid_seb_p90"]))
    c = rep["criteria"]
    print("\njoints %d  skeleton identical %s  pivot delta %.6f"
          % (rep["target_joints"], rep["skeleton_identical"],
             rep["pivot_max_delta"]))
    print("mesh bbox error %.4f  weights %.6f  inverted %d  normals-vs-source "
          "max median %.2f deg" % (rep["mesh_bbox_err"], c["weight_max_error"],
                                   c["inverted_total"], c["normal_max_median"]))
    print("decode ambiguity: %d vertices (max %.3f) under a 2-id reading"
          % (c["decode_ambiguity_n"], c["decode_ambiguity_max"]))
    print("rigid median %.2f p90 %.2f (target's own baseline is reported by scan)"
          % ((c["rigid_median"] or 0), (c["rigid_p90"] or 0)))
    if rep["problems"]:
        print("problems:")
        for p in rep["problems"]:
            print("  -", p)
    else:
        print("problems: none")
    print("PASS" if c["pass"] else "FAIL")
    write_json(out_dir(profile["profile"]) / "check.json", rep)
    return 0 if c["pass"] else 5


def cmd_decl(args):
    profile = _profile(args)
    if not profile["decl"].get("kits"):
        raise Fail("profile has no kit list; run `map --write` first")
    paths = inputs.ensure(profile, args)
    root = paths["root"]
    stock = inputs.target_text(root, profile,
                               profile["target"]["player_decl_entry"])
    prop = inputs.target_text(root, profile,
                              profile["target"]["prop_decl_entry"])
    player = decls.player_decl(stock, profile)
    far = decls.move_prop(player, profile)
    clean = decls.prop_clean(prop)
    out = out_dir(profile["profile"])
    n = profile["profile"]
    write_bytes(out / ("%s.decl.nocloth" % n), player)
    write_bytes(out / ("%s.decl.nocloth.propfar" % n), far)
    write_bytes(out / "prop.decl.nocloth.clean", clean)
    print("player decl      %s B" % "{:,}".format(len(player)),
          _reg(profile, "decl_sha256", player))
    print("player decl far  %s B" % "{:,}".format(len(far)),
          _reg(profile, "decl_far_sha256", far))
    print("prop decl clean  %s B" % "{:,}".format(len(clean)),
          _reg(profile, "propdecl_sha256", clean))
    print("line endings: %s" % profile["decl"].get("newlines", "preserve"))
    return 0


def cmd_render(args):
    profile = _profile(args)
    mesh = Path(args.mesh) if args.mesh else \
        out_dir(profile["profile"]) / ("%s.bmd6model" % profile["profile"])
    if not mesh.is_file():
        raise Fail("mesh not found: %s (run `build` first, or pass --mesh)"
                   % mesh)
    made = render.run(profile, mesh)
    for p in made:
        print("wrote", p)
    return 0


def cmd_dry_run(args):
    profile = _profile(args)
    _payloads(profile, args)
    installer.cmd_dry_run(profile, args)
    return 0


def cmd_install(args):
    profile = _profile(args)
    _payloads(profile, args)
    installer.cmd_install(profile, args)
    return 0


def cmd_verify(args):
    profile = _profile(args)
    reg = profile.get("regression") or {}
    keys = [k for _, _, k, _ in VERIFY if k in reg]
    if not keys:
        raise Fail("profile has no regression hashes to compare against",
                   code=2)
    out = out_dir(profile["profile"])
    n = profile["profile"]
    ok = True
    missing = False
    print("%-24s %-8s %s" % ("artifact", "result", "sha256"))
    for label, pattern, key, cmd in VERIFY:
        if key not in reg:
            continue
        path = out / pattern.format(p=n)
        if not path.is_file():
            print("%-24s %-8s run `%s` first" % (label, "MISSING", cmd))
            ok = False
            missing = True
            continue
        got = sha256_file(path)
        good = got == reg[key]
        ok = ok and good
        print("%-24s %-8s %s%s" % (label, "MATCH" if good else "DIFF",
                                   got[:16],
                                   "" if good else
                                   "  expected " + reg[key][:16]))
    if ok:
        print("\nPASS: matches the tested build")
    elif missing:
        print("\nFAIL: some files are missing - run the commands above, then "
              "verify again")
    else:
        print("\nFAIL: differs from the tested build - rebuild and re-run "
              "`check`")
    return 0 if ok else 1


def cmd_uninstall(args):
    profile = _profile(args, required=False)
    installer.cmd_uninstall(profile, args)
    return 0


def cmd_status(args):
    profile = _profile(args, required=False)
    installer.cmd_status(profile, args)
    return 0


def cmd_import(args):
    profile = _profile(args)
    installer.cmd_import_legacy(profile, args)
    return 0


def cmd_validate(args):
    profile = _profile(args)
    prof_mod.validate(profile)
    print("profile ok:", profile["_path"])
    print("chapters:", ", ".join(profile["chapters"]))
    print("keep %d, map %d, override %d, kits %d"
          % (len(profile["submeshes"]["keep"]),
             len(profile["joints"].get("map") or {}),
             len(profile["joints"].get("override") or {}),
             len(profile["decl"].get("kits") or {})))
    return 0


def cmd_package(args):
    return package.run(args)


def build_parser():
    ap = argparse.ArgumentParser(
        prog="bodyswap.py",
        description="Player body-swap tool for The Evil Within 1.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p, state=False, out=False):
        p.add_argument("--profile", help="profile name or path")
        p.add_argument("--game-root",
                       help="the install you play - the one install writes to. "
                            "Close the game first. (or set TEW_GAME_ROOT)")
        if state:
            p.add_argument("--state-dir", help="installer state folder")

    p = sub.add_parser("scan", help="extract the source and report candidate fit")
    common(p)
    p.set_defaults(func=cmd_scan)

    p = sub.add_parser("map", help="propose the joint map and kits")
    common(p)
    p.add_argument("--write", action="store_true",
                   help="merge the proposal into the profile")
    p.set_defaults(func=cmd_map)

    p = sub.add_parser("build", help="build the mesh")
    common(p)
    p.add_argument("--accept-poor", action="store_true",
                   help="build even when the scan verdict is poor")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("check", help="independent check of a built mesh")
    common(p)
    p.add_argument("--mesh")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("decl", help="write the player and prop decls")
    common(p)
    p.set_defaults(func=cmd_decl)

    p = sub.add_parser("render", help="offline bind/pose renders")
    common(p)
    p.add_argument("--mesh")
    p.set_defaults(func=cmd_render)

    p = sub.add_parser("verify", help="compare built files with the profile's "
                                      "recorded hashes")
    common(p)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("dry-run", help="patch a temp copy and report sizes")
    common(p, state=True)
    p.add_argument("--package", action="append")
    p.add_argument("--mesh")
    p.add_argument("--decl")
    p.add_argument("--propdecl")
    p.add_argument("--built", action="store_true",
                   help="use out/<profile>/ files for --variant")
    p.add_argument("--variant", choices=("normal", "far"), default="normal")
    p.set_defaults(func=cmd_dry_run)

    p = sub.add_parser("install", help="write the live install")
    common(p, state=True)
    p.add_argument("--package", action="append")
    p.add_argument("--all", dest="all_chapters", action="store_true")
    p.add_argument("--mesh")
    p.add_argument("--decl")
    p.add_argument("--propdecl")
    p.add_argument("--built", action="store_true",
                   help="use out/<profile>/ files for --variant")
    p.add_argument("--variant", choices=("normal", "far"), default="normal")
    p.add_argument("--label")
    p.add_argument("--force", action="store_true")
    p.add_argument("--adopt", action="store_true")
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("uninstall", help="restore the backed-up packages")
    common(p, state=True)
    p.add_argument("--package", action="append")
    p.add_argument("--stock-root")
    p.set_defaults(func=cmd_uninstall)

    p = sub.add_parser("status", help="per package: stock / installed / foreign")
    common(p, state=True)
    p.add_argument("--package", action="append")
    p.add_argument("--stock-root")
    p.set_defaults(func=cmd_status)

    p = sub.add_parser("import-legacy",
                       help="adopt an old install_manifest.json")
    common(p, state=True)
    p.add_argument("--manifest", required=True)
    p.add_argument("--force", action="store_true",
                   help="import even if the legacy manifest names a different "
                        "install root")
    p.set_defaults(func=cmd_import)

    p = sub.add_parser("validate", help="check the profile")
    common(p)
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("package",
                       help="write a clean copy for sharing (no game data)")
    p.add_argument("--dest", required=True)
    p.add_argument("--zip", help="also write a .zip with the same files")
    p.set_defaults(func=cmd_package)
    return ap


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except Fail as exc:
        print("error:", exc, file=sys.stderr)
        return exc.code
