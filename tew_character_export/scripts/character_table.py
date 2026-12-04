#!/usr/bin/env python3
"""character_table.py -- the shipped-character table every other step reads.

Reads the cached package scan (`pkgscan.py`) once and writes
`<work>/_inventory/characters.json`.  The table replaces the hard-coded `pl`
lists and per-character package rescans:

  * 209 character folders (pl/em/np/am/zz/zb), 1,157 meshes;
  * per id: prefix/family, display name from the spawning entityDefs, mesh
    variants and LODs with their package of origin, joint count, materials with
    their storage class, shipped chapters, spawn counts per chapter, other
    packages, and the assemblies the entity records use;
  * a global material index so the texture steps resolve decls without opening
    a package.

Assembly rule (Stage 9 Part 2, Step 5): a record's `md6` strings resolve to a
base mesh plus part meshes in `<base>_NNxx` folders.  Parts replace the base
mesh's matching default piece (slot 0 = head, 1 = upper, 2 = lower; 3xxx and
6xxx folders are extras; 50xx/51xx/52xx are alternate outfit sets for slots
0/1/2).  A record that names several parts in one slot lists alternatives, not
a combination, so it produces no extra assembly; it is reported instead.

The table is content-keyed: the cache key is `pkgscan`'s package content key
plus the table version, so a re-run with unchanged packages is a cached read.

Usage:
    python scripts/character_table.py --summary
    python scripts/character_table.py --character np00xx
    python scripts/character_table.py --character np00xx --assemblies
    python scripts/character_table.py --force
"""
import argparse
import hashlib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
sys.path.insert(0, os.path.join(REPO, "scripts"))
import config  # noqa: E402
import pkgscan  # noqa: E402
import material_resolver  # noqa: E402

TABLE_VERSION = 4
OUT = "_inventory/characters.json"

FAMILIES = {
    "pl": "player", "em": "enemy", "np": "npc", "am": "animal",
    "zz": "zombie", "zb": "zombie_boss",
}

# Sebastian is the one documented multi-model export: runtime body + head prop
# (`pl0010`), and the long-coat outfit (`pl0020`) is part of his material set so
# the documented coat exports keep working.
COMPOSITIONS = {
    "pl0000": {"head_prop": "pl0010", "outfit": "pl0020"},
}

PART_FOLDER = re.compile(r"^(.+?)_(\d)(\d|[a-z])xx$")
MESH_MD6 = re.compile(
    r"characters/(\w+)/([^/]+)/model/([^/]+)\.(?:md6mesh|bmd6model)$", re.I)
ACTOR = ("idNpc", "idPartner", "idPlayer", "idActor", "idEnemy", "idCorpse",
         "idVillage", "idHuman")


# --------------------------------------------------------------------------
def norm(name):
    return (name or "").replace("\\", "/").strip("/").lower()


def part_of(folder):
    """(base folder, slot, extra) for a part folder, or None for a base model."""
    m = PART_FOLDER.match(folder.lower())
    if not m:
        return None
    first, second = m.group(2), m.group(3)
    if first in "05" and second in "012":
        slot = int(second)
    else:
        slot = None
    return m.group(1), slot, second


def part_id(mesh_name):
    m = re.search(r"_(\d{4})(?:_|$)", mesh_name.lower())
    return m.group(1) if m else mesh_name.lower()


def mesh_flags(mesh_name):
    return pkgscan._mesh_flags(mesh_name)


def md6_mesh(scan, name, depth=0):
    """Resolve an `.md6` declaration to its mesh path, following `inherit`."""
    key = norm(name)
    key = key[:-4] if key.endswith(".md6") else key
    d = scan["md6defs"].get(key + ".md6")
    if d and d.get("mesh"):
        return d["mesh"]
    if d and d.get("inherit") and depth < 8:
        return md6_mesh(scan, d["inherit"], depth + 1)
    if depth == 0 and not key.endswith((".md6mesh", ".bmd6model")):
        return "characters/%s.model/%s.md6mesh" % (key, key.rsplit("/", 1)[-1])
    return None


