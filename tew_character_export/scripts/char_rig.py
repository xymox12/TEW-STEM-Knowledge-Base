#!/usr/bin/env python3
"""char_rig.py -- generic skeleton and attachment helpers for character exports.

Stage 9 replaces Sebastian's single `rig/hierarchy_stored.json` with the parent
array every `.md6mesh` stores:

    n      = raw[0x30]                                  joint count
    offset = 0x5D + 40 * (8 * ceil(n / 8))              locator of the array
    parent = big-endian int16[n]                        -1 = root, else slot < n

The array is indexed like the joint-name table, so slot 0 (`origin`) is the
single root and every other slot names its parent.  The map-side
`build_stored_hierarchy.py` proved the same locator on the Sebastian body and
head meshes; this module generalises it to any mesh and merges several meshes by
joint name (shared names become one node; the base/body mesh's parent wins on a
conflict, the same rule as Sebastian's `spine_02`).

It also implements the two attachment kinds from Step 5:

  * a submesh inside a mesh whose material belongs to a weapon/prop folder
    (`characters/wp|cp|it|tr/...`) -- dropped unless attachments are on;
  * an `AttachingItemList` item from the entityDef -- merged as another source
    mesh.

With attachments on, the item is rigidly moved to a target joint's bind frame
and skinned 100% to that joint, so it sits in the hand/at the hip instead of at
the origin.

Usage (self-test):
    python scripts/char_rig.py tmp/extract/<pkg>/characters/np/np00xx/model/np00xx_ng.md6mesh
"""
import os
import re
import struct
import sys
from collections import defaultdict

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
config_dir = os.path.join(REPO, "scripts")
if config_dir not in sys.path:
    sys.path.insert(0, config_dir)

import config  # noqa: E402
config.add_map_scripts_to_path()
import md6mesh_parse  # noqa: E402
import md6skin  # noqa: E402

LOCATOR_PREFIX = 0x5D
LOCATOR_STRIDE = 40


def stored_parents(path):
    """{joint name: parent name or None} from the shipped parent array."""
    d = open(path, "rb").read()
    header, _subs = md6mesh_parse.parse(path)
    names = list(header["joint_names"])
    n = d[0x30]
    if n != len(names):
        raise ValueError("%s: joint count %d != name table %d"
                         % (os.path.basename(path), n, len(names)))
    t = (n + 7) // 8
    off = LOCATOR_PREFIX + LOCATOR_STRIDE * (8 * t)
    par = struct.unpack_from(">%dh" % n, d, off)
    if par[0] != -1 or any(p < 0 or p >= i for i, p in enumerate(par[1:], 1)):
        raise ValueError("%s: invalid parent array at 0x%x" % (path, off))
    if sum(1 for p in par if p == -1) != 1:
        raise ValueError("%s: more than one root" % path)
    return {name: (None if par[i] < 0 else names[par[i]])
            for i, name in enumerate(names)}, off


def merge_parents(trees, master=0, labels=None):
    """Merge several {name: parent} maps by joint name.

    Returns (parents, conflicts).  Shared names keep the master tree's parent;
    a differing parent is recorded as `{joint, master, other, tree}`.
    """
    labels = labels or [str(i) for i in range(len(trees))]
    parents = dict(trees[master])
    conflicts = []
    for ti, tree in enumerate(trees):
        if ti == master:
            continue
        for name, parent in tree.items():
            if name not in parents:
                parents[name] = parent
            elif parents[name] != parent:
                conflicts.append({"joint": name, "master": parents[name],
                                  "other": parent, "tree": labels[ti]})
    validate_tree(parents)
    return parents, conflicts


def validate_tree(parents):
    roots = [n for n, p in parents.items() if p is None]
    if len(roots) != 1:
        raise ValueError("merged hierarchy has %d roots (%s)" %
                         (len(roots), ", ".join(roots[:5])))
    seen = set()
    stack = list(roots)
    while stack:
        n = stack.pop()
        if n in seen:
            raise ValueError("cycle or repeated node at %s" % n)
        seen.add(n)
        stack.extend(k for k, p in parents.items() if p == n)
    if seen != set(parents):
        raise ValueError("merged hierarchy is disconnected: %d of %d"
                         % (len(seen), len(parents)))


