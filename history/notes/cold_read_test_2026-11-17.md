# Cold read test: rebuild the map and character exporters from the KB (2026-11-17)

Tester: cold reader, KB only. No repo, no game code, no history/ copies, nothing under Epic was opened.

## Scope of reading

- Entry docs: README.md, STATUS.md (full).
- Guides (full): pipelines/map_export_rebuild.md, pipelines/character_export_rebuild.md.
- Pipeline docs (full): pipelines/map_export.md, pipelines/character_export.md.
- Formats read in full or in the sections the guides cite:
  - formats/tangoresource.md (all)
  - formats/character_rig.md (all)
  - formats/models.md (s.2, s.4, character additions)
  - formats/decl_material.md (s.1, s.3, s.6, s.8, character additions)
  - formats/virtual_textures.md (s.1, s.2.3, s.3, s.4, s.6, s.9)
  - formats/bimage.md (s.1, s.2, s.3, s.5, s.11)
  - formats/entitysource.md (s.4, s.4a, s.6, s.8)
  - formats/lights.md (s.1, s.2, s.5, s.8)
- Checked by grep or count only: DECISIONS.md, paths.md, registries/ (row counts, cited IDs).
- Not read: engine/ (neither guide links into it), experiments/, probes_envareas.md, save_zwei.md, viewers.md, live_tools.md, texture_import.md, and the unread sections of the formats above.
- Pseudo-code below uses only what the KB states. Anything I had to infer is tagged MG/CG (guess) or B (blocker).

## 1. Summary table per step

Status key: OK = KB is enough to write the step. GUESS n = could proceed, n guesses. BLOCKER n = cannot proceed without missing info.

### 1a. map_export_rebuild.md

| Step | Status | IDs |
|---|---|---|
| 1 Package reader | GUESS 1 | MG1 |
| 2 Name pool | GUESS 1 | MG2 |
| 3 Decompression | OK | |
| 4 Decl parser | OK | |
| 5 Entity source / placements | GUESS 2 | MG3, MG4 |
| 6 LMB and MD6 readers | GUESS 1 | MG5 |
| 7 Resolver | GUESS 2 | MG6, MG7 |
| 8 Materials and textures (VT) | BLOCKER 1, GUESS 2 | B1; MG8, MG9 |
| 9 Lights | BLOCKER 1, GUESS 4 | B2; MG10, MG11, MG12, MG13 |
| 10 Vegetation | GUESS 1 | MG14 |
| 11 Emission | GUESS 1 | MG15 |
| 12 glb writer | OK (needs the MAPF-OI-41 cache fix first, no new guess) | |
| 13 Chapter driver and cache | GUESS 1 | MG16 |
| 14 Validation | GUESS 1 | MG17 |

### 1b. character_export_rebuild.md

| Step | Status | IDs |
|---|---|---|
| 0 Module map and config | OK (stale sentence, see L5) | |
| 1 Map-side readers | BLOCKER 1 (VT decode only; readers OK) | B1 |
| 2 Discovery and file resolution | GUESS 2 | CG1, CG2 |
| 3 Mesh reader | OK (IBM count contradiction, see K11) | |
| 4 Skeleton from stored parents | OK | |
| 5 Bind pose and inverse binds | GUESS 1 | CG3 |
| 6 Helper joints and drivers | GUESS 2 | CG4, CG5 |
| 7 Materials and textures | BLOCKER 1 (VT), GUESS 3 | B1; CG6, CG7, CG8 |
| 8 Static textured glb | BLOCKER 1 (Sebastian byte baseline only) | B3 |
| 9 Skinned glb | GUESS 3 | CG9, CG10, CG11 |
| 10 Attachments | GUESS 2 | CG12, CG13 |
| 11 Viewer | BLOCKER 1, GUESS 2 | B4; CG14, CG15 |
| 12 GUI and batch | GUESS 1 | CG16 |
| 13 Validation | OK (map validator dependency MG17) | |

Totals: 4 distinct blockers (B1 appears in three steps). 33 guesses (MG1 to MG17, CG1 to CG16).

## 2. Pseudo-code per step

Each block is what I could write from the KB. Lines marked with an ID are where I had to guess or stopped.

### Map step 1: package reader
```
f = mmap(base/<pkg>.tangoresource)                       # read head and directory only
assert BE32(0) == 0xCDAB9423                             # tangoresource s.1, s.8
nameCount = BE32(4); walk nameCount x {LE len, bytes, LE len, bytes, LE hash} -> dir_end   # head names unused
dir_off = BE32(dir_end); dir_size = BE32(dir_end+4); dir = read(dir_off, dir_size)
c0..c5 = BE32 x 6 from dir[0:24]
entry_off = first o >= dir_end+8 (1-byte steps) where c0 BE records {nameIdx, offset, compSize, uncompSize}   # MG1
            pass the s.8 checks
```
MG1 (tangoresource s.3 says "first byte offset"; s.8 says only "a candidate start passes"; _find_entries l.120-147 is not in the KB): if two offsets pass, the KB does not say which to take.

### Map step 2: name pool
```
pool = dir[24 + 2*(c3+c4) : entry_off]     # the u16 table is skipped, meaning unknown
n = BE32(pool, 0); names = next n NUL-terminated latin-1 strings
name_of(i) = names[i]                      # 0-based
check: 29 packages, shift 0 (validate_tango_names)
```
MG2 (guide step 2 pitfall MAPF-OI-04 says "decode from a second package" for the c3+c4 table; no recipe is given. The skip works only if the pool offset formula is right, which the 29/29 check tests).

