"""In-place installer: state, patch, dry-run, install, uninstall, status."""
import json
import os
import re
import shutil
import struct
import time
from pathlib import Path

from .formats import tr
from .util import (Fail, game_root, human, read_bytes, sha256_bytes,
                   sha256_file, state_dir, write_bytes, write_json)

SCHEMA = 1


def install_key(root):
    return sha256_bytes(str(Path(root).resolve()).encode("utf-8"))[:12]


def state_paths(args, root):
    d = Path(state_dir(args)) / install_key(root)
    d.mkdir(parents=True, exist_ok=True)
    (d / "backups").mkdir(exist_ok=True)
    return d, d / "manifest.json"


def load_manifest(p):
    if Path(p).is_file():
        m = json.loads(Path(p).read_text(encoding="utf-8"))
        if m.get("schema_version") != SCHEMA:
            raise Fail("%s: manifest schema %r" % (p, m.get("schema_version")))
        return m
    return {"schema_version": SCHEMA, "packages": {}}


def save_manifest(p, m):
    write_json(p, m)


def assert_writable(path):
    try:
        with open(path, "r+b"):
            pass
    except OSError as exc:
        raise Fail("cannot write %s (%s); close the game first" % (path, exc))


def entries_named(v, name):
    low = name.lower()
    return [i for i in range(len(v.entries)) if v.name_of(i).lower() == low]


def apply_decl_set(text, updates, drops=()):
    """Set top-level decl keys, adding missing ones; `drops` removes whole lines."""
    lines = text.splitlines(keepends=True)
    if drops:
        pats = [re.compile(r"^\s*%s\b" % re.escape(k), re.IGNORECASE)
                for k in drops]
        lines = [line for line in lines
                 if not any(p.match(line) for p in pats)]
    missing = []
    for key, value in updates.items():
        pat = re.compile(r"^(\s*%s[ \t]+)\S+" % re.escape(key), re.IGNORECASE)
        hit = False
        for i, line in enumerate(lines):
            m = pat.match(line)
            if m:
                lines[i] = m.group(1) + value + line[m.end():]
                hit = True
        if not hit:
            missing.append((key, value))
    if missing:
        nl = "\r\n" if any(line.endswith("\r\n") for line in lines) else "\n"
        block = "".join("%s\t%s%s" % (k, v, nl) for k, v in missing)
        for i in range(len(lines) - 1, -1, -1):
            if lines[i].strip() == "}":
                lines.insert(i, block)
                break
        else:
            lines.append(block)
    return "".join(lines)


def patch_payload(path, jobs):
    """Patch payloads in place.  jobs = [(index, payload, kind)]."""
    v = tr.PackageView(path)
    try:
        entries = list(v.entries)
        dir_off, entry_off = v.dir_off, v.entry_off
        count = len(entries)
    finally:
        v.close()
    buf = bytearray(read_bytes(path))
    original_size = len(buf)
    report = []
    for idx, payload, kind in jobs:
        if not 0 <= idx < count:
            raise Fail("entry index %d out of range" % idx)
        a, off, comp, uncomp = entries[idx]
        new_comp = tr.deflate(payload)
        if len(new_comp) > comp:
            raise Fail("entry %d (%s): %d > %d bytes, would need an insert "
                       "which this tool does not do"
                       % (idx, kind, len(new_comp), comp), code=7)
        table = dir_off + entry_off + idx * 16
        if bytes(buf[table:table + 16]) != struct.pack(">IIII", a, off, comp,
                                                       uncomp):
            raise Fail("%s: entry table mismatch at %d" % (path, idx))
        buf[off:off + len(new_comp)] = new_comp
        struct.pack_into(">I", buf, table + 8, len(new_comp))
        struct.pack_into(">I", buf, table + 12, len(payload))
        report.append({"entry": idx, "kind": kind, "offset": off,
                       "old_comp": comp, "new_comp": len(new_comp),
                       "old_uncomp": uncomp, "new_uncomp": len(payload),
                       "spare": comp - len(new_comp)})
    if len(buf) != original_size:
        raise Fail("internal: file size changed")
    return bytes(buf), report


def verify_patched(path, jobs):
    v = tr.PackageView(path)
    try:
        for idx, payload, kind in jobs:
            if v.read_payload(idx) != payload:
                return False, "%s payload mismatch at entry %d" % (kind, idx)
        return True, "ok (%d entries)" % len(v.entries)
    finally:
        v.close()


def classify(pkg_path, man_entry, stock_root=None, pkg=None):
    if not Path(pkg_path).is_file():
        return "missing", None
    h = sha256_file(pkg_path)
    if man_entry:
        if h == man_entry.get("patched_sha256"):
            return "installed", h
        if h == man_entry.get("original_sha256"):
            return "stock", h
    if stock_root and pkg:
        ref = Path(stock_root) / "base" / (pkg + ".tangoresource")
        if ref.is_file() and sha256_file(ref) == h:
            return "stock", h
    if man_entry is None and not stock_root:
        return "no-baseline", h
    return "foreign", h


