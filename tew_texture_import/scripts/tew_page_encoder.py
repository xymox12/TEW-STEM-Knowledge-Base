"""Minimal encoder for the game's diffuse VT page segment.

The diffuse plane is the first codestream segment (page-header field ``+0x0a``)
and is a 6-block JPEG-XR-style macroblock: four Y blocks plus one Co and one Cg
block per 16x16 (4:2:0).  This module reproduces the game decoder's exact
inverse core transform (``FUN_1402e4df0``), its QP-derived dequantisation
(``FUN_1402e1f30`` / ``FUN_1402e1f60``), the zig-zag scan order and the AC
run/size Huffman tables.

Nothing here touches the game folder.  ``replace_diffuse`` only rewrites segment
0 of an in-memory record; the other segments, fallback colours and flags are
left byte-identical.
"""
import base64
import struct

import numpy as np

# Scan order from the decoder table DAT_1415b7b60 (natural index per scan index).
ZIGZAG = [
    0, 1, 8, 16, 9, 2, 3, 10, 17, 24, 32, 25, 18, 11, 4, 5, 12, 19, 26, 33, 40,
    48, 41, 34, 27, 20, 13, 6, 7, 14, 21, 28, 35, 42, 49, 56, 57, 50, 43, 36,
    29, 22, 15, 23, 30, 37, 44, 51, 58, 59, 52, 45, 38, 31, 39, 46, 53, 60, 61,
    54, 47, 55, 62, 63,
]

# Base quantisation matrices at DAT_1415b7870 (Y) and DAT_1415b78f0 (chroma).
BASE_VA = {"y": 0x1415B7870, "c": 0x1415B78F0}
# Huffman (counts, symbols) pairs.
HUFF_VA = {
    "y_dc": (0x1415B7FD0, 0x1415B7FE8),
    "y_ac": (0x1415B8020, 0x1415B8050),
    "c_dc": (0x1415B7FF8, 0x1415B8010),
    "c_ac": (0x1415B8038, 0x1415B8100),
}

