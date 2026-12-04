#!/usr/bin/env python3
"""light_records.py -- decode idLight per-instance parameters from The Evil Within
save-snapshot entity records (see light_format.md for the evidence).

    parse_lights(records_bin_path, records_json_path) -> list[dict]

Method (summary): after the generic idEntity header the record is a flat,
sequential dump of the *saved* members of idLight.  Member order/types were taken
from the executable's reflection table for idLight (file offset 0x20a29c0..).
Floats/ints are big-endian, bools one byte, strings LE-u32-length-prefixed,
ResourcePtr = 0x01 (null) | 0x00 + str(type) + str(name).
Positions are anchored on the idLight lightOrientation 3x3 matrix, which sits at a
fixed distance (424 bytes) after the end of the entityDef name string.
"""
import json
import math
import re
import struct
import sys

SCALE = 128.0
LIGHT_TYPES = {0: "LIGHT_POINT", 1: "LIGHT_SPOT", 2: "LIGHT_PARALLEL"}  # 0 and 2 confirmed by data; 1 is a guess


DAMAGE = {0x62, 0x63, 0x65, 0x67, 0x68, 0x69, 0x6a, 0x6b}   # filler bytes ('b'..'k', mostly 'h'/'j') left by the snapshot's back-reference damage


def _dmg(raw):
    """True if raw bytes contain two adjacent filler bytes (g/h) -> value unrecoverable."""
    return any(a in DAMAGE and c in DAMAGE for a, c in zip(raw, raw[1:])) or False


class Rd:
    """Sequential big-endian reader with graceful failure and damage tracking.

    damage_filter: apply the _dmg float test to every 4-byte read.  True for save-snapshot
    records (the filler bytes come from the snapshot's back-reference damage).  False for
    package records: the package copy is not damaged this way, and the test only nulled
    real values there (MAPF-OI-48).
    """

    def __init__(self, b, p, damage_filter=True):
        self.b, self.p = b, p
        self.damage_filter = damage_filter
        self.damaged = []   # names of fields whose raw bytes are filler (value unrecoverable)
        self.assumed = []   # ResourcePtr flags that were damaged and assumed null

    def _take(self, n, name):
        raw = self.b[self.p:self.p + n]
        if len(raw) < n:
            raise ValueError("record truncated at %d (%s)" % (self.p, name))
        self.p += n
        bad = self.damage_filter and _dmg(raw)
        if bad:
            self.damaged.append(name)
        return raw, bad

    def f(self, name="?"):
        raw, bad = self._take(4, name)
        return None if bad else struct.unpack(">f", raw)[0]

    def fv(self, n, name="?"):
        v = [self.f(name) for _ in range(n)]
        return None if any(x is None for x in v) else v

    def u32(self, name="?"):
        raw, bad = self._take(4, name)
        return None if bad else struct.unpack(">I", raw)[0]

    def u8(self, name="?"):
        raw, _ = self._take(1, name)
        return raw[0]

    def enum32(self, name="?"):
        """Small BE enum stored as u32: only the last byte matters; the upper bytes are zero in a
        healthy record, so damage there is ignored (filler in the last byte -> None)."""
        raw, _ = self._take(4, name)
        if name in self.damaged and raw[3] not in DAMAGE:
            self.damaged.remove(name)
        return None if raw[3] in DAMAGE and raw[3] > 3 else raw[3]

    def b8(self, name="?"):
        v = self.u8(name)
        if v > 1:                       # not a valid bool: damaged byte
            if name not in self.damaged:
                self.damaged.append(name)
            return None
        return bool(v)

    def s(self):  # LE-length string
        n = struct.unpack_from("<I", self.b, self.p)[0]
        if n > 200:
            raise ValueError("bad string length %d at %d" % (n, self.p))
        v = self.b[self.p + 4:self.p + 4 + n]
        self.p += 4 + n
        return v.decode("latin-1")

    def resptr(self, name="?"):
        flag = self.u8(name)
        if flag == 1:
            return None
        if flag == 0:
            t = self.s()
            n = self.s()
            return {"type": t, "name": n}
        # damaged flag byte: if two plausible strings follow, it was a non-null pointer (flag 0)
        try:
            n1 = struct.unpack_from("<I", self.b, self.p)[0]
            if 1 <= n1 <= 40 and all(32 <= c < 127 for c in self.b[self.p + 4:self.p + 4 + n1]):
                q = self.p
                t = self.s()
                try:
                    n = self.s()
                    self.assumed.append(name + "(non-null)")
                    return {"type": t, "name": n}
                except ValueError:
                    self.p = q
        except struct.error:
            pass
        self.assumed.append(name)      # damaged flag: assume null (length-consistent with neighbours)
        return None