def plan(profile, args, mesh_path, decl_path, propdecl_path, pkg):
    """Resolve entry indices and payloads for one package."""
    root = game_root(args)
    path = Path(root) / "base" / (pkg + ".tangoresource")
    if not path.is_file():
        raise Fail("package not found: %s" % path)
    mesh = read_bytes(mesh_path)
    decl = read_bytes(decl_path)
    propdecl = read_bytes(propdecl_path) if propdecl_path else None
    v = tr.PackageView(str(path))
    try:
        ni = v.find(profile["target"]["body_entry"])
        if ni < 0:
            raise Fail("%s: body entry not found" % pkg)
        di = entries_named(v, profile["target"]["player_decl_entry"])
        if not di:
            raise Fail("%s: player decl entry not found" % pkg)
        pi = entries_named(v, profile["target"]["prop_decl_entry"]) \
            if propdecl is not None else []
        if propdecl is not None and not pi:
            raise Fail("%s: prop decl entry not found" % pkg)
        jobs = [(ni, mesh, "mesh")] + [(i, decl, "decl") for i in di]
        jobs += [(i, propdecl, "propdecl") for i in pi]
        for spec in (profile.get("materials") or {}).get("patch") or []:
            entry = spec.get("entry")
            if not entry:
                raise Fail("materials.patch needs an entry")
            idxs = entries_named(v, entry)
            if not idxs:
                raise Fail("%s: material decl not found: %s" % (pkg, entry))
            for i in idxs:
                text = v.read_payload(i).decode("latin-1")
                text = apply_decl_set(text, spec.get("set") or {},
                                      spec.get("drop") or [])
                jobs.append((i, text.encode("latin-1"), "materialdecl"))
    finally:
        v.close()
    return path, jobs


def report_rows(rows, prefix=""):
    for r in rows:
        print("%s  entry %-6d %-8s comp %d -> %d (spare %d), uncomp %d -> %d"
              % (prefix, r["entry"], r["kind"], r["old_comp"], r["new_comp"],
                 r["spare"], r["old_uncomp"], r["new_uncomp"]))


def cmd_dry_run(profile, args):
    root = game_root(args)
    d, mpath = state_paths(args, root)
    man = load_manifest(mpath)
    pkgs = args.package or profile["chapters"]
    for pkg in pkgs:
        path, jobs = plan(profile, args, args.mesh, args.decl, args.propdecl, pkg)
        state, h = classify(str(path), man["packages"].get(pkg))
        print("\n%-26s %s  %s" % (pkg, (h or "")[:16], state))
        if state == "foreign":
            print("  warning: package is not stock and not installed by this tool")
        new, rows = patch_payload(str(path), jobs)
        report_rows(rows)
        tmp = Path(d) / ("_dryrun_" + pkg + ".tangoresource")
        tmp.write_bytes(new)
        try:
            ok, msg = verify_patched(str(tmp), jobs)
        finally:
            tmp.unlink()
        print("  verify: %s  patched sha256 %s" % (msg, sha256_bytes(new)[:16]))
        if not ok:
            raise Fail("dry run verification failed")
    print("\ndry run only; nothing written")


def cmd_install(profile, args):
    if not args.mesh or not args.decl:
        raise Fail("install requires --mesh and --decl (no defaults)", code=2)
    root = game_root(args)
    d, mpath = state_paths(args, root)
    man = load_manifest(mpath)
    pkgs = args.package or (profile["chapters"] if args.all_chapters else
                            profile["chapters"][:1])
    for pkg in pkgs:
        path, jobs = plan(profile, args, args.mesh, args.decl,
                          args.propdecl, pkg)
        assert_writable(str(path))
        state, h = classify(str(path), man["packages"].get(pkg))
        prev = man["packages"].get(pkg)
        if state == "foreign":
            raise Fail("%s is not stock and not in this tool's manifest; "
                       "restore stock or pass --adopt" % pkg)
        if state == "installed" and not args.force:
            print("%-26s already installed (use --force)" % pkg)
            continue
        new, rows = patch_payload(str(path), jobs)
        report_rows(rows)
        bak = Path(d) / "backups" / (pkg + ".tangoresource")
        original = h
        if state == "installed":
            original = (prev or {}).get("original_sha256")
            if not original or not bak.exists():
                raise Fail("%s is installed but its baseline/backup is gone; "
                           "restore stock first" % pkg)
            if sha256_file(bak) != original:
                raise Fail("%s backup does not match the recorded original" % pkg)
        if not bak.exists():
            shutil.copy2(str(path), str(bak))
            if sha256_file(bak) != h:
                raise Fail("backup hash mismatch for %s" % pkg)
        tmp = Path(str(path) + ".bodyswap.tmp")
        with open(tmp, "wb") as f:
            f.write(new)
            f.flush()
            os.fsync(f.fileno())
        ok, msg = verify_patched(str(tmp), jobs)
        if not ok:
            tmp.unlink()
            raise Fail("verification failed: %s" % msg)
        os.replace(tmp, path)
        patched = sha256_file(path)
        man["packages"][pkg] = {
            "state": "installed", "time": int(time.time()),
            "original_sha256": original, "patched_sha256": patched,
            "backup": str(bak), "profile": profile["profile"],
            "label": args.label or Path(args.decl).name,
            "entries": rows}
        save_manifest(mpath, man)
        print("%-26s installed, patched %s" % (pkg, patched[:16]))
    print("\nmanifest:", mpath)