def mesh_tuple(scan, mesh_path):
    """(prefix, folder, mesh) if the resolved path names a shipped mesh."""
    m = MESH_MD6.search(mesh_path or "")
    if not m:
        return None
    mesh = m.group(3).lower()
    if mesh not in scan["meshes"]:
        return None
    return m.group(1).lower(), m.group(2).lower(), mesh


def ed_chain(scan, key, field, depth=0):
    """Union of a list field over the entityDef inheritance chain."""
    d = scan["entitydefs"].get(key)
    if not d or depth > 12:
        return []
    out = list(d.get(field) or [])
    parent = d.get("inherit")
    if parent and parent in scan["entitydefs"]:
        out += ed_chain(scan, parent, field, depth + 1)
    return out


# --------------------------------------------------------------------------
def _pick_default(entry):
    """The full-LOD mesh the default export uses."""
    full = [r for r in entry["_mesh_list"]
            if not r["lod"] and not r["damage"]]
    if not full:
        full = [r for r in entry["_mesh_list"] if not r["damage"]]
    if not full:
        return None

    def rank(r):
        name = r["mesh"]
        return (not name.endswith("_ng"),
                name != entry["id"],
                0 if name.endswith("_ng") else 1,
                name)
    return sorted(full, key=rank)[0]


def _build_characters(scan, resolver):
    meshes_by_id = pkgscan.character_meshes(scan)
    records = _records(scan)
    spawn = defaultdict(Counter)          # id -> {chapter: refs}
    defs = defaultdict(Counter)           # id -> {entitydef: refs}
    classes = defaultdict(Counter)        # id -> {entity class: refs}

    # --- spawn counts and display names (same counting as the Part 1 scan)
    for chapter_pkg, recs in records.items():
        chap = pkgscan.CHAPTER_NUMBER.get(chapter_pkg, chapter_pkg)
        for r in recs:
            resolved = _resolve_record(scan, r)
            if not resolved:
                continue
            seen = set()
            for prefix, folder, mesh in resolved:
                if (prefix, folder, mesh) in seen:
                    continue
                seen.add((prefix, folder, mesh))
                spawn[folder][chap] += 1
                defs[folder][r["entity_def"] or ""] += 1
                if r.get("class"):
                    classes[folder][r["class"]] += 1

    # --- entities and assemblies
    assemblies = _assemblies(scan, records)
    attachments = _attachments(scan, records)

    chars = {}
    all_materials = {}
    for cid in sorted(meshes_by_id):
        recs = sorted(meshes_by_id[cid], key=lambda r: r["mesh"])
        entry = {
            "id": cid,
            "prefix": recs[0]["prefix"],
            "family": FAMILIES.get(recs[0]["prefix"], recs[0]["prefix"]),
            "part_of": part_of(cid),
            "display_name": None,
            "entitydef": None,
            "entitydefs": [],
            "entity_class": None,
            "entity_class_count": 0,
            "entity_classes": [],
            "entity_class_reason": None,
            "spawn_classes": {},
            "chapters": [],
            "spawns": {},
            "also_in": [],
            "meshes": {},
            "_mesh_list": [],
            "variants": [],
            "lods": [],
            "default_mesh": None,
            "default_sources": [],
            "material_sources": [],
            "materials": [],
            "export_materials": [],
            "assemblies": assemblies.get(cid, [{"name": "default", "parts": [],
                                                "slots": {}, "extras": [],
                                                "entities": [], "chapters": [],
                                                "records": 0}]),
            "attachments": attachments.get(cid, []),
            "weapon_submeshes": [],
        }
        for rec in recs:
            lod, damage = mesh_flags(rec["mesh"])
            row = {
                "mesh": rec["mesh"],
                "package": rec["primary"],
                "packages": sorted(rec["packages"]),
                "joints": rec["joints"],
                "bytes": rec["bytes"],
                "sha1": rec["sha1"],
                "lod": lod,
                "damage": damage,
                "submeshes": [dict(s, material=norm(s["material"]))
                              for s in rec["submeshes"]],
            }
            entry["meshes"][rec["mesh"]] = row
            entry["_mesh_list"].append(row)
            if damage:
                continue
            if lod:
                entry["lods"].append(rec["mesh"])
            else:
                entry["variants"].append(rec["mesh"])
        entry["variants"].sort()
        entry["lods"].sort()
        entry["chapters"] = sorted(
            {pkgscan.CHAPTER_NUMBER[p] for p in scan["presence"].get(cid, [])
             if p in pkgscan.CHAPTER_NUMBER},
            key=lambda x: int(str(x).split("-")[0]))
        entry["also_in"] = sorted(
            p for p in scan["presence"].get(cid, [])
            if p not in pkgscan.CHAPTER_NUMBER)
        entry["spawns"] = dict(sorted(spawn.get(cid, {}).items(),
                                      key=lambda kv: int(str(kv[0]).split("-")[0])))
        if defs.get(cid):
            top = defs[cid].most_common()
            entry["entitydef"] = top[0][0]
            entry["display_name"] = top[0][0].rsplit("/", 1)[-1]
            entry["entitydefs"] = [k for k, _ in top if k]
        if classes.get(cid):
            top = classes[cid].most_common()
            entry["spawn_classes"] = dict(top)
            entry["entity_class"] = top[0][0]
            entry["entity_class_count"] = top[0][1]
            entry["entity_classes"] = [k for k, _ in top]
        else:
            p = entry.get("part_of")
            if p:
                entry["entity_class_reason"] = "part of %s (no entity record)" % p[0]
            elif entry["prefix"] == "pl":
                entry["entity_class_reason"] = "player/story model (no entity record)"
            else:
                entry["entity_class_reason"] = "no spawning entity record"
        # materials over all meshes of the id
        mats = set()
        for row in entry["meshes"].values():
            mats.update(s["material"] for s in row["submeshes"])
        entry["materials"] = sorted(mats)

        default = _pick_default(entry)
        if default:
            entry["default_mesh"] = default["mesh"]
            entry["default_sources"] = [
                {"id": cid, "mesh": default["mesh"], "role": "body"}]
            comp = COMPOSITIONS.get(cid, {})
            for role, other_id in comp.items():
                other = chars.get(other_id)
                if other is None:
                    # not built yet: resolve its default later in a second pass
                    continue
                if role == "outfit":
                    entry["material_sources"].append(
                        {"id": other_id, "mesh": other["default_mesh"],
                         "role": "outfit"})
                else:
                    entry["default_sources"].append(
                        {"id": other_id, "mesh": other["default_mesh"],
                         "role": role})
        chars[cid] = entry

    # second pass for compositions whose target was not built yet
    for cid, entry in chars.items():
        comp = COMPOSITIONS.get(cid, {})
        if not comp or not entry["default_mesh"]:
            continue
        entry["default_sources"] = [{"id": cid, "mesh": entry["default_mesh"],
                                     "role": "body"}]
        entry["material_sources"] = []
        for role, other_id in comp.items():
            other = chars.get(other_id)
            if not other or not other["default_mesh"]:
                continue
            src = {"id": other_id, "mesh": other["default_mesh"], "role": role}
            if role == "outfit":
                entry["material_sources"].append(src)
            else:
                entry["default_sources"].append(src)
    for entry in chars.values():
        if not entry["material_sources"]:
            entry["material_sources"] = [dict(s) for s in entry["default_sources"]]
        else:
            # the outfit belongs to the material set, not to the default glb
            have = {(s["id"], s["mesh"]) for s in entry["material_sources"]}
            for s in entry["default_sources"]:
                if (s["id"], s["mesh"]) not in have:
                    entry["material_sources"].append(dict(s))
        entry["export_materials"] = sorted({
            sub["material"]
            for src in entry["material_sources"]
            for sub in chars[src["id"]]["meshes"][src["mesh"]]["submeshes"]})
        # weapon submeshes inside the default export
        for row in entry["material_sources"]:
            for sub in chars[row["id"]]["meshes"][row["mesh"]]["submeshes"]:
                if resolver.is_attachment_material(sub["material"], entry["id"]):
                    entry["weapon_submeshes"].append({
                        "source": row["id"], "mesh": row["mesh"],
                        "submesh": sub["name"], "material": sub["material"]})

    # --- global material index
    for entry in chars.values():
        for name in entry["materials"]:
            if name not in all_materials:
                all_materials[name] = resolver.resolve(name)

    # drop private build fields
    for entry in chars.values():
        entry.pop("_mesh_list", None)

    spawned = sum(1 for e in chars.values() if e["spawns"])
    counts = {
        "ids": len(chars),
        "meshes": sum(len(e["meshes"]) for e in chars.values()),
        "spawned": spawned,
        "materials": len(all_materials),
        "assemblies": sum(len(e["assemblies"]) for e in chars.values()),
        "attachments": sum(len(e["attachments"]) for e in chars.values()),
    }
    return chars, all_materials, counts