def _orth(m):
    if any(not math.isfinite(x) or abs(x) > 1.01 for x in m):
        return False
    for r in range(3):
        if abs(sum(m[r * 3 + c] ** 2 for c in range(3)) - 1) > 0.02:
            return False
    for a, b in ((0, 1), (0, 2), (1, 2)):
        if abs(sum(m[a * 3 + c] * m[b * 3 + c] for c in range(3))) > 0.02:
            return False
    return True


def _name_end(s):
    n = struct.unpack_from("<I", s, 0)[0]
    base = 4 + n + 48
    nl = struct.unpack_from("<I", s, base)[0]
    return base + 4 + nl


def _def_end(s, o):
    # NB: damaged bytes show up as 'h' (0x68) filler, so never use a greedy [a-z]+ here
    m = re.search(rb"light/(?:point|parallel|spot)|func/emitter_tango", s[o:o + 90])
    return (o + m.end(), m.group().decode()) if m else (None, None)


def _bf(s, o):
    return struct.unpack_from(">f", s, o)[0]


def _decode_light_block(s, O, hdr_axis, out, r):
    """Decode the idLight member block; O = offset of lightOrientation. Values that are
    unrecoverable (filler bytes) come back as None and are listed in out['_damaged']."""
    out["megaShadowOpts"] = {"megaWorldCacheAlwaysDirty": r.b8("megaWorldCacheAlwaysDirty"),
                             "megaDynamicCubeMap": r.b8("megaDynamicCubeMap")}
    out["lightColor_rgba"] = r.fv(4, "lightColor")
    out["lightRadius_render"] = r.fv(3, "lightRadius")
    out["lightCenter_render"] = r.fv(3, "lightCenter")
    out["lightOffset_render"] = r.fv(3, "lightOffset")
    out["lightOrientation"] = r.fv(9, "lightOrientation")
    sp = r.fv(15, "spotLight")
    out["spotLight"] = None if sp is None else {"target": sp[0:3], "right": sp[3:6], "up": sp[6:9],
                                                  "start": sp[9:12], "end": sp[12:15]}
    out["noShadows"] = r.b8("noShadows")
    out["noSpecular"] = r.b8("noSpecular")
    out["forwardLightInfluenceScale"] = r.f("forwardLightInfluenceScale")
    out["falloffExp"] = r.f("falloffExp")
    out["penumbraAngle"] = r.f("penumbraAngle")
    out["bEnableTransmissionShadows"] = r.b8("bEnableTransmissionShadows")
    out["transmissionScale"] = r.f("transmissionScale")
    out["specularScale"] = r.f("specularScale")
    out["specularFresnelScatteringScale"] = r.f("specularFresnelScatteringScale")
    out["shadowMapQualityLevel"] = r.enum32("shadowMapQualityLevel")
    out["bAffectsForwardLighting"] = r.b8("bAffectsForwardLighting")
    out["bOnlyForwardLighting"] = r.b8("bOnlyForwardLighting")
    out["particleScale"] = r.f("particleScale")
    out["forceLightCachePriority"] = r.b8("forceLightCachePriority")
    out["vls"] = {"isVLSLight": r.b8("isVLSLight"), "vlsIntensity": r.f("vlsIntensity"),
                  "vlsShadowPower": r.f("vlsShadowPower"), "vlsPropertyDecl": r.resptr("vlsPropertyDecl")}
    out["volumeEffect"] = r.resptr("volumeEffect")
    out["forceCubeDynamicLight"] = r.b8("forceCubeDynamicLight")
    out["lightType_raw"] = r.enum32("lightType")
    out["lightClass_raw"] = r.enum32("lightClass")
    out["startOff"] = r.b8("startOff")
    out["lightMaterial"] = r.resptr("lightMaterial")
    out["iesPowerScale"] = r.f("iesPowerScale")
    out["iesAreaScale"] = r.f("iesAreaScale")
    out["envEffectsDecl"] = r.resptr("envEffectsDecl")
    out["soundInfo"] = {"shader": r.resptr("soundShader"), "waitForTrigger": r.b8("waitForTrigger")}
    out["lightGenAreaScale"] = r.f("lightGenAreaScale")
    out["dynamicModelLightingScale"] = r.fv(3, "dynamicModelLightingScale")
    out["slowLight"] = r.b8("slowLight")
    out["staticSpecularScale"] = r.f("staticSpecularScale")
    out["staticSpecularVector"] = r.fv(3, "staticSpecularVector")
    out["additiveBlendLight"] = r.b8("additiveBlendLight")
    out["bakedParallelShadows"] = r.b8("bakedParallelShadows")
    out["environmentID"] = r.enum32("environmentID")
    out["maxVisibleRange"] = r.f("maxVisibleRange")
    out["isVolume"] = r.b8("isVolume")
    out["volumePriority"] = r.enum32("volumePriority")
    out["volumeIntensity"] = r.f("volumeIntensity")
    out["volumeScale"] = r.f("volumeScale")
    out["volumeVisibleRange"] = r.f("volumeVisibleRange")
    out["volumeFadeRange"] = r.f("volumeFadeRange")
    out["_end"] = r.p


