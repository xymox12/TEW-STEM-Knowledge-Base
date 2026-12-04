#!/usr/bin/env python3
"""Decode The Evil Within (2014) light-probe data ("LPP\\x04" .bmodel) for chapter 6.

Usage:  python3 light_probes.py [--evidence]
Reads   ../inputs/probe_re/*   (never modified)
Writes  probes.json, probes_topdown.png, probes_l1_arrows.png  (next to this script)

Coordinates: game Z-up. "render" units / 128 = "local" map units. Everything in the
LPP file is BIG-endian.

LPP v4 layout (verified against the exe writer at 0x1402204b0 / 0x140221820 and
against the data: every byte of the 112,664-byte file is accounted for):
  u32 BE  magic            "LPP\\x04"
  u32 BE  numBatches       (23)
  numBatches x batch:
      f32 BE[9]  basis     row-major 3x3 box orientation (identity in every batch)
      f32 BE[3]  centre    box centre, render units
      f32 BE[3]  half      box half-extents along the basis axes, render units
      u32 BE     count
      count x probe (60 bytes):
          f32 BE[3]  position, render units
          f32 BE[12] SH: 3 colour channels (R,G,B) x 4 coeffs (L0, then 3 L1 terms)
  f32 BE   trailing float = 1.0 (0x3f800000); the exe writer emits it after the last batch
           (0x140220885: movss from a constant) - likely a global scale; 1.0 here
"""
import glob, json, os, re, struct, sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))


def _arg(flag, default):
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


# CLI (all optional):
#   --pkg  PATH\<map>.tangoresource  extract the LPP + probe-area volumes from the package into --probe-dir
#   --map  NAME                      chapter map name (default losing_grip_on_ourselves)
#   --probe-dir DIR                  folder with the extracted resources (default ../inputs/probe_re)
#   --lights PATH                    lights.json from build_lights.py (probe-area entities)
#   --out-dir DIR                    where probes.json and the PNGs go (default: this folder)
MAP = _arg('--map', 'losing_grip_on_ourselves')
IN = os.path.join(HERE, '..', 'inputs')
PR = _arg('--probe-dir', os.path.join(IN, 'probe_re'))
LIGHTS = _arg('--lights', os.path.join(IN, 'lights.json'))
OUT = _arg('--out-dir', HERE)
PFX = 'maps__root__chapter__%s__' % MAP
LPP = os.path.join(PR, PFX + '_area1.bmodel')


def extract_from_package(pkg_path):
    """Write the LPP probe block and *probearea* meshes into PR.

    Name-pool fix: the LPP payload is `maps/root/chapter/<map>/<map>.areaprobe`
    (the old `_area1.bmodel` name was a mis-labelled alias; `_area1.bmodel` is a
    16-byte stub now).
    """
    import re
    sys.path.insert(0, HERE)
    import tango_extract
    p = tango_extract.Package(pkg_path)
    os.makedirs(PR, exist_ok=True)
    n = 0
    for i, (a, _o, _c, _u) in enumerate(p.entries):
        nm = p.name_of(a).replace('\\', '/')
        low = nm.lower()
        if not low.startswith('maps/root/chapter/%s/' % MAP.lower()):
            continue
        want = (low.endswith('.bmodel') and
                ('_area' in low or 'probearea' in low))
        if low.endswith('.areaprobe') and p.payload(i)[:4] == b'LPP\x04':
            want = True
        if want:
            open(os.path.join(PR, re.sub(r'[^A-Za-z0-9._-]+', '__', nm)), 'wb').write(p.payload(i))
            n += 1
    print('extracted', n, 'probe resources to', PR)


def find_lpp():
    """The probe file: any extracted resource whose payload starts with LPP\\x04."""
    if os.path.isdir(PR):
        cands = [LPP] + [os.path.join(PR, f) for f in sorted(os.listdir(PR))]
        for p in cands:
            if not os.path.isfile(p):
                continue
            try:
                with open(p, 'rb') as fh:
                    if fh.read(4) == b'LPP\x04':
                        return p
            except OSError:
                pass
    return LPP


S = 128.0   # render units per local unit


