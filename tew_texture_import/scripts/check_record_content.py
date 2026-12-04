import sys, json
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config
config.add_reference_scripts_to_path()
import patch_vt_pages as P

BUILD = config.WORK / "raincoat/build_clothes"


def content(b):
    lens, segs = P.record_segments(b)
    head = b[0x28:0x68]
    return (tuple(lens), tuple(segs), head[6], head[0x30:0x40],
            tuple(head[0:6]))


out = {}
for atlas in ["an_emergency_call", "modelviewer"]:
    op = config.VT_DIR / (atlas + "_vmtr.pages")
    npth = BUILD / (atlas + "_vmtr.pages")
    ro = P.load_records(str(op))
    rn = P.page_map(P.load_records(str(npth)))
    identical = child_only = content_changed = missing = 0
    for r in ro:
        r2 = rn.get((r["mip"], r["x"], r["y"]))
        if r2 is None:
            missing += 1
            continue
        with open(op, "rb") as f:
            f.seek(r["off"]); bo = f.read(r["size"])
        with open(npth, "rb") as f:
            f.seek(r2["off"]); bn = f.read(r2["size"])
        if bo == bn:
            identical += 1
        elif content(bo) == content(bn):
            child_only += 1
        else:
            content_changed += 1
    out[atlas] = {"records": len(ro), "identical_bytes": identical,
                  "child_link_only": child_only,
                  "content_changed": content_changed, "missing": missing}
    print(atlas, out[atlas], flush=True)
(BUILD / "content_check.json").write_text(json.dumps(out, indent=1),
                                          encoding="utf-8")