_KEYS = ["megaShadowOpts", "lightColor_rgba", "lightRadius_render", "lightCenter_render", "lightOffset_render",
         "lightOrientation", "spotLight", "noShadows", "noSpecular", "forwardLightInfluenceScale", "falloffExp",
         "penumbraAngle", "bEnableTransmissionShadows", "transmissionScale", "specularScale",
         "specularFresnelScatteringScale", "shadowMapQualityLevel", "bAffectsForwardLighting",
         "bOnlyForwardLighting", "particleScale", "forceLightCachePriority", "vls", "volumeEffect",
         "forceCubeDynamicLight", "lightType_raw", "lightClass_raw", "startOff", "lightMaterial", "iesPowerScale",
         "iesAreaScale", "envEffectsDecl", "soundInfo", "lightGenAreaScale", "dynamicModelLightingScale", "slowLight",
         "staticSpecularScale", "staticSpecularVector", "additiveBlendLight", "bakedParallelShadows",
         "environmentID", "maxVisibleRange", "isVolume", "volumePriority", "volumeIntensity", "volumeScale",
         "volumeVisibleRange", "volumeFadeRange"]


def decode_light_block(s, O, hdr_axis, damage_filter=True):
    """Decode as far as the record allows; on a parse error the remaining keys are None and
    out['_error'] says where it stopped.  damage_filter: see Rd."""
    out = {k: None for k in _KEYS}
    out["vls"] = {"isVLSLight": None, "vlsIntensity": None, "vlsShadowPower": None, "vlsPropertyDecl": None}
    out["soundInfo"] = {"shader": None, "waitForTrigger": None}
    out["megaShadowOpts"] = {"megaWorldCacheAlwaysDirty": None, "megaDynamicCubeMap": None}
    r = Rd(s, O - 54, damage_filter)
    try:
        _decode_light_block(s, O, hdr_axis, out, r)
    except (ValueError, struct.error, IndexError) as ex:
        out["_error"] = str(ex)
        out["_end"] = r.p
    out.setdefault("_error", None)
    out["_damaged"] = r.damaged
    out["_assumed_null_resptr"] = r.assumed
    return out


def parse_lights(bin_path, json_path, damage_filter=True):
    """damage_filter=False for package records (pkg_lights.py); True (default) for saves."""
    blob = open(bin_path, "rb").read()
    rows = json.load(open(json_path))
    res = []
    for r in rows:
        if r["class"] not in ("idLight", "idLightProbeArea"):
            continue
        s = blob[r["offset_in_blob"]:r["offset_in_blob"] + r["length"]]
        d = {
            "name": r["name"], "class": r["class"], "def": r["entity_def"],
            "origin_render": r["origin_render"],
            "origin_local": [v / SCALE for v in r["origin_render"]],
            "axis": r["axis"], "layers": r["layers"], "kind": r["kind"],
            "confidence": [],
        }
        res.append(d)
        if r["class"] == "idLightProbeArea":
            d["type"] = "probe_area"
            d["confidence"].append("not an idLight: light-probe volume; per-instance data not decoded")
            continue
        o = _name_end(s)
        e, dname = _def_end(s, o)
        if e is None:
            d["type"] = "unknown"
            d["confidence"].append("entityDef string not found (record damaged)")
            continue
        d["def_recovered"] = r["entity_def"] is None
        d["def"] = dname
        O = e + 424
        if O + 36 > len(s):
            d["type"] = "unknown"
            d["confidence"].append("record truncated before light block")
            continue
        m = [_bf(s, O + 4 * k) for k in range(9)]
        d["anchor_orthonormal"] = _orth(m)
        # damaged anchor is tolerated if the neighbourhood is at least filler-like
        b = decode_light_block(s, O, r["axis"], damage_filter)
        if b["_error"]:
            d["confidence"].append("block parse stopped early (%s); later fields unavailable" % b["_error"])
        d.update(_derive(d, b, s, o, e, O))
    return res


