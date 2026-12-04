#!/usr/bin/env python3
"""rig_hierarchy.py -- build the joint hierarchy for the rigged Sebastian export.

The `.md6mesh` files carry joint names, inverse-bind matrices and the `8t-1` slot
list, but **no parent array**.  Nothing shipped in the packages states the tree
either (see `docs/rigging_report.md` §2 and §7).  This script therefore builds
the tree from the strongest evidence available and records, per link, which
evidence it rests on, so nothing is passed off as proven when it is not.

Evidence used, in order of strength:

  order      the `8t-1` slot list is a depth-first pre-order: every joint is
             followed by its own subtree, and helper/support bones are appended
             at the end of their parent's subtree.  A parent therefore always
             has a smaller slot number than its children; the list also puts
             the obvious chains (`spine_00..02`, `r_thigh..toe`) next to each
             other.  This is checked for every link (`preorder_ok`).
  naming     the name grammar: `x_00..03` finger segments, `_01.._02` collar
             segments, `bn_*` helpers on their base joint, `*_normalmap`
             helpers on `head`, `l_`/`r_` mirroring.
  weights    which joints share blended vertices with which.  Used to support
             or falsify a link (a parent that shares no vertex with its child
             would tear) and to pick a parent where naming is silent.
  geometry   the nearest bind position, used only where neither naming nor
             blended vertices apply (the eyes are a separate submesh, the belt
             master and the back attachment point carry no blend with pelvis /
             spine_02).  Weakest tag in the file.

Nothing here is marked `proven`: an animation frame that reproduces the stored
local transforms would be the proof, and the `.bma` payload is still undecoded
(see `rig/hierarchy.json` -> `notes`).  Every link is therefore `inferred`
except the roots, which are structural.

Outputs:
    rig/hierarchy.json          joint -> parent + per-link evidence
    rig/renders/skeleton_front.png
    rig/renders/skeleton_side.png
    rig/renders/skeleton_sheet.png

Usage:
    python scripts/rig_hierarchy.py
    python scripts/rig_hierarchy.py --no-render
"""
import argparse
import json
import math
import os
import sys
from collections import Counter, defaultdict

import numpy as np
from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
import config  # noqa: E402

config.add_map_scripts_to_path()
import md6skin  # noqa: E402
import md6mesh_parse  # noqa: E402

PACKAGE = "losing_grip_on_ourselves"
BODY_MESH = "characters/pl/pl0000/model/pl0000_ng.md6mesh"
HEAD_MESH = "characters/pl/pl0010/model/pl0010_ng.md6mesh"

# submeshes kept by the runtime assembly (the 13 body-only + the head prop)
HEADLESS = ("m_ring__rm,m_vest_metal__nvm,m_holster__lt,m_botton__nv,m_hand_l,"
            "m_metal5,m_vest__nv,m_boots2__bt,m_metal__mt,m_r_shrit_arm__na,"
            "m_pants_leg__np,m_r_sholder,m_shirt__nn").split(",")

