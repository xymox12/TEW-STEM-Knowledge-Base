# Resource format notes (live + package)

Working notes from the collision-visualisation investigation. All RVAs are
`EvilWithin.exe` RVAs (image base `0x140000000`).

**Status: SOLVED.** The `.tangoresource` container is fully decoded
(`tango_extract.py`), the Havok 2013 binary-tagfile schema is recovered
(`tango_havok.py`), and the `hkpBvCompressedMeshShape` collision mesh is
decoded and exported to OBJ/PLY either from the live process
(`tango_collision_live.py`) or **fully offline** from the extracted `world`
(`tango_world_offline.py`, byte-for-byte identical to the live result).  See
the end of this file for the complete decode.

---

## 1. `.tangoresource` container (cracked)

```
u32  magic          0xCDAB9423   (big-endian on disk: 23 94 AB CD)
u32  nameCount      big-endian
nameCount x {
    u32   lenA      little-endian
    char  nameA[lenA]
    u32   lenB      little-endian
    char  nameB[lenB]
    u32   hash      little-endian
}
-> dirEnd
u32  dataDirOffset  big-endian, absolute file offset
u32  dataDirSize    big-endian
... payload region: dirEnd+8 .. dataDirOffset ...
```

At `dataDirOffset`:

```
u32  c0 .. c4                 big-endian (a 6th u32 follows, usually 1)
u16  (c3 + c4) entries        big-endian offset tables
string pool:
    u32  count                big-endian
    count x NUL-terminated resource names
c0 x {
    u32  nameIdx              big-endian, index into that name list
    u32  offset               big-endian, absolute file offset
    u32  compSize             big-endian
    u32  uncompSize           big-endian
}
```

The count prefix is part of the format: read it, then exactly `count` names.
Splitting the pool from byte 0 (what `tango_extract.py` did until 2026-11-14)
keeps the prefix's zero bytes as phantom empty names and shifts every `name_of()`
by 1–2 entries. `validate_tango_names.py` checks the alignment on every package
and must report shift 0.

Payloads are contiguous and exactly tile `dirEnd+8 .. dataDirOffset`
(`offset[i+1] == offset[i] + compSize[i]`), which is how the entry table is
located robustly: scan the directory block for the longest 16-byte record
chain with that invariant.

* `compSize == uncompSize` -> payload stored verbatim.
* otherwise -> **bare RFC1951 deflate stream**, `windowBits = -15`
  (no zlib/gzip header). Confirmed at the call site below.

Verified on all packages: `init`, `p1`, `common`, `losing_grip_on_ourselves`
and the rest of `base/*.tangoresource`.

All 29 packages now return their full `counts[0]` entries and a strictly parsed
name pool. The earlier note about "17 of 28 verify exactly; the other 11 use a
second directory variant and only yield a partial table" was wrong twice over:
the entry-table search already stepped one byte at a time (the odd-offset fix),
and the "partial" look came from the shifted name pool, not a second directory
variant. `validate_tango_names.py` covers `common`, `init`, `p1` and the
`title*`/`modelviewer*` packages too.

### Worked example

`init.tangoresource`

| field | value |
|---|---|
| nameCount | 11,565 |
| dirEnd | `0x1902E8` |
| dataDirOffset / size | `0x217811` / 2,830 |
| c0..c5 | 30, 19, 2, 30, 19, 1 |
| entries | 30 |

`losing_grip_on_ourselves.tangoresource`

| field | value |
|---|---|
| nameCount | 15,800 |
| dirEnd | `0x217C14` |
| dataDirOffset / size | `0x1D392279` / 6,424,188 |
| c0..c5 | 27530, 27214, 15933, 27530, 940845, 1 |
| entries | 27,530 |

Note: the *resource names* in the data directory are a separate string pool
from the `nameA/nameB` pairs at the head of the file; both describe the same
package index.

---

## 2. Decompressor (confirmed)

`0x8689C` is the per-resource loader:

