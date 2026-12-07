"""Resolve and extract the profile's payloads into out/<profile>/."""
from pathlib import Path

from . import builder
from .formats import tr
from .util import Fail, game_root, out_dir, read_bytes, sha16, write_bytes


def read_payload(root, pkg, entry):
    path = Path(root) / "base" / (pkg + ".tangoresource")
    if not path.is_file():
        raise Fail("package not found: %s" % path)
    v = tr.PackageView(str(path))
    try:
        i = v.find(entry)
        if i < 0:
            raise Fail("%s: entry not found: %s" % (pkg, entry))
        return v.read_payload(i)
    finally:
        v.close()


def entry_names(root, pkg, suffix=None):
    path = Path(root) / "base" / (pkg + ".tangoresource")
    v = tr.PackageView(str(path))
    try:
        names = [v.name_of(i) for i in range(len(v.entries))]
    finally:
        v.close()
    if suffix:
        names = [n for n in names if n.lower().endswith(suffix.lower())]
    return names


def ensure(profile, args, log=print):
    """Return paths to the extracted inputs; extract when missing."""
    root = game_root(args)
    out = out_dir(profile["profile"])
    src_base = profile["source"]["mesh_entry"].rsplit("/", 1)[-1]
    src_dir = out / "source"
    raw_path = src_dir / (src_base + ".orig")
    src_path = src_dir / src_base
    body_path = out / "target.body.bmd6model"
    decl_path = src_dir / "source.decl"

    if not raw_path.is_file():
        raw = read_payload(root, profile["source"]["package"],
                           profile["source"]["mesh_entry"])
        expect = profile["source"].get("expect") or {}
        if expect.get("mesh_sha256_16") and \
                sha16(raw) != expect["mesh_sha256_16"].upper():
            log("warning: source mesh sha %s != profile %s"
                % (sha16(raw), expect["mesh_sha256_16"]))
        write_bytes(raw_path, raw)
        log("extracted source mesh %s (%d B, %s)"
            % (raw_path.name, len(raw), sha16(raw)))
    if not src_path.is_file():
        repointed, report = builder.repoint(read_bytes(raw_path),
                                           profile["materials"].get("repoint"))
        write_bytes(src_path, repointed)
        for r in report:
            log("repointed %s: %d occurrences, %d bytes"
                % (r["from"].rsplit("/", 1)[-1], r["occurrences"],
                   r["bytes_changed"]))
    if not body_path.is_file():
        body = read_payload(root, profile["target"]["package"],
                            profile["target"]["body_entry"])
        expect = (profile["target"].get("expect") or {}).get("body_sha256_16")
        if expect and sha16(body) != expect.upper():
            log("warning: target body sha %s != profile %s"
                % (sha16(body), expect))
        write_bytes(body_path, body)
        log("extracted target body (%d B, %s)" % (len(body), sha16(body)))
    if not decl_path.is_file() and profile["source"].get("decl_entry"):
        try:
            decl = read_payload(root, profile["source"]["package"],
                                profile["source"]["decl_entry"])
            write_bytes(decl_path, decl)
        except Fail:
            pass
    return {"root": root, "out": out, "src": src_path, "raw": raw_path,
            "body": body_path, "decl": decl_path}


def target_text(root, profile, entry):
    return read_payload(root, profile["target"]["package"], entry)