# Exact 64x64 integer core-transform matrix measured from FUN_1402e4df0:
# column j is the 8x8 output (raster) for dequantised coefficient j = 2048.
_IDCT_T_B64 = (
    "AAFjAU4BLQEAAckAiwBHAGMB7QHQAaIBYwEXAcAAYgBOAdABtQGJAU4BBwG1AFwALQGiAYkBYgEtAe0AowBTAAABYwFOAS0B"
    "AAHJAIsARwDJABcBBwHtAMkAngBtADcAiwDAALUAowCLAG0ASwAmAEcAYgBcAFMARwA3ACYAEwAAAS0BiwC5/wD/nf6y/jf/"
    "YwGiAcAAnv+d/hP+MP7p/k4BiQG1AKT/sv4w/kv++f4tAWIBowCt/9P+Xv53/hP/AAEtAYsAuf8A/53+sv43/8kA7QBtAMn/"
    "N//p/vn+Yv+LAKMASwDa/3X/QP9L/5P/RwBTACYA7f+5/57/pP/J/wAByQB1/53+AP9HAE4BLQFjARcBQP8T/p3+YgDQAaIB"
    "TgEHAUv/MP6y/lwAtQGJAS0B7QBd/17+0/5TAIkBYgEAAckAdf+d/gD/RwBOAS0ByQCeAJP/6f43/zcABwHtAIsAbQC1/0D/"
    "df8mALUAowBHADcA2v+e/7n/EwBcAFMAAAFHALL+N/8AAS0Bdf+d/mMBYgAw/un+YwGiAUD/E/5OAVwAS/75/k4BiQFL/zD+"
    "LQFTAHf+E/8tAWIBXf9e/gABRwCy/jf/AAEtAXX/nf7JADcA+f5i/8kA7QCT/+n+iwAmAEv/k/+LAKMAtf9A/0cAEwCk/8n/"
    "RwBTANr/nv8AAbn/sv7JAAAB0/51/2MBYwGe/zD+FwFjAV7+QP/tAU4BpP9L/gcBTgF3/kv/0AEtAa3/d/7tAC0Bnv5d/6IB"
    "AAG5/7L+yQAAAdP+df9jAckAyf/5/p4AyQAT/5P/FwGLANr/S/9tAIsAXf+1/8AARwDt/6T/NwBHAK3/2v9iAAABN/91/2MB"
    "AP+5/04B0/5jAen+QP/tAZ3+nv/QAV7+TgH5/kv/0AGy/qT/tQF3/i0BE/9d/6IB0/6t/4kBnv4AATf/df9jAQD/uf9OAdP+"
    "yQBi/5P/FwE3/8n/BwET/4sAk/+1/8AAdf/a/7UAXf9HAMn/2v9iALn/7f9cAK3/AAHT/osARwAA/2MBsv7JAGMBXv7AAGIA"
    "nf7tATD+FwFOAXf+tQBcALL+0AFL/gcBLQGe/qMAUwDT/qIBd/7tAAAB0/6LAEcAAP9jAbL+yQDJABP/bQA3ADf/FwH5/p4A"
    "iwBd/0sAJgB1/8AAS/9tAEcArf8mABMAuf9iAKT/NwAAAZ3+TgHT/gABN/+LALn/YwET/tABXv5jAen+wACe/04BMP61AXf+"
    "TgH5/rUApP8tAV7+iQGe/i0BE/+jAK3/AAGd/k4B0/4AATf/iwC5/8kA6f4HARP/yQBi/20Ayf+LAED/tQBd/4sAk/9LANr/"
    "RwCe/1wArf9HAMn/JgDt/wABYwFOAS0BAAHJAIsARwAtAWoBagFiAS0B7QCjAFMAiwDAALUAowCLAG0ASwAmALn/nv+k/63/"
    "uf/J/9r/7f8A/53+sv7T/gD/N/91/7n/nf6W/pb+lv6d/un+QP+e/7L+MP5L/nf+sv75/kv/pP83/+n++f4T/zf/Yv+T/8n/"
    "AAEtAYsAuf8A/53+sv43/y0BYgGjAK3/0/6W/pb+E/+LAKMASwDa/3X/QP9L/5P/uf+t/9r/EwBHAGIAXAA3AAD/0/51/0cA"
    "AAFjAU4ByQCd/pb+QP9iAGMBagFqARcBsv53/kv/XABOAdABtQEHATf/E/+T/zcAyQAXAQcBngAAAckAdf+d/gD/RwBOAS0B"
    "LQHtAF3/lv7T/lMAagFiAYsAbQC1/0D/df8mALUAowC5/8n/JgBiAEcA7f+k/63/AP83/4sAYwEAAbn/sv7T/p3+6f7AAGoB"
    "YwGe/5b+lv6y/vn+tQDQAU4BpP9L/nf+N/9i/20AFwHJAMn/+f4T/wABRwCy/jf/AAEtAXX/nf4tAVMAlv4T/y0BYgFd/5b+"
    "iwAmAEv/k/+LAKMAtf9A/7n/7f9cADcAuf+t/yYAYgAA/7n/TgHJAAD/0/6LAGMBnf6e/2oBFwGd/pb+wABqAbL+pP+1AQcB"
    "sv53/rUA0AE3/8n/BwGeADf/E/9tABcBAAG5/7L+yQAAAdP+df9jAS0Brf+W/u0ALQGe/l3/agGLANr/S/9tAIsAXf+1/8AA"
    "uf8TAFwAyf+5/1MAJgCe/wD/RwBOATf/AP8tAYsAnf6d/mIAagHp/p3+agHAAJb+sv5cALUB+f6y/okBtQAw/jf/NwAHAWL/"
    "N//tAG0A6f4AATf/df9jAQD/uf9OAdP+LQET/13/agHT/q3/agGe/osAk/+1/8AAdf/a/7UAXf+5/zcAJgCe/0cAEwCk/1MA"
    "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"
)
IDCT_T = np.frombuffer(base64.b64decode(_IDCT_T_B64), "<i2").reshape(64, 64).astype(np.int64)


def _va2off(pe, va):
    base = pe.OPTIONAL_HEADER.ImageBase
    for s in pe.sections:
        if s.VirtualAddress + base <= va < s.VirtualAddress + base + s.SizeOfRawData:
            return s.PointerToRawData + (va - (s.VirtualAddress + base))
    raise ValueError("unmapped VA %#x" % va)


def load_game_tables(exe_path):
    """Read the Huffman tables and base quantisation matrices from the exe."""
    import pefile

    pe = pefile.PE(exe_path, fast_load=True)
    data = open(exe_path, "rb").read()
    huff = {}
    for name, (vc, vs) in HUFF_VA.items():
        oc = _va2off(pe, vc)
        counts = list(data[oc:oc + 17])
        total = sum(counts[1:17])
        os_ = _va2off(pe, vs)
        syms = list(data[os_:os_ + total])
        codes = {}
        code = 0
        idx = 0
        for length in range(1, 17):
            for _ in range(counts[length]):
                codes[syms[idx]] = (length, code)
                idx += 1
                code += 1
            code <<= 1
        huff[name] = codes
    base = {}
    for name, va in BASE_VA.items():
        o = _va2off(pe, va)
        base[name] = np.frombuffer(data[o:o + 128], "<i2").astype(np.int64)
    return huff, base


