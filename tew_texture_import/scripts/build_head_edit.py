#!/usr/bin/env python3
"""Build the user-painted face for every Sebastian face record.

Plan (user, 2026-11-24):

* the 2026-11-20 painted sheet is the face, not only its hair/beard;
* ``pl0020_head_c_ng`` and ``pl0011_face_c_ng`` (long coat, ch1/ch15) get the
  user's sheet as painted (clean);
* ``pl0000_head_c_ng`` (default outfit, every other chapter) gets the user's
  sheet plus the game's grime.  The grime is ``pl0000 stock - pl0020 stock``
  (the two stock sheets differ only in the painted dirt/grazes/scrape); it is
  applied as a per-channel multiplicative ratio so it keeps the stock grime's
  look and contrast on the user's lighter skin;
* on all three, the stock teeth and tongue blocks stay stock (the user's sheet
  has a 3-row teeth layout; the stock has 4 rows).  The teeth/tongue UV islands
  are taken from the meshes that sample them, not from rectangles, so the ear
  islands are not clipped.  Everything else (skin, scar, eyebrows, moustache,
  ears, lips, eyes, neck) comes from the user's sheet;
* outside the head UV coverage the stock sheet is kept.

The script also runs the landmark alignment check (eyelid line, nostrils, lip
top) and writes the per-region change report.  Nothing here writes a game file.

Usage:
    python scripts\\build_head_edit.py
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "scripts"))
import config  # noqa: E402

config.add_reference_scripts_to_path()
import acc_sheets as A  # noqa: E402
import acc_mod as M  # noqa: E402
import raincoat as R  # noqa: E402
import bake_clothes_transfer as B  # noqa: E402

SIZE = 1920
HEAD0 = "characters/pl/pl0000/model/texture/pl0000_head_c_ng"
HEAD2 = "characters/pl/pl0020/model/texture/pl0020_head_c_ng"
HEAD11 = "characters/pl/pl0011/model/texture/pl0011_face_c_ng"
DEFAULT_SRC = config.WORK / "bimage" / "modded_src" / "sebastian_head_2026-11-20.png"
DEFAULT_OUT = config.WORK / "head_stage"

# grime ratio (stock pl0000 / stock pl0020), per channel
GRIME_EPS = 8.0
GRIME_MIN = 0.4
GRIME_MAX = 2.2
GRIME_THRESHOLD = 1

# meshes that sample each sheet, used for the coverage and mouth masks
COVERAGE_ITEMS = [
    ("pl0000", HEAD0, ["m_face"]),
    ("pl0001", HEAD0, ["m_mouth2__mo", "m_face1"]),
    ("pl0018", HEAD0, ["m_face"]),
    ("pl0020", HEAD0, ["m_mouth1"]),
    ("pl0011", HEAD11, ["m_face"]),
    ("pl0017", HEAD2, ["m_face"]),
    ("pl0020", HEAD2, ["m_mouth3"]),
]
MOUTH_ITEMS = [
    ("pl0001", HEAD0, ["m_mouth2__mo"]),   # teeth + tongue block of the pl0000 sheet
    ("pl0020", HEAD0, ["m_mouth1"]),       # tongue block
]


def rect(shape, x0, y0, x1, y1):
    h, w = shape
    m = np.zeros((h, w), bool)
    m[int(y0 * h):int(y1 * h), int(x0 * w):int(x1 * w)] = True
    return m


def decode_rect(material, atlas="common", mip=0):
    rec = A.load_vmtr()[atlas][material]
    r = (rec["x"], rec["y"], rec["w"], rec["h"])
    rgb, missing = M.decode_rect_rgb(atlas, r, mip)
    return rgb, r, missing


def _submeshes(cid, material, names):
    subs = R.submeshes_for(material, R.character_mesh(cid))
    if names is None:
        return subs
    want = {n.lower() for n in names}
    return [s for s in subs if (s.name or "").lower() in want]


def coverage(items, size=SIZE):
    out = np.zeros((size, size), bool)
    for cid, material, names in items:
        for sub in _submeshes(cid, material, names):
            tris = list(sub.triangles())
            if not tris:
                continue
            part, _ = A.rasterise_labels(tris, sub, [1] * len(tris), size, size)
            out |= part > 0
    return out


def charts(sub):
    """UV-connected charts of a submesh: list of dicts with triangle ids."""
    tris = list(sub.triangles())
    n = len(sub.verts)
    parent = list(range(n))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for a, b, c in tris:
        ra, rb, rc = find(a), find(b), find(c)
        parent[rb] = ra
        parent[find(rc)] = ra
    groups = {}
    for ti, (a, _b, _c) in enumerate(tris):
        groups.setdefault(find(a), []).append(ti)
    out = []
    for root, tids in groups.items():
        vids = set()
        for ti in tids:
            vids.update(tris[ti])
        u = np.array([[sub.verts[v][3], sub.verts[v][4]] for v in vids])
        out.append({"tris": tids,
                    "u0": float(u[:, 0].min()), "u1": float(u[:, 0].max()),
                    "v0": float(u[:, 1].min()), "v1": float(u[:, 1].max()),
                    "verts": len(vids)})
    return out


def chart_mask(sub, tids, size=SIZE):
    tris = list(sub.triangles())
    sel = [tris[t] for t in tids]
    part, _ = A.rasterise_labels(sel, sub, [1] * len(sel), size, size)
    return part > 0


def mouth_and_features(size=SIZE):
    """Mouth (teeth+tongue) mask and the ear/nose chart masks."""
    mouth = coverage(MOUTH_ITEMS, size)
    ears = []
    nose = None
    subs = _submeshes("pl0000", HEAD0, ["m_face"])
    if subs:
        for ch in charts(subs[0]):
            cu = (ch["u0"] + ch["u1"]) / 2
            cv = (ch["v0"] + ch["v1"]) / 2
            if ch["verts"] >= 200 and ch["v0"] > 0.80:
                m = chart_mask(subs[0], ch["tris"], size)
                ears.append(m)
            elif ch["verts"] >= 150 and ch["v1"] < 0.10:
                nose = chart_mask(subs[0], ch["tris"], size)
    # the pl0020 teeth charts live on the pl0020 sheet; add them to the mouth
    for sub in _submeshes("pl0020", HEAD2, ["m_mouth3"]):
        for ch in charts(sub):
            if ch["u0"] > 0.79 and ch["v0"] > 0.79:
                mouth |= chart_mask(sub, ch["tris"], size)
    return mouth, ears, nose


def grime_ratio(stock0, stock2):
    s0 = stock0.astype(np.float32)
    s2 = stock2.astype(np.float32)
    ratio = (s0 + GRIME_EPS) / (s2 + GRIME_EPS)
    return np.clip(ratio, GRIME_MIN, GRIME_MAX)


def align_check(user, stock0):
    """Landmark offsets of the user's sheet vs the stock sheet (px at 1920)."""
    out = {}
    labs = {"stock": B.srgb_to_lab(stock0.astype(np.float32)),
            "user": B.srgb_to_lab(user.astype(np.float32))}
    for tag, lab in labs.items():
        L, a = lab[..., 0], lab[..., 1]
        d = {}
        for side, u0, u1 in (("left", 0.37, 0.44), ("right", 0.56, 0.63)):
            band = L[int(0.280 * SIZE):int(0.322 * SIZE),
                     int(u0 * SIZE):int(u1 * SIZE)]
            d["eyelid_" + side] = (int(0.280 * SIZE) + int(band.mean(1).argmin())) / SIZE
        box = L[int(0.400 * SIZE):int(0.455 * SIZE),
                int(0.455 * SIZE):int(0.545 * SIZE)]
        ys, xs = np.nonzero(box < 40)
        if len(xs):
            d["nostril_u"] = (xs.mean() + 0.455 * SIZE) / SIZE
            d["nostril_v"] = (ys.mean() + 0.400 * SIZE) / SIZE
        mb = np.zeros((SIZE, SIZE), bool)
        mb[int(0.465 * SIZE):int(0.585 * SIZE),
           int(0.34 * SIZE):int(0.66 * SIZE)] = True
        lips = mb & (a > 18) & (L > 30)
        ys, xs = np.nonzero(lips)
        if len(xs):
            d["lip_top"] = ys.min() / SIZE
            d["lip_u0"] = xs.min() / SIZE
            d["lip_u1"] = xs.max() / SIZE
            d["lip_v1"] = ys.max() / SIZE
            d["lip_cu"] = xs.mean() / SIZE
            d["lip_cv"] = ys.mean() / SIZE
        out[tag] = d
    off = {}
    for key in out["user"]:
        if key in out["stock"]:
            off[key] = round((out["user"][key] - out["stock"][key]) * SIZE, 1)
    return {"stock": out["stock"], "user": out["user"], "offset_px": off}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--source", default=str(DEFAULT_SRC))
    ap.add_argument("--out", default=str(DEFAULT_OUT))
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    stock0, rect0, miss0 = decode_rect(HEAD0)
    stock2, rect2, miss2 = decode_rect(HEAD2)
    stock11, rect11, miss11 = decode_rect(HEAD11)
    full = np.asarray(Image.open(a.source).convert("RGB")
                      .resize((SIZE, SIZE), Image.LANCZOS))

    Image.fromarray(stock0).save(out / "pl0000_head_stock.png")
    Image.fromarray(stock2).save(out / "pl0020_head_stock.png")
    Image.fromarray(stock11).save(out / "pl0011_face_stock.png")
    Image.fromarray(full).save(out / "pl0000_head_source_1920.png")

    cov = coverage(COVERAGE_ITEMS)
    mouth, ears, nose = mouth_and_features()
    assert len(ears) == 2, "expected two ear charts, got %d" % len(ears)
    all_ears = ears[0] | ears[1]
    nose_mask = nose if nose is not None else np.zeros_like(mouth)
    assert not (mouth & all_ears).any(), "mouth mask touches an ear"

    # coat outfit (pl0020 and pl0011): the user's sheet, stock teeth/tongue
    coat = full.copy()
    coat[~cov] = stock2[~cov]
    coat[mouth] = stock2[mouth]
    Image.fromarray(coat).save(out / "pl0020_head_edited_1920.png")
    Image.fromarray(coat).save(out / "pl0011_face_edited_1920.png")

    # default outfit (pl0000): the user's sheet + the game's grime
    ratio = grime_ratio(stock0, stock2)
    grime_px = np.abs(stock0.astype(np.int16) - stock2.astype(np.int16)).max(2) > GRIME_THRESHOLD
    default = full.astype(np.float32) * ratio
    default = np.clip(default, 0, 255).astype(np.uint8)
    default[~grime_px] = full[~grime_px]
    default[~cov] = stock0[~cov]
    default[mouth] = stock0[mouth]
    Image.fromarray(default).save(out / "pl0000_head_edited_1920.png")

    # before/after strips
    for name, stock, edited in (("pl0000", stock0, default),
                                ("pl0020", stock2, coat)):
        side = np.concatenate([stock, edited], 1)
        Image.fromarray(side).resize((side.shape[1] // 2, side.shape[0] // 2),
                                     Image.LANCZOS).save(out / ("%s_before_after.png" % name))

    # region map
    rgb = np.zeros((SIZE, SIZE, 3), np.uint8)
    rgb[cov] = (90, 90, 90)
    rgb[mouth] = (240, 60, 60)
    for e in ears:
        rgb[e] = (150, 80, 220)
    if nose is not None:
        rgb[nose] = (60, 220, 120)
    Image.fromarray(rgb).save(out / "head_regions.png")

    # installer mask: exactly the UV coverage of the meshes that sample the
    # sheets (the sheets are stock outside it, so this only re-encodes used pages)
    Image.fromarray((cov * 255).astype(np.uint8)).save(out / "head_coverage_mask.png")

    def region_stats(edited, stock):
        d = np.abs(edited.astype(np.int16) - stock.astype(np.int16)).max(2)
        ch = d > 0
        regs = {
            "face_skin": cov & ~mouth & ~all_ears & ~nose_mask,
            "mouth_teeth_tongue": mouth,
            "ear_left": ears[0],
            "ear_right": ears[1],
            "nose_island": nose_mask,
            "outside_coverage": ~cov,
        }
        rows = {}
        for name, sel in regs.items():
            n = int(sel.sum())
            rows[name] = {
                "pixels": n,
                "changed": int((ch & sel).sum()),
                "max_abs": int(d[sel].max()) if n else 0,
                "mean_abs": round(float(d[sel].mean()), 3) if n else 0.0,
            }
        return rows

    align = align_check(full, stock0)
    grime_d = np.abs(default.astype(np.int16) - full.astype(np.int16)).max(2)
    grime_area = cov & ~mouth
    black = (lambda m: round(float((full[m].max(1) < 10).mean() * 100), 3)
             if m.any() else 0.0)
    report = {
        "source": str(Path(a.source).resolve()),
        "rects": {"pl0000": list(rect0), "pl0020": list(rect2), "pl0011": list(rect11)},
        "missing_pages": [miss0, miss2, miss11],
        "coverage_px": int(cov.sum()),
        "mouth_px": int(mouth.sum()),
        "ear_px": [int(e.sum()) for e in ears],
        "nose_px": int(nose.sum()) if nose is not None else 0,
        "grime": {"eps": GRIME_EPS, "min": GRIME_MIN, "max": GRIME_MAX,
                  "threshold": GRIME_THRESHOLD,
                  "applied_px": int((grime_px & grime_area).sum()),
                  "changed_px": int(((grime_d > 0) & grime_area).sum()),
                  "max_abs_on_user": int(grime_d[grime_area].max()),
                  "mean_abs_on_user": round(float(grime_d[grime_area].mean()), 3)},
        "alignment": align,
        "near_black_inside": {
            "ear_left_pct": black(ears[0]),
            "ear_right_pct": black(ears[1]) if len(ears) > 1 else 0.0,
            "nose_pct": black(nose) if nose is not None else 0.0,
        },
        "regions": {"pl0000_vs_stock0": region_stats(default, stock0),
                    "pl0020_vs_stock2": region_stats(coat, stock2)},
        "files": {
            "source_1920": str((out / "pl0000_head_source_1920.png").resolve()),
            "pl0000": str((out / "pl0000_head_edited_1920.png").resolve()),
            "pl0020": str((out / "pl0020_head_edited_1920.png").resolve()),
            "pl0011": str((out / "pl0011_face_edited_1920.png").resolve()),
            "coverage_mask": str((out / "head_coverage_mask.png").resolve()),
        },
    }
    (out / "head_edit.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