### Map step 3: payload
```
raw = read(e.offset, e.compSize)
if compSize == uncompSize: return raw
out = zlib.decompressobj(-15).decompress(raw); assert len(out) == uncompSize
```

### Map step 4: decl parser
```
tokens: "quoted" (backslash -> /), '{', '}', bare words; '=', ',', ';' and whitespace skipped   # decl s.8a
parse_block: key then value; '{' -> float list if all tokens numeric, else dict; first duplicate key wins
decl = parse(generated/decls/material/<lower(mat)>.decl)
```

### Map step 5: placements
```
for row in entitysource rows:                                # entitysource s.8 gives the row fields
  if class not KEEP_CLASS or class in EXCLUDE tuple: skip    # map s.5 lists both
  if name starts with DROP_NAME prefix or contains "faveroom": skip
  tngFuncKeyframed: keep only if name or model contains "ceilingfan"
  tngVegetationEntity: go to step 10
  model = resolve(row.models)                                 # step 7; none -> unresolved
  excluded if basename in EXCLUDED_MODELS                     # MG3
  scale = renderModelInfo.scale of the entityDef              # MG4
  axis[i] *= scale[i // 3]                                    # bake_scale, map s.4.5
  key = (basename, round(origin, 0.1), round(pre-scale axis, 0.001)); drop duplicates
  emit {mesh: basename, origin_render, axis, layers, name}
```
MG3: map s.5 gives only the categories (test rope, exp_liquid_00, em1001, em1002) and the 18 count. The exact strings EXCLUDED_MODELS matches are not in the KB.
MG4: map s.4.5 says "only renderModelInfo.scale is read" and the regex that once matched inertiaScale is not given. The decl grammar (decl s.8a) can reach it, but the path is not written down.

### Map step 6: LMB and MD6
```
LMB: n = BE32 @8; p = 12
  per submesh: LE nameLen, name; BE marker, vc, ic, flags; skip 40 meta
               vc x (BE f32 xyz, uv; normal = (b-128)/127 renormalised); ic x BE16; skip 32 footer
  flags 31 -> triangle list; flags 543 or 0xFFFF in indices -> strip with restarts (models s.4a)
  skip if material has clip, occluder, heathaze, textures/common/, or is a leak/splatter/bloodshader decal
  skip if any vertex non-finite; triangles written (a,c,b); pos = v/128
MD6: nJ = d[0x30]; t = ceil(nJ/8); names from 0x2D + BE32@0x29 (LE len, ascii)
  bounds = names_end + 424*t - 4*nJ; IBM read but NOT applied (bind pose only)
  nSub = BE32(bounds+24); submeshes from bounds+28:
     LE nameLen+name; LE matLen+path; u8 flags; BE vc; BE tc; 24B bbox; vc x 32B; 3*tc BE16; 11B trailer
  pos = v/128; triangles (a,c,b); JOINTS/WEIGHTS dropped
```
MG5: positions /128 for MD6 is the same divisor as LMB, but models s.2d and s.4b both say MD6 units are "not proven" and "not calibrated" (MAPF-OI-16).

### Map step 7: resolver
```
LMB (static): for name in [stem, stem_ng, stem_l1, stem_l2, stem_l3]  (not varied if stem already has a suffix)
   e = exact path, else generated/models/ path, else any entry with LMB magic 18 4C 4D 42
   decl-follow branch: MG6
MD6 (animated): exact .bmd6model; else <stem>_ng; else the md6def "mesh" line (MG7)
excluded (characters): basename ^(pl|em|np|cp|am|ch)\d, or _l1/_l2/_l3.md6
```
MG6: guide step 7 says resolve_entry "follows model or lodmodel[n] of a decl". entitysource s.6 says that branch is unreachable (code correction 2026-11-17). The guide and the KB disagree, so a rebuilder must choose.
MG7: the md6def "mesh line" format is not given (entitysource s.6 item 3; character_export s.17.3 says "md6def's mesh line, following inherit").

### Map step 8: materials and textures
```
for mat in materials used by placements:
  d = decl(mat)
  if VMTR rect for lower(mat) exists (chapter atlas first, then common):     # keyed by material name, see K16
    for page in page_range(rect, mip): s = 120 << mip; px0 = rx//s .. px1 = (rx+rw-1)//s (same for y)
      rec = page index[(mip, px, py)]; missing -> grey fill (diffuse 128, normal (128,128,255), spec 128)
      slots = decode_jpegxr(rec)                                            # B1
      crop 4 px border (core 120); mosaic at (px-px0)*120; mip 0 = full, mip 1 = half
      diffuse: Co=R-128, Cg=G-128, Y=A; t=Y-Cg; R=t+Co; G=Y+Cg; B=t-Co; clip
      normal: X=A, Y=G; Z=sqrt(1-X'^2-Y'^2); out R=A, G=255-G, B=(Z/2+1/2)*255
      spec: slot 0 R (tentative)
  elif d.transmap and no diffusemap and no rect: decode transmap bimage
       codec: BC1 if record size == 8*blocks, BC3 if 16*blocks; mip by nearest width   # bimage s.11
  else: placeholder_rgb(name, surfacetype) (decl s.8c keyword rules; default 0.6)
```
B1 (JPEG-XR): virtual_textures s.4 gives the entry point, the 0x60000 output layout and the plane meanings. It does not give the JPEG-XR bitstream, what "output shift" means, or how the colour-transform bytes 5A 5A 5A 5A 64 5A are used. s.9 "Note, decoder" says the emulator is the only route and "The code contains no such decoder". The emulator (tew_page_emu.py) is not in the KB, and only memset/memcpy/memmove are listed as emulated imports. Blocks all VT-stored maps (maps and characters).
MG8: vt_extract writes safe_name/unique_names; the glTF, transmap and emission writers use replace("/", "__"). Only chapter 6 was checked (map s.6 "latent name mismatch").
MG9: sRGB treatment of diffuse is an assumption (decl s.8d "Colour space ... assumption"); the guide cites G27, which is in history/ and not readable from the KB.

