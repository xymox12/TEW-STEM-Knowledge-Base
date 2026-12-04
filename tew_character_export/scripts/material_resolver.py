#!/usr/bin/env python3
"""material_resolver.py -- resolve a character material through its decl.

The character pipeline used to classify materials by name prefix (`pl0000_*`)
and to hard-code Sebastian's hair/eyelash/cornea rules.  This module replaces
that with the shipped data:

  * every material is looked up in the cached package scan (`pkgscan.py`), which
    holds the parsed material decl and the stand-alone `.bimage` names;
  * storage is classified exactly like `build_texture_jobs.py` did: virtual
    texture, `.bimage`, card (`transmap`/`texturemap`), alias
    (`virtualmaterial`) or missing;
  * alpha mode and cut-out come from the decl (`transmap`, `clipthreshold`) and
    from shader/name tokens (`hair`, `lash`, `cornea`, glass surface type), not
    from Sebastian's exact material names;
  * hair and eyelash normal/spec maps are taken from the decl's
    `sparebumpmap`/`sparespecularmap` (or the `_c_` -> `_n_`/`_s_` sibling)
    instead of the fixed `pl0010_*` resources;
  * placeholders (materials that will have no `baseColorTexture`) are grouped by
    the same causes the map manifests use: glass/transmap, decl texture
    missing, decal, card, video.

The resolver is pure: it never opens a package, it reads the `pkgscan` cache.
"""
import os
import re
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)

# Decl keys that name a texture (the same filter the map pipeline uses).
TEXTURE_KEY = re.compile(
    r"(map|map2)$|^spare|sss|^translucency|^materialmap|^covermap|^transmap|"
    r"^texturemap|^transmissionmap")

ALPHA_KEYS = ("stageprogram", "sssprogram", "surfacetype", "transmap",
              "texturemap", "transmissionmap", "clipthreshold")


def norm(name):
    return (name or "").replace("\\", "/").strip("/").lower()


def short(name):
    return norm(name).rsplit("/", 1)[-1]


# Atlases whose page indexes the map pipeline already caches are preferred.
ATLAS_PRIORITY = ["Losing_Grip_on_Ourselves", "common"]


def pick_vmtr(rects):
    """One rect from the shipped atlases, preferring the already-cached ones."""
    if not rects:
        return None
    if isinstance(rects, dict):
        return rects

    def rank(r):
        try:
            return ATLAS_PRIORITY.index(r["atlas"])
        except ValueError:
            return len(ATLAS_PRIORITY)
    return min(rects, key=rank)


def is_attachment_material(name, base_folder=None):
    """A weapon/prop submesh shipped under another character's folder."""
    m = re.match(r"characters/(\w+)/([^/]+)/", norm(name))
    if not m:
        return False
    prefix, folder = m.group(1), m.group(2)
    if prefix not in ("wp", "cp", "it", "tr"):
        return False
    return base_folder is None or folder.lower() != norm(base_folder)


