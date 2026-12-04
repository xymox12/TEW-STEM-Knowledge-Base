#!/usr/bin/env python3
"""test_md6skin.py -- unit test for the joint-id -> slot/name/IBM mapping.

No test framework: plain asserts, exit code 1 on failure.

The bug this pins down: `md6skin` used to index the parser's `inverse_bind`
list with the 1-based slot, so a joint stored at `slot == len(inverse_bind)`
fell off the end and `ibm()` returned None.  The file always has
`8*ceil(n/8)` IBM entries (padding ones are identity), and the loader now reads
all of them.  The test checks, on the two meshes the rig needs:

  * every vertex-referenced id has a name, an IBM and `is_padding() == False`;
  * `origin` is name index 0 and is not in the id list;
  * the number of real ids is `n-1` and the number of padding ids is
    `8*ceil(n/8) - n`;
  * the last slot of the file resolves (the old off-by-one), and its IBM is
    identity;
  * the name/IBM that md6skin returns for a known id equals the parser's own
    table entry at that slot (i.e. the mapping is not shifting anything).

Usage:
    python scripts/test_md6skin.py
"""
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402

PACKAGE = "losing_grip_on_ourselves"
MESHES = {
    "body": "characters/pl/pl0000/model/pl0000_ng.md6mesh",
    "head": "characters/pl/pl0010/model/pl0010_ng.md6mesh",
}
IDENTITY = [1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0]


def is_identity(m, tol=1e-6):
    return m is not None and all(abs(a - b) < tol for a, b in zip(m, IDENTITY))


def check_mesh(label, path):
    sk = md6skin.load(path)
    names = sk.header["joint_names"]
    n = len(names)
    tier = (n + 7) // 8
    cap = 8 * tier
    print("%s: %d names, %d slots, %d IBM entries read"
          % (label, n, len(sk.slots), len(sk.ibms)))

    assert len(sk.ibms) == cap, "expected the full %d-entry IBM table" % cap
    assert len(sk.perm) == cap - 1, "expected an 8t-1 id list"
    assert names[0] == "origin", "name index 0 must be origin"

    real = sk.real_ids()
    padding = sorted(set(sk.slots) - set(real))
    assert len(real) == n - 1, "real ids %d != n-1 %d" % (len(real), n - 1)
    assert len(padding) == cap - n, "padding %d != 8t-n %d" % (len(padding), cap - n)

    used = set()
    for s in sk.subs:
        for js in s.joints:
            used.update(x for x in set(js) if x)
    assert used, "%s has no skinned vertices" % label
    for j in sorted(used):
        assert j in sk.slots, "%s: vertex id %d is not in the id list" % (label, j)
        assert not sk.is_padding(j), "%s: vertex id %d is a padding slot" % (label, j)
        assert sk.ibm(j) is not None, "%s: id %d has no IBM" % (label, j)
        assert not sk.name(j).startswith("?"), "%s: id %d has no name" % (label, j)
        slot = sk.slots[j]
        assert sk.ibm(j) == tuple(sk.header["inverse_bind"][slot]) or \
            sk.ibm(j) == sk.header["inverse_bind"][slot], \
            "%s: id %d slot %d does not match the parser table" % (label, j, slot)

    # the old off-by-one: the joint stored at slot == len(inverse_bind) has an
    # IBM in the file (identity) and must not be dropped
    last_slot = cap - 1
    last_ids = [j for j in sk.slots if sk.slots[j] == last_slot]
    assert last_ids, "%s: no id at the last slot" % label
    for j in last_ids:
        assert sk.ibm(j) is not None, "%s: last-slot id %d was dropped" % (label, j)
        assert is_identity(sk.ibm(j)), "%s: last-slot id %d is not identity" % (label, j)
    for j in padding:
        assert is_identity(sk.ibm(j)), "%s: padding id %d is not identity" % (label, j)

    # the root-most joint of the list sits at the origin (`trajectory` on the
    # body; the head prop's list starts at `spine_02`, which is not at 0)
    if "trajectory" in names:
        jid = next(j for j in sk.slots if sk.name(j) == "trajectory")
        assert max(abs(x) for x in sk.position(jid)) < 1e-6, "trajectory is not at 0"
    return {"names": n, "slots": len(sk.slots), "real_ids": len(real),
            "padding_ids": padding, "vertices_used_ids": sorted(used),
            "first_id_name": sk.name(1)}


def main():
    out = {}
    for label, rel in MESHES.items():
        out[label] = check_mesh(label, str(config.EXTRACT / PACKAGE / rel))
    print("\nall md6skin assertions passed")
    print("body: %d real ids, %d padding ids %s"
          % (out["body"]["real_ids"], len(out["body"]["padding_ids"]),
             out["body"]["padding_ids"]))
    print("head: %d real ids, %d padding ids %s"
          % (out["head"]["real_ids"], len(out["head"]["padding_ids"]),
             out["head"]["padding_ids"]))
    print("body ids used by vertices: %d, head: %d"
          % (len(out["body"]["vertices_used_ids"]),
             len(out["head"]["vertices_used_ids"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