def _resolve_record(scan, r):
    out = []
    seen = set()
    for md6 in r.get("models") or []:
        t = mesh_tuple(scan, md6_mesh(scan, md6))
        if t and t not in seen:
            seen.add(t)
            out.append(t)
    r["_folder_keys"] = tuple(sorted({t[1] for t in out}))
    return out


def _records(scan):
    """Main-game entity records that name a model or belong to an actor class."""
    out = {}
    for pkg in pkgscan.MAIN_PACKAGES:
        block = (scan.get("records") or {}).get(pkg) or {}
        rows = []
        for r in block.get("records") or []:
            cls = r.get("class") or ""
            if not r.get("models") and not cls.startswith(ACTOR):
                continue
            rows.append({"name": r["name"], "class": cls,
                         "entity_def": r.get("entity_def"),
                         "models": list(r.get("models") or []),
                         "layers": list(r.get("layers") or [])})
        out[pkg] = rows
    return out


def _assemblies(scan, records):
    """Per base id: default + every unambiguous recorded part set."""
    by_id = defaultdict(lambda: defaultdict(lambda: {
        "parts": [], "slots": {}, "extras": [], "entities": set(),
        "chapters": set(), "records": 0, "examples": [],
    }))
    ambiguous = defaultdict(list)
    foreign = defaultdict(Counter)
    defaults = defaultdict(lambda: {"entities": set(), "chapters": set(),
                                    "records": 0})

    for pkg, recs in records.items():
        chapter = pkgscan.CHAPTER_NUMBER.get(pkg, pkg)
        for r in recs:
            resolved = _resolve_record(scan, r)
            if not resolved:
                continue
            bases = [f for _, f, _ in resolved if not part_of(f)]
            parts = [(f, m) for _, f, m in resolved if part_of(f)]
            for base in sorted(set(bases)):
                mine = []
                for folder, mesh in parts:
                    pb = part_of(folder)
                    if pb and pb[0] == base:
                        mine.append((folder, mesh))
                    elif pb and pb[0] not in bases:
                        foreign[base][folder] += 1
                # damage parts are excluded, as for Sebastian
                kept, damaged = [], []
                for folder, mesh in mine:
                    lod, damage = mesh_flags(mesh)
                    (damaged if damage else kept).append((folder, mesh))
                if not kept:
                    defaults[base]["entities"].add(r["entity_def"] or "")
                    defaults[base]["chapters"].add(chapter)
                    defaults[base]["records"] += 1
                    continue
                slots, extras, amb = {}, [], False
                for folder, mesh in kept:
                    pb = part_of(folder)
                    slot = pb[1] if pb else None
                    pid = part_id(mesh)
                    if slot is None:
                        extras.append((pid, folder, mesh))
                    else:
                        slots.setdefault(slot, []).append((pid, folder, mesh))
                for slot, rows in slots.items():
                    if len(rows) > 1:
                        amb = True
                if amb:
                    ambiguous[base].append({
                        "record": r["name"], "entity_def": r["entity_def"],
                        "chapter": chapter,
                        "slots": {str(k): [x[0] for x in v]
                                  for k, v in sorted(slots.items())},
                        "extras": [x[0] for x in extras]})
                    continue
                ids = sorted([rows[0][0] for rows in slots.values()] +
                             [x[0] for x in extras])
                if not ids:
                    defaults[base]["entities"].add(r["entity_def"] or "")
                    defaults[base]["chapters"].add(chapter)
                    defaults[base]["records"] += 1
                    continue
                name = base + "__" + "_".join(ids)
                a = by_id[base][name]
                a["parts"] = sorted(set(a["parts"]) | {rows[0][2]
                                                       for rows in slots.values()} |
                                    {x[2] for x in extras})
                a["slots"] = {str(k): v[0][2] for k, v in sorted(slots.items())}
                a["extras"] = sorted(set(a["extras"]) | {x[2] for x in extras})
                a["entities"].add(r["entity_def"] or "")
                a["chapters"].add(chapter)
                a["records"] += 1
                if len(a["examples"]) < 3:
                    a["examples"].append(r["name"])

    out = {}
    for base, rows in by_id.items():
        default = {
            "name": "default",
            "parts": [], "slots": {}, "extras": [],
            "entities": sorted(defaults[base]["entities"] - {""}),
            "chapters": sorted(defaults[base]["chapters"]),
            "records": defaults[base]["records"],
            "examples": [],
        }
        out[base] = [default]
        for name in sorted(rows):
            a = rows[name]
            if not a["records"]:
                continue
            out[base].append({
                "name": name,
                "parts": a["parts"],
                "slots": a["slots"],
                "extras": a["extras"],
                "entities": sorted(a["entities"] - {""}),
                "chapters": sorted(a["chapters"]),
                "records": a["records"],
                "examples": a["examples"],
            })
        if ambiguous[base]:
            out[base][0]["ambiguous"] = ambiguous[base][:40]
            out[base][0]["ambiguous_count"] = len(ambiguous[base])
        if foreign[base]:
            out[base][0]["foreign_parts"] = dict(foreign[base])
    # ids without records still get a default row
    for cid in pkgscan.character_meshes(scan):
        out.setdefault(cid, [{"name": "default", "parts": [], "slots": {},
                              "extras": [], "entities": [], "chapters": [],
                              "records": 0, "examples": []}])
    return out