def tree_order(parents, slot_hint=None):
    """Parents-first node order; stable by the slot hint where one exists."""
    children = defaultdict(list)
    root = None
    for name, parent in parents.items():
        if parent is None:
            root = name
        else:
            children[parent].append(name)
    hint = slot_hint or {}

    def key(n):
        return (hint.get(n, 10 ** 6), n)
    order, stack = [], [root]
    while stack:
        n = stack.pop()
        order.append(n)
        stack.extend(sorted(children[n], key=key, reverse=True))
    return order


def bind_globals(path):
    """{joint name: 4x4 bind global} = inverse(IBM), game space, render units."""
    skin = md6skin.load(path)
    out = {}
    for jid in skin.real_ids():
        m = skin.ibm(jid)
        if m is None:
            continue
        T = np.eye(4)
        T[:3, :4] = np.asarray(m, dtype=np.float64).reshape(3, 4)
        out[skin.name(jid)] = np.linalg.inv(T)
    return out, skin


def weighted_joints(skin, subs):
    """{joint name: weight} over the given submeshes (cheap 2/4-bone decode)."""
    counts = {}
    for sub in subs:
        for js, raw in zip(sub.joints, sub.skin_raw):
            for jid, val in _weights(js, raw):
                if jid:
                    name = skin.name(jid)
                    counts[name] = counts.get(name, 0.0) + val
    return counts


def dominant_joint(skin, sub):
    """The joint carrying most vertices of a submesh (not the grip: see below)."""
    counts = weighted_joints(skin, [sub])
    if not counts:
        return None
    return max(counts, key=counts.get)


def attachment_root(parents, weighted):
    """The topmost weighted joint: the root of the item's own chain.

    This is the grip end.  The dominant joint is usually the heavy end of a
    hinged prop (the Keeper's sack is 894 weight on `wp8401_04`, the last link),
    which put the striking end in the hand.  The root of the weighted subtree is
    where the prop hangs from: `wp8401_00` for the sack, `string1` for the key
    ring, `notebook` for Joseph's notebook, `pelvis` for Kidman's holstered
    pistol.
    """
    roots = [n for n in weighted if parents.get(n) not in weighted]
    if not roots:
        return None
    return max(roots, key=lambda n: weighted[n])


def material_stem(name):
    """`characters/wp/wp8401/model/...` -> `wp8401` (the item's own id)."""
    m = re.match(r"characters/(?:wp|cp|it|tr)/([^/]+)/", (name or "").lower())
    return m.group(1) if m else None


def _weights(js, b):
    """Cheap 2/4-bone split used only for the dominant-joint hint."""
    d = len(set(j for j in js if j))
    if d <= 1:
        return [(j, 1.0) for j in js[:1] if j]
    h = (b >> 4) / 16.0
    if d == 2:
        return [(js[0], 1.0 - h), (js[1], h)]
    l = (b & 15) / 16.0
    return [(js[0], (1 - l) * (1 - h)), (js[1], (1 - l) * h),
            (js[2], l * (1 - h)), (js[3], l * h)]


def rigid_transform(bind_source, bind_target):
    """T that moves a source-frame point into the target joint's bind frame."""
    return bind_target @ np.linalg.inv(bind_source)


def pick_attach_joint(base_bind, preferred=("attach_00", "r_hand", "attach_01",
                                            "l_hand", "origin")):
    """The hand socket.  `attach_00` sits under `r_hand`, `attach_01` under
    `l_hand` in every shipped character skeleton (stored parent arrays), so the
    old preference for attach_01 put props in the left hand."""
    for name in preferred:
        if name in base_bind:
            return name
    return next(iter(base_bind))