# ---------------------------------------------------------------------------
# The tree.  name -> (parent, evidence tag)
#   order    pre-order position alone decides it
#   naming   the name grammar decides it
#   weights  blended-vertex adjacency decides it
#   anchor   a head-prop joint attached to a body joint (head / jaw)
#   root     structural root
# ---------------------------------------------------------------------------
BODY = {
    "origin": (None, "root"),
    "trajectory": ("origin", "order"),
    "attach_em00": ("origin", "order"),
    "attach_em01": ("origin", "order"),
    "attach_em02": ("origin", "order"),
    "pelvis": ("origin", "order"),

    "r_thigh": ("pelvis", "naming"),
    "r_shin": ("r_thigh", "naming"),
    "r_foot": ("r_shin", "naming"),
    "r_toe": ("r_foot", "naming"),
    "r_sup_knee": ("r_shin", "order"),
    "l_thigh": ("pelvis", "naming"),
    "l_shin": ("l_thigh", "naming"),
    "l_foot": ("l_shin", "naming"),
    "l_toe": ("l_foot", "naming"),
    "l_sup_knee": ("l_shin", "order"),

    "belt_01": ("pelvis", "order"),
    "spine_00": ("pelvis", "naming"),
    "spine_01": ("spine_00", "naming"),
    "spine_02": ("spine_01", "naming"),
    "neck_00": ("spine_02", "naming"),
    "neck_01": ("neck_00", "naming"),
    "head": ("neck_01", "naming"),
    "jaw": ("head", "naming"),

    # mouth / tongue (lower half of the face)
    "r_ripbtm": ("jaw", "weights"),
    "l_ripbtm": ("jaw", "weights"),
    "ripdtm": ("jaw", "weights"),
    "tan_00": ("jaw", "naming"),
    "tan_01": ("tan_00", "order"),
    # eyes / lids / brows / cheeks / nose (upper half)
    "r_eye": ("head", "geometry"),
    "l_eye": ("head", "geometry"),
    "r_eyelid": ("head", "weights"),
    "l_eyelid": ("head", "weights"),
    "r_ripcorner": ("head", "order"),
    "l_ripcorner": ("head", "order"),
    "r_riptop": ("head", "order"),
    "l_riptop": ("head", "order"),
    "riptop": ("head", "order"),
    "r_nose": ("head", "weights"),
    "l_nose": ("head", "weights"),
    "r_eyebrow_00": ("head", "weights"),
    "l_eyebrow_00": ("head", "weights"),
    "r_eyebrow_01": ("r_eyebrow_00", "naming"),
    "l_eyebrow_01": ("l_eyebrow_00", "naming"),
    "r_cheek_up": ("head", "weights"),
    "l_cheek_up": ("head", "weights"),
    "r_cheek_down": ("jaw", "weights"),
    "l_cheek_down": ("jaw", "weights"),
    "r_eyelid_down": ("head", "weights"),
    "l_eyelid_down": ("head", "weights"),
    "cloth_04": ("head", "order"),
    "cloth_05": ("cloth_04", "order"),
    "cloth_06": ("cloth_05", "order"),

    # right arm
    "r_shoulder": ("spine_02", "weights"),
    "r_upperarm": ("r_shoulder", "naming"),
    "r_forearm": ("r_upperarm", "naming"),
    "r_sup_forearm_01": ("r_forearm", "order"),
    "r_hand": ("r_forearm", "naming"),
    "r_thumb_00": ("r_hand", "naming"),
    "r_thumb_01": ("r_thumb_00", "naming"),
    "r_thumb_02": ("r_thumb_01", "naming"),
    "r_index_00": ("r_hand", "naming"),
    "r_index_01": ("r_index_00", "naming"),
    "r_index_02": ("r_index_01", "naming"),
    "r_index_03": ("r_index_02", "naming"),
    "r_middle_00": ("r_hand", "naming"),
    "r_middle_01": ("r_middle_00", "naming"),
    "r_middle_02": ("r_middle_01", "naming"),
    "r_middle_03": ("r_middle_02", "naming"),
    "r_ring_00": ("r_hand", "naming"),
    "r_ring_01": ("r_ring_00", "naming"),
    "r_ring_02": ("r_ring_01", "naming"),
    "r_ring_03": ("r_ring_02", "naming"),
    "r_pinky_00": ("r_hand", "naming"),
    "r_pinky_01": ("r_pinky_00", "naming"),
    "r_pinky_02": ("r_pinky_01", "naming"),
    "r_pinky_03": ("r_pinky_02", "naming"),
    "attach_00": ("r_hand", "naming"),
    "attach_l_hand": ("r_hand", "order"),
    "attach_07": ("r_hand", "order"),
    "r_sup_forearm_00": ("r_hand", "order"),
    "r_sleeve": ("r_sup_forearm_00", "weights"),
    "r_sup_elbow": ("r_forearm", "order"),
    "r_sup_upperarm_01": ("r_upperarm", "order"),
    "r_sup_upperarm_00": ("r_upperarm", "order"),
    "bn_r_shoulder": ("r_shoulder", "naming"),
    "bn_r_holsterring": ("r_shoulder", "order"),

    # left arm (mirror)
    "l_shoulder": ("spine_02", "weights"),
    "l_upperarm": ("l_shoulder", "naming"),
    "l_forearm": ("l_upperarm", "naming"),
    "l_sup_forearm_01": ("l_forearm", "order"),
    "l_hand": ("l_forearm", "naming"),
    "l_thumb_00": ("l_hand", "naming"),
    "l_thumb_01": ("l_thumb_00", "naming"),
    "l_thumb_02": ("l_thumb_01", "naming"),
    "l_index_00": ("l_hand", "naming"),
    "l_index_01": ("l_index_00", "naming"),
    "l_index_02": ("l_index_01", "naming"),
    "l_index_03": ("l_index_02", "naming"),
    "l_middle_00": ("l_hand", "naming"),
    "l_middle_01": ("l_middle_00", "naming"),
    "l_middle_02": ("l_middle_01", "naming"),
    "l_middle_03": ("l_middle_02", "naming"),
    "l_ring_00": ("l_hand", "naming"),
    "l_ring_01": ("l_ring_00", "naming"),
    "l_ring_02": ("l_ring_01", "naming"),
    "l_ring_03": ("l_ring_02", "naming"),
    "l_pinky_00": ("l_hand", "naming"),
    "l_pinky_01": ("l_pinky_00", "naming"),
    "l_pinky_02": ("l_pinky_01", "naming"),
    "l_pinky_03": ("l_pinky_02", "naming"),
    "attach_01": ("l_hand", "naming"),
    "l_sup_forearm_00": ("l_hand", "order"),
    "l_sleeve": ("l_sup_forearm_00", "weights"),
    "l_sup_elbow": ("l_forearm", "order"),
    "l_sup_upperarm_01": ("l_upperarm", "order"),
    "l_sup_upperarm_00": ("l_upperarm", "order"),
    "bn_l_shoulder": ("l_shoulder", "naming"),
    "bn_l_holsterring": ("l_shoulder", "order"),

    # chest / back attachments and cloth helpers
    "attach_02": ("spine_02", "geometry"),
    "attach_06": ("spine_02", "weights"),
    "tie": ("spine_02", "weights"),
    "r_backstrap_01": ("spine_02", "order"),
    "l_backstrap": ("spine_02", "weights"),
    "r_backstrap_02": ("spine_02", "weights"),
    "l_collar_01": ("spine_02", "weights"),
    "l_collar_02": ("l_collar_01", "naming"),
    "r_collar_01": ("spine_02", "weights"),
    "r_collar_02": ("r_collar_01", "naming"),
    "bn_backholsterring": ("l_backstrap", "geometry"),
    "bn_vestbackbelt": ("spine_01", "weights"),
    "bn_vestbackflap": ("bn_vestbackbelt", "order"),

    # belt / bags / holsters
    "belt_00": ("pelvis", "geometry"),
    "bag_00": ("belt_00", "order"),
    "bn_beltbagflap": ("bag_00", "naming"),
    "attach_05": ("belt_00", "order"),
    "bn_beltcuffs": ("belt_00", "naming"),
    "belt_sub_01": ("belt_00", "naming"),
    "belt_sub_02": ("belt_00", "naming"),
    "belt_sub_03": ("belt_00", "naming"),
    "belt_sub_04": ("belt_00", "naming"),
    "belt_sub_05": ("belt_00", "naming"),
    "belt_sub_06": ("belt_00", "naming"),
    "belt_sub_07": ("belt_00", "naming"),
    "belt_sub_08": ("belt_00", "naming"),
    "belt_sub_09": ("belt_00", "naming"),
    "bag_01": ("bag_00", "naming"),

    "attach_cam": ("pelvis", "order"),
    "event_pos": ("pelvis", "order"),
}