### Map step 9: lights
```
for idLight row (slice to next row, cap 6000 bytes):          # lights s.8
  E = end of entityDef name; O = E + 424                      # lights s.1 anchor
  colour = f32BE x4 @O-52; radius = f32BE x3 @O-36; centre = f32BE x3 @O-24
  orientation = 9 f32 @O; spot = target,right,up,start,end @O+36; noShadows @O+96; falloffExp @O+102; penumbra @O+106
  lightType and startOff: after variable-length fields                    # B2
  radius component outside (0, 8000) -> null
  parked (lights_off): colour max<=0, or (not directional and raw radius in (1e-3, 200000]), or startOff
  dropped: no origin; colour unreadable; max<=0 or >1000; radius outside (1e-3, 1e6) per axis
  colour = rgb / max; intensity = max * 20; range = max(radius)/128 (sphere)
  pos = origin/128 + A^T * centre/128; yup (x,y,z)->(x,z,-y)
  spot: dir = A^T * (Lo^T * tg/|tg|); outer = atan2(max(|right|,|up|), |tg|) clamped [2,80] deg
        inner = outer - penumbra if penumbra > 0 else 0.6*outer
  decay = clamp(falloffExp, 0.5, 4)
```
B2: lights s.1 lists lightType, startOff and maxVisibleRange as "next | var", after lightMaterial, envEffectsDecl, soundInfo, vlsPropertyDecl and volumeEffect. Only the values null or false are given for soundInfo and envEffectsDecl, with no encoding. Without those encodings, the offsets of lightType (spot vs point) and startOff (the parked count) cannot be found. This is the stopping point.
MG10: parked total 208 (map s.4.3, guide step 9) vs 215 provisional (lights s.5; VER-02 open).
MG11: falloffExp has "two regimes: 0.2-4 and 100-2000 (warm fire/bulb)" [open] (lights s.1). The clamp to [0.5, 4] (lights s.8) flattens the second regime; the KB does not say which is right.
MG12: large-fill threshold is "raw radius over 8,000" (map s.4.3) but the parked rule uses (1e-3, 200000] (lights s.8). The radius nulling uses 8,000.
MG13: "16 *_point_* named lights are spot at instance level" (lights s.1). The rule that picks spot vs point is not written; entityDef "light/(point|parallel|spot)" (lights s.8) cannot decide it alone.

### Map step 10: vegetation
```
for tngVegetationEntity rows (chapter 9 only): model = bg/bg0516.md6      # MG14
  M = YUP @ [axis^T | origin/128]                                        # scale 1.8 already in axis
  group by LMB basename under node "foliage"
  per instance: R = M[:3,:3]; s = column norms; q = quat(R/s)
     if R/s orthonormal: TRANSLATION (VEC3), ROTATION (VEC4 xyzw), SCALE (VEC3)
     else: plain matrix node
```
MG14: the KB says the model comes "from the entity def" and the transforms are "inline", but it does not say which record field holds bg/bg0516.md6.

### Map step 11: emission
```
classify(mat):
  skip if probe area or textures/common/, lppsky stage or /sky/
  addprogram basicadd -> tex = transmap or transmissionmap via global bimage index (own package first, then name order)
  lppbinkpassblend* -> factor = [0.35]*3 (--screen-emissive), reuse base texture
  materialmap ending _i or _i_ng AND name matches EMISSIVE_NAME AND not under characters/ -> tex = _i bimage
  basicfilter, environmentadd -> not emissive
decode: RGB only; reject all-zero; factor = decl colour; if max(factor) > 1: strength = max; factor /= strength
```
MG15: the _i map path is coded but "not confirmed in game" (MAPF-OI-11, emission s.4.2 / guide step 11).

### Map step 12: glb writer
```
mesh cache keyed by basename (BUG MAPF-OI-41: key by package path before trusting any chapter)
node: matrix column-major of YUP @ [axis^T | origin/128]
primitive: mode 4; indices u16 if vertices <= 65535 else u32
  POSITION f32 min/max; NORMAL renormalised ((0,0,1) if zero); TEXCOORD_0 raw (u, v)
material: baseColorTexture (factor [1,1,1,1] when texture); metallic 0; roughness 0.9 (glass 0.05, BLEND)
  doubleSided true; normal texture unscaled; REPEAT sampler; LINEAR_MIPMAP_LINEAR
extensions: KHR_lights_punctual, EXT_mesh_gpu_instancing, KHR_materials_emissive_strength, KHR_materials_specular (opt)
GLB 2.0: JSON padded with spaces, BIN padded with zeros
```