def plan_weapons(path, resolver, base_id, base_bind):
    """{submesh name: {target, root, T, rule, evidence}} for weapon submeshes.

    A submesh whose vertices are weighted to a dedicated chain named after the
    item (`wp8401_00`..`wp8401_04`) is authored at the origin and must be moved;
    its grip is the chain root, not the dominant (heavy) joint.  Submeshes that
    the base skeleton already authors on the body (`pl5100`'s holstered wp0800,
    weighted to `pelvis`) are left in place.
    """
    skin = md6skin.load(path)
    parents, _off = stored_parents(path)
    out = {}
    groups = {}
    for sub in skin.subs:
        if not resolver.is_attachment_material(sub.material, base_id):
            continue
        counts = weighted_joints(skin, [sub])
        root = attachment_root(parents, counts)
        if not root or root not in base_bind:
            continue
        stem = material_stem(sub.material)
        if not stem or not root.lower().startswith(stem):
            # authored on a body joint (holster/hip/back): keep its bind pose
            out[sub.name.lower()] = {
                "target": None, "root": root,
                "rule": "body-weighted weapon (left in its authored place)",
                "evidence": "weights are body joints (%s)" % ", ".join(
                    sorted(counts, key=lambda n: -counts[n])[:3]),
            }
            continue
        target = pick_attach_joint(base_bind)
        key = root
        if key not in groups:
            groups[key] = {
                "target": target,
                "root": root,
                "T": rigid_transform(base_bind[root], base_bind[target]),
                "rule": "grip = item chain root (not the dominant joint)",
                "evidence": ("%s is the root of the %s chain; its bind is the model "
                             "origin and the mesh is thin there"
                             % (root, stem)),
                "submeshes": [],
            }
        groups[key]["submeshes"].append(sub.name.lower())
    for group in groups.values():
        for name in group["submeshes"]:
            out[name] = {k: v for k, v in group.items() if k != "submeshes"}
    return out


def plan_external(path, base_bind):
    """{target, root, T, rule, evidence} for an AttachingItemList mesh.

    The grip is the item's own chain root (topmost weighted joint), not the
    dominant joint.  If the root names a joint the base skeleton also has
    (`cp0376` -> `pelvis`, a holstered pistol) it stays there; otherwise it goes
    to the right-hand `attach_00` socket.
    """
    bind, skin = bind_globals(path)
    if not bind:
        return None
    parents, _off = stored_parents(path)
    counts = weighted_joints(skin, skin.subs)
    root = attachment_root(parents, counts)
    source = root if root in bind else ("origin" if "origin" in bind
                                        else next(iter(bind)))
    if source in base_bind:
        target = source
        rule = "same-named joint exists in the base (holster/body socket)"
    else:
        target = pick_attach_joint(base_bind)
        rule = "grip = item chain root; right-hand attach_00"
    return {"target": target, "root": source,
            "T": rigid_transform(bind[source], base_bind[target]),
            "rule": rule,
            "evidence": ("topmost weighted joint is %s (dominant is %s)"
                         % (root, max(counts, key=counts.get) if counts else None))}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mesh", nargs="+")
    a = ap.parse_args(argv)
    trees, labels = [], []
    for path in a.mesh:
        parents, off = stored_parents(path)
        trees.append(parents)
        labels.append(os.path.basename(path))
        print("%-30s %3d joints, parent array at 0x%x, root %s"
              % (os.path.basename(path), len(parents), off,
                 next(n for n, p in parents.items() if p is None)))
    if len(trees) > 1:
        merged, conflicts = merge_parents(trees, labels=labels)
        print("merged: %d joints, %d conflicts" % (len(merged), len(conflicts)))
        for c in conflicts[:10]:
            print("  %s: master %s, %s %s" % (c["joint"], c["master"],
                                              c["tree"], c["other"]))
        print("order: %d nodes, root %s" %
              (len(tree_order(merged)),
               next(n for n, p in merged.items() if p is None)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