# the 12 *_normalmap helpers all hang off the head
for _n in ("l_forehead", "r_forehead", "l_eyeside", "r_eyeside", "l_eye",
           "r_eye", "glabella", "nose", "l_mouthside", "r_mouthside",
           "jawtip", "neck"):
    BODY[_n + "_normalmap"] = ("head", "naming")

# The head prop's own facial rig: 58 joints the body does not have.  Parents
# follow the head prop's own pre-order slot list (an eye pupil is listed right
# after its eye, an eyelid's `_in/_middle/_out` right after the lid, ...) and
# the blend counts in pl0010 (e.g. eyelid_u_r_in<->eyelid_u_r_middle 68 vs
# eyebrow_r_in<->glabella 170).
HEAD_ONLY = {
    "eye_r": ("head", "anchor"),
    "eye_pupil_r": ("eye_r", "order"),
    "eye_l": ("head", "anchor"),
    "eye_pupil_l": ("eye_l", "order"),

    "eyelid_u_r": ("head", "anchor"),
    "eyelid_u_r_in": ("eyelid_u_r", "order"),
    "eyelid_u_r_middle": ("eyelid_u_r_in", "order"),
    "eyelid_u_r_out": ("eyelid_u_r_middle", "order"),
    "eyelid_d_r": ("head", "anchor"),
    "eyelid_d_r_in": ("eyelid_d_r", "order"),
    "eyelid_d_r_middle": ("eyelid_d_r_in", "order"),
    "eyelid_d_r_out": ("eyelid_d_r_middle", "order"),
    "eyelid_u_l": ("head", "anchor"),
    "eyelid_u_l_in": ("eyelid_u_l", "order"),
    "eyelid_u_l_middle": ("eyelid_u_l_in", "order"),
    "eyelid_u_l_out": ("eyelid_u_l_middle", "order"),
    "eyelid_d_l": ("head", "anchor"),
    "eyelid_d_l_in": ("eyelid_d_l", "order"),
    "eyelid_d_l_middle": ("eyelid_d_l_in", "order"),
    "eyelid_d_l_out": ("eyelid_d_l_middle", "order"),

    "eyebrow_r_in": ("head", "anchor"),
    "eyebrow_r_middle": ("eyebrow_r_in", "order"),
    "eyebrow_r_out": ("eyebrow_r_middle", "order"),
    "glabella": ("head", "anchor"),
    "eyebrow_l_in": ("head", "anchor"),
    "eyebrow_l_middle": ("eyebrow_l_in", "order"),
    "eyebrow_l_out": ("eyebrow_l_middle", "order"),

    "nose_r_in": ("head", "anchor"),
    "nose_r_out": ("nose_r_in", "order"),
    "nose_center": ("head", "anchor"),
    "nose_l_in": ("head", "anchor"),
    "nose_l_out": ("nose_l_in", "order"),

    "mouth_u_r_corner": ("head", "anchor"),
    "mouth_u_r_middle": ("mouth_u_r_corner", "order"),
    "mouth_u_center": ("mouth_u_r_middle", "order"),
    "mouth_u_l_middle": ("mouth_u_center", "order"),
    "mouth_u_l_corner": ("mouth_u_l_middle", "order"),

    "mouth_d_r_middle": ("jaw", "anchor"),
    "mouth_d_l_middle": ("jaw", "anchor"),
    "mouth_d_center": ("jaw", "anchor"),
    "mouth_d_r_coner": ("jaw", "anchor"),
    "mouth_d_l_coner": ("jaw", "anchor"),
    "tongue_00": ("jaw", "anchor"),
    "tongue_01": ("tongue_00", "order"),
    "jaw_tip": ("jaw", "anchor"),
    "mouth_r_side": ("jaw", "anchor"),
    "mouth_l_side": ("jaw", "anchor"),

    "cheek_r_in": ("head", "anchor"),
    "cheek_r_middle": ("cheek_r_in", "order"),
    "cheek_r_out": ("cheek_r_middle", "order"),
    "cheek_l_in": ("head", "anchor"),
    "cheek_l_middle": ("cheek_l_in", "order"),
    "cheek_l_out": ("cheek_l_middle", "order"),
    "temple_r": ("head", "anchor"),
    "temple_l": ("head", "anchor"),

    "neck_center": ("jaw", "weights"),
    "neck_r_side": ("jaw", "weights"),
    "neck_l_side": ("jaw", "weights"),
}

