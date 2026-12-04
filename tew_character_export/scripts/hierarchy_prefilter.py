#!/usr/bin/env python3
"""Vectorized necessary-condition sieve for arbitrary preorder tree tables.

This module does not compare candidates to one expected hierarchy. It finds
windows that could encode *any* structurally plausible tree with the requested
node count. The downstream hierarchy validator remains authoritative.
"""
from __future__ import annotations

from collections.abc import Iterable

import numpy as np
import struct


SCALAR_FAMILIES = (
    "parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward",
    "depth", "subtree_size", "descendant_count",
    "subtree_end_inclusive", "subtree_end_exclusive",
)


class OffsetRanges:
    """Repeatable compact iterable of sorted integer offsets."""

    def __init__(self, ranges):
        self.ranges = tuple((int(a), int(b)) for a, b in ranges if b > a)

    def __iter__(self):
        for start, stop in self.ranges:
            yield from range(start, stop)

    def __len__(self):
        return sum(stop - start for start, stop in self.ranges)


def _merge_ranges(ranges):
    merged = []
    for start, stop in sorted(ranges):
        if stop <= start:
            continue
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], stop))
        else:
            merged.append((start, stop))
    return merged


def _append_index_runs(out, base, indices):
    """Append maximal half-open runs for sorted local indices."""
    if not len(indices):
        return
    cuts = np.flatnonzero(np.diff(indices) > 1) + 1
    starts = np.r_[0, cuts]
    ends = np.r_[cuts, len(indices)]
    for left, right in zip(starts, ends):
        out.append((base + int(indices[left]), base + int(indices[right - 1]) + 1))


def _dtype(width: int, endian: str, signed: bool):
    letter = {1: "i" if signed else "u", 2: "i" if signed else "u",
              4: "i" if signed else "u"}[width]
    return np.dtype(("<" if endian == "little" else ">") + letter + str(width))


def _limits(family: str, n: int):
    """Root/child domain bounds that every valid encoding must satisfy."""
    i = np.arange(n, dtype=np.int64)
    if family in ("parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward"):
        lo = np.zeros(n, dtype=np.int64)
        hi = np.maximum(i - 1, -1)
        if family == "parent_abs1":
            lo[1:] = 1
            hi[1:] = i[1:]
        elif family == "parent_rel_back":
            lo[1:] = -i[1:]
            hi[1:] = -1
        elif family == "parent_rel_forward":
            lo[1:] = 1
            hi[1:] = i[1:]
        # The root is a sentinel, handled separately.
        return lo, hi, None
    if family == "depth":
        lo = np.zeros(n, dtype=np.int64)
        if n > 1:
            lo[1:] = 1
        hi = i.copy()
        return lo, hi, 0
    if family == "subtree_size":
        return np.ones(n, dtype=np.int64), n - i, n
    if family == "descendant_count":
        return np.zeros(n, dtype=np.int64), n - i - 1, n - 1
    if family == "subtree_end_inclusive":
        return i.copy(), np.full(n, n - 1, dtype=np.int64), n - 1
    if family == "subtree_end_exclusive":
        return i + 1, np.full(n, n, dtype=np.int64), n
    raise ValueError(f"unsupported scalar family: {family}")


def _root_values(family: str, n: int, width: int, signed: bool):
    _lo, _hi, fixed = _limits(family, n)
    if fixed is not None:
        return (int(fixed),)
    if family in ("parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward"):
        if signed:
            return (-1, 0, 1)
        return (0, 1, (1 << (8 * width)) - 1)
    return (0,)


