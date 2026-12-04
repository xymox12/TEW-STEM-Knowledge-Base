#!/usr/bin/env python3
"""envarea_records.py -- decode idEnvArea (45) and idEnvironment (18) save records of The Evil Within.

Method (same as light_format.md): member tables from EvilWithin.exe's reflection data.
  * idEnvArea has super-class idLight and the same instance size (0x5f0) -> it adds NO members of its own.
    The saved (flags 0x200000/0x300000) member dump is therefore the idLight member dump (light_records.py):
        lightColor, lightRadius, lightCenter, ..., envEffectsDecl (ResourcePtr<const idDeclEnv>, offset 1288), ...
    The anchor O = (end of entityDef string "environment/envarea") + 424 is the lightOrientation matrix, as for lights.
  * idEnvironment (func/environment, super idEntity, size 0x3f0): only saved member is
        envEffectsDecl  ResourcePtr<const idDeclEnv> @1000 (flags 0x300000); isLoadActivate @992 is not saved.
    The record is the generic idEntity dump followed by the ResourcePtr  (00, str "env", str decl-name), then layer strings.
Usage: python3 envarea_records.py [records.bin records.json] > envarea.json
"""
import json, math, re, struct, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import light_records as L

SCALE = 128.0
HERE = os.path.dirname(os.path.abspath(__file__))
# usage: envarea_records.py RECORDS.bin RECORDS.json [OUT.json]   (records from build_envareas.py)
BIN = sys.argv[1] if len(sys.argv) > 2 else os.path.join('dump', 'envarea_re', 'records.bin')
JS = sys.argv[2] if len(sys.argv) > 2 else os.path.join('dump', 'envarea_re', 'records.json')
OUT_JSON = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, 'envarea.json')


def env_fallback(s, start=0):
    m = re.search(rb'\x00\x03\x00\x00\x00env(.{4})', s[start:], re.S)
    if not m:
        return None
    p = start + m.end() - 4
    n = struct.unpack_from('<I', s, p)[0]
    if not 1 <= n <= 80:
        return None
    return {'type': 'env', 'name': s[p + 4:p + 4 + n].decode('latin-1')}


def aabb_of_obb(origin, axis, half):
    """world AABB of the oriented box (idMat3 rows = local axes in world)."""
    ext = [sum(abs(axis[r * 3 + c]) * half[r] for r in range(3)) for c in range(3)]
    return [[origin[c] - ext[c] for c in range(3)], [origin[c] + ext[c] for c in range(3)]]


def decode_envarea(s, r):
    o = L._name_end(s)
    m = re.search(rb'environm.{3,4}/envarea', s[o:o + 90])
    out = {'name': r['name'], 'class': 'idEnvArea', 'layers': r['layers'], 'origin_local': r['origin_local'],
           'axis': r['axis'], 'record_length': len(s), 'confidence': []}
    if not m:
        out['confidence'].append('entityDef string not found')
        return out
    out['entity_def'] = 'environment/envarea'
    if m.group() != b'environment/envarea':
        out['confidence'].append('entityDef string damaged in save (%r)' % m.group().decode())
    E = o + m.end()
    O = E + 424
    b = L.decode_light_block(s, O, r['axis'])
    out['env_decl'] = b['envEffectsDecl']
    out['env_decl_source'] = 'member envEffectsDecl'
    if b['_error'] and b['envEffectsDecl'] is None:
        fb = env_fallback(s, O)
        if fb:
            out['env_decl'] = fb; out['env_decl_source'] = 'pattern scan (member walk desynced: %s)' % b['_error']
            out['confidence'].append('walk desynced after lightType (record padded/damaged); env name recovered by scanning for ResourcePtr "env"')
    rad = b['lightRadius_render']
    out['lightColor_rgba'] = b['lightColor_rgba']
    out['lightRadius_render'] = rad
    out['lightCenter_render'] = b['lightCenter_render']
    out['lightOffset_render'] = b['lightOffset_render']
    out['lightOrientation'] = b['lightOrientation']
    out['isVolume'] = b['isVolume']
    out['volumePriority'] = b['volumePriority']
    out['volumeIntensity'] = b['volumeIntensity']
    out['volumeScale'] = b['volumeScale']
    out['volumeVisibleRange'] = b['volumeVisibleRange']
    out['maxVisibleRange'] = b['maxVisibleRange']
    out['environmentID'] = b['environmentID']
    out['lightType_raw'] = b['lightType_raw']
    out['startOff'] = b['startOff']
    out['noShadows'] = b['noShadows']
    out['damaged_fields'] = b['_damaged']
    if rad and all(math.isfinite(v) for v in rad):
        half = [v / SCALE for v in rad]
        out['half_extents_local_units'] = half   # along the entity's local axes (axis rows)
        out['aabb_world_local_units'] = aabb_of_obb(r['origin_local'], r['axis'], half)
    if not b['_damaged'] and not b['_error']:
        out['confidence'].append('high: layout identical to idLight, all fields sane')
    return out


def decode_environment(s, r):
    out = {'name': r['name'], 'class': 'idEnvironment', 'layers': r['layers'], 'origin_local': r['origin_local'],
           'axis': r['axis'], 'record_length': len(s), 'confidence': []}
    m = re.search(rb'\x00\x03\x00\x00\x00env', s)
    fb = env_fallback(s, 0x100)
    out['env_decl'] = fb
    if fb is None:
        out['confidence'].append('ResourcePtr not found (damaged)')
    else:
        out['confidence'].append('high: the only saved member of idEnvironment is envEffectsDecl')
    return out


def main():
    blob = open(BIN, 'rb').read()
    rows = json.load(open(JS))
    res = {'areas': [], 'environments': []}
    for r in rows:
        s = blob[r['offset_in_blob']:r['offset_in_blob'] + r['length']]
        if r['class'] == 'idEnvArea':
            res['areas'].append(decode_envarea(s, r))
        elif r['class'] == 'idEnvironment':
            res['environments'].append(decode_environment(s, r))
    return res


if __name__ == '__main__':
    res = main()
    json.dump(res, open(OUT_JSON, 'w'), indent=1)
    from collections import Counter
    print(len(res['areas']), 'envareas;', len(res['environments']), 'idEnvironment')
    c = Counter((a['env_decl'] or {}).get('name') for a in res['areas'])
    for k, v in c.most_common():
        print('  %3d  %s' % (v, k))
    c2 = Counter((a['env_decl'] or {}).get('name') for a in res['environments'])
    print('idEnvironment:', dict(c2))