# ----------------------------------------------------------------------------- parsing
def parse_lpp(path=None):
    path = path or find_lpp()
    d = open(path, 'rb').read()
    assert d[:4] == b'LPP\x04', d[:4]
    nb = struct.unpack('>I', d[4:8])[0]
    o, batches = 8, []
    for i in range(nb):
        basis = np.frombuffer(d[o:o + 36], '>f4').astype(float).reshape(3, 3); o += 36
        centre = np.frombuffer(d[o:o + 12], '>f4').astype(float); o += 12
        half = np.frombuffer(d[o:o + 12], '>f4').astype(float); o += 12
        n = struct.unpack('>I', d[o:o + 4])[0]; o += 4
        rec = np.frombuffer(d[o:o + n * 60], '>f4').astype(float).reshape(n, 15); o += n * 60
        batches.append(dict(index=i, basis=basis, centre=centre, half=half,
                            pos=rec[:, :3], sh=rec[:, 3:].reshape(n, 3, 4)))
    tail = d[o:]
    return batches, tail


def lmb_bbox(path):
    """vertex bbox (render units, entity-local) of an LMB mesh"""
    d = open(path, 'rb').read()
    assert d[:4] == b'\x18LMB'
    ns = struct.unpack('>I', d[8:12])[0]; o = 12; V = []
    for _ in range(ns):
        nl = struct.unpack('<I', d[o:o + 4])[0]; o += 4 + nl
        _m, vc, ic, _f = struct.unpack('>4I', d[o:o + 16]); o += 16 + 40
        V.append(np.frombuffer(d[o:o + vc * 32], np.dtype([('p', '>f4', 3), ('r', 'u1', 20)]))['p'].astype(float))
        o += vc * 32 + ic * 2 + 32
    V = np.vstack(V)
    return V.min(0), V.max(0)


def load_volumes():
    rows = json.load(open(LIGHTS))
    ents = {l['name']: l for l in rows
            if l.get('type') == 'probe_area'
            or l.get('class') == 'idLightProbeArea'
            or 'probearea' in l['name'].lower()}
    meshes = {}
    for f in glob.glob(os.path.join(PR, PFX + '*probearea*.bmodel')):
        nm = os.path.basename(f)[len(PFX):-len('.bmodel')]
        meshes[nm] = lmb_bbox(f)
    return ents, meshes


def associate(batches, ents, meshes):
    """Find the probe-area entity (+ authored volume mesh) for every batch.
    batch box == entity origin + mesh bbox  (centre) and mesh half-extents (half).
    NOTE the mesh file named ..._probearea_K holds the volume of entity ..._probearea_(K+1)."""
    en = list(ents)
    O = np.array([ents[n]['origin_render'] for n in en])
    for b in batches:
        best = None
        for mn, (lo, hi) in meshes.items():
            if np.abs((hi - lo) / 2 - b['half']).max() > 0.6:
                continue
            off = (lo + hi) / 2
            dist = np.linalg.norm(O + off - b['centre'], axis=1)
            j = int(dist.argmin())
            if best is None or dist[j] < best[0]:
                best = (float(dist[j]), en[j], mn)
        if best and best[0] < 1.0:
            b['entity'], b['mesh'], b['assoc'] = best[1], best[2], 'exact (entity origin + mesh centre, mesh half-extent)'
            # The shipped volume file ..._probearea_K is the volume of entity
            # ..._probearea_(K+1) (verified on chapter 6: 18 fort batches, every
            # file index one lower).  Label it with the entity it belongs to and
            # keep the real file name separately.
            em = re.search(r"probearea_(\d+)$", best[1])
            mm = re.search(r"probearea_(\d+)$", best[2] or "")
            if em and mm and int(em.group(1)) == int(mm.group(1)) + 1:
                b['mesh_file'] = best[2]
                b['mesh'] = best[2][:mm.start(1)] + em.group(1)
                b['assoc'] += (" (file %s; the volume-file index is one lower than the entity)"
                               % best[2])
        else:
            dist = np.linalg.norm(O - b['centre'], axis=1); j = int(dist.argmin())
            b['entity'], b['mesh'] = en[j], None
            b['assoc'] = 'nearest entity origin (%.0f render units away); volume mesh file not supplied' % dist[j]
        b['region'] = 'market' if b['entity'].startswith('market') else 'fort'
    # which batches re-use the positions of other (smaller) batches?
    keys = [{tuple(np.round(p, 2)) for p in b['pos']} for b in batches]
    for i, b in enumerate(batches):
        sub = [j for j in range(len(batches)) if j != i and keys[j] and keys[j] <= keys[i] | set()
               and len(keys[j]) < len(keys[i])]
        cov = [j for j in range(len(batches)) if j != i and len(keys[i] & keys[j]) > 0
               and len(keys[j]) <= len(keys[i]) and b['half'].max() > batches[j]['half'].max()]
        b['same_positions_as'] = cov
        b['role'] = 'parent' if cov and b['half'].max() > 700 else 'leaf'