def _attachments(scan, records):
    """AttachingItemList items per character id, resolved to shipped meshes."""
    out = defaultdict(lambda: defaultdict(lambda: {
        "item": None, "item_id": None, "mesh": None, "defs": set()}))
    for key, d in scan["entitydefs"].items():
        attach = ed_chain(scan, key, "attach")
        if not attach:
            continue
        folders = set()
        for md6 in [d.get("model")] + list(d.get("lod") or []):
            t = mesh_tuple(scan, md6_mesh(scan, md6))
            if t:
                folders.add(t[1])
        if not folders:
            continue
        for item in sorted(set(attach)):
            t = mesh_tuple(scan, md6_mesh(scan, item))
            if not t:
                continue
            prefix, folder, mesh = t
            if prefix not in ("wp", "cp", "it", "tr"):
                continue
            for f in folders:
                base = part_of(f)[0] if part_of(f) else f
                row = out[base][mesh]
                row["item"] = item
                row["item_id"] = folder
                row["mesh"] = mesh
                row["defs"].add(key)
    return {k: [dict(v, defs=sorted(v["defs"])) for _, v in sorted(d.items())]
            for k, d in out.items()}


# --------------------------------------------------------------------------
def _key(scan):
    h = hashlib.sha256()
    h.update(json.dumps({"table_version": TABLE_VERSION,
                         "scan": scan["key"]["hash"]}, sort_keys=True).encode())
    return h.hexdigest()