### Map step 13: chapter driver and cache
```
steps = [entities, placements, mesh_cache, materials, textures, emission, lights, gltf, validate]
for s in steps:
  if stored {inputs, outputs} match (file_sig = size + mtime_ns; package = content key; STEP_VERSIONS) and outputs exist: skip
  else run; on failure write manifest and exit 2
```
MG16: SCRIPT_INPUTS (export_chapter.py l.99-113) is not in the KB. This only affects caching, not output.

### Map step 14: validation
```
for glb: structural checks -> count ERRORs                    # check list not in KB (MG17)
crosscheck: random.seed(5); sample 20 nodes; compare to placements.json; print max abs error
accept: 0 errors on all chapters
```
MG17: the structural check list is not in the KB, and the expected cross-check value is not stated either.

### Character step 0: config
```
GAME_ROOT = env TEW_GAME_ROOT or parent(Command_console)
MAP_SCRIPTS = env TEW_MAP_SCRIPTS or <map repo>/scripts      # imported, never copied (config.py)
WORK = env TEW_WORK or Command_console/dump/characters
```

### Character step 1: map-side readers
```
Package(path): name_of, payload (map steps 1 to 3)
parse_decl (map step 4); md6mesh_parse (map step 6); bimage reader (bimage s.2, s.3)
vt_extract + tew_page_emu for VT pages                         # B1
```

### Character step 2: discovery
```
scan 14 main packages + extras:
  collect generated/nextgen/characters/<pfx>/<id>/model/<name>.bmd6model (or .md6mesh), md6defs, entity records, decls, bimages
meshes per id; flags: strip _ng; LOD if last token in {l, m, l1, l2, l3, lod}; damage if last token d or btm
default = first of: full (not LOD, not damage), name ends _ng, name == id, sorted
records: keep those that name a model or have an "actor class"    # CG1
  model -> md6def mesh line, follow inherit up to depth 8          # CG2
assembly: part = ^(.+?)_(\d)(\d|[a-z])xx$; slot from 2nd digit (first digit 0 or 5, second 0-2); 3xxx/6xxx extras
  _btm and _d dropped; two parts in one slot -> no assembly
attachments: AttachingItemList .md6 lines (inherit chain) with folder wp, cp, it or tr
```
CG1: "actor class" is not defined. The KB does not say which package table the entity records come from (map entitysource route or entityDef decls).
CG2: the md6def mesh-line grammar is not given (same gap as MG7).

### Character step 3: mesh reader
```
d = bytes; assert d[0:4] == 1A 36 4D 4D
n = d[0x30]; t = ceil(n/8)                                  # pl0000_ng: n = 161, t = 21
names = n x (LE len, ascii) from 0x2D + BE32(0x29)
parent[i] = int16BE at 0x5D + 40*8t + 2*i                   # root = -1
bbox = names_end + 424t - 4n; IBM[k] = 12 f32BE at bbox - 48*8t + 48k   (k < 8t)
perm = 8t-1 bytes at IBM - (8t-1); slot(id) = index_of(id in perm) + 1  (0 or not real -> origin)
vertex (32B): pos f32BE, uv, normal bytes 20-22, weight byte 23, joint ids bytes 28-31 (1-based)
submesh: as map step 6 MD6 layout (u8 flags = 1)
```

### Character step 4: stored tree
```
per mesh (body first): p = int16BE[n] at 0x5D + 40*8*ceil(n/8)
  require p[0] == -1, p[i] < i, exactly one root
merge: names -> parent; first (body) wins; conflicts printed (spine_02 only)
order: depth-first, parents first; children by slot hint then name
expect: body 161, head 79, union 219, shared 21, head-only 58
```

### Character step 5: bind pose
```
B_n  = inv(M4(IBM[slot(n)]))                    # render units, Z-up
C    = YUP 3x3: (x,y,z) -> (x,z,-y)
D    = diag(1/128, 1/128, 1/128, 1)             # scales rows 0-2 (rig s.13.5)   # CG3
BP_n = C4 * D * B_n
IBM'_n = transpose(inv(BP_n))  as float32 MAT4
local_root = BP_root; local_n = inv(BP_parent) * BP_n
check per skin: joint_global * IBM' ~ I within 1e-4
```
CG3: the code scales the whole top three rows, so rotations carry 1/128 too (rig s.4.5, s.13.5). The KB says the posed result is the same, but "not tested". A rebuilder who uses translation-only D would get a different node matrix and the same bind check.

### Character step 6: helper joints
```
rules = union(body table from pl/pl0000.md6, coat table from pl0000.bmn)     # body 12; coat adds sup_spine_00 -> 13
for each rule {h = helper, f = driver, s0, s1}: pf = parent(f), ph = parent(h)
  C     = R_h^T * R_pf                                # bind
  delta = L_f_now * L_f_bind^T                        # local rotations
  Q     = C * delta * C^T
  axis  = unit(P_f - P_pf) in helper frame
  tw    = normalise(proj(Q.xyz onto axis), Q.w)       # CG4
  sw    = Q * tw^-1
  q     = tw^s0 * sw^s1                               # quat_pow = scale angle by power
  helper_local = bind_local(h) * q                    # translation unchanged
```
CG4: "normalise(projection, Q.w)" is a reading of the KB text (rig s.13.9). The sign handling for Q.w is not stated.
CG5: which package holds pl/pl0000.md6 and the .bmn is not stated ("code extracts both files ... via trace_helper_refs"). The rule count (12 in body md6, 13 after the union) is explained only in rig s.13.9, not in the guide.