# ----------------------------------------------------------------------------- conventions
def dir_to_light_game(sh):
    """Best-supported reading of the L1 triple (see probe_format.md; z sign weakly supported).
    sh: (...,3,4) -> (...,3) luminance-weighted dominant direction, game Z-up axes."""
    l1 = np.einsum('c,...ck->...k', [0.3, 0.59, 0.11], sh[..., 1:])
    return np.stack([l1[..., 2], -l1[..., 0], -l1[..., 1]], -1)


def to_three_sh(sh, scale=1.0):
    """(3,4) stored coefficients -> three.js SphericalHarmonics3 array (9 x RGB, Y-up),
    ASSUMING stored = polynomial form  L(n) = c0 + c.n  (unit basis), then multiplying in the
    real-SH constants three expects (radiance coefficients incl. Y00, Y1m).  L2 bands = 0.
    Game (x,y,z) -> three (x,z,-y)."""
    out = np.zeros((9, 3))
    for c in range(3):
        c0, c1, c2, c3 = sh[c]
        dirg = np.array([c3, -c1, -c2])            # game axes, toward-light reading
        dx, dy, dz = dirg[0], dirg[2], -dirg[1]    # three axes
        out[0, c] = c0 / 0.282095
        out[1, c] = dy / 0.488603                  # Y1,-1 ~ y
        out[2, c] = dz / 0.488603                  # Y1,0  ~ z
        out[3, c] = dx / 0.488603                  # Y1,1  ~ x
    return out * scale


# ----------------------------------------------------------------------------- export
def export_json(batches, path):
    def r(a, n=5):
        return np.round(np.asarray(a, float), n).tolist()
    out = dict(
        format='LPP v4 light probes, The Evil Within, chapter "losing_grip_on_ourselves" (area1)',
        units='position_local = render / 128, game Z-up. volume.*_render in render units.',
        sh_convention=('sh_rgb[i][channel R,G,B][k]: k=0 DC (always >0), k=1..3 the three L1 terms in FILE order. '
                       'Stored as written by the game (no rescaling). Working reading: polynomial form '
                       'L(n)=c0+c.n, order (Y1-1,Y10,Y11)~(y,z,x) with sign flip, i.e. dir_to_light_game=(c3,-c1,-c2). '
                       'See probe_format.md; axis assignment of x,y medium confidence, z and absolute scale low.'),
        fileroom_covered=False,
        batches=[])
    for b in batches:
        p = b['pos'] / S
        out['batches'].append(dict(
            batch=b['index'], region=b['region'], role=b['role'], entity=b['entity'], mesh=b['mesh'],
            mesh_file=b.get('mesh_file'),
            association=b['assoc'], same_positions_as_batches=b['same_positions_as'],
            volume=dict(basis=r(b['basis'], 4), centre_render=r(b['centre'], 2), half_render=r(b['half'], 2),
                        centre_local=r(b['centre'] / S, 3), half_local=r(b['half'] / S, 3),
                        min_local=r((b['centre'] - b['half']) / S, 3), max_local=r((b['centre'] + b['half']) / S, 3)),
            probe_bbox_local=dict(min=r(p.min(0), 3), max=r(p.max(0), 3)),
            count=len(p),
            dc_mean_rgb=r(b['sh'][:, :, 0].mean(0), 5),
            positions_local=r(p, 4),
            sh_rgb=r(b['sh'], 5)))
    json.dump(out, open(path, 'w'), separators=(',', ':'))


# ----------------------------------------------------------------------------- pictures
def colour(dc, ref):
    """DC (linear RGB) -> display sRGB, exposure so that `ref` maps to ~0.8"""
    x = np.clip(dc / ref * 0.8, 0, None)
    x = x / (1 + 0.0 * x)
    x = np.clip(x, 0, 1) ** (1 / 2.2)
    return x


