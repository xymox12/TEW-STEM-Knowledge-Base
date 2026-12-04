import sys, json
from pathlib import Path
import numpy as np
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config
config.add_reference_scripts_to_path()
import acc_sheets as A, acc_mod as M, patch_vt_pages as P
import raincoat as R
import tew_page_emu
from PIL import Image

BUILD = config.WORK / "raincoat/build_clothes"
BAKE = config.WORK / "raincoat/export/clothes_bake/pl0020_clothes_c_ng_bake.png"
emu = tew_page_emu.Emu(str(config.EXE))
emu.init_statics()
src = np.asarray(Image.open(BAKE).convert("RGB"))
srcs = M.build_source_mips(src, (src.shape[1], src.shape[0]))


def content(b):
    """Segments + page header, excluding the child-link fields (record 0x08)."""
    lens, segs = P.record_segments(b)
    head = b[0x28:0x68]
    return (tuple(lens), tuple(segs), head[6], head[0x30:0x40],
            tuple(head[0:6]))


res = {}
for atlas in ["an_emergency_call", "modelviewer"]:
    orig_path = config.VT_DIR / (atlas + "_vmtr.pages")
    patched_path = BUILD / (atlas + "_vmtr.pages")
    ro = P.load_records(str(orig_path))
    rn = P.load_records(str(patched_path))
    by_new = P.page_map(rn)
    rect = R.rects_of(R.CLOTHES)[atlas]
    identical = 0
    child_only = 0
    changed = 0
    promoted = 0
    decode_bad = 0
    psnrs = []
    for r in ro:
        key = (r["mip"], r["x"], r["y"])
        r2 = by_new.get(key)
        if r2 is None:
            decode_bad += 1
            continue
        with open(orig_path, "rb") as f:
            f.seek(r["off"]); bo = f.read(r["size"])
        with open(patched_path, "rb") as f:
            f.seek(r2["off"]); bn = f.read(r2["size"])
        if bo == bn:
            identical += 1
            continue
        if content(bo) == content(bn):
            child_only += 1
            continue
        changed += 1
        l0o = int.from_bytes(bo[0x28 + 0x0a:0x28 + 0x0c], "big")
        l0n = int.from_bytes(bn[0x28 + 0x0a:0x28 + 0x0c], "big")
        if l0o == 0 and l0n > 0:
            promoted += 1
            try:
                mip, px, py = key
                a = np.frombuffer(emu.decode_page(bn), np.uint8).reshape(6, 128, 128, 4)[1]
                exp = M.page_from_source(srcs[mip], mip, px, py, rect)
                d = np.abs(a.astype(int) - exp.astype(int))
                mse = (d * d).mean()
                psnrs.append((99.0 if mse == 0 else 10 * np.log10(255 * 255 / mse), int(d.max())))
            except Exception:
                decode_bad += 1
    res[atlas] = {"records": len(ro), "identical_bytes": identical,
                  "child_link_only": child_only, "content_changed": changed,
                  "promoted": promoted, "errors": decode_bad,
                  "promoted_psnr_mean": round(float(np.mean([p for p, _ in psnrs])), 3) if psnrs else None,
                  "promoted_psnr_min": round(float(np.min([p for p, _ in psnrs])), 3) if psnrs else None,
                  "promoted_max_abs": int(max([m for _, m in psnrs])) if psnrs else None,
                  "patched_sha256": M.sha256_file(patched_path),
                  "patched_size": patched_path.stat().st_size}
    print(atlas, json.dumps(res[atlas]), flush=True)
(BUILD / "promotion_check.json").write_text(json.dumps(res, indent=1), encoding="utf-8")