### Character step 7: materials and textures
```
for mat of submesh materials:
  storage (first match): VT rect (atlas Losing_Grip_on_Ourselves, then common, then first listed)
                       > standalone bimage > alias (virtualmaterial) > card (transmap/texturemap/transmissionmap) > missing
  alpha: cornea | glass | alphaforward_eye | eye_oc | eyeoc -> BLEND
         lash -> MASK (clipthreshold or 0.9); hair -> MASK (clipthreshold or 0.5); decal -> MASK 0.5
         transmap w/o diffusemap -> MASK; else OPAQUE
  coverage: covermap counts only with usematerialmap
            cut-out if card triangles hit texels < 128 (CG7) and below-128 fraction < 0.98 -> MASK 0.5
  hair: spec/normal from sparespecularmap / sparebumpmap or <stem>_s_ng / <stem>_n_ng
  export: base JPEG q91 (opaque) or PNG; base/normal max 1024, rough max 512; rough G = clip(1-s, 0.10, 0.96) (tokens: clothes coat head face teethtongue hand tools)
  hair: hi = p99.5(s) (min 0.02); n = clip((s/hi)^0.7); roughG = base - span*n; spec = min + (max-min)*n   # CG7 method
  default material: factor [1,1,1,1], metallic 0, roughness 1.0; no config -> [0.62,0.60,0.57,1], roughness 0.75
```
CG6: bimage f21 = 8 (R8) and 3 (RGBA8) are not decoded by the map exporter (bimage s.11 raises). The character decode_bimage codec support is not in the KB. Layout is given (bimage s.2: R8 = w*h, RGBA8 = w*h*4), so this is a guess.
CG7: coverage hit test samples "BARY (vertices, edge midpoints, etc.; list in the script)" (char s.17.4). The sample set is not written down. The hair percentile interpolation is not stated.
CG8: material_config.json key format and the resize filter are not given. Only sizes and quality are.

### Character step 8: static glb
```
for mesh file in out list:
  node name = stem; matrix = column-major(YUP)
  primitive per kept submesh: POSITION = (C*v)/128; NORMAL = C*n renormalised; TEXCOORD_0; indices (a,c,b), u16 or u32 if > 65535 verts
  filters, in order: assembly parts replace base slots (0 head, 1 upper, 2 lower)
                     attachments off -> drop wp/cp/it/tr; drop damage
                     pl0000 default: keep only the 13 HEADLESS submesh names; drop m_eye_screen     # B3
  materials keyed by lower-case name; images embedded (default)
```
B3: char s.17.5 says "keep only the 13 HEADLESS submesh names ... The same list appears in both scripts", but the list is not in the KB. The Sebastian byte-identical acceptance (13,871,336 B, prefix 7922c7e2) cannot be reproduced from the KB. Other characters are not affected.

### Character step 9: skinned glb
```
joint nodes 0..n_j-1 in tree order
mesh nodes (identity matrix, skin = its skin index)
armature root "<id>_rig" (identity), children = [root joint, mesh nodes]; scene = [armature root]
per source mesh: joints = [root] + real joints, minus root, minus *_normalmap unless a vertex references them   # CG9
  sorted by node index; skeleton = armature root; IBM' from step 5
per vertex weights (nested, CG11): w = [(1-l)(1-h), (1-l)h, l(1-h), l*h] over distinct ids; accumulate; sort; keep 4
  q = round(w*65535); q0 += 65535 - sum(q)
external attachment: joints = {origin, target}; all vertices 65535 -> target
helper extras: tew_role = helper:normalmap (name ends _normalmap) or helper:other (prefix sup_/bn_ or contains _sup_, _bn_, twist)
legacy Sebastian hierarchy (rig/hierarchy_stored.json): CG10
```
CG9: "generic path: role is empty, so the rule is helper_role" (rig s.13.6). helper_role is not defined anywhere in the KB.
CG10: the KB says the generic path "reproduces the same tree (CP5)". The CP5 evidence sits in history/ docs and cannot be checked here. The legacy file is built from an old manifest and "not reproducible from the repo alone" (char s.17.5, s.17.9).
CG11: 3/4-bone decode is "best supported, not byte-proven" (rig s.3; CHR-O01).

### Character step 10: attachments
```
root = topmost weighted joint (its parent not weighted); if several, the heaviest      # rig s.13.7
socket = first of [attach_00, r_hand, attach_01, l_hand, origin] present in base      # CG12
weapon submesh moved if material characters/{wp,cp,it,tr}/<folder>, folder != base id, and root name starts with item stem
  holster roots (body joints) stay in place
external item: target = root name if it exists in base (cp0376 -> pelvis), else socket
T = B_target * inv(B_source_root); verts = P*M3^T + t; normals likewise; then C and /128
```
CG12: CHR-O07 is open (high). The socket order is coded, but the renders that would confirm attach_00 under r_hand were not checked.
CG13: the guide pitfall says "Keeper hammer held by the handle". DECISIONS 2026-11-16 says the Keeper "holds wp8401 by the spiked head, not the handle". The item is also called "sack", "m_bag" and "hammer" in different sections.