AMBIGUOUS = {
    "r_ripcorner": "head vs jaw (blend head 3066 / jaw 2991); head chosen to match "
                   "the head prop's mouth_u_r_corner",
    "l_ripcorner": "head vs jaw (blend 2965 / 2890); head chosen like r_ripcorner",
    "r_riptop": "head (1431) vs jaw (1091)",
    "l_riptop": "head (1469) vs jaw (1099)",
    "riptop": "head (900); could follow the upper lip chain",
    "tie": "spine_02 (93 blends); stage 6 assumed neck_00",
    "l_collar_01": "spine_02 (103) vs neck_00 (35); stage 6 assumed neck_00",
    "r_collar_01": "spine_02 (91) vs neck_00 (17); stage 6 assumed neck_00",
    "r_backstrap_02": "spine_02 (55) vs r_backstrap_01 (22)",
    "bn_vestbackbelt": "spine_01 (44) vs pelvis (44)",
    "r_sup_forearm_01": "pre-order puts it before r_hand, so r_forearm; the "
                        "expression asset pairs it with r_hand",
    "r_sup_forearm_00": "pre-order puts it inside r_hand's subtree",
    "bn_backholsterring": "0.26 units from l_backstrap; no weights",
    "neck_center": "jaw (1710 of 1735 blended verts); the name suggests the neck",
    "r_cheek_down": "jaw; identical position to the head prop's mouth_r_side",
    "l_cheek_down": "jaw; identical position to the head prop's mouth_l_side",
    "mouth_u_r_corner": "head (1481) but also blends jaw (706)",
    "mouth_u_l_corner": "head (1474) but also blends jaw (722)",
}