```
0x8685E  memset(z_stream, 0, 0x58)
0x86868  zalloc = 0x8B560 ; 0x86877 zfree = 0x8B5B0
0x86886  r9d = 0x58                       ; sizeof(z_stream)
0x8688C  r8  = "1.2.3"                    ; ZLIB_VERSION
0x86893  edx = -15                        ; windowBits -> raw deflate
0x8689C  inflateInit2_(&strm, -15, "1.2.3", 0x58)
0x868A9  strm.avail_in  = entry->compSize      (entry+0x0C)
0x868B0  strm.avail_out = entry->uncompSize    (entry+0x10)
0x868B7  strm.next_in   = compressed buffer
0x868BC  strm.next_out  = destination buffer
0x868C1  inflate(&strm, Z_FINISH)
```

`BGL_DecompressThread` (0x8B508, thread made at 0x8B4C0) is the async
wrapper around the same object, with a 256 MB scratch buffer
(`0x10000000` at `[bgl+0xC8]`).

There is **no dictionary** and **no zlib header**: plain raw inflate.
That is why scanning the package for `78 9C` found nothing.

---

## 3. Map resources for `losing_grip_on_ourselves`

| entry | name | comp | uncomp |
|---:|---|---:|---:|
| 9646 | `generated/maps/.../losing_grip_on_ourselves.mapfileinfo` | 431,175 | 2,096,379 |
| 9647 | `maps/.../losing_grip_on_ourselves.proc` | 13 | 16 |
| 9648 | `maps/.../_area0.bmodel` | 13 | 16 |
| 9649 | `maps/.../_area1.bmodel` | 94,946 | 112,664 |
| 9650 | `maps/.../losing_grip_on_ourselves.areaprobe` | 192,541 | 480,504 |
| 9651 | `maps/.../losing_grip_on_ourselves/world` | 24,331 | 42,580 |
| 9652 | `aas` | 631,808 | 1,507,814 |

Extracted to `Command_console/dump/losing_grip/`.

* `.mapfileinfo` is plain text: `mapProcFile005`, `numAreas = 2`,
  `numNodes = 49,948`, node planes `( x y z d ) child0 child1`.
* `.proc` / `_area0.bmodel` are 16-byte stubs (`18 4C 4D 42` = `\x18LMB`).
* `_area1.bmodel` starts with `LPP\x04` (version 4) - a separate mesh format,
  not Havok.
* `aas` starts with `2SAA` (AAS2 navigation mesh, contains
  `aas_monster48`).
* `.areaprobe` starts with `SND\x09`.

## 4. `world` = Havok collision mesh

The extracted `world` blob is 42,580 bytes and is **8 concatenated Havok 2013
*binary tagfiles***.  Each block starts with the tagfile magic
`0xCAB00D1E 0xD011FACE` (little-endian on disk: `1e 0d b0 ca ce fa 11 d0`):

| block | offset | size |
|---:|---:|---:|
| 0 | `0x0001F0` | 2,951 |
| 1 | `0x000D77` | 13,723 |
| 2 | `0x004312` | 11,654 |
| 3 | `0x007098` | 5,873 |
| 4 | `0x008789` | 1,871 |
| 5 | `0x008ED8` | 2,043 |
| 6 | `0x0096D3` | 1,872 |
| 7 | `0x009E23` | 2,097 |

`0x0000..0x01F0` is an idTech table-of-contents; every part record contains
its block size as a big-endian u32 at `+0x20` (`0xB87`, `0x359B`, `0x2D86`,
`0x16F1`, `0x74F`, `0x7FB`, `0x750`, `0x831`).

Each tagfile begins:

```
magic                   1e 0d b0 ca ce fa 11 d0
0x02                    TAG_METADATA
0x0A                    tagfile header version
[u8 len*2][chars]       "hk_2013.3.0-r1"
u32 le 0x15             number of classes (21)
...                     class / member type table ...
...                     object data (BV-tree bit streams) ...
```

### Tagfile tags (from Havok SDK `hkBinaryTagfileCommon.h`)

```
TAG_FILE_INFO        = 1    (+ integer version)
TAG_METADATA         = 2    (an hkGenericClass)
TAG_OBJECT           = 3    (hkGenericObject, not remembered)
TAG_OBJECT_REMEMBER  = 4    (hkGenericObject, gets an id)
TAG_OBJECT_BACKREF   = 5    (+ integer id)
TAG_OBJECT_NULL      = 6
TAG_FILE_END         = 7
```