class MaterialResolver:
    def __init__(self, scan, assume_cover_for_damage=False):
        self.scan = scan
        self.decls = scan.get("decls", {})
        self.bimages = set(scan.get("bimages", []))
        self.vmtr = scan.get("vmtr", {})
        # --include-damage: the damage shells' decl ships `covermap` without
        # `usematerialmap` (the clean variant sets it), yet the rect's slot 0
        # alpha is a binary torn-cloth mask (2.75 % of the rect, 2026-11-20).
        self.assume_cover_for_damage = bool(assume_cover_for_damage)
        self._cache = {}

    # ------------------------------------------------------------------ decl
    def decl(self, name):
        return self.decls.get(norm(name))

    def params(self, name):
        d = self.decl(name)
        return (d or {}).get("params") or {}

    # --------------------------------------------------------------- storage
    def image_storage(self, image):
        """Storage of one texture name (VMTR rect, .bimage resource or missing)."""
        k = norm(image)
        if k in self.vmtr:
            rect = pick_vmtr(self.vmtr[k])
            return {"kind": "virtual_texture", **rect,
                    "atlases": [r["atlas"] for r in self.vmtr[k]]}
        if k in self.bimages:
            return {"kind": "bimage",
                    "resource": "generated/textures/" + k + ".bimage"}
        return {"kind": "missing"}

    def storage(self, name):
        k = norm(name)
        if k in self.vmtr:
            rect = pick_vmtr(self.vmtr[k])
            return {"kind": "virtual_texture", **rect,
                    "atlases": [r["atlas"] for r in self.vmtr[k]]}
        if k in self.bimages:
            return {"kind": "bimage",
                    "resource": "generated/textures/" + k + ".bimage"}
        p = self.params(k)
        vm = p.get("virtualmaterial")
        if isinstance(vm, str) and vm:
            target = self.image_storage(vm)
            return {"kind": "alias", "target": norm(vm), "target_storage": target}
        for key in ("transmap", "texturemap", "transmissionmap"):
            if isinstance(p.get(key), str) and p[key]:
                src = norm(p[key])
                return {"kind": "card", "image": src,
                        "image_storage": self.image_storage(src)}
        if self.decl(k):
            return {"kind": "missing", "has_decl": True}
        return {"kind": "missing"}

    # ----------------------------------------------------------------- alpha
    def alpha(self, name):
        """(mode, cutoff, cause) from the decl, then generic name/shader tokens."""
        k = norm(name)
        s = short(k)
        p = self.params(k)
        stage = str(p.get("stageprogram") or "").lower()
        surf = str(p.get("surfacetype") or "").lower()
        clip = p.get("clipthreshold")
        try:
            clip = float(clip) if clip is not None else None
        except (TypeError, ValueError):
            clip = None
        text = s + " " + stage + " " + surf
        tokens = {t for t in re.split(r"[^a-z0-9]+", text) if t}

        if "cornea" in s or "glass" in surf or "alphaforward_eye" in stage:
            return "BLEND", None, "glass/cornea (surfacetype/stageprogram)"
        if "eye_oc" in s or "eyeoc" in s:
            return "BLEND", None, "eye-occlusion card"
        if "lash" in s or "lash" in stage:
            return "MASK", clip if clip is not None else 0.9, "eyelash (transmap)"
        if "hair" in s or "hair" in stage:
            return "MASK", clip if clip is not None else 0.5, "hair (transmap)"
        if "decal" in tokens:
            return "MASK", 0.5, "decal"
        if "transmap" in {str(k2).lower() for k2 in p} and not (
                isinstance(p.get("diffusemap"), str)):
            # a transmap-only material is a cut-out card (blood/leak style)
            return "MASK", clip if clip is not None else 0.5, "transmap card"
        return "OPAQUE", None, "opaque"

    # ------------------------------------------------------------ coverage
    def coverage(self, name, assume_mask=False):
        """The decl's `covermap` (the game's alpha/coverage plane), if shipped.

        `covermap` is only an opacity mask when the same decl sets
        `usematerialmap`; materials that merely ship the key (em1000's cloth,
        it0020's brain) use slot 0 alpha for other shader data and leave their
        atlas background black.  Emitting those as MASK would erase the mesh.
        `assume_mask` is the damage-shell exception (`--include-damage`): its
        decl drops `usematerialmap`, but its atlas rect's slot 0 alpha is the
        binary torn-cloth cut-out.
        """
        p = self.params(norm(name))
        cov = p.get("covermap")
        if not isinstance(cov, str) or not cov:
            return None
        if not p.get("usematerialmap") and not assume_mask:
            return None
        st = self.image_storage(cov)
        if st.get("kind") == "missing":
            # The decl's `covermap` often names an unshipped texture (the
            # clothes decls name pl0000_Clothes_C_NG); the shader's coverage
            # is slot 0 alpha of the material's own atlas rect then.
            own = self.storage(norm(name))
            if own.get("kind") == "virtual_texture":
                st = dict(own, cover_source="material's own rect")
        diff = p.get("diffusemap")
        return {
            "name": norm(cov),
            "storage": st,
            "same_as_diffuse": bool(isinstance(diff, str)
                                    and norm(diff) == norm(cov)),
            "usematerialmap": bool(p.get("usematerialmap")),
            "usepowerfrommaterialmap": bool(p.get("usepowerfrommaterialmap")),
            "twosided": bool(p.get("twosided")),
            "source": ("decl.covermap + usematerialmap" if p.get("usematerialmap")
                       else "decl.covermap (damage shell, --include-damage)"),
        }

    # ------------------------------------------------------------ hair maps
    def _sibling(self, name, suffix):
        s = short(name)
        c = re.sub(r"_(c|n|s)(_ng|_ng|_d)?$", "", s)
        cand = c + "_" + suffix + (s[len(c) + 2:] if len(s) > len(c) + 2 else "")
        return cand

    def hair_maps(self, name):
        """normal/spec texture names for a hair or eyelash material, if shipped."""
        k = norm(name)
        s = short(k)
        if "hair" not in s and "lash" not in s:
            return {}
        p = self.params(k)
        out = {}
        for key, role, sfx in (("sparebumpmap", "normal", "n"),
                               ("sparespecularmap", "specular", "s")):
            val = p.get(key)
            if isinstance(val, str) and val:
                st = self.image_storage(val)
                if st["kind"] != "missing":
                    out[role] = {"name": norm(val), **st, "source": "decl." + key}
        # No decl map: the shipped textures use the same stem with _n_/_s_.
        stem = re.sub(r"_(c|n|s)_(ng|d)$", "", s)
        for role, sfx in (("normal", "n"), ("specular", "s")):
            if role in out:
                continue
            for cand in (stem + "_" + sfx + "_ng", stem + "_" + sfx):
                st = self.image_storage(cand)
                if st["kind"] != "missing":
                    out[role] = {"name": cand, **st, "source": "sibling name"}
                    break
        return out

    # ------------------------------------------------------------- placeholder
    def placeholder(self, name):
        """{is_placeholder, cause} for a material with no baseColorTexture."""
        k = norm(name)
        s = short(k)
        p = self.params(k)
        st = self.storage(k)
        kind = st["kind"]
        if kind in ("virtual_texture", "bimage"):
            return {"is_placeholder": False, "cause": None, "base_source": k}
        if kind == "alias":
            tgt = st.get("target", "")
            if st.get("target_storage", {}).get("kind") in ("virtual_texture", "bimage"):
                return {"is_placeholder": False, "cause": None, "base_source": tgt}
        if kind == "card":
            if st.get("image_storage", {}).get("kind") != "missing":
                return {"is_placeholder": False, "cause": None,
                        "base_source": st.get("image")}
            img = str(st.get("image") or "")
            cause = ("video (shader token, no texture)"
                     if "_video" in img else "card (transmap image missing)")
            return {"is_placeholder": True, "cause": cause,
                    "base_source": st.get("image")}
        # missing: say why
        stage = str(p.get("stageprogram") or "").lower()
        surf = str(p.get("surfacetype") or "").lower()
        imgs = [p.get(k2) for k2 in ("transmap", "texturemap", "transmissionmap",
                                    "diffusemap", "diffusemap2")
                if isinstance(p.get(k2), str)]
        if any("_video" in str(x).lower() for x in imgs) or "screen" in s:
            cause = "video (shader token, no texture)"
        elif "cornea" in s or "glass" in surf:
            cause = "glass/transmap"
        elif "decal" in s or "decal" in stage:
            cause = "decal"
        elif any("transmap" in str(k2).lower() or "texturemap" in str(k2).lower()
                 for k2 in p):
            cause = "card (transmap/texturemap)"
        elif isinstance(p.get("diffusemap"), str) or isinstance(p.get("covermap"), str):
            cause = "decl texture missing"
        elif self.decl(k):
            cause = "decl has no base texture"
        else:
            cause = "no decl or texture"
        return {"is_placeholder": True, "cause": cause, "base_source": None}

    # ------------------------------------------------------------------ full
    def resolve(self, name):
        k = norm(name)
        if k in self._cache:
            return self._cache[k]
        d = self.decl(k)
        p = self.params(k)
        mode, cutoff, alpha_cause = self.alpha(k)
        ph = self.placeholder(k)
        entry = {
            "material": name,
            "short": short(k),
            "has_decl": d is not None,
            "decl_resource": (d or {}).get("resource"),
            "decl_package": (d or {}).get("package"),
            "decl_keys": sorted(p),
            "decl_params": {key: p[key] for key in ALPHA_KEYS if key in p},
            "storage": self.storage(k),
            "alphaMode": mode,
            "alphaCutoff": cutoff,
            "alpha_cause": alpha_cause,
            "placeholder": ph,
            "coverage": self.coverage(
                k, assume_mask=self.assume_cover_for_damage and "damage" in k),
            "hair_maps": self.hair_maps(k),
            "images": {},
        }
        for key, val in p.items():
            if isinstance(val, str) and TEXTURE_KEY.search(key.lower()):
                entry["images"][key] = {"name": norm(val),
                                        **self.image_storage(val)}
        self._cache[k] = entry
        return entry

    # ---------------------------------------------------------------- helpers
    def is_attachment_material(self, name, base_folder=None):
        return is_attachment_material(name, base_folder)


def load(scan=None):
    if scan is None:
        import pkgscan
        scan = pkgscan.scan(verbose=False)
    return MaterialResolver(scan)


def alpha_for(resolver, name):
    """Convenience: the (mode, cutoff) a glTF material should use."""
    a = resolver.resolve(name)
    return a["alphaMode"], a["alphaCutoff"]