def draw(batches, ents, png, arrows=False):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib.patches import Rectangle
    allp = np.vstack([b['pos'] for b in batches]); alldc = np.vstack([b['sh'][:, :, 0] for b in batches])
    ref = np.percentile(alldc.mean(1), 97)
    fig = plt.figure(figsize=(17, 10.5), facecolor='#101114')
    gs = fig.add_gridspec(2, 2, width_ratios=[1.25, 1], height_ratios=[1, 0.62], hspace=0.16, wspace=0.12)
    axF = fig.add_subplot(gs[:, 0]); axM = fig.add_subplot(gs[0, 1]); axG = fig.add_subplot(gs[1, 1])
    for ax in (axF, axM, axG):
        ax.set_facecolor('#08090b'); ax.set_aspect('equal')
        for s in ax.spines.values(): s.set_color('#444')
        ax.tick_params(colors='#9aa')
    for reg, ax, title in (('fort', axF, 'fort / chapter main area (18 batches)'),
                           ('market', axM, 'market underground (5 batches)')):
        bs = [b for b in batches if b['region'] == reg]
        for b in sorted(bs, key=lambda b: -b['half'].max()):
            c, h = b['centre'] / S, b['half'] / S
            ax.add_patch(Rectangle((c[0] - h[0], c[1] - h[1]), 2 * h[0], 2 * h[1], fill=False,
                                   ec='#6aa6ff' if b['role'] == 'parent' else '#c9a46a',
                                   ls='--' if b['role'] == 'parent' else '-', lw=1.0, alpha=.8))
            ax.text(c[0] - h[0] + .3, c[1] + h[1] - .3, 'b%d' % b['index'], color='#fff', fontsize=7, va='top', alpha=.85)
        leafs = [b for b in bs if b['role'] == 'leaf'] or bs
        P = np.vstack([b['pos'] for b in leafs]) / S; DC = np.vstack([b['sh'][:, :, 0] for b in leafs])
        ax.scatter(P[:, 0], P[:, 1], c=colour(DC, ref), s=26, edgecolors='none', zorder=3)
        if arrows:
            D = dir_to_light_game(np.vstack([b['sh'] for b in leafs]))
            n = np.linalg.norm(D[:, :2], axis=1, keepdims=True) + 1e-9
            lum = DC @ [.3, .59, .11]
            ax.quiver(P[:, 0], P[:, 1], (D[:, 0] / n[:, 0]) * 0.9, (D[:, 1] / n[:, 0]) * 0.9,
                      angles='xy', scale_units='xy', scale=1, color='w', width=0.0022, alpha=.6, zorder=4)
        ax.set_title(title, color='#ddd', fontsize=11)
        lo = np.min([b['centre'][:2] / S - b['half'][:2] / S for b in bs], 0); hi = np.max([b['centre'][:2] / S + b['half'][:2] / S for b in bs], 0)
        ax.set_xlim(lo[0] - 3, hi[0] + 3); ax.set_ylim(lo[1] - 3, hi[1] + 3); ax.grid(color='#222', lw=.5)
        ax.set_xlabel('local x', color='#9aa'); ax.set_ylabel('local y', color='#9aa')
    # locator: whole chapter incl. fileroom
    axG.set_title('locator: fileroom vs every probe-area entity (local units)', color='#ddd', fontsize=11)
    for n, e in ents.items():
        o = np.array(e.get('origin_local') or (np.asarray(e['origin_render'], float) / S))
        col = '#c9a46a' if n.startswith('fort') else ('#6aa6ff' if n.startswith('market') else '#c06ad8')
        axG.scatter(o[0], o[1], s=14, c=col, marker='o' if n.startswith(('fort', 'market')) else 's', zorder=3)
    axG.scatter(P[:0, 0], P[:0, 1])
    for b in batches:
        axG.scatter(b['pos'][:, 0] / S, b['pos'][:, 1] / S, s=1.5, c='#ffd27a', zorder=2)
    axG.add_patch(Rectangle((-10, -1), 11.5, 10.5, fill=True, fc='#3fe07a', ec='#3fe07a', alpha=.9, zorder=4))
    axG.annotate('opening fileroom\nx -10..1.5, y -1..9.5\nNO probes', (0, 5), (60, -80), color='#3fe07a', fontsize=9,
                 arrowprops=dict(arrowstyle='-', color='#3fe07a'))
    axG.annotate('fort batches', (-360, 160), (-300, -70), color='#c9a46a', fontsize=9)
    axG.annotate('market batches', (285, 235), (150, 150), color='#6aa6ff', fontsize=9)
    axG.annotate('st22 entities\n(no LPP data here)', (110, -175), (-60, -260), color='#c06ad8', fontsize=9)
    axG.grid(color='#222', lw=.5); axG.set_xlabel('local x', color='#9aa')
    axG.autoscale()
    fig.suptitle('The Evil Within chapter 6 - decoded light probes (top-down). Colour = DC term (linear, gamma 2.2, white ~ p97 = %.3f); '
                 'solid = leaf volumes, dashed blue = parent volumes' % ref, color='#eee', fontsize=12, y=0.955)
    fig.savefig(png, dpi=100, facecolor=fig.get_facecolor(), bbox_inches='tight')