Class / member names are stored as `[u8 len*2][chars]` with no NUL.
Verified on `hkBaseObject` (len byte `0x18`), `hkReferencedObject` (`0x24`),
`memSizeAndRefCount` (`0x24`), `hkcdShape` (`0x12`), `type` (`0x08`),
`dispatchType` (`0x18`), `bitsPerKey` (`0x14`),
`shapeInfoCodecType` (`0x24`).

The reflection data names every class used by the shape:

```
hkpBvCompressedMeshShape : hkpBvTreeShape
  convexRadius, weldingType, hasPerPrimitiveCollisionFilterInfo,
  hasPerPrimitiveUserData, collisionFilterInfoPalette,
  userDataPalette, userStringPalette
hkpBvCompressedMeshShapeTree
  hkcdStaticMeshTreeBase
    numPrimitiveKeys, maxKeyValue, sections, primitives,
    sharedVerticesIndex, firstPackedVertex, numPackedVertices,
    numSharedIndices, leafIndex, page, flags, layerData, unusedData,
    codecParms, packedVertices, primitiveDataRuns, dataRuns
  hkcdStaticTreeDynamicStorage< hkcdStaticTreeCodec3Axis5 >
  hkcdStaticTreeDynamicStorage< hkcdStaticTreeCodec3Axis4 >
```

Havok SDK reference (headers only):
`https://github.com/sigmaco/havok-2013-v1.0r1`

### Vertex codec — confirmed

`hkpBvCompressedMeshShape` quantises vertices into one `hkUint32` each:

```
x = domain.min.x + codecParms.x * ((v      ) & 0x7FF)   // 11 bits
y = domain.min.y + codecParms.y * ((v >> 11) & 0x7FF)   // 11 bits
z = domain.min.z + codecParms.z * ((v >> 22) & 0x3FF)   // 10 bits
```

`codecParms = (domain.max - domain.min) / ((1 << bits) - 1)` per axis.
Verified to 5e-8 relative error on blocks 0, 4, 5, 6, 7 (block 0 codec at
`0x0A9A`: `2.444788, 2.432281, 1.95175`; block 4 at `0x08EF`;
block 5 at `0x093F`; block 6 at `0x08EF`; block 7 at `0x094F` — offsets are
file-absolute).

Domain AABBs found so far (file offsets):

| block | domain aabb | min | max |
|---:|---|---|---|
| 0 | `0x0874` | (-2476.0, -2517.76, -870.24) | (2528.48, 2461.12, 1126.4) |
| 4 | `0x0874` | (808.22, 596.74, 51.2) | (810.19, 602.94, 58.88) |
| 5 | `0x0874` | (-882.48, 485.52, 25.84) | (-881.72, 486.48, 43.12) |
| 6 | `0x0874` | (-855.92, 507.92, 25.92) | (-855.44, 510.16, 29.96) |
| 7 | `0x0874` | (-876.88, 453.68, 26.92) | (-861.65, 497.17, 30.0) |
| 2 | `0x49CA` | (-877.41, -25.93, -3.2) | (715.28, 585.05, 61.44) |
| 3 | `0x7732` | (-877.54, 453.68, 27.12) | (808.91, 615.10, 53.28) |

Blocks 2 and 3 are the actual level geometry (x -877..810); the others are
large-volume / small-prop shapes with their own bit allocation (the class
has a per-shape `m_bitsPerKey`). Their codec triples were not located with
the 11/11/10 assumption, so they presumably use a different split.

Remaining work: the tagfile value stream is **byte-packed** (not 4-byte
aligned), so `packedVertices` / `primitiveDataRuns` / `dataRuns` arrays are
not findable by aligned scanning. The `hkGenericObject` value encoding has
to be pinned down from the type table before the arrays can be walked.

### Tagfile value encoding (decoded from the exe)

The reader lives at `0x5908DE`..`0x591867` (`hkBinaryTagfileReader::load`)
and the value readers at `0x590190` / `0x590300` / `0x590BA0`.  The stream
uses **signed LEB128**:

```
byte0 = (value << 1) | sign            ; low bit = sign
       continuation = 0x80 on every byte but the last
value  = (byte0 >> 1) & 0x3F
       | (byte1 & 0x7F) << 6
       | (byte2 & 0x7F) << 13 ...
strings: varint byteLength then that many raw bytes (no NUL)
```

