#!/usr/bin/env python3
"""build_envareas.py -- save snapshot -> envarea.json (idEnvArea / idEnvironment records).

Slices the env-related entity records out of the decompressed save using the
parsed entity table, then runs envarea_records.py on them (method and fields:
docs/envarea_format.md).

    python build_envareas.py --save dump\\saves\\save.bin --entities dump\\saves\\entities.json \\
        --out dump\\gltf_inputs\\envarea.json
"""
import argparse, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import parse_save_entities as PSE


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--save", required=True)
    ap.add_argument("--entities", default="")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    d, _ = PSE.decompress_save(open(a.save, "rb").read())
    rows = json.load(open(a.entities)) if a.entities else PSE.build_rows(d)
    rows.sort(key=lambda r: r["offset"])
    blob, sel = bytearray(), []
    for i, r in enumerate(rows):
        c = r["class"].lower()
        if not ("env" in c or "fog" in c or "ambient" in c):
            continue
        o = r["offset"]
        e = min(rows[i + 1]["offset"] if i + 1 < len(rows) else len(d), o + 12000)
        sel.append(dict(r, offset_in_blob=len(blob), length=e - o, save_offset=o))
        blob.extend(d[o:e])
    with tempfile.TemporaryDirectory() as td:
        bp, jp = os.path.join(td, "records.bin"), os.path.join(td, "records.json")
        open(bp, "wb").write(blob)
        json.dump(sel, open(jp, "w"))
        subprocess.check_call([sys.executable, os.path.join(HERE, "envarea_records.py"), bp, jp, a.out])
    print("%d env records -> %s" % (len(sel), a.out))


if __name__ == "__main__":
    main()
