#!/usr/bin/env python3
"""build_placements.py -- entity table -> placements.json + materials_raw.json

Builds the inputs for tew_gltf_export.py from either

* a decompressed save snapshot (`instanceNNNN.zwei` via parse_save_entities), or
* the entity table that ships inside the chapter package (`--pkg`, via
  pkg_entities; no save needed),

plus the chapter package:

* every static-ish entity with a visual model: LMB (`.lwo`) meshes and
  animated props (`.md6` -> decl -> `.md6mesh`, exported in bind pose);
* the mesh files are cached in --cache (LMB under their basename,
  md6mesh as `<name>.md6mesh`);
* materials_raw.json: decl text for every material used (LMB submesh names
  and md6mesh material paths), for build_materials.py;
* placement_stats.json: why records were not placed (non-render class, no
  model, unresolved visual model path, duplicate, other) plus the unresolved
  model paths.

Skipped: characters/NPCs (pl/em/np/cp/am/ch md6), pickups and spawn props
(common_game_prop, sroomitm, game_prop, item_, archive_), faveroom variants,
logic-only classes (idTarget*, idInfo, idTrigger, idEnvArea, idReferenceMap,
idLight, ...).

Usage:
    python build_placements.py --save dump\\saves\\QUICKSAVE_instance8598.bin
        [--game ..] [--map losing_grip_on_ourselves]
        [--cache dump\\saves\\lmb_cache] [--out-dir dump\\gltf_inputs]

    # save-free: entities from the chapter package itself
    python build_placements.py --pkg <game>\\base\\losing_grip_on_ourselves.tangoresource
        [--game ..] [--cache ...] [--out-dir ...]
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import export_save_area_obj as E      # noqa: E402
import lmb_parse                       # noqa: E402
import parse_save_entities as PSE      # noqa: E402
import pkg_entities                    # noqa: E402
import tango_extract                   # noqa: E402

KEEP_CLASS = ("idStaticEntity", "idInstanceEntity", "idProp", "idStatic", "idMoveable",
              "idDoor", "idGimmick", "idDamageable", "idFunc", "idTrap", "idLadder",
              "idVillage")
# Keyframed movers (tngFuncKeyframed: gondola gears, elevator parts, ceiling fans...)
# are not rendered in general; only the ones whose model / name matches
# FAN_RE are exported (the viewers spin them).  39 such records exist in chapter 6,
# 3 of them ceiling fans.
FAN_CLASS = ("tngFuncKeyframed",)
FAN_RE = re.compile(r"ceilingfan", re.I)
# Classes kept out of the normal mesh path but exported as instanced groups.
# tngVegetationEntity names its model in the entity def, not in a render class;
# the_cruelest_intentions has 10,980 of them (one sunflower model).
VEG_CLASS = ("tngVegetationEntity",)

# Models that ship only as a test/physics asset or a collision proxy.  They are
# counted as `excluded` (not `unresolved`) and listed in placement_stats with a
# reason, so the unresolved list stays actionable.
EXCLUDED_MODELS = {
    "bg/test_phys_rope.md6":
        "test asset: physics rope (its md6def points at tr/tr0021)",
    "models/zwei/characters/exp_liquid/exp_liquid_00.lwo":
        "collision-only effect (only a .dcm ships, no visual mesh)",
}
DROP_CLASS = ("idNpc", "idPartner", "idPlayer", "idTarget", "idInfo", "idTrigger",
              "idEnvArea", "idReferenceMap", "idLight", "idVolume", "TargetSpawn")
DROP_NAME = ("common_game_prop", "sroomitm", "game_prop", "item_", "archive_")
CHAR_MD6 = re.compile(r"^(pl|em|np|cp|am|ch)\d", re.I)


_SCALE_RE = re.compile(r"(?<![A-Za-z0-9_])scale\s*=\s*\{\s*x\s*=\s*([-+0-9.eE]+)\s*;\s*y\s*=\s*"
                       r"([-+0-9.eE]+)\s*;\s*z\s*=\s*([-+0-9.eE]+)")


def render_scale_from_decl(txt):
    """Render scale of an entityDef decl: the `scale` inside `renderModelInfo`.

    The old lookup searched the whole decl case-insensitively and so matched the
    tail of `inertiaScale = {..}` in the physics block (IV stands 2x, haystacks 5x).
    Returns [sx, sy, sz] or None when the renderModelInfo block has no scale.
    """
    i = txt.find("renderModelInfo")
    if i < 0:
        return None
    j = txt.find("{", i)
    if j < 0:
        return None
    depth = 0
    blk = txt[j:]
    for k in range(j, len(txt)):
        c = txt[k]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                blk = txt[j:k + 1]
                break
    m = _SCALE_RE.search(blk)
    return [float(g) for g in m.groups()] if m else None


def md6_base(model):
    b = model.replace("\\", "/").rsplit("/", 1)[-1].lower()
    return b[:b.find(".md6") + 4] if ".md6" in b else None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--save", help="decompressed instanceNNNN.zwei (save route)")
    src.add_argument("--pkg", help="chapter .tangoresource (package route, save-free)")
    ap.add_argument("--entities-json", default=None,
                    help="predecoded pkg_entities rows (with --pkg; skips the second decode)")
    ap.add_argument("--entity-stats-json", default=None,
                    help="stats sidecar written next to --entities-json")
    ap.add_argument("--game", default=E.DEFAULT_GAME)
    ap.add_argument("--map", default="")
    ap.add_argument("--cache", default=os.path.join("dump", "saves", "lmb_cache"))
    ap.add_argument("--out-dir", default=os.path.join("dump", "gltf_inputs"))
    a = ap.parse_args(argv)

    if a.pkg:
        pkg_path = a.pkg
        if bool(a.entities_json) != bool(a.entity_stats_json):
            ap.error("--entities-json and --entity-stats-json go together")
        if a.entities_json:
            with open(a.entities_json, encoding="utf-8") as fh:
                rows = json.load(fh)
            with open(a.entity_stats_json, encoding="utf-8") as fh:
                ent_stats = json.load(fh)
            print("entity source: predecoded %s (%d records)"
                  % (os.path.basename(a.entities_json), len(rows)))
        else:
            rows, ent_stats = pkg_entities.decode_package(pkg_path)
            print("entity source: package %s (entry %s, %d records, %d undecoded)"
                  % (os.path.basename(pkg_path), ent_stats["entry_index"],
                     ent_stats["records"], len(ent_stats["undecoded"])))
        map_name = a.map or os.path.splitext(os.path.basename(pkg_path))[0]
    else:
        pkg_path = os.path.join(a.game, "base", (a.map or "losing_grip_on_ourselves") +
                                ".tangoresource")
        payload, _ = PSE.decompress_save(open(a.save, "rb").read())
        rows = PSE.build_rows(payload)
        ent_stats = None
        print("entity source: save %s (%d records)" % (os.path.basename(a.save), len(rows)))
        map_name = a.map or "losing_grip_on_ourselves"
    pkg = tango_extract.Package(pkg_path)
    lwo_idx = E.pkg_lwo_index(pkg)
    by_name = {}
    for i, (nm, _o, _c, _u) in enumerate(pkg.entries):
        by_name.setdefault(pkg.name_of(nm).replace("\\", "/").lower(), []).append(i)
    by_base = {}
    for n, ii in by_name.items():
        by_base.setdefault(n.rsplit("/", 1)[-1], []).extend(ii)
    os.makedirs(a.cache, exist_ok=True)
    os.makedirs(a.out_dir, exist_ok=True)

    md6_cache = {}
    md6_idx = E.pkg_md6_index(pkg)

    scale_cache = {}

    def entitydef_scale(entity_def):
        """Per-axis render scale from generated/decls/entitydef/<def>.decl."""
        if not entity_def:
            return [1.0, 1.0, 1.0]
        if entity_def in scale_cache:
            return scale_cache[entity_def]
        out = [1.0, 1.0, 1.0]
        key = ("generated/decls/entitydef/" + entity_def.replace("\\", "/").lower()
               + ".decl")
        for i in by_name.get(key, []):
            txt = pkg.payload(i).decode("latin-1", "replace")
            sc = render_scale_from_decl(txt)
            if sc:
                out = sc
                break
        scale_cache[entity_def] = out
        return out

    def resolve_md6(model):
        low = model.replace("\\", "/").lower()
        if low in md6_cache:
            return md6_cache[low]
        res = E.extract_md6(pkg, md6_idx, model, a.cache)
        if res is None:
            # legacy fallback: a .md6 entry that is a decl naming the mesh
            b = md6_base(model)
            for i in by_base.get(b or "", []):
                d = pkg.payload(i)
                if d[:1] != b"{":
                    continue
                m = re.search(rb'mesh\s+"([^"]+)"', d)
                if not m:
                    continue
                mp = m.group(1).decode("latin-1").replace("\\", "/").lower()
                for j in by_name.get(mp, []) + by_name.get(mp + ".md6mesh", []):
                    md = pkg.payload(j)
                    if md[:4] == b"\x1a6MM":
                        fn = mp.rsplit("/", 1)[-1].split(".")[0] + ".md6mesh"
                        path = os.path.join(a.cache, fn)
                        if not os.path.isfile(path):
                            open(path, "wb").write(md)
                        res = path
                        break
                if res:
                    break
        md6_cache[low] = res
        return res

    reasons = collections.Counter()
    skipped_classes = collections.Counter()
    skipped_names = collections.Counter()
    no_model_classes = collections.Counter()
    unresolved = collections.Counter()
    unresolved_examples = []
    veg = {"records": 0, "placed": 0, "unresolved": 0,
           "models": collections.Counter(), "entity_defs": collections.Counter(),
           "scales": collections.Counter()}
    scaled = {"records": 0, "placed": 0, "by_scale": collections.Counter()}
    excluded = collections.Counter()
    excluded_reason = {}
    out, stats, seen = [], {"lwo": 0, "md6": 0}, set()

    def bake_scale(axis, scale):
        """Apply the entitydef scale in model space (world = R @ S @ v)."""
        if all(abs(v - 1.0) < 1e-9 for v in scale):
            return axis
        return [float(a) * scale[i // 3] for i, a in enumerate(axis)]

    def count_scale(scale, placed):
        if all(abs(v - 1.0) < 1e-9 for v in scale):
            return
        scaled["records"] += 1
        scaled["by_scale"][tuple(scale)] += 1
        if placed:
            scaled["placed"] += 1

    for r in rows:
        cls = r["class"]
        rec_scale = entitydef_scale(r.get("entity_def"))
        if cls in VEG_CLASS:
            # Vegetation: model comes from the entity def (r["models"]), the
            # instance transform is inline in the record, and the render scale
            # comes from the def's renderModelInfo.scale.
            veg["records"] += 1
            models = [m for m in r["models"] if m]
            path = model = None
            for m in models:
                if md6_base(m):
                    path = resolve_md6(m)
                    if path:
                        model = m
                        break
            if not path:
                veg["unresolved"] += 1
                if models:
                    reasons["unresolved_model"] += 1
                    for m in models:
                        unresolved[m.replace("\\", "/")] += 1
                else:
                    reasons["no_model"] += 1
                    no_model_classes[cls] += 1
                continue
            scale = rec_scale
            dkey = (os.path.basename(path).lower(),
                    tuple(round(v, 1) for v in r["origin_render"]),
                    tuple(round(v, 3) for v in r["axis"]))
            if dkey in seen:
                reasons["duplicate"] += 1
                continue
            seen.add(dkey)
            veg["placed"] += 1
            veg["models"][model] += 1
            veg["entity_defs"][r.get("entity_def") or "?"] += 1
            veg["scales"][tuple(scale)] += 1
            count_scale(scale, True)
            stats["md6"] += 1
            out.append({"name": r["name"], "class": cls, "layers": r["layers"],
                        "model": model, "lmb": os.path.basename(path),
                        "origin_render": r["origin_render"],
                        "axis": bake_scale(r["axis"], scale),
                        "instanced": True, "group": "vegetation",
                        "scale": scale, "entity_def": r.get("entity_def")})
            continue
        is_fan = (cls.startswith(FAN_CLASS)
                  and (FAN_RE.search(r["name"]) or any(m and FAN_RE.search(m)
                                                       for m in r["models"])))
        if is_fan:
            pass
        elif not cls.startswith(KEEP_CLASS) or cls.startswith(DROP_CLASS):
            reasons["non_render_class"] += 1
            skipped_classes[cls] += 1
            continue
        low = r["name"].lower()
        if low.startswith(DROP_NAME) or "faveroom" in low:
            reasons["other"] += 1
            skipped_names[low.split("_")[0] if low else "(empty)"] += 1
            continue
        if any("faveroom" in l.lower() for l in r["layers"]):
            reasons["other"] += 1
            skipped_names["faveroom layer"] += 1
            continue
        skip_key = next((m.replace("\\", "/").lower() for m in r["models"]
                         if m and m.replace("\\", "/").lower() in EXCLUDED_MODELS), None)
        if skip_key:
            reasons["excluded"] += 1
            excluded[skip_key] += 1
            excluded_reason[skip_key] = EXCLUDED_MODELS[skip_key]
            continue
        path = None
        model = None
        lwo_candidates = sorted(
            (m for m in r["models"] if ".lwo" in m.lower() and E.is_visual_model(m)),
            key=E.model_rank)
        for m in lwo_candidates:
            path = E.extract_lmb(pkg, lwo_idx, m, a.cache)
            if path:
                model = m
                break
        if not path:
            for m in r["models"]:
                b = md6_base(m)
                if b and not CHAR_MD6.match(b) and not b.endswith(("_l1.md6", "_l2.md6", "_l3.md6")):
                    path = resolve_md6(m)
                    if path:
                        model = m
                        break
        if not path:
            models = [m for m in r["models"] if m]
            def is_visual(m):
                low = m.lower()
                if ".lwo" in low:
                    return E.is_visual_model(m)
                return any(ext in low for ext in (".md6", ".bmd6model", ".md6mesh"))
            visual = [m for m in models if is_visual(m)]
            if not models:
                reasons["no_model"] += 1
                no_model_classes[cls] += 1
            elif not visual:
                reasons["other"] += 1
                skipped_names["non-visual model only"] += 1
            else:
                key = visual[0].replace("\\", "/").lower()
                reason = EXCLUDED_MODELS.get(key)
                if reason is None and all(CHAR_MD6.match(md6_base(m) or "")
                                          for m in visual):
                    reason = ("character model: map export excludes character md6 "
                              "(see tew_character_export)")
                if reason:
                    reasons["excluded"] += 1
                    excluded[key] += 1
                    excluded_reason[key] = reason
                else:
                    reasons["unresolved_model"] += 1
                    for m in visual:
                        unresolved[m.replace("\\", "/")] += 1
                    if len(unresolved_examples) < 40:
                        unresolved_examples.append({"name": r["name"], "class": cls,
                                                    "models": visual[:6]})
            continue
        dkey = (os.path.basename(path).lower(), tuple(round(v, 1) for v in r["origin_render"]),
                tuple(round(v, 3) for v in r["axis"]))
        if dkey in seen:                     # exact duplicate (same mesh, position, rotation)
            reasons["duplicate"] += 1
            continue
        seen.add(dkey)
        stats["md6" if path.endswith(".md6mesh") else "lwo"] += 1
        count_scale(rec_scale, True)
        is_lmb = not path.endswith(".md6mesh")
        out.append({"name": r["name"], "class": cls, "layers": r["layers"], "model": model,
                    "lmb": os.path.basename(path), "origin_render": r["origin_render"],
                    "axis": bake_scale(r["axis"], rec_scale),
                    "lmb_resource": E.lmb_resource(pkg, lwo_idx, model) if is_lmb else None})

    mats = set()
    for f in sorted({o["lmb"] for o in out}):
        p = os.path.join(a.cache, f)
        try:
            if f.endswith(".md6mesh"):
                import md6mesh_parse
                mats.update(s.material for s in md6mesh_parse.parse(p)[1])
            else:
                mats.update(s.name for s in lmb_parse.parse(p)[1])
        except Exception as exc:
            print("bad mesh", f, exc)
    raw = {}
    for m in sorted(mats):
        txt = None
        want = m.lower()
        keys = [want]
        if not want.startswith("generated/decls/material/"):
            keys.append("generated/decls/material/" + want + ".decl")
        for key in keys:
            for i in by_name.get(key, []):
                d = pkg.payload(i)
                if d[:1] == b"{":
                    txt = d.decode("latin-1")
                    break
            if txt:
                break
        raw[m] = txt
    def write_json_if_changed(path, data, indent):
        text = json.dumps(data, indent=indent)
        try:
            if os.path.isfile(path):
                with open(path, encoding="utf-8") as fh:
                    if fh.read() == text:     # text mode normalises CRLF/LF
                        return False
        except (OSError, UnicodeDecodeError):
            pass
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return True

    write_json_if_changed(os.path.join(a.out_dir, "placements.json"),
                          {"source": ("package:" + os.path.basename(pkg_path)) if a.pkg
                           else ("save:" + os.path.basename(a.save)),
                           "map": map_name,
                           **({"pkg": os.path.basename(pkg_path)} if a.pkg else {"save": os.path.basename(a.save)}),
                           **({"entities": {k: ent_stats[k] for k in ("entry_index", "header_count", "records",
                                                                      "undecoded", "no_entity_def", "no_model",
                                                                      "no_layer")}} if ent_stats else {}),
                           "scale_render_to_local": 128, "axis_mode": "rows",
                           "placements": out}, 0)
    write_json_if_changed(os.path.join(a.out_dir, "materials_raw.json"), raw, 1)
    order = ("non_render_class", "no_model", "unresolved_model", "excluded",
             "duplicate", "other")
    reason_counts = {k: reasons.get(k, 0) for k in order}
    reason_counts["placed"] = len(out)
    placement_stats = {
        "records": len(rows),
        "placed": len(out),
        "by_reason": reason_counts,
        "lwo": stats["lwo"],
        "md6": stats["md6"],
        "ceiling_fans_placed": sum(1 for o in out if o["class"].startswith(FAN_CLASS)),
        "duplicate": reasons.get("duplicate", 0),
        "unresolved_model_records": reasons.get("unresolved_model", 0),
        "unresolved_model_paths": [
            {"model": m, "count": n} for m, n in unresolved.most_common()],
        "unresolved_examples": unresolved_examples,
        "excluded_models": [
            {"model": m, "count": n, "reason": excluded_reason.get(m, "")}
            for m, n in excluded.most_common()],
        "non_render_classes": dict(skipped_classes.most_common(25)),
        "no_model_classes": dict(no_model_classes.most_common(25)),
        "other_names": dict(skipped_names.most_common(25)),
        "vegetation": {
            "records": veg["records"],
            "placed": veg["placed"],
            "unresolved": veg["unresolved"],
            "models": dict(veg["models"].most_common(10)),
            "entity_defs": dict(veg["entity_defs"].most_common(10)),
            "scales": {",".join("%g" % v for v in k): n
                       for k, n in veg["scales"].most_common(10)},
            "instancing": "EXT_mesh_gpu_instancing",
        },
        "entitydef_scale": {
            "records_nonunit": scaled["records"],
            "placed_nonunit": scaled["placed"],
            "by_scale": {",".join("%g" % v for v in k): n
                         for k, n in scaled["by_scale"].most_common(10)},
        },
    }
    write_json_if_changed(os.path.join(a.out_dir, "placement_stats.json"),
                          placement_stats, 1)
    print("placements %d of %d records (lwo %d, md6 %d; non-render class %d, no model %d, "
          "unresolved model %d, excluded %d, duplicate %d, other %d); unresolved paths %d; "
          "unique meshes %d, materials %d (no decl %d)"
          % (len(out), len(rows), stats["lwo"], stats["md6"],
             reason_counts["non_render_class"], reason_counts["no_model"],
             reason_counts["unresolved_model"], reason_counts["excluded"],
             reason_counts["duplicate"], reason_counts["other"], len(unresolved),
             len({o['lmb'] for o in out}), len(mats),
             sum(1 for v in raw.values() if v is None)))
    print("ceiling fans (tngFuncKeyframed, model/name ~ ceilingfan): %d placed"
          % placement_stats["ceiling_fans_placed"])
    if veg["records"]:
        print("vegetation: %d records -> %d instances of %s (def %s, scale %s), unresolved %d"
              % (veg["records"], veg["placed"],
                 ", ".join(veg["models"].keys()) or "-",
                 ", ".join(veg["entity_defs"].keys()) or "-",
                 ", ".join("%g" % v for v in (next(iter(veg["scales"])) if veg["scales"] else (1.0,))),
                 veg["unresolved"]))
    if scaled["records"]:
        print("entitydef scale: %d records (placed %d) with scale != 1: %s"
              % (scaled["records"], scaled["placed"],
                 ", ".join("%s x%d" % (",".join("%g" % v for v in k), n)
                           for k, n in scaled["by_scale"].most_common(5))))


if __name__ == "__main__":
    main()