Header (verified on all 8 blocks):

```
magic                            1e 0d b0 ca ce fa 11 d0
varint 1                         TAG_FILE_INFO
varint 5                         tagfile format version (must be 4 or 5)
string "hk_2013.3.0-r1"
varint -10, 0, 0, 0              header extras
```

Metadata (verified for the first 9 classes of every block):

```
varint 2                         TAG_METADATA
string  className
varint  classVersion
varint  parentIndex + 1          (0 = no parent)
varint  numMembers
  repeat numMembers:
    string memberName
    varint memberType
    string typeName              (only for container/struct types 9 and 25)
```

Member type ids seen so far:

| id | meaning (inferred) |
|---:|---|
| 0 | 32-bit int (`memSizeAndRefCount`, `hkcdShape::type`) |
| 1 | 8-bit / enum (`dispatchType`, `bitsPerKey`, `weldingType`, bools) |
| 2 | 32-bit (`hkpShape::userData`) |
| 3 | float (`convexRadius`) |
| 9 | embedded object, carries class name (`tree`) |
| 18 | `hkArray<hkUint32>` (palettes) |
| 25 | `hkArray<struct>`, carries element type name (`nodes`) |
| 26 | `hkArray<hkStringPtr>` (`userStringPalette`) |
| 33 | packed 3-axis value (`hkcdStaticTreeCodec3Axis::xyz`) |

Open issue: after the last class (`hkcdStaticTreeCodec3Axis`, member `xyz`
type 33) there are a few bytes before the next metadata block that are not
yet accounted for, so the class list stops at 9 instead of ~21.  The
`TAG_OBJECT` framing (tag 3 + class index + member-present bitmap + values)
is confirmed from the code at `0x590BA0` / `0x590190`, but the class index
base is still unclear.

### Update: full 27-class schema recovered

Two extra rules fixed the metadata parse:

* member types **33 and 35** carry one extra varint (32: 3 for `xyz`,
  35: 6 for `codecParms`);
* a string whose length varint has **bit 0 set** is a *reference*, not a
  literal (encode `index = value >> 1`).

With those, block 0 parses cleanly into 27 classes and the class chain is:

```
hkBaseObject
hkReferencedObject                memSizeAndRefCount
hkcdShape                         type dispatchType bitsPerKey shapeInfoCodecType
hkpShapeBase
hkpShape                          userData
hkpBvTreeShape                    bvTreeType
hkpBvCompressedMeshShape          convexRadius weldingType
                                  hasPerPrimitiveCollisionFilterInfo
                                  hasPerPrimitiveUserData
                                  collisionFilterInfoPalette userDataPalette
                                  userStringPalette tree
hkcdStaticTreeDynamicStorage<Codec3Axis5>   nodes
hkcdStaticTreeCodec3Axis                    xyz (type 33, extra 3)
hkcdStaticTreeCodec3Axis5                   hiData loData
hkcdStaticTreeDynamicStorage5
hkcdStaticTreeTree<...Storage5>             domain
hkAabb                                      min max
hkcdStaticMeshTreeBase                      numPrimitiveKeys <ref> maxKeyValue
                                            sections primitives sharedVerticesIndex
hkcdStaticTreeDynamicStorage<Codec3Axis4>
hkcdStaticTreeCodec3Axis4                   data
hkcdStaticTreeDynamicStorage4
hkcdStaticTreeTree<...Storage4>
hkcdStaticMeshTreeBaseSection      v3       codecParms(35,extra 6)
                                            firstPackedVertex sharedVertices
                                            primitives dataRuns numPackedVertices
                                            numSharedIndices leafIndex page flags
                                            layerData unusedData
hkcdStaticMeshTreeBasePrimitiveDataRunBase<uint>  value index count
hkcdStaticMeshTree<CommonConfig,uint,ulonglong,1121,DataRun>
                                            packedVertices (18)
                                            <ref 54> (18)
                                            primitiveDataRuns (25)
```

`HK_TAG_STRING_LIST` (1,752 entries) was located in the exe at rva
`0x1E53140` (array of 1,753 string pointers, entry 0 = "variant",
"hkAabb" = index 146), but the tagfile's string references do not index it
directly, so `<ref N>` names are still unresolved.