def mat4(ibm):
    m = np.eye(4)
    m[:3, :4] = np.asarray(ibm, dtype=np.float64).reshape(3, 4)
    return m


def build(set_name, skin):
    """Return {name: record} for one .md6mesh skeleton."""
    out = {}
    for jid in skin.slots:
        if skin.is_padding(jid):
            continue
        name = skin.name(jid)
        out[name] = {
            "id": jid,
            "slot": skin.slots[jid],
            "pos": [round(float(x), 4) for x in skin.position(jid)],
            "sets": [set_name],
        }
    # `origin` (name index 0) is the implicit root and has no slot in the list
    out.setdefault("origin", {"id": 0, "slot": 0, "pos": [0.0, 0.0, 0.0],
                              "sets": [set_name]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-render", action="store_true")
    a = ap.parse_args(argv)

    body = md6skin.load(str(config.EXTRACT / PACKAGE / BODY_MESH))
    head = md6skin.load(str(config.EXTRACT / PACKAGE / HEAD_MESH))
    rb = build("body", body)
    rh = build("head", head)

    problems = []

    # ---- coverage ------------------------------------------------------
    body_names = set(rb)
    head_names = set(rh)
    shared = sorted(body_names & head_names)
    head_only = sorted(head_names - body_names)
    body_only = sorted(body_names - head_names)
    if set(BODY) != body_names:
        problems.append("BODY table covers %d, mesh has %d: missing %s / extra %s"
                        % (len(BODY), len(body_names),
                           sorted(body_names - set(BODY))[:6],
                           sorted(set(BODY) - body_names)[:6]))
    if set(HEAD_ONLY) != set(head_only):
        problems.append("HEAD_ONLY covers %d, head prop has %d: missing %s / extra %s"
                        % (len(HEAD_ONLY), len(head_only),
                           sorted(set(head_only) - set(HEAD_ONLY))[:6],
                           sorted(set(HEAD_ONLY) - set(head_only))[:6]))
    for n in shared:
        d = np.linalg.norm(np.asarray(rb[n]["pos"], float) -
                           np.asarray(rh[n]["pos"], float))
        if d > 0.02:
            problems.append("%s: shared joint position differs by %.3f" % (n, d))

    # ---- vertex counts and blend adjacency -----------------------------
    def skin_stats(skins, set_names):
        verts = Counter()
        blend = Counter()
        for (skin, set_name) in skins:
            for sub in skin.subs:
                for js in sub.joints:
                    ids = sorted({j for j in js if j})
                    names = [skin.name(j) for j in ids]
                    for n in names:
                        verts[n] += 1
                    for i in range(len(names)):
                        for k in range(i + 1, len(names)):
                            blend[tuple(sorted((names[i], names[k])))] += 1
        return verts, blend

    bverts, bblend = skin_stats([(body, "body")], ["body"])
    hverts, hblend = skin_stats([(head, "head")], ["head"])
    verts = Counter(bverts)
    verts.update(hverts)
    blend = Counter(bblend)
    blend.update(hblend)

    # ---- merge ---------------------------------------------------------
    joints = {}
    for n, rec in rb.items():
        joints[n] = dict(rec)
    for n, rec in rh.items():
        if n in joints:                     # shared name = same node
            joints[n]["sets"].append("head")
            joints[n]["head_id"] = rec["id"]
            joints[n]["head_slot"] = rec["slot"]
        else:
            joints[n] = dict(rec)

    parents = {}
    parents.update(BODY)
    parents.update(HEAD_ONLY)

    for n in joints:
        joints[n]["vertices"] = int(verts.get(n, 0))
        v = joints[n]["vertices"]
        if n.endswith("_normalmap"):
            role = "helper:normalmap"
        elif v == 0 and (n.startswith("attach") or n in ("origin", "trajectory",
                                                         "event_pos")):
            role = "helper:attach"
        elif v == 0:
            role = "helper:unused"
        else:
            role = "deform"
        joints[n]["role"] = role

    # ---- per-link evidence --------------------------------------------
    links = []
    for n, (p, ev) in sorted(parents.items()):
        j = joints[n]
        rec = {"joint": n, "parent": p, "evidence": ev,
               "source": "inferred", "sets": j["sets"]}
        if p is not None:
            pj = joints[p]
            rec["bone_length"] = round(float(np.linalg.norm(
                np.asarray(j["pos"], float) - np.asarray(pj["pos"], float))), 3)
            rec["blend_with_parent"] = int(blend.get(tuple(sorted((n, p))), 0))
            if n in rb and p in rb:
                rec["preorder_ok"] = bool(rb[n]["slot"] > rb[p]["slot"])
                if not rec["preorder_ok"]:
                    problems.append("%s: slot %d before parent %s slot %d"
                                    % (n, rb[n]["slot"], p, rb[p]["slot"]))
            if n in rh and p in rh:
                rec["head_preorder_ok"] = bool(rh[n]["slot"] > rh[p]["slot"])
                if not rec["head_preorder_ok"]:
                    problems.append("head %s: slot %d before parent %s slot %d"
                                    % (n, rh[n]["slot"], p, rh[p]["slot"]))
        else:
            rec["source"] = "root"
        if n in AMBIGUOUS:
            rec["note"] = AMBIGUOUS[n]
        rec["vertices"] = int(verts.get(n, 0))
        if p is not None and rec["vertices"] and not rec["blend_with_parent"]:
            rec["no_blend_with_parent"] = True
        links.append(rec)

    # ---- validation ----------------------------------------------------
    roots = [n for n, (p, _) in parents.items() if p is None]
    if roots != ["origin"]:
        problems.append("expected exactly one root `origin`, got %s" % roots)
    for l in links:
        if l["evidence"] == "weights" and not l.get("blend_with_parent"):
            problems.append("%s: tagged `weights` but shares no blended vertex"
                            % l["joint"])
    for n in parents:
        seen, cur = set(), n
        while cur is not None:
            if cur in seen:
                problems.append("cycle through %s" % n)
                break
            seen.add(cur)
            cur = parents.get(cur, (None, ""))[0] if cur in parents else None
    child_count = Counter(p for p, _ in parents.values() if p)
    leaves = [n for n in parents if child_count[n] == 0]

    # ---- json ----------------------------------------------------------
    report = {
        "package": PACKAGE,
        "meshes": {"body": BODY_MESH, "head": HEAD_MESH},
        "counts": {
            "joints_total": len(joints),
            "body_joints": len(rb),
            "head_joints": len(rh),
            "shared_by_name": len(shared),
            "head_only": len(head_only),
            "body_only": len(body_only),
            "with_vertices_body": sum(1 for n in rb if bverts.get(n)),
            "with_vertices_head": sum(1 for n in rh if hverts.get(n)),
            "leaves": len(leaves),
        },
        "shared_joint_names": shared,
        "head_only_joint_names": head_only,
        "joints": {n: dict(joints[n], parent=parents[n][0],
                           source="root" if parents[n][0] is None else "inferred",
                           evidence=parents[n][1])
                   for n in sorted(joints)},
        "helpers": {
            "normalmap": sorted(n for n in joints
                                if joints[n]["role"] == "helper:normalmap"),
            "attach": sorted(n for n in joints
                             if joints[n]["role"] == "helper:attach"),
            "unused": sorted(n for n in joints
                             if joints[n]["role"] == "helper:unused"),
            "deform": sorted(n for n in joints if joints[n]["role"] == "deform"),
            "note": ("Helpers carry no vertices. The 12 *_normalmap joints are "
                     "normal-map projection helpers, not deformers; keep them out "
                     "of the visible armature in the export (a separate bone "
                     "collection in Blender)."),
        },
        "links": links,
        "problems": problems,
        "notes": [
            "No parent table exists in the .md6mesh layout (stage 1) or in any "
            "decoded package resource; see docs/rigging_report.md §2.",
            "The .bma animation payload is undecoded, so the local-transform "
            "parent test could not be run: every link is marked inferred, not proven.",
            "The 8t-1 slot list is a depth-first pre-order; links marked `order` "
            "rest on it, `naming` on the name grammar, `weights` on blended-vertex "
            "adjacency, `anchor` on the head prop attaching to a body joint.",
            "12 *_normalmap joints and the attach/event joints carry no vertices; "
            "their parents come from the pre-order alone.",
        ],
    }
    dest = config.WORK / "rig" / "hierarchy.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)

    print("joints %d = body %d + head-only %d (shared by name %d)"
          % (len(joints), len(rb), len(head_only), len(shared)))
    print("links %d, leaves %d, no-blend links %d, problems %d"
          % (len(links), len(leaves),
             sum(1 for l in links if l.get("no_blend_with_parent")), len(problems)))
    ev = Counter(l["evidence"] for l in links)
    print("evidence:", dict(sorted(ev.items())))
    print("max bone length %.2f render units" % max(l.get("bone_length", 0) for l in links))
    for l in links:
        if l.get("no_blend_with_parent"):
            print("  no blend with parent: %-22s -> %-18s %5d verts"
                  % (l["joint"], l["parent"], l["vertices"]))
    for p in problems:
        print("  PROBLEM", p)
    print("wrote", dest)

    if not a.no_render:
        render(joints, parents, body, head)
    return 0 if not problems else 1


# ---------------------------------------------------------------------------
# skeleton renders
# ---------------------------------------------------------------------------
def _mesh_tris(mesh, keep=None, exclude=()):
    tris = []
    for s in mesh.subs:
        name = s.name.lower()
        if keep is not None and name not in keep:
            continue
        if any(x in name for x in exclude):
            continue
        if not s.verts:
            continue
        P = np.asarray([v[:3] for v in s.verts], dtype=np.float64)
        T = np.asarray(list(s.triangles()), dtype=np.int64)
        if len(T) == 0:
            continue
        T = T[:, [0, 2, 1]]
        N = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
        ln = np.linalg.norm(N, axis=1)
        ln[ln < 1e-9] = 1.0
        N /= ln[:, None]
        tris.append((P, T, N))
    return tris


def _draw_view(joints, parents, tris, axis_u, axis_v, axis_d, flip_u, size, label,
               bounds=None):
    """Orthographic view: u/v are the screen axes, d is depth (near = high)."""
    EDGE = {"naming": (120, 220, 130), "order": (255, 168, 42),
            "weights": (110, 170, 255), "anchor": (205, 130, 255)}
    pts = [np.asarray(j["pos"], float) for j in joints.values()]
    lo = np.min(pts, axis=0)
    hi = np.max(pts, axis=0)
    lo = np.minimum(lo, [-8, -8, 0])
    hi = np.maximum(hi, [8, 8, 93])
    if bounds is not None:
        lo, hi = np.asarray(bounds[0], float), np.asarray(bounds[1], float)
    span = max(hi[axis_u] - lo[axis_u], hi[axis_v] - lo[axis_v]) * 1.06
    scale = (size - 40) / span
    cu = (lo[axis_u] + hi[axis_u]) / 2.0
    cv = (lo[axis_v] + hi[axis_v]) / 2.0

    def uv(p):
        u = (p[axis_u] - cu) * scale
        v = (p[axis_v] - cv) * scale
        if flip_u:
            u = -u
        return (size / 2 + u, size / 2 - v)

    img = Image.new("RGB", (size, size), (18, 19, 22))
    dr = ImageDraw.Draw(img)
    # mesh: flat-shaded, painter's algorithm
    faces = []
    for P, T, N in tris:
        for t, n in zip(T, N):
            faces.append((P[t[0], axis_d] + P[t[1], axis_d] + P[t[2], axis_d],
                          P[t[0]], P[t[1]], P[t[2]], n))
    faces.sort(key=lambda f: f[0])
    light = np.array([0.45, -0.55, 0.70])
    light = light / np.linalg.norm(light)
    for _, p0, p1, p2, n in faces:
        ln = max(0.0, float(np.dot(n, light)))
        c = int(40 + 100 * ln)
        dr.polygon([uv(p0), uv(p1), uv(p2)], fill=(c, c + 2, c + 6))
    # bones, dim for the joints that carry no vertices
    for n, (p, ev) in sorted(parents.items()):
        if p is None:
            continue
        a = uv(joints[p]["pos"])
        b = uv(joints[n]["pos"])
        if not joints[n]["vertices"]:
            dr.line([a, b], fill=(96, 82, 52), width=1)
        else:
            dr.line([a, b], fill=EDGE.get(ev, (200, 200, 200)), width=2)
    for n, j in joints.items():
        x, y = uv(j["pos"])
        if j["vertices"]:
            dr.ellipse([x - 3, y - 3, x + 3, y + 3], fill=(255, 240, 190))
        else:
            dr.ellipse([x - 1, y - 1, x + 1, y + 1], fill=(150, 130, 90))
    for i, (ev, col) in enumerate(sorted(EDGE.items())):
        dr.rectangle([8, 8 + i * 15, 20, 18 + i * 15], fill=col)
        dr.text((26, 7 + i * 15), ev, fill=(215, 215, 215))
    dr.text((8, 8 + 4 * 16), label, fill=(210, 210, 210))
    return img


def render(joints, parents, body, head):
    outdir = config.WORK / "rig" / "renders"
    outdir.mkdir(parents=True, exist_ok=True)
    tris = _mesh_tris(body, keep=set(s.lower() for s in HEADLESS))
    tris += _mesh_tris(head, exclude=("m_eye_screen",))
    size = 900
    front = _draw_view(joints, parents, tris, 1, 2, 0, False, size,
                       "front: camera on +x (the character faces it); his left (+y) is on the right")
    side = _draw_view(joints, parents, tris, 0, 2, 1, False, size,
                      "side: camera on +y; the nose points right (+x is forward)")
    front.save(outdir / "skeleton_front.png")
    side.save(outdir / "skeleton_side.png")
    head_view = _draw_view(joints, parents, tris, 1, 2, 0, False, size,
                           "head close-up, front: the 58 head-prop facial joints "
                           "(purple = anchored on a body joint)",
                           bounds=([-12, -7, 76.5], [10, 7, 94.5]))
    head_view.save(outdir / "skeleton_head.png")
    sheet = Image.new("RGB", (size * 2 + 12, size), (12, 13, 15))
    sheet.paste(front, (0, 0))
    sheet.paste(side, (size + 12, 0))
    sheet.save(outdir / "skeleton_sheet.png")
    print("wrote %s/skeleton_{front,side,head,sheet}.png" % outdir)


if __name__ == "__main__":
    raise SystemExit(main())