# ----------------------------------------------------------------------------- evidence (optional)
def evidence(batches, ents):
    leafs = [b for b in batches if b['role'] == 'leaf']
    A = np.vstack([b['sh'] for b in batches]); dc = A[:, :, 0]
    print('probes', sum(len(b['pos']) for b in batches), ' DC<=0:', int((dc <= 0).sum()))
    r = np.linalg.norm(A[:, :, 1:], axis=2) / np.maximum(dc, 1e-9)
    m = dc > 0.02
    print('|L1|/DC (DC>0.02) percentiles 50/90/99/max', np.percentile(r[m], [50, 90, 99]).round(2), r[m].max().round(2))
    rng = np.random.default_rng(1); nn = []; rnd = []
    for b in leafs:
        P = b['pos']; l = np.log(b['sh'][:, :, 0].mean(1) + 1e-3)
        for j in range(len(P)):
            d = np.linalg.norm(P - P[j], axis=1); d[j] = 1e9; k = d.argmin()
            if d[k] < 200: nn.append(abs(l[j] - l[k])); rnd.append(abs(l[j] - l[rng.integers(len(P))]))
    print('smoothness: median |dlog DC| nearest neighbour %.3f vs random in-batch pair %.3f (n=%d)' % (np.median(nn), np.median(rnd), len(nn)))
    for b in batches:
        print(' batch %2d %-7s n=%3d  mean DC RGB %s' % (b['index'], b['region'], len(b['pos']), np.round(b['sh'][:, :, 0].mean(0), 4)))
    allp = np.vstack([b['pos'] for b in batches])
    fc = np.array([-544, 544, 90.0])
    print('nearest probe to fileroom centre: %.0f render = %.0f local' % (np.linalg.norm(allp - fc, axis=1).min(), np.linalg.norm(allp - fc, axis=1).min() / S))
    d = [(np.linalg.norm(np.array(e['origin_render']) - fc) / S, n) for n, e in ents.items()]
    print('nearest probe-area ENTITY to fileroom:', sorted(d)[:2])
    # pairwise gradient test of L1 axes
    import itertools
    D = []; L = []; y = []; bt = []
    for b in leafs:
        P = b['pos']; lum = b['sh'][:, :, 0] @ [.3, .59, .11]; l1 = np.einsum('c,pck->pk', [.3, .59, .11], b['sh'][:, :, 1:])
        for j in range(len(P)):
            for k in range(j + 1, len(P)):
                dd = P[k] - P[j]; n = np.linalg.norm(dd); md = (lum[j] + lum[k]) / 2
                if 20 < n < 180 and md > .01:
                    D.append(dd / 100); L.append((l1[j] + l1[k]) / 2 / md); y.append((lum[k] - lum[j]) / md); bt.append(b['index'])
    D, L, y, bt = map(np.array, (D, L, y, bt)); ok = np.abs(y) < 1.5
    res = []
    for perm in itertools.permutations(range(3)):
        for sg in itertools.product([1, -1], repeat=3):
            f = (D * (L[:, list(perm)] * np.array(sg))).sum(1)
            res.append((np.corrcoef(f[ok], y[ok])[0, 1], perm, sg))
    res.sort(key=lambda t: -t[0])
    print('L1 axis test (corr of d.v with relative DC change over neighbour pairs), top 3 of 48 signed perms (perm indexes L1 idx 0..2 = file k=1..3):')
    for c, p, s in res[:3]: print('   %.3f perm=%s sign=%s' % (c, p, s))
    print('   worst %.3f' % res[-1][0])


if __name__ == '__main__':
    if '--pkg' in sys.argv:
        extract_from_package(_arg('--pkg', ''))
    os.makedirs(OUT, exist_ok=True)
    batches, tail = parse_lpp()
    ents, meshes = load_volumes()
    associate(batches, ents, meshes)
    print('batches', len(batches), 'probes', sum(len(b['pos']) for b in batches), 'trailing bytes', tail.hex())
    export_json(batches, os.path.join(OUT, 'probes.json'))
    draw(batches, ents, os.path.join(OUT, 'probes_topdown.png'))
    draw(batches, ents, os.path.join(OUT, 'probes_l1_arrows.png'), arrows=True)
    if '--evidence' in sys.argv:
        evidence(batches, ents)