def _derive(d, b, s, o, e, O):
    conf = d["confidence"]
    col = b["lightColor_rgba"]
    rad = b["lightRadius_render"]
    ctr = b["lightCenter_render"]
    lt = b["lightType_raw"]
    if lt is not None and lt > 3:          # single filler byte inside the u32
        d["confidence"].append("lightType raw %d is a damage marker; treated as unknown" % lt)
        b["lightType_raw"] = lt = None
    ltype = "unknown" if lt is None else LIGHT_TYPES.get(lt, "LIGHT_%d" % lt)
    # cross-check with entityDef: light/point must be 0, light/parallel 2
    if d["def"] == "light/point" and lt not in (0, None):
        conf.append("lightType %s contradicts entityDef light/point (instance override)" % lt)
    if d["def"] == "light/parallel" and lt not in (2, None):
        conf.append("lightType %s contradicts entityDef light/parallel" % lt)
    if lt is None and not any("damage marker" in c for c in conf):
        conf.append("lightType damaged; inferred from entityDef")
    if lt is None:
        ltype = {"light/point": "LIGHT_POINT", "light/parallel": "LIGHT_PARALLEL"}.get(d["def"], "unknown")
    dm = list(b["_damaged"])
    # state/tail sanity: ies scale must be ~1, tail should reach the layer string
    tail = s[b["_end"]:b["_end"] + 40]
    tail_ok = b"mapcontrol" in tail or b["_end"] + 4 >= len(s) - 1 or len(s) >= 6000
    if not tail_ok and not b["_error"]:
        conf.append("block end does not line up with layer string (possible desync after a non-null ResourcePtr)")
    ia, ib = b["iesPowerScale"], b["iesAreaScale"]
    if ia is not None and not (0.0 <= ia <= 100.0):
        conf.append("iesPowerScale implausible (%r): desync" % ia)
    out = {
        "type": ltype,
        "color_rgb": None if col is None else col[:3],
        "color_alpha": None if col is None else col[3],
        "color_note": "linear RGB multiplier, HDR (values >1 occur); alpha is 1.0 for every undamaged light",
        "radius_render": rad,
        "radius_local": None if rad is None else [v / SCALE for v in rad],
        "center_offset_render": ctr,
        "center_offset_local": None if ctr is None else [v / SCALE for v in ctr],
        "light_offset_render": b["lightOffset_render"],
        "light_orientation": b["lightOrientation"],
        "spot": b["spotLight"],
        "falloff_exp": b["falloffExp"],
        "penumbra_angle": b["penumbraAngle"],
        "color_normalized": None if col is None or max(col[:3]) <= 0 else [v / max(col[:3]) for v in col[:3]],
        "intensity": None if col is None else max(col[:3]),
        "intensity_note": "no separate intensity field: brightness is the lightColor magnitude (RGB may exceed 1)",
        "on": True if b["startOff"] is None else (not b["startOff"]),   # unreadable startOff -> assume on (no decoded light has startOff=1)
        "start_off": b["startOff"],
        "no_shadows": b["noShadows"],
        "no_specular": b["noSpecular"],
        "light_class_raw": b["lightClass_raw"],
        "light_type_raw": lt,
        "light_material": (b["lightMaterial"] or {}).get("name"),
        "max_visible_range_render": b["maxVisibleRange"],
        "specular_scale": b["specularScale"],
        "forward_light_influence_scale": b["forwardLightInfluenceScale"],
        "ies_power_scale": ia,
        "ies_area_scale": ib,
        "light_gen_area_scale": b["lightGenAreaScale"],
        "static_specular_scale": b["staticSpecularScale"],
        "is_volume": b["isVolume"],
        "volume": {"priority": b["volumePriority"], "intensity": b["volumeIntensity"], "scale": b["volumeScale"],
                   "visible_range": b["volumeVisibleRange"], "fade_range": b["volumeFadeRange"]},
        "vls": b["vls"],
        "mega_shadow_opts": b["megaShadowOpts"],
        "shadow_map_quality_level": b["shadowMapQualityLevel"],
        "sound_shader": (b["soundInfo"]["shader"] or {}).get("name"),
        "extra": {k: b[k] for k in (
            "bEnableTransmissionShadows", "transmissionScale", "specularFresnelScatteringScale",
            "bAffectsForwardLighting", "bOnlyForwardLighting", "particleScale", "forceLightCachePriority",
            "forceCubeDynamicLight", "dynamicModelLightingScale", "staticSpecularVector", "additiveBlendLight",
            "bakedParallelShadows", "environmentID", "volumeEffect", "envEffectsDecl")},
        "damaged_fields": dm,
        "assumed_null_resptr": b["_assumed_null_resptr"],
    }
    out["light_group_strings"] = [x.decode() for x in re.findall(rb"no_light|world_light", s[e:O])]
    sp = [_bf(s, e + 4 + 4 * k) for k in range(3)]
    out["spawn_pos_differs_from_origin"] = any(abs(a - c) > 1e-3 for a, c in zip(sp, d["origin_render"]))
    if col is not None and abs(col[3] - 1.0) > 1e-3:
        conf.append("alpha != 1")
    out["radius_render_raw"] = rad
    out["radius_local_raw"] = None if rad is None else [v / SCALE for v in rad]
    if rad is not None and not all(math.isfinite(v) and 0 < v < 8000 for v in rad):
        conf.append("radius implausible (%s): ignored" % ",".join("%.0f" % v for v in rad))
        out["radius_render"] = out["radius_local"] = None
        rad = None
    if ctr is not None and not all(math.isfinite(v) and abs(v) < 3000 for v in ctr):
        conf.append("lightCenter implausible: ignored")
        out["center_offset_render"] = out["center_offset_local"] = ctr = None
    # ---- world-space helpers (idMat3 convention: rows are the local X/Y/Z axes in world space) ----
    A = d["axis"]
    def rot(v):
        return [sum(v[k] * A[k * 3 + c] for k in range(3)) for c in range(3)]
    if ctr is not None:
        sc = rot(ctr)
        out["shading_origin_local"] = [(d["origin_render"][i] + sc[i]) / SCALE for i in range(3)]
    else:
        out["shading_origin_local"] = d["origin_local"]
    sp_ = b["spotLight"]
    if ltype == "LIGHT_SPOT" and sp_:
        tw = rot(sp_["target"])
        n = math.sqrt(sum(v * v for v in tw)) or 1.0
        out["spot_dir_world"] = [v / n for v in tw]
        tl = math.sqrt(sum(v * v for v in sp_["target"])) or 1.0
        out["spot_half_angle_deg"] = {
            "right": math.degrees(math.atan2(math.sqrt(sum(v * v for v in sp_["right"])), tl)),
            "up": math.degrees(math.atan2(math.sqrt(sum(v * v for v in sp_["up"])), tl))}
        out["spot_range_render"] = tl
    if ltype == "LIGHT_PARALLEL":
        out["parallel_dir_world"] = [A[0], A[1], A[2]]
    if ltype == "LIGHT_PARALLEL":
        conf.append("parallel (directional) light: direction from lightOrientation/axis; radius not meaningful")
    core = [n for n in ("lightColor", "lightRadius", "lightCenter") if n in dm]
    if core:
        conf.append("core fields damaged: %s" % ",".join(core))
        out["usable"] = False
    else:
        out["usable"] = True
    if out["assumed_null_resptr"]:
        conf.append("ResourcePtr flag damaged, assumed null (%s): fields after it moderately reliable"
                    % ",".join(out["assumed_null_resptr"]))
    if not conf:
        conf.append("high: layout verified against reflection table, fields sane")
    return out


if __name__ == "__main__":
    # self-test: python light_records.py RECORDS.bin RECORDS.json [OUT.json]   (the pipeline uses build_lights.py)
    import sys
    if len(sys.argv) < 3:
        sys.exit("usage: light_records.py RECORDS.bin RECORDS.json [OUT.json]")
    L = parse_lights(sys.argv[1], sys.argv[2])
    out = sys.argv[3] if len(sys.argv) > 3 else "lights.json"
    json.dump(L, open(out, "w"), indent=1)
    print(len(L), "records written to", out)