def qp_scale(qp):
    """FUN_1402e1f30: QP byte -> quantiser scale."""
    if qp < 1:
        return 5000
    if qp < 0x65:
        if qp < 0x32:
            return 5000 // qp
        return (100 - qp) * 2
    return 0


def quant_table(base, qp):
    """FUN_1402e1f60: QP-derived dequantisation table (64 ushort values)."""
    scale = qp_scale(qp)
    factor = ((scale * 0x8F5D) >> 16) + 2 * scale
    q = (np.asarray(base, np.int64) * factor) >> 16
    return np.clip(q, 1, 255).astype(np.int16)


class Writer:
    def __init__(self, huff):
        self.huff = huff
        self.bits = []

    def put(self, value, n):
        for i in range(n - 1, -1, -1):
            self.bits.append((value >> i) & 1)

    def sym(self, table, symbol):
        codes = self.huff[table]
        if symbol not in codes:
            raise ValueError("symbol %d not in %s" % (symbol, table))
        length, code = codes[symbol]
        self.put(code, length)

    def dc(self, table, value):
        s = 0 if value == 0 else int(abs(value)).bit_length()
        self.sym(table, s)
        if s:
            self.put(value if value > 0 else value + (1 << s) - 1, s)

    def ac(self, table, cq):
        run = 0
        for k in range(1, 64):
            v = int(cq[ZIGZAG[k]])
            if v == 0:
                run += 1
                continue
            while run >= 16:
                self.sym(table, 0xF0)
                run -= 16
            s = int(abs(v)).bit_length()
            self.sym(table, (run << 4) | s)
            self.put(v if v > 0 else v + (1 << s) - 1, s)
            run = 0
        if run:
            self.sym(table, 0)

    def bytes(self):
        out = bytearray((len(self.bits) + 7) // 8)
        for i, b in enumerate(self.bits):
            if b:
                out[i >> 3] |= 1 << (7 - (i & 7))
        return bytes(out)


def encode_planes(Y, Co, Cg, qp, huff, base):
    """Encode the three plane arrays (128x128 uint8) to a diffuse segment.

    Y/Co/Cg are the slot-1 channels: A, R, G.  Returns (segment_bytes, bits).
    """
    dqy = quant_table(base["y"], qp)
    dqc = quant_table(base["c"], qp)
    pinv_y = np.linalg.pinv(IDCT_T.astype(np.float64) * dqy[None, :])
    pinv_c = np.linalg.pinv(IDCT_T.astype(np.float64) * dqc[None, :])

    Yp = np.asarray(Y, np.int32) - 128
    Up = np.asarray(Co, np.int32)
    Vp = np.asarray(Cg, np.int32)
    yb, ub, vb = [], [], []
    for mb in range(64):
        mby, mbx = divmod(mb, 8)
        y0, x0 = mby * 16, mbx * 16
        for dy, dx in ((0, 0), (0, 8), (8, 0), (8, 8)):
            yb.append(Yp[y0 + dy:y0 + dy + 8, x0 + dx:x0 + dx + 8].reshape(-1))
        ub.append(Up[y0:y0 + 16, x0:x0 + 16].reshape(8, 2, 8, 2).mean((1, 3)).reshape(-1))
        vb.append(Vp[y0:y0 + 16, x0:x0 + 16].reshape(8, 2, 8, 2).mean((1, 3)).reshape(-1))

    yq = np.rint(2048.0 * (np.array(yb, np.float64) @ pinv_y.T)).astype(np.int64)
    uq = np.rint(2048.0 * (np.array(ub, np.float64) @ pinv_c.T)).astype(np.int64)
    vq = np.rint(2048.0 * (np.array(vb, np.float64) @ pinv_c.T)).astype(np.int64)

    w = Writer(huff)
    pred = {"y": 0, "u": 0, "v": 0}
    for mb in range(64):
        for bi in range(4):
            cq = yq[mb * 4 + bi]
            w.dc("y_dc", int(cq[0]) - pred["y"])
            pred["y"] = int(cq[0])
            w.ac("y_ac", cq)
        cq = uq[mb]
        w.dc("c_dc", int(cq[0]) - pred["u"])
        pred["u"] = int(cq[0])
        w.ac("c_ac", cq)
        cq = vq[mb]
        w.dc("c_dc", int(cq[0]) - pred["v"])
        pred["v"] = int(cq[0])
        w.ac("c_ac", cq)
    return w.bytes(), len(w.bits)


def encode_slot(slot, qp, huff, base):
    """slot: 128x128x4 uint8 [Co, Cg, 0, Y] -> diffuse segment bytes."""
    return encode_planes(slot[..., 3], slot[..., 0], slot[..., 1], qp, huff, base)


def encode_slot3(rgb, qp, huff, base):
    """Encode segment 4 (decoder slot 3, the coat's second albedo) from RGB.

    Segment 4 uses the same 4:2:0 block syntax as the diffuse, but the decoder
    converts YCoCg to RGB before writing slot 3 and the chroma inputs are
    **unbiased** (slot 1 stores Co/Cg + 128).  Proved on a coat page: re-encoding
    the decoded slot 3 at QP 100 and setting header byte 5 reproduces it at
    58.26 dB / max 3.
    """
    rgb = np.asarray(rgb, np.float64)
    R, G, B = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    Y = 0.25 * R + 0.5 * G + 0.25 * B
    Co = 0.5 * R - 0.5 * B
    Cg = -0.25 * R + 0.5 * G - 0.25 * B
    slot = np.zeros(rgb.shape[:2] + (4,), np.int16)
    slot[..., 0] = np.rint(Co)
    slot[..., 1] = np.rint(Cg)
    slot[..., 3] = np.rint(Y)
    return encode_planes(slot[..., 3], slot[..., 0], slot[..., 1], qp, huff, base)


def parse_segment(seg, huff, qp, base):
    """Parse a diffuse segment into 64 macroblocks of (component, coeffs)."""
    dq = {"y": quant_table(base["y"], qp), "u": quant_table(base["c"], qp),
          "v": quant_table(base["c"], qp)}

    class Bits:
        def __init__(self, data):
            self.data = data
            self.pos = 0

        def bit(self):
            if self.pos >= len(self.data) * 8:
                self.pos += 1
                return 0
            b = (self.data[self.pos >> 3] >> (7 - (self.pos & 7))) & 1
            self.pos += 1
            return b

        def read(self, n):
            v = 0
            for _ in range(n):
                v = (v << 1) | self.bit()
            return v

    dec = {}
    for name, codes in huff.items():
        rev = {}
        for sym, (ln, cd) in codes.items():
            rev.setdefault(ln, {})[cd] = sym
        dec[name] = rev

    def read_sym(bits, name):
        code = 0
        rev = dec[name]
        for length in range(1, 17):
            code = (code << 1) | bits.bit()
            hit = rev.get(length, {}).get(code)
            if hit is not None:
                return hit
        return None

    def signed(u, n):
        return 0 if n == 0 else (u - ((1 << n) - 1) if u < (1 << (n - 1)) else u)

    bits = Bits(seg)
    pred = {"y": 0, "u": 0, "v": 0}
    mbs = []
    for _ in range(64):
        blocks = []
        for comp, tdc, tac in (
            ("y", "y_dc", "y_ac"), ("y", "y_dc", "y_ac"),
            ("y", "y_dc", "y_ac"), ("y", "y_dc", "y_ac"),
            ("u", "c_dc", "c_ac"), ("v", "c_dc", "c_ac"),
        ):
            c = np.zeros(64, np.int64)
            s = read_sym(bits, tdc)
            pred[comp] += signed(bits.read(s), s)
            c[0] = pred[comp]
            idx = 1
            while idx < 64:
                a = read_sym(bits, tac)
                run, size = a >> 4, a & 0xF
                idx += run
                if size == 0:
                    if run != 0xF:
                        break
                else:
                    c[ZIGZAG[idx]] = signed(bits.read(size), size)
                idx += 1
            blocks.append((comp, c, dq[comp]))
        mbs.append(blocks)
    return mbs, bits.pos


def reconstruct_slot(mbs):
    """Model reconstruction of slot 1 from parsed coefficients (validation only)."""
    slot = np.zeros((128, 128, 4), np.uint8)
    for mb, blocks in enumerate(mbs):
        mby, mbx = divmod(mb, 8)
        y0, x0 = mby * 16, mbx * 16
        for bi, (comp, c, dq) in enumerate(blocks):
            blk = ((IDCT_T @ (c * dq) + 1024) >> 11).reshape(8, 8)
            if comp == "y":
                ys, xs = (y0 + (8 if bi >= 2 else 0), x0 + (8 if bi & 1 else 0))
                slot[ys:ys + 8, xs:xs + 8, 3] = np.clip(blk + 128, 0, 255)
            else:
                up = np.repeat(np.repeat(np.clip(blk, 0, 255), 2, 0), 2, 1)
                slot[y0:y0 + 16, x0:x0 + 16, 0 if comp == "u" else 1] = up
    return slot


def replace_diffuse(rec, seg):
    """Replace segment 0 in a page record, updating only field +0x0a."""
    old = struct.unpack_from(">H", rec, 0x28 + 0x0A)[0]
    body = bytearray(rec[:0x68] + seg + rec[0x68 + old:])
    struct.pack_into(">H", body, 0x28 + 0x0A, len(seg))
    pad = (-len(body)) % 0x40
    if pad:
        body += b"\x00" * pad
    return bytes(body)