def _quick_anchors(values: np.ndarray, family: str, root_values):
    """Return columns with useful additional necessary constraints."""
    n = values.shape[1]
    if n < 2:
        return ()
    # Child 1 has only one possible parent for parent-index families. For
    # interval/depth families, child 1 has a narrow valid range. Check a few
    # early positions before the full vectorized domain pass.
    cols = [1]
    if n > 2:
        cols.append(2)
    if n > 5:
        cols.extend((n // 2, n - 1))
    return tuple(dict.fromkeys(cols))


def _root_mask(values: np.ndarray, family: str, n: int, width: int, signed: bool):
    if family in ("parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward"):
        return np.isin(values[:, 0], _root_values(family, n, width, signed))
    fixed = _limits(family, n)[2]
    return values[:, 0] == fixed


def _necessary_rows(values: np.ndarray, family: str, n: int, width: int, signed: bool):
    """Filter rows with necessary per-cell and local constraints."""
    mask = _root_mask(values, family, n, width, signed)
    if n <= 1:
        return mask
    lo, hi, _ = _limits(family, n)
    # Apply a handful of high-value constraints before evaluating every cell.
    cols = _quick_anchors(values, family, _root_values(family, n, width, signed))
    for col in cols:
        if family.startswith("parent_") and col == 1:
            expected = {"parent_abs0": 0, "parent_abs1": 1,
                        "parent_rel_back": -1, "parent_rel_forward": 1}[family]
            mask &= values[:, col] == expected
        else:
            mask &= (values[:, col] >= lo[col]) & (values[:, col] <= hi[col])
    if not np.any(mask):
        return mask
    # Check all node-local bounds and the one additional depth invariant in
    # one vector operation. Every valid tree encoding necessarily passes.
    selected = np.flatnonzero(mask)
    rows = values[selected]
    bounded = np.all((rows[:, 1:] >= lo[1:]) & (rows[:, 1:] <= hi[1:]), axis=1)
    if family == "depth":
        wide = rows.astype(np.int64, copy=False)
        bounded &= np.all(wide[:, 1:] <= wide[:, :-1] + 1, axis=1)
    mask[selected] = bounded
    return mask


def prefilter_scalar_windows(data: bytes | bytearray | memoryview, node_count: int, *,
                             families: Iterable[str] | None = None,
                             widths=(1, 2, 4), endians=("little", "big"),
                             signed_options=(True, False), start=0, stop=None,
                             chunk_rows=500_000, include_n_plus_one=True) -> dict:
    """Find necessary-condition offsets grouped by encoding/layout.

    Every output offset can contain a structurally plausible arbitrary tree;
    false positives are expected and must be validated downstream. The scan
    covers every byte alignment. N+1 candidates include a possible prefix or
    suffix pad around an N-cell table. Results are grouped by family, width,
    endian and signedness so callers can avoid cross-validating unrelated
    formats.
    """
    blob = data if isinstance(data, bytes) else bytes(data)
    n = int(node_count)
    if n < 1:
        raise ValueError("node_count must be positive")
    stop = len(blob) if stop is None else min(len(blob), int(stop))
    start = max(0, int(start))
    if stop < start:
        raise ValueError("stop must be >= start")
    families = tuple(families or SCALAR_FAMILIES)
    results = []
    for family in families:
        _limits(family, n)
        for width in widths:
            if width not in (1, 2, 4):
                continue
            for endian in endians:
                if endian not in ("little", "big"):
                    continue
                for signed in signed_options:
                    dtype = _dtype(width, endian, signed)
                    base_ranges = []
                    nbytes = n * width
                    last = stop - nbytes
                    if last < start:
                        continue
                    for chunk_start in range(start, last + 1, max(1, int(chunk_rows))):
                        rows = min(max(1, int(chunk_rows)), last - chunk_start + 1)
                        # A 2-D strided view represents every unaligned table
                        # start in this chunk without allocating the full matrix.
                        view = np.ndarray((rows, n), dtype=dtype, buffer=blob,
                                          offset=chunk_start, strides=(1, width))
                        keep = _necessary_rows(view, family, n, width, signed)
                        if np.any(keep):
                            _append_index_runs(base_ranges, chunk_start, np.flatnonzero(keep))
                    base_ranges = _merge_ranges(base_ranges)
                    window_ranges = list(base_ranges)
                    if include_n_plus_one:
                        # Suffix N+1 windows already start at each N-cell body;
                        # the downstream length check clips the tail boundary.
                        # Prefix layouts shift each body start back one cell.
                        for a, b in base_ranges:
                            first_body = max(a, start + width)
                            if b > first_body:
                                window_ranges.append((first_body - width, b - width))
                    window_ranges = _merge_ranges(window_ranges)
                    offsets = OffsetRanges(window_ranges)
                    results.append({
                        "family": family, "width": width, "endian": endian,
                        "signed": bool(signed), "count": n,
                        "offsets": offsets,
                        "offset_ranges": len(window_ranges),
                        "necessary_n_offsets": sum(b - a for a, b in base_ranges),
                        "candidate_offsets": len(offsets),
                    })
    return {"by_encoding": results, "stats": {
        "formats": len(results),
        "candidate_offsets_total": sum(row["candidate_offsets"] for row in results),
        "node_count": n,
    }}


def self_test():
    """Check that known valid arbitrary-tree encodings survive the sieve."""
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import hierarchy_validators as hv

    trees = ([None, 0, 1, 1, 0, 4, 4, 0], [None, 0, 0, 2, 2, 0, 5, 5])
    families = SCALAR_FAMILIES
    checked = 0
    for tree in trees:
        for family in families:
            for width, endian, signed in ((1, "little", True), (1, "big", False),
                                          (2, "little", True), (2, "big", False)):
                root = -1 if signed else 0
                try:
                    encode_family = "subtree_size" if family == "descendant_count" else family
                    raw = hv._encode_parent(tree, encode_family, width, endian, signed=signed,
                                            root_sentinel=root)
                    if family == "descendant_count":
                        fmt = {1: "b" if signed else "B", 2: "h" if signed else "H"}[width]
                        vals = [x - 1 for x in struct.unpack(("<" if endian == "little" else ">") + str(len(tree)) + fmt, raw)]
                        raw = struct.pack(("<" if endian == "little" else ">") + str(len(tree)) + fmt, *vals)
                except (ValueError, struct.error, OverflowError, AttributeError):
                    continue
                blob = b"\x9d\x00\xA5" + raw + b"\x77" + raw + b"\x13"
                result = prefilter_scalar_windows(blob, len(tree), families=(family,),
                                                  widths=(width,), endians=(endian,),
                                                  signed_options=(signed,), include_n_plus_one=False)
                offsets = result["by_encoding"][0]["offsets"]
                assert 3 in offsets and 4 + len(raw) in offsets, (family, width, endian, signed, offsets)
                exhaustive = hv.scan_bytes(blob, tree, encodings=[family], lengths=(len(tree),),
                                           widths=(width,), endians=(endian,),
                                           signed_options=(signed,), keep_best=None)
                retained = hv.scan_bytes(blob, tree, encodings=[family], lengths=(len(tree),),
                                         widths=(width,), endians=(endian,),
                                         signed_options=(signed,), candidate_offsets=offsets,
                                         keep_best=None)
                full_hits = {(r["byte_offset"], r["encoding"]) for r in exhaustive}
                sieve_hits = {(r["byte_offset"], r["encoding"]) for r in retained}
                assert full_hits <= sieve_hits, (family, full_hits, sieve_hits)
                # Also verify both prefix and suffix N+1 windows. The values
                # are legal pad/sentinel cells for the validator.
                padded = (b"\x9d\x00\xA5" + bytes(width) + raw +
                          b"\xff" * width + raw + bytes(width) + b"\x13")
                padded_offsets = set(prefilter_scalar_windows(
                    padded, len(tree), families=(family,), widths=(width,),
                    endians=(endian,), signed_options=(signed,),
                    include_n_plus_one=True)["by_encoding"][0]["offsets"])
                full_padded = hv.scan_bytes(padded, tree, encodings=[family],
                                            lengths=(len(tree) + 1,), widths=(width,),
                                            endians=(endian,), signed_options=(signed,),
                                            keep_best=None)
                kept_padded = hv.scan_bytes(padded, tree, encodings=[family],
                                            lengths=(len(tree) + 1,), widths=(width,),
                                            endians=(endian,), signed_options=(signed,),
                                            candidate_offsets=padded_offsets, keep_best=None)
                assert {(r["byte_offset"], r["node_offset"], r["encoding"]) for r in full_padded} <= {
                    (r["byte_offset"], r["node_offset"], r["encoding"]) for r in kept_padded
                }, (family, width, endian, signed, full_padded, kept_padded)
                checked += 1
    return {"valid_fixtures_retained": checked}


if __name__ == "__main__":
    import json
    print(json.dumps(self_test(), indent=2))