def build(force=False, verbose=False):
    scan = pkgscan.scan(force=force, verbose=verbose)
    resolver = material_resolver.MaterialResolver(scan)
    chars, materials, counts = _build_characters(scan, resolver)
    doc = {
        "meta": {
            "generator": "character_table.py",
            "table_version": TABLE_VERSION,
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "key": _key(scan),
            "scan_key": scan["key"]["hash"],
            "main_packages": pkgscan.MAIN_PACKAGES,
            "chapter_numbers": pkgscan.CHAPTER_NUMBER,
            "counts": counts,
        },
        "characters": chars,
        "materials": materials,
    }
    out = config.WORK / OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=0), encoding="utf-8")
    if verbose:
        print("[table] wrote %s (%.1f MB): %d ids, %d meshes, %d materials"
              % (out, out.stat().st_size / 1e6, counts["ids"],
                 counts["meshes"], counts["materials"]))
    return doc


def load(force=False, verbose=False):
    out = config.WORK / OUT
    scan = pkgscan.scan(force=False, verbose=False)
    key = _key(scan)
    if not force and out.is_file():
        try:
            doc = json.loads(out.read_text(encoding="utf-8"))
            if doc.get("meta", {}).get("key") == key:
                return doc
        except (OSError, ValueError):
            pass
    return build(force=force, verbose=verbose or True)