Class order is parents-first; concat parent members then own members to get
the runtime field order.  Object data in block 0 starts at `0x66E`:

```
0x66e  08            TAG_OBJECT_REMEMBER (4)
0x66f  0e            class index 7 ?      <- still unresolved
0x670  64 45 04      ...
0x673  e0 c2 b1 9b ac 06 03 06 01 ff 07 02 01 00 00 00 03 ...
0x684  domain min  (-2476.0, -2517.76, -870.24)   <- confirmed
```

### Object framing (from `0x590BA0`)

```
tag          varint  3 = OBJECT, 4 = OBJECT_REMEMBER, 5 = BACKREF(+index),
                     6 = NULL
class index  varint  -> classes[ index ] at [reader+0x38]
bitmap       ceil(numMembers/8) raw bytes, bit i = member i present
values       in class order (parents first), only for present members
```

Member value encodings (jump table at `0x590168`, cases at `0x58FF1F`…):

| type | encoding |
|---:|---|
| 2 | 1 raw byte (int8) |
| 3 | 4 raw bytes, little-endian float (`0x590710` does `read(...,4)` then `movss`) |
| 4 | varint (int) |
| 5,6,7 | other scalar cases |
| 8 | no value |
| 9 | object / vector with a name |

The class index base is the one remaining unknown: the file says `7`, but
in the parsed class list index 7 is `hkcdStaticTreeDynamicStorage<...>`
while the root object must be `hkpBvCompressedMeshShape` (index 6).  Either
the reader's class array is 1-based or it is a global registry, not the
per-file metadata order.

Cheapest way to settle it: load the chapter, break at `0x590D76`
(`mov r14, [rax + rcx*8]`) and read `ebx` plus the array at `[r13+0x38]`.






## 5. Runtime notes

The live game opens (title screen):

```
base\init.tangoresource
base\p1.tangoresource
base\title.tangoresource
base\common.streamed
base\common_en.streamed
base\title.streamed
virtualtextures\common_vmtr.pages
virtualtextures\title_vmtr.pages
```

so `.tangoresource` is definitely the runtime format.

`%LOCALAPPDATA%\TangoGameworks\The Evil Within_ng (Epic)\FileCache000.bin`
(1 GiB, preallocated) plus `FileCacheHeader.bin` (128 KiB) exist but are
all zeroes until the engine actually streams blocks.

## 6. Live collision objects (earlier notes)

| What | Where |
|---|---|
| `idCollisionModelLocal` vtable | `0x154D668` |
| `idCollisionModel` vtable | `0x154D598` |
| collision-model list anchor | `module+0x2253C08` |
| collision-model resource list object | `module+0x2253BB0` |

Live world resource header `0x25F845D3580`, declared size `0xA08A00`.

## 7. Package loader (`.streamed` variant)

`0x87F80` reads magic, then `{u32 dirOffset, u32 dirSize}` and builds the
`.streamed` (sound) directory. `.streamed` files are audio only; the map
payloads are in `.tangoresource`.

---

## 8. Collision mesh: fully decoded (OBJ/PLY)

### 8.1 The object class-index base (solved)

The tagfile reader resolves an object's class index against the per-file class
array with **one null slot at index 0**, i.e. `array[0] = null`,
`array[fileClass + 1] = class`.  Evidence:

* parent references in the metadata are stored as `parentFileIndex + 1` and the
  reader indexes the array with that value directly (`0x590437`:
  `mov rcx,[r13+0x38]; movsxd rcx,ebx; mov rcx,[rax+rcx*8]`);
* `hkBaseObject` (file class 0) must land at `array[1]` for its child's
  parent index `1` to resolve;
* object class index `7` therefore means **file class 6 =
  `hkpBvCompressedMeshShape`**.

String references use the same reader pool: a reference value `N` resolves to
`literalPool[N - 2]` (the reader pre-seeds two strings).

### 8.2 Root object and tree (confirmed)

Block 0 object stream:

```
0x66e  08        TAG_OBJECT_REMEMBER
0x66f  0e        class index 7  -> hkpBvCompressedMeshShape
0x670  64 45     bitmap: present {dispatchType, userData, bvTreeType,
                  weldingType, hasPerPrimitiveUserData, tree}
0x672  02        dispatchType (u8)
0x673  6-byte varint userData
0x679  03        bvTreeType = 3 (compressed mesh)
0x67a  06        weldingType
0x67b  01        hasPerPrimitiveUserData = true
0x67c  ff 07     tree bitmap (all 11 members)
0x67e  02        tree nodes count (1)
0x67f  5*x       Codec3Axis5 nodes (5 bytes each)
...    domain      hkAabb (min vec4 + max vec4, 32 bytes)
```

Value encodings used by these objects:

| metadata type | encoding |
|---|---|
| 0 | int32 |
| 1 | 1 raw byte (u8 / enum / bool) |
| 2 | signed LEB128 varint (u32) |
| 3 | 4-byte little-endian float |
| 4 | `hkVector4`: 4 floats (16 bytes) |
| 9 | embedded struct (`typeName`), serialized as a generic object with bitmap |
| 18 (0x12) | array of type 2 (varint) |
| 25 (0x19) | array of struct (`typeName`) |
| 26 (0x1A) | array of strings |
| 33 (0x21) | fixed array of `extra` u8 |
| 35 (0x23) | fixed array of `extra` floats |

### 8.3 Runtime layout (used for the live dump)

64-bit, `hkArray = {void* ptr; int size; int capacityAndFlags;}`.

```
hkpBvCompressedMeshShape:
  +48  float convexRadius
  +52  u8 weldingType
  +53  bool hasPerPrimitiveCollisionFilterInfo
  +54  bool hasPerPrimitiveUserData
  +56  hkArray<u32> collisionFilterInfoPalette
  +72  hkArray<u32> userDataPalette
  +88  hkArray<string> userStringPalette
  +112 hkpBvCompressedMeshShapeTree tree   (160 bytes)

tree (= hkcdStaticMeshTree<...>):
  +0   hkArray<Codec3Axis5> nodes        (5-byte nodes)
  +16  hkAabb domain                     (min[4] max[4])
  +48  int32 numPrimitiveKeys
  +52  int32 bitsPerKey
  +56  uint32 maxKeyValue
  +64  hkArray<Section> sections
  +80  hkArray<Primitive> primitives     (4 bytes: u8 indices[4])
  +96  hkArray<u16> sharedVerticesIndex
  +112 hkArray<u32> packedVertices
  +128 hkArray<u64> sharedVertices       (21/21/22-bit quantised)
  +144 hkArray<DataRun> primitiveDataRuns

Section (96 bytes):
  +0  hkArray<Codec3Axis4> nodes         (4-byte nodes)
  +16 hkAabb domain
  +48 float codecParms[6]  = [minX,minY,minZ, scaleX,scaleY,scaleZ]
  +72 u32 firstPackedVertex
  +76 u32 sharedVertices.data
  +80 u32 primitives.data
  +84 u32 dataRuns.data
  +88 u8 numPackedVertices
  +89 u8 numSharedIndices
  +90 u16 leafIndex
  +92 u8 page, +93 flags, +94 layerData, +95 unusedData
```

### 8.4 Mesh decode (validated)

* A section owns the next `(nodes.size + 1) / 2` entries of the global
  `primitives` array, in section order.  This sum equals the primitive count
  exactly (e.g. block 2: 36+84+73+111+47+121 = 472) and agrees with the
  `primitiveDataRuns` counts.
* Each primitive is four **local** vertex indices.  For a section:
  * `local < numPackedVertices` -> `packedVertices[firstPackedVertex + local]`
  * otherwise -> `sharedVertices[ sharedVerticesIndex[sharedBase + local -
    numPackedVertices] ]`, where `sharedBase` is the running sum of previous
    sections' `numSharedIndices`.
* Packed vertex (`u32`): `x=v&0x7FF`, `y=(v>>11)&0x7FF`,
  `z=(v>>22)&0x3FF`; `pos = codecParms.min + codecParms.scale * index`.
* Shared vertex (`u64`) is quantised over the **tree** domain with 21/21/22
  bits: `pos = domain.min + (domain.max-domain.min) * index / ((1<<bits)-1)`.
* `indices[3] == indices[2]` encodes a triangle; otherwise the primitive is a
  quad.
* `DE AD DE AD` is an unused sentinel primitive and is skipped.

### 8.5 Tool