### Character step 11: viewer and hinges
```
rig_hinges.py needs rig/hierarchy.json present (value unused)                              # CG14
for each joint: 6 candidates +/- e_k of bind rotation; world axis = R_bind * sign*e_k
  rotate subtree by TRIAL about joint origin (CG15); d = displacement of target point
  score = along - 0.35*side; keep best
targets: jaw (jaw_tip, (0,-1,0), 30 deg); forearm (hand, unit(shoulder-hand)); shin (foot, unit(-1,0.35,0))
         upperarm (hand, (0,-1,0), clamp(0.85*need, 30, 50)); head (nose_center, (0,0,1))
fingers: segments _01/_02; target next segment; TRIAL 28; palm normal cross(k,f); right hand negated
presets (deg): arms 43, arms_raised -90, head 40, jaw 18, elbow 60, knee 60, wrist 90 (axis = forearm), fingers 40
applyPose: reset to bind; presets as rotateOnAxis(local); sliders as rotateOnWorldAxis; applyHelpers
shader and light constants: index.html not in KB                                             # B4
```
CG14: rig s.13.8 says "must exist", and rig s.4.2 says it is "superseded" with no generator in the KB. A stub would likely work because the value is unused.
CG15: TRIAL is given only for jaw (30), fingers (28) and upperarm (clamp). Forearm, shin and head have no stated trial angle.
B4: char s.17.9 says "Viewer light and shader constants ... [UNKNOWN in the KB]". Blocks the viewer look only, not the glb.

### Character step 12: orchestrator
```
for id in ids:
  for step in [extract, materials, jobs, vt, coverage, coverage_use, decode, prepare, report, glb, rigged, variants, validate, render]:
    if cached(step): skip     # inputs: file/tree signatures + script sha256 + step version (+ exe sha)
    else run; on failure write manifest, exit 2
status: not exported | up to date | stale (reason) | failed
exit: 0 ok, 2 failed, 3 cancelled
```
CG16: manifest, report and characters.json schemas are not in the KB. The cache rules are enough to build the orchestrator, but the output shape is not.

### Character step 13: validation
```
per image: magic PNG or JPEG; URI exists
per material: texture index in range; warn if transparent without texture
no images -> error unless --allow-untextured (warning)
per skin: IBM count = joints; MAT4 float32; JOINTS_0 max < joints; WEIGHTS_0 sums to 65535 +-1
bind: for each vertex, sum_i w_i * (G_joint_i * IBM_i) * p == p within 1e-4
--unrigged: rigged positions * unrigged node matrix == unrigged POSITION within 1e-4
```
Depends on MG17 for the map validator (validate_glb.py).

## 3. Blockers

- **B1. JPEG-XR VT page decode (map step 8; character steps 1 and 7).** KB: formats/virtual_textures.md s.9 step 4 and "Note, decoder" ("The code contains no such decoder"); s.4 gives only the entry point, output planes and slot meanings. The KB does not describe the JPEG-XR bitstream or the variant's colour-transform and output-shift parameters. The emulator route needs tew_page_emu.py, which is not in the KB, plus the import stubs it must provide (only memset/memcpy/memmove are listed; "any other import ... sets a fault"). decl s.3 and virtual_textures s.6 cite pages_decoder_api.md, which is not in the KB. Result: no VT diffuse, normal or spec for any material, in either exporter.
- **B2. lightType and startOff offsets (map step 9).** KB: formats/lights.md s.1 rows "next | var", after envEffectsDecl, soundInfo, vlsPropertyDecl and volumeEffect. Only values (null, false) are given for two of them, not encodings. Blocks the spot/point decision (MG13) and the startOff part of the parked count (MG10).
- **B3. HEADLESS list (character step 8).** KB: pipelines/character_export.md s.17.5. Blocks the Sebastian byte-identical unrigged baseline. Other characters are not affected.
- **B4. Viewer shader and light constants (character step 11).** KB: pipelines/character_export.md s.17.9 and guide s.14 mark them UNKNOWN. Blocks the viewer look only.

## 4. Guesses

Map (MG):
- **MG1 (step 1).** Entry-table start when more than one offset passes. KB: formats/tangoresource.md s.3 ("first byte offset") vs s.8 ("a candidate start passes only if"); `_find_entries` l.120-147 is not in the KB.
- **MG2 (step 2).** The c3+c4 table is skipped; guide pitfall MAPF-OI-04 says "decode from a second package" with no recipe. KB: tangoresource s.8, character guide not involved.
- **MG3 (step 5).** Exact EXCLUDED_MODELS strings. KB: pipelines/map_export.md s.5 gives only the categories; entitysource s.6 gives the 18 count.
- **MG4 (step 5).** renderModelInfo.scale location and format. KB: map s.4.5 ("Only renderModelInfo.scale is read"), no field path or regex.
- **MG5 (step 6).** MD6 unit scale (/128). KB: formats/models.md s.2d ("not proven") and s.4b ("not calibrated"); MAPF-OI-16 open.
- **MG6 (step 7).** Decl-follow branch. KB: guide step 7 says resolve_entry "follows model or lodmodel[n] of a decl"; entitysource s.6 ("Code correction 2026-11-17") says that branch is unreachable.
- **MG7 (step 7).** md6def "mesh line" format. KB: entitysource s.6 item 3; character s.17.3.
- **MG8 (step 8).** Name-escape mismatch beyond chapter 6. KB: map s.6 "Latent name mismatch" (only chapter 6 checked).
- **MG9 (step 8).** sRGB handling of baseColor. KB: decl s.8d "Colour space ... assumption"; the guide cites G27, which is not in the KB registries.
- **MG10 (step 9).** Parked total: 208 or 215. KB: map s.4.3 and guide step 9 say 208; lights s.5 says "215 = 208 + 7 ... provisional"; VER-02 open.
- **MG11 (step 9).** falloffExp clamp to [0.5, 4] vs the second regime at 100-2000. KB: lights s.1 (marked [open]); lights s.8 and map s.4.3 clamp.
- **MG12 (step 9).** Large-fill threshold: 8,000 (map s.4.3) vs (1e-3, 200000] (lights s.8). Radius nulling at 8,000 (lights s.8).
- **MG13 (step 9).** Spot vs point selection. KB: lights s.1 ("16 *_point_* named lights are spot at instance level"); the rule is not written. Depends on B2.
- **MG14 (step 10).** Vegetation model field. KB: map s.4.5 says "model from the entity def" and gives no field.
- **MG15 (step 11).** `_i` emission map handling. KB: map s.4.2 and guide step 11; MAPF-OI-11 "not confirmed in game".
- **MG16 (step 13).** SCRIPT_INPUTS and STEP_VERSIONS details beyond the listed values. KB: map s.1.3; code is at export_chapter.py l.99-113 and not in the KB. Caching only.
- **MG17 (step 14).** Structural check list and expected cross-check value. KB: guide step 14 names the print but gives no number.