def get(doc, cid):
    cid = cid.lower()
    try:
        return doc["characters"][cid]
    except KeyError:
        raise SystemExit("unknown character id %r (209 ids; try --summary)" % cid)


def mesh_path(rec, extract_root=None):
    """Work-folder path of a table mesh record."""
    root = extract_root or config.EXTRACT
    return (root / rec["package"] / "characters" / rec["prefix"] / rec["id"] /
            "model" / (rec["mesh"] + ".md6mesh"))


def source_meshes(doc, cid, which="default"):
    """[(id, mesh record)] for a character's default or material source set."""
    entry = get(doc, cid)
    rows = entry["default_sources" if which == "default" else "material_sources"]
    return [(r["id"], doc["characters"][r["id"]]["meshes"][r["mesh"]])
            for r in rows]


def assembly_meshes(doc, cid, assembly="default"):
    """Base source meshes plus the assembly's part meshes, damage excluded."""
    entry = get(doc, cid)
    out = list(source_meshes(doc, cid, "default"))
    if assembly in (None, "default"):
        return out
    row = next((a for a in entry["assemblies"] if a["name"] == assembly), None)
    if row is None:
        raise SystemExit("unknown assembly %r for %s (have: %s)"
                         % (assembly, cid,
                            ", ".join(a["name"] for a in entry["assemblies"][:8])))
    for mesh in row["parts"]:
        owner, rec = _find_mesh(doc, mesh)
        if rec:
            r = dict(rec)
            r["id"] = owner["id"]
            r["prefix"] = owner["prefix"]
            out.append((owner["id"], r))
    return out


def _find_mesh(doc, mesh):
    """(owning character entry, mesh row) for a mesh name anywhere in the table."""
    for entry in doc["characters"].values():
        rec = entry["meshes"].get(mesh)
        if rec:
            return entry, rec
    return None, None


def slot_of_submesh(base_id, sub):
    """Part slot the base submesh belongs to, from its material path or name."""
    m = re.search(r"/%s_(\d)(\d)xx/" % re.escape(base_id.lower()),
                  sub["material"])
    if m:
        if m.group(1) in "05" and m.group(2) in "012":
            return int(m.group(2)), "material folder"
        return None, "extra material folder"
    name = sub["name"].lower()
    toks = [t for t in re.split(r"[^a-z0-9]+", name) if t]
    for slot, words in ((0, ("head", "hair", "eye", "eyes", "teeth", "tongue",
                             "face", "matsuge", "beard", "lash", "cap")),
                        (1, ("shirt", "fuku", "body", "arm", "hand", "cloth",
                             "jacket", "coat", "vest", "glove")),
                        (2, ("pants", "boot", "leg", "under", "skirt", "shoe"))):
        if any(w in name for w in words):
            return slot, "submesh name"
    return None, "unknown"


# --------------------------------------------------------------------------
def summary(doc):
    chars = doc["characters"]
    counts = doc["meta"]["counts"]
    print("%d ids, %d meshes, %d spawned, %d materials" %
          (counts["ids"], counts["meshes"], counts["spawned"],
           counts["materials"]))
    fam = Counter(e["family"] for e in chars.values())
    print("families:", ", ".join("%s %d" % kv for kv in sorted(fam.items())))
    print("%d ids have assemblies (%d extra assembly rows)" %
          (sum(1 for e in chars.values() if len(e["assemblies"]) > 1),
           counts["assemblies"] - counts["ids"]))
    print("%-10s %-8s %4s %4s %5s %5s  %s" %
          ("id", "family", "mesh", "var", "lod", "asm", "name"))
    for cid in sorted(chars)[:20]:
        e = chars[cid]
        print("%-10s %-8s %4d %4d %5d %5d  %s" %
              (cid, e["family"], len(e["meshes"]), len(e["variants"]),
               len(e["lods"]), len(e["assemblies"]), e["display_name"] or ""))