```
python tango_collision_live.py --pid <EvilWithin pid> \
    --world dump/losing_grip/maps/root/chapter/losing_grip_on_ourselves/world \
    --out   dump/losing_grip/collision
```

It recovers each tagfile's overall AABB from the extracted `world`, scans the
running process for the exact 32-byte `min vec4 + max vec4` pattern, and reads
the live `hkArray`s.  A hit at `domain` gives `tree = domain - 16`,
`shape = tree - 112`.

Also:

```
python tango_collision_svg.py dump.json walls.svg --walls-only
```

`tango_collision_svg.py` renders a top-down SVG with walls (mostly-horizontal
normals) brighter than floors.

### 8.6 Outputs for `losing_grip_on_ourselves`

`dump/losing_grip/collision/`:

| file | contents |
|---|---|
| `dump.json` | raw live arrays for blocks 0..7 |
| `collision.obj` | all 8 parts (2,089 verts, 1,304 faces) |
| `collision.ply` | same, ASCII PLY |
| `walls_topdown.svg` | top view, walls highlighted |
| `all_topdown.svg` | top view, floors + walls |

Block domains:

| block | domain min | domain max | notes |
|---:|---|---|---|
| 0 | (-2476.0, -2517.76, -870.24) | (2528.48, 2461.12, 1126.4) | huge world-bounds shell |
| 1 | (-929.63, -25.93, -3.78) | (724.0, 613.42, 61.44) | main geometry |
| 2 | (-877.41, -25.93, -3.2) | (715.28, 585.05, 61.44) | main geometry |
| 3 | (-877.54, 453.68, 27.12) | (808.91, 615.10, 53.28) | main geometry |
| 4 | (808.22, 596.74, 51.2) | (810.19, 602.94, 58.88) | small prop |
| 5 | (-882.48, 485.52, 25.84) | (-881.72, 486.48, 43.12) | small prop |
| 6 | (-855.92, 507.92, 25.92) | (-855.44, 510.16, 29.96) | small prop |
| 7 | (-876.88, 453.68, 26.92) | (-861.65, 497.17, 30.0) | small prop |

Runtime note: process PIDs change on restart; re-run the tool with the current
PID.  The shape addresses observed in this session were around
`0x27c0b407xxx`.

### 8.7 Offline tagfile decode (solved)

The tagfile is now parsed **without the game**.  The missing piece was that
arrays use a **column-major (struct-of-arrays) layout** and a small header:

```
array      := count:varint  header:u8  data
header 0x01  raw elements            (structs, fixed arrays)
header 0x08  signed-LEB128 integers   (u32/u16)
header 0x10  signed-LEB128 integers   (u64)
header 0x06  vectors, 3 floats each
```

Key consequences:

* an **array of structs** writes one present-member bitmap for the whole
  array, then each member as a column across all elements;
* a nested struct member (e.g. `hkAabb`) writes its own bitmap, then its
  members' columns;
* a nested array member (e.g. a section's `nodes`) is stored per element as
  `count / header / data` and the chunks are concatenated;
* `int32`, `uint8`, `float` and fixed arrays are raw columns;
* integers are stored as *signed 32/64-bit* values (`0xF3B44E2C` is encoded as
  a negative LEB).

Verified offline against the live shapes for **all 8 blocks**: `packedVertices`,
`sharedVertices` and `primitives` match byte-for-byte, and the exported OBJ is
identical to the live-derived one (2,089 verts, 1,304 faces).

Tool:

```
python tango_world_offline.py <world> <out_dir> [--blocks 1,2,3]
```

writes `collision_offline.obj`, `collision_offline.ply`,
`collision_offline_topdown.svg` and `offline_dump.json`.  Outputs for
`losing_grip` are in `dump/losing_grip/collision_offline/`.

Sections present only some members; note in particular that
`firstPackedVertex` (member 3), `numSharedIndices` (member 8) and the
`page/flags/layerData/unusedData` members (10-13) may be absent and default to
zero.

### 8.8 Block 1

Block 1 was missing from the early domain table.  Its domain is
`(-929.63, -25.93, -3.78) .. (724.0, 613.42, 61.44)`; it is the largest
geometry block (585 packed vertices, 546 primitives).  All 8 blocks are now
exported.