Character (CG):
- **CG1 (step 2).** "actor class" undefined; source of entity records (entitysource vs entityDef). KB: character s.17.3.
- **CG2 (step 2).** md6def mesh-line grammar and inherit lookup (same root as MG7). KB: character s.17.3.
- **CG3 (step 5).** D scales rows 0-2 (rotation included). KB: character_rig s.4.5 and s.13.5 ("assumption: the posed result is the same; not tested").
- **CG4 (step 6).** Twist/swing normalisation "normalise(projection, Q.w)" and sign handling. KB: character_rig s.13.9.
- **CG5 (step 6).** Source package for pl0000.md6 and pl0000.bmn. KB: character_rig s.13.9 ("via trace_helper_refs").
- **CG6 (step 7).** Character bimage R8 and RGBA8 decode. KB: bimage s.11 (map raises for them), bimage s.2-3 (layouts); character codec support not stated.
- **CG7 (step 7).** Coverage sample set (BARY) and hair percentile method. KB: character s.17.4 ("list in the script").
- **CG8 (step 7).** material_config.json format and resize filter. KB: character s.17.4 (sizes only).
- **CG9 (step 9).** helper_role undefined; normalmap skin rule. KB: character_rig s.13.6.
- **CG10 (step 9).** Generic path equals legacy Sebastian hierarchy. KB: character s.17.5 cites CP5 (history/); not checkable here.
- **CG11 (step 9).** Nested 3/4-bone weights. KB: character_rig s.3 ("not byte-proven"); CHR-O01 open.
- **CG12 (step 10).** Socket order (attach_00 under r_hand) with CHR-O07 open. KB: character s.6 and s.15; registries/open_items.csv CHR-O07 (high).
- **CG13 (step 10).** Keeper item and grip identity ("handle" vs "spiked head"; sack, m_bag, hammer). KB: guide step 10 pitfall vs DECISIONS 2026-11-16.
- **CG14 (step 11).** rig/hierarchy.json required but superseded. KB: character_rig s.4.2 and s.13.8; character s.17.9.
- **CG15 (step 11).** TRIAL angle for forearm, shin, head. KB: character_rig s.13.8.
- **CG16 (step 12).** Manifest, report and characters.json schemas. KB: character s.2, s.17.2 give cache rules only.

## 5. Contradictions and numbers that disagree