def show(doc, cid, show_assemblies=False):
    e = get(doc, cid)
    print("%s  %s / %s  default=%s" %
          (e["id"], e["family"], e["prefix"], e["default_mesh"]))
    print("display name: %s" % (e["display_name"] or "-"))
    print("entityDefs: %s" % (", ".join(e["entitydefs"][:6]) or "-"))
    print("chapters: %s   spawns: %s" %
          (", ".join(e["chapters"]), " ".join("%s:%d" % kv
                                              for kv in e["spawns"].items())))
    print("also in: %s" % (", ".join(e["also_in"]) or "-"))
    print("meshes (%d):" % len(e["meshes"]))
    for name, m in sorted(e["meshes"].items()):
        print("  %-24s %-28s j=%-4d %6.1f KB  %s" %
              (name, m["package"], m["joints"], m["bytes"] / 1024,
               "LOD" if m["lod"] else "damage" if m["damage"] else ""))
        if name == e["default_mesh"]:
            for s in m["submeshes"]:
                mat = doc["materials"].get(s["material"], {})
                print("      %-30s %-58s %-10s %s" %
                      (s["name"], s["material"].rsplit("/", 1)[-1],
                       (mat.get("storage") or {}).get("kind", "?"),
                       mat.get("alphaMode", "")))
    print("export materials (%d):" % len(e["export_materials"]))
    for name in e["export_materials"]:
        mat = doc["materials"].get(name, {})
        st = (mat.get("storage") or {}).get("kind", "?")
        ph = mat.get("placeholder") or {}
        print("  %-60s %-16s %-7s %s" %
              (name.rsplit("/", 1)[-1], st, mat.get("alphaMode", ""),
               "placeholder: " + ph["cause"] if ph.get("is_placeholder") else ""))
    asm_mats = set()
    for row in e["assemblies"]:
        for mesh in row.get("parts") or []:
            owner, rec = _find_mesh(doc, mesh)
            if rec:
                asm_mats.update(s["material"] for s in rec["submeshes"])
    extra = sorted(asm_mats - set(e["export_materials"]))
    if extra:
        print("assembly-only materials (%d):" % len(extra))
        for name in extra:
            mat = doc["materials"].get(name, {})
            st = (mat.get("storage") or {}).get("kind", "?")
            print("  %-60s %-16s %-7s" %
                  (name.rsplit("/", 1)[-1], st, mat.get("alphaMode", "")))
    if e["attachments"]:
        print("attachments: %s" % ", ".join(a["item"] for a in e["attachments"]))
    if e["weapon_submeshes"]:
        print("weapon submeshes: %s" %
              ", ".join(w["submesh"] + " (" + w["material"].rsplit("/", 1)[-1] + ")"
                        for w in e["weapon_submeshes"]))
    if show_assemblies:
        print("assemblies (%d):" % len(e["assemblies"]))
        for a in e["assemblies"]:
            print("  %-40s parts=%s records=%d chapters=%s" %
                  (a["name"], ",".join(a["parts"]) or "-", a["records"],
                   ",".join(a["chapters"])))
        for a in e["assemblies"]:
            if a.get("ambiguous"):
                print("  ambiguous: %d records; example %s slots %s"
                      % (a.get("ambiguous_count"), a["ambiguous"][0]["record"],
                         a["ambiguous"][0]["slots"]))
                break


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--character", default=None)
    ap.add_argument("--assemblies", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--json", action="store_true", help="dump the whole document")
    a = ap.parse_args(argv)
    doc = load(force=a.force)
    if a.json:
        print(json.dumps(doc, indent=1))
        return 0
    if a.character:
        show(doc, a.character, a.assemblies)
        return 0
    summary(doc)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
