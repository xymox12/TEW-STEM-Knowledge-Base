#!/usr/bin/env python3
"""Read-only survey of Sebastian's head, face and skin materials.

Question: could a shader route like the clothes one (TEX-T57) retexture the face
without the VT atlas repack?  That depends on which render programs these
materials use and whether those programs are shared with many other materials.

    .venv\\Scripts\\python scripts\\survey_face_skin.py [--game-root <OLD_GAME_ROOT>]

Writes <TEW_WORK>\\survey\\face_skin.md (decl texts and program usage counts).
Nothing is written to the game.  The report holds game text, so it stays in the
work folder and is not committed.
"""
import argparse
import collections
import hashlib
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402
import patch_packages as PP  # noqa: E402

TARGETS = ["pl0000_head_c_ng", "pl0020_head_c_ng", "pl0011_face_c_ng",
           "pl0010_face_c_ng", "pl0000_teethtongue_c_ng", "pl0000_damage_c_ng",
           "pl00_eye_c_ng", "hand_c_ng", "pl0000_hand_c_ng"]
PROG_KEYS = ["lppalbedoprogram", "sssprogram", "depthfillprogram", "translucencyprogram"]
KEY_RE = re.compile(rb"^[ \t]*(\w+)[ \t]+(\S+)", re.M)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--game-root", default=str(config.GAME_ROOT))
    a = ap.parse_args(argv)
    base = Path(a.game_root) / "base"
    wanted = {t.lower() + ".decl" for t in TARGETS}
    found = collections.defaultdict(dict)       # name -> {text sha: (text, [packages])}
    usage = {k: collections.Counter() for k in PROG_KEYS}
    shaders = {}                                # program file -> (comp, uncomp, packages)
    for pkg in sorted(base.glob("*.tangoresource")):
        try:
            view = PP.PackageView(str(pkg))
        except Exception as e:
            print("skip %s: %s" % (pkg.name, e))
            continue
        try:
            for i in range(len(view.entries)):
                n = view.name_of(i).replace("\\", "/").lower()
                if n.startswith("generated/shader_retail/hlsl_pc/") and \
                        ("occluder" in n or "onlyvmtrs" in n or "ssssskin" in n):
                    _, _, comp, uncomp = view.entries[i]
                    rec = shaders.setdefault(n.rsplit("/", 1)[-1], [comp, uncomp, []])
                    rec[2].append(pkg.name)
                    continue
                if not (n.startswith("generated/decls/material/") and n.endswith(".decl")):
                    continue
                text = view.read_payload(i)
                kv = {k.decode(): v.decode(errors="replace") for k, v in KEY_RE.findall(text)}
                for k in PROG_KEYS:
                    if k in kv:
                        usage[k][kv[k]] += 1
                leaf = n.rsplit("/", 1)[-1]
                if leaf in wanted:
                    h = hashlib.sha256(text).hexdigest()[:12]
                    ent = found[n].setdefault(h, (text, []))
                    ent[1].append(pkg.name)
        finally:
            view.close()
        print("scanned %s" % pkg.name)

    out = config.SURVEY / "face_skin.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines = ["# Head / face / skin material survey", ""]
    progs = collections.defaultdict(set)
    for name in sorted(found):
        lines += ["## " + name, ""]
        for h, (text, pkgs) in found[name].items():
            kv = {k.decode(): v.decode(errors="replace") for k, v in KEY_RE.findall(text)}
            lines.append("variant %s in %d package(s): %s" % (h, len(pkgs), ", ".join(pkgs[:6])
                                                          + (" ..." if len(pkgs) > 6 else "")))
            for k in PROG_KEYS:
                if k in kv:
                    progs[k].add(kv[k])
            lines += ["", "```", text.decode("latin-1").rstrip(), "```", ""]
    lines += ["## Program usage across all material decls", ""]
    for k in PROG_KEYS:
        for p in sorted(progs[k]):
            lines.append("- %s %s: used by %d decls" % (k, p, usage[k][p]))
    lines.append("")
    lines += ["## Occluder / SSS / _onlyvmtrs program files (hlsl_pc)", ""]
    for nm in sorted(shaders):
        comp, uncomp, pk = shaders[nm]
        lines.append("- %s  %d bytes (compressed %d), in %s" % (nm, uncomp, comp, ", ".join(sorted(set(pk)))))
    lines.append("")
    missing = [t for t in TARGETS if not any(n.endswith("/" + t.lower() + ".decl") for n in found)]
    if missing:
        lines.append("Not found: " + ", ".join(missing))
    out.write_text("\n".join(lines), encoding="utf-8")
    print("\nwrote %s" % out)
    for k in PROG_KEYS:
        for p in sorted(progs[k]):
            print("%-18s %-60s %5d decls" % (k, p, usage[k][p]))
    # Which depth-fill (occluder) programs does no decl name?  Those are candidates for a
    # private per-material program, as _onlyvmtrs was for albedo.
    used = usage["depthfillprogram"]
    unused = sorted(nm[:-5] for nm in shaders
                    if nm.endswith(".pd3d") and nm.startswith("occluder")
                    and ("ssssskin" in nm or "skinscatter" in nm or "facial" in nm)
                    and used[nm[:-5]] == 0)
    with open(out, "a", encoding="utf-8") as f:
        f.write("\n## depthfillprogram usage (all decls)\n\n")
        for nm, n in used.most_common():
            f.write("- %s: %d decls\n" % (nm, n))
        f.write("\n## skin occluder programs named by no decl\n\n")
        for nm in unused:
            f.write("- %s\n" % nm)
    print("\nskin/facial occluder programs that NO decl names (candidates):")
    for nm in unused:
        print("  " + nm)
    print("depthfillprogram values in use: " + ", ".join(
        "%s=%d" % kv for kv in used.most_common(12)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