def cmd_uninstall(profile, args):
    root = game_root(args)
    d, mpath = state_paths(args, root)
    man = load_manifest(mpath)
    print("install root: %s" % Path(root).resolve())
    print("state:        %s" % mpath)
    pkgs = args.package or list(man["packages"])
    if not pkgs:
        print("nothing recorded for this install (%s)" % mpath)
        return
    for pkg in pkgs:
        rec = man["packages"].get(pkg)
        if not rec:
            print("%-26s not in the manifest" % pkg); continue
        path = Path(root) / "base" / (pkg + ".tangoresource")
        assert_writable(str(path))
        bak = Path(rec["backup"])
        if not bak.is_file():
            if args.stock_root:
                src = Path(args.stock_root) / "base" / (pkg + ".tangoresource")
                if not src.is_file():
                    raise Fail("no backup and no stock copy for %s" % pkg)
                bak = src
            else:
                raise Fail("no backup for %s; pass --stock-root" % pkg)
        tmp = Path(str(path) + ".restore.tmp")
        shutil.copy2(str(bak), str(tmp))
        os.replace(tmp, path)
        got = sha256_file(path)
        if got != rec["original_sha256"]:
            raise Fail("%s: restored %s != recorded %s"
                       % (pkg, got[:16], rec["original_sha256"][:16]))
        if bak.parent == Path(d) / "backups":
            bak.unlink()
        rec["state"] = "uninstalled"
        save_manifest(mpath, man)
        print("%-26s restored %s" % (pkg, got[:16]))
    print("done")


def cmd_status(profile, args):
    root = game_root(args)
    d, mpath = state_paths(args, root)
    man = load_manifest(mpath)
    if args.package:
        pkgs = args.package
    elif profile and profile.get("chapters"):
        pkgs = profile["chapters"]
    else:
        pkgs = list(man["packages"])
    print("manifest:", mpath)
    for pkg in pkgs:
        path = Path(root) / "base" / (pkg + ".tangoresource")
        state, h = classify(str(path), man["packages"].get(pkg),
                            args.stock_root, pkg)
        extra = ""
        rec = man["packages"].get(pkg)
        if rec:
            extra = " (%s)" % rec.get("label", "")
        print("  %-26s %-12s %s%s" % (pkg, state, (h or "-")[:16], extra))
    if not pkgs:
        print("  no installs recorded for this game root")


def cmd_import_legacy(profile, args):
    root = game_root(args)
    d, mpath = state_paths(args, root)
    man = load_manifest(mpath)
    print("install root: %s" % Path(root).resolve())
    print("state:        %s" % mpath)
    old = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    installs = old.get("installs", old)
    legacy_roots = sorted({str(Path(r).resolve())
                           for r in (rec.get("live") for rec in installs.values())
                           if r})
    others = [r for r in legacy_roots
              if r.lower() != str(Path(root).resolve()).lower()]
    if others and not getattr(args, "force", False):
        print("the legacy manifest was written for:")
        for r in others:
            print("   ", r)
        raise Fail("refusing to import into a different install: this would key "
                   "the state to %s instead of the root above. Pass --force if "
                   "you really mean it." % Path(root).resolve(), code=10)
    n = 0
    for pkg, rec in installs.items():
        path = Path(root) / "base" / (pkg + ".tangoresource")
        orig = rec.get("original_sha256")
        if not orig:
            continue
        entry = man["packages"].get(pkg, {})
        entry.setdefault("original_sha256", orig)
        entry["imported_from"] = str(Path(args.manifest).resolve())
        live = sha256_file(path) if path.is_file() else None
        if rec.get("state") == "installed" and live == rec.get("patched_sha256"):
            src = Path(rec.get("backup", ""))
            if src.is_file():
                bak = Path(d) / "backups" / (pkg + ".tangoresource")
                shutil.copy2(str(src), str(bak))
                entry.update({"state": "installed",
                              "patched_sha256": rec["patched_sha256"],
                              "backup": str(bak)})
                print("%-26s imported as installed" % pkg)
            else:
                print("%-26s recorded installed but its backup is gone; "
                      "baseline only" % pkg)
        else:
            print("%-26s baseline only (%s)" % (pkg, live[:16] if live else "-"))
        man["packages"][pkg] = entry
        n += 1
    save_manifest(mpath, man)
    print("imported %d package records into %s" % (n, mpath))