- **K1.** Open items: STATUS.md says 133 rows (26 high, 89 med, 18 low). README says 139. registries/open_items.csv has 139 rows: 26 high, 93 med, 20 low.
- **K2.** Bugs fixed: README says 66. registries/bugs_fixed.csv has 67 rows.
- **K3.** Lights by type: map s.4.3 gives 4,800 point + 741 spot + 16 directional = 5,557, but the stated total is 5,758.
- **K4.** Lights total: 5,758 (map s.4.3; lights s.5) vs 5,764 (lights s.2, s.5; MAPF-OI-21). Lights s.5: "differ by 6; not reconciled".
- **K5.** Parked-off total: 208 (map s.4.3; guide step 9; VER-02) vs 215 provisional (lights s.5). Lights s.8 says the group is the union of three rules, so 208 is a category sum.
- **K6.** Large-fill: map s.4.3 "raw radius over 8,000" vs lights s.8 parked bound 200000 (see MG12).
- **K7.** Placeholders: map s.4.1 presents the post-stage-8 causes as the 160 total, but the causes sum to 170 (84 + 34 + 18 + 24 + 10). decl s.6 says the same and flags it open. Guide step 8 says 160.
- **K8.** Chapter time column in map s.2 sums to 1,812.5 s, but the stated total is 1,609 s ("10 new packages"). The column covers all 14 chapters.
- **K9.** Second transform: MAPF-OI-06 and guide step 5 say 38 records differ. entitysource s.4a sums to 39 (34 + 2 + 2 + 1). entitysource s.8 says 62 other-tag records are ignored, but 12,479 - 12,416 = 63.
- **K10.** Package count: tangoresource s.5 says "Total 29 packages", but it names 23 (14 main + 5 DLC + 4 title/modelviewer). Six are not listed. The guide's 29/29 checks depend on this count.
- **K11.** IBM entries: character_rig s.2 says "n entries", while s.13.1 and guide step 5 say 8t entries (slots >= n are identity). s.2 also calls body slots 0..4 "padded" although they are real names (origin, trajectory, attach_em00..02).
- **K12.** Keeper grip: DECISIONS 2026-11-16 says "holds wp8401 by the spiked head, not the handle". Guide step 10 pitfall says "Keeper hammer held by the handle".
- **K13.** Socket: DECISIONS 2026-11-16 says the user confirmed attach_00 under r_hand. CHR-O07 (high, open) and character s.15 say the render check is still to do.
- **K14.** Resolver decl branch: guide step 7 vs entitysource s.6 correction (MG6).
- **K15.** Codec choice: guide step 8 says "Codec from the word at 0x21". bimage s.11 says the exporter ignores f21 and uses record size, and that bimage.py's comment is stale. For BC1/BC3 the two agree, but the guide text is wrong.
- **K16.** VMTR key: decl s.3 says "the decl gives a .vmtr rect". decl s.8b says the key is the material name, not the diffusemap value.
- **K17.** cp/ch classification: DECISIONS 2026-11-14 excludes cp and ch from the map as characters (policy). CHR-O19 says the classifier wrongly treats cp and ch as characters (open). character_rig s.10 says cp is not a character.
- **K18.** Page-scan mip bound: virtual_textures s.9 step 1 says "mip < 16". s.6 and the pages_index.py comment say "mip < 12".
- **K19.** Sandbox size for the same 300 files: paths.md s.1 says 58.349 GB (robocopy) and 62.65 GB (manifest).
- **K20.** README s.4 Step 6 gives --light-scale 0.5. The KB (map s.3) corrects it to 20 in place. The repo README is still wrong (STATUS MAPP-O19, high).
- **K21.** Helper rules: character_rig s.6.2 says the body md6 table has 12 records; s.6.6 and guide step 6 say "13 parsed, 12 applied". The 13 is the union with the coat table (s.13.9), which the guide does not explain.

## 6. Broken links and unresolved references

- **L1.** character_export_rebuild s.0 cites history/notes/rebuild_gaps_character.md. README's notes index lists only rebuild_gaps_map.md. Not verifiable from the KB.
- **L2.** map_export_rebuild steps 8 and 9 cite G27 and G31 (gap IDs from the gap audit in history/notes/rebuild_gaps_map.md). They are not in registries/.
- **L3.** MAPR-01 (map s.6 and registry reference) is not in any CSV under registries/ or registries/_parts/.
- **L4.** map_export_rebuild step 5 says "(step 13 check)", but step 13 has no placement count check.
- **L5.** character_export_rebuild s.0 says "Build them from map_export_rebuild.md when that guide is written". That guide now exists. Stale text.
- **L6.** character_export_rebuild step 1 and s.1 cite models.md "section 2 (character additions at the end)". The additions are under a separate heading, "Character-side additions (2026-11-17)", not in s.2.
- **L7.** Cited sources not in the KB tree: pages_decoder_api.md, pages_format.md, pages_re_names.md (virtual_textures s.1, s.6, s.7; decl s.3), resource_format.md, pkg_entities_format.md, map_manifest_findings.md, md6mesh_format.md, probe_format.md, material_notes.md (tangoresource sources), character_notes.md, rigging_report.md, helper_drivers.md, checkpoint5.md, export_chapter.md. DECISIONS 2026-11-17 says repo docs were replaced by stubs, so these citations need the history/ copies to check.
- **L8.** STATUS.md "Next steps" cites console_session_1.md. The tree has experiments/console_sessions.md only.
- **L9.** DECISIONS.md cites history/notes/repo_docs_migration_2026-11-17.md, which the README index does not list.
- **L10.** entitysource s.6 and character_rig s.10 say "(other agent)" for other docs. Stale wording, no target.

## 7. Terms used but never defined

- helper_role (character_rig s.13.6).
- TRIAL (character_rig s.13.8).
- BARY (character s.17.4).
- HEADLESS (character s.17.5; list not given).
- "actor class" (character s.17.3).
- "legacy" (Sebastian legacy branch, character s.17.5).
- CP1, CP2, CP5, "stage 8b", "stage 9", "Part 2", "Part 3", "rig stage 1-6": evidence labels that point to history/, never defined in the KB.
- "fileroom" (map s.4.3 and s.6; a chapter 6 room and viewer, not defined).
- SCRIPT_INPUTS, STEP_VERSIONS, file_sig, cached(): partly given, code not in KB.
- WRIST_LIMITS, GENERIC_HAIR, CONST_ROUGH: named but values only partly given. WRIST_LIMITS appears only in DECISIONS (dance, out of scope).
- "pair", "equal", "h_only", "nibble_swap", "rigid2" (character_rig s.3): falsified alternatives named without definition (not needed for the rebuild).
- Keeper item names: "sack", "hammer", "m_bag", "m_spike", wp8401 (no single defined term).

## 8. Notes

- Nothing was executed and no code was run. Every number above was checked by arithmetic or by grep on the KB files.
- Map and character guides agree on every acceptance number I could check against the topic files, except the ones listed in K1 to K21.
- Dependency that the guides state but do not enforce: the MAPF-OI-41 basename cache fix must land before step 12 output is trusted (map s.6, guide step 7).
