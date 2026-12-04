#!/usr/bin/env python3
"""Read-only encoders and validators for candidate parent-tree arrays.

This module deliberately does not read game files.  Callers supply a bounded
byte string and the expected parent indices in preorder, with the root at
index 0 and each non-root parent represented by its 0-based node index.

The validator families are:

* ``parent_abs0`` / ``parent_abs1``: absolute parent indices, with sentinel
  variants for root.  ``parent_rel_back`` / ``parent_rel_forward``: signed
  relative distances from child to parent.
* ``depth``; ``subtree_size``; ``subtree_end_inclusive`` and
  ``subtree_end_exclusive``. Each uniquely recovers a tree when node order is
  preorder and the sequence is structurally valid.
* ``first_child_next_sibling_split`` and
  ``first_child_next_sibling_interleaved``: FCNS references, with configurable
  no-child/no-sibling sentinels.
* ``ancestor_mask``: for every node, a fixed-width row of words with exactly
  its strict ancestors set. ``child_mask``: one word per parent, with direct
  children set (only supported when N fits one word). These specify the tree.
* ``preorder_parentheses``: 1=open / 0=close balanced-parenthesis traversal;
  this specifies the preorder tree. Leaf/internal flags alone do not specify
  parentage and are intentionally not accepted as a hierarchy validator.

``scan_bytes`` tests every byte offset in the requested half-open range by
default (including unaligned values), and considers N and N+1 value layouts.
For N+1 it tests both a prefix and suffix extra cell; that cell must be one of
the encoding's allowed padding/sentinel values. Results are aggregated by
unique byte window so repeated constants and repeated candidate blocks do not
cause unbounded duplicate work or output.

Example::

    result = scan_bytes(blob, [None, 0, 1], encodings=["parent_abs0"],
                        widths=(1, 2, 4), endians=("little", "big"))
    for hit in result:
        print(hit["encoding"], hit["byte_offset"], hit["edges"], hit["score"])

No candidate establishes provenance or proves that the source field is a
parent table; this module only checks byte representations against a supplied
reference tree.
"""
from __future__ import annotations

import struct
from collections import Counter, OrderedDict
from typing import Iterable, Sequence


def _tree_order(parents: Sequence[int | None]) -> list[int]:
    children = _children(parents)
    order = []
    stack = [0]
    while stack:
        node = stack.pop()
        order.append(node)
        stack.extend(reversed(children[node]))
    return order


def _validate_tree(parents: Sequence[int | None], preorder: bool):
    n = len(parents)
    if not n or parents[0] is not None:
        return False, "root index 0 must be the sole root"
    roots = [i for i, p in enumerate(parents) if p is None]
    if roots != [0]:
        return False, "tree must have exactly one root at index 0"
    for child in range(1, n):
        p = parents[child]
        if p is None or p < 0 or p >= n or p == child:
            return False, f"invalid parent index for node {child}"
    order = _tree_order(parents)
    if len(order) != n:
        return False, "one or more nodes are unreachable from root"
    if len(set(order)) != n:
        return False, "parent links contain a cycle or repeated traversal"
    if preorder and order != list(range(n)):
        return False, "parent list is not a depth-first preorder tree"
    return True, None


def _normalize_expected(parent_indices: Sequence[int | None], preorder=True) -> list[int | None]:
    parents = list(parent_indices)
    if len(parents) < 1:
        raise ValueError("expected hierarchy must contain a root")
    if parents[0] not in (None, -1, 0):
        raise ValueError("root must be index 0 with parent None, -1, or 0")
    parents[0] = None
    n = len(parents)
    for child, parent in enumerate(parents[1:], 1):
        if not isinstance(parent, int) or parent < 0 or parent >= n or parent == child:
            raise ValueError("expected parents must be valid non-self indices")
    valid, why = _validate_tree(parents, preorder=preorder)
    if not valid:
        raise ValueError("invalid expected hierarchy: " + why)
    return parents


def _children(parents: Sequence[int | None]) -> list[list[int]]:
    out = [[] for _ in parents]
    for child, parent in enumerate(parents):
        if child and parent is not None:
            out[parent].append(child)
    return out


def _expected_depths(parents: Sequence[int | None]) -> list[int]:
    depths = [0] * len(parents)
    for child in range(1, len(parents)):
        depths[child] = depths[parents[child]] + 1  # type: ignore[index]
    return depths


def _expected_ends(parents: Sequence[int | None]) -> list[int]:
    """Inclusive last-descendant index for preorder nodes."""
    ends = list(range(len(parents)))
    stack: list[int] = []
    for i, depth in enumerate(_expected_depths(parents)):
        while len(stack) > depth:
            node = stack.pop()
            ends[node] = i - 1
        if len(stack) != depth:
            raise ValueError("expected hierarchy is not in depth-first preorder")
        stack.append(i)
    n = len(parents)
    while stack:
        ends[stack.pop()] = n - 1
    return ends


def _decode_parent_values(values: Sequence[int], spec: dict, n: int):
    family = spec["family"]
    node_offset = int(spec.get("node_offset", 0))
    is_fcns = family in ("first_child_next_sibling_split", "first_child_next_sibling_interleaved")
    if family == "ancestor_mask":
        bits = int(spec.get("word_bits", 0))
        required = n * ((n + bits - 1) // bits) if bits in (8, 16, 32) else -1
        if len(values) != required:
            return None, [f"ancestor_mask requires {required} words"]
        nodes = list(values)
    elif family == "child_mask":
        bits = int(spec.get("word_bits", 0))
        required = n if bits in (8, 16, 32) and n <= bits else -1
        if len(values) != required:
            return None, [f"child_mask requires {required} words"]
        nodes = list(values)
    elif family == "preorder_parentheses":
        if len(values) not in (2 * n, 2 * n + 1):
            return None, [f"preorder_parentheses requires 2N or 2N+1 bits, got {len(values)}"]
        if len(values) == 2 * n + 1:
            extra = values[0] if node_offset else values[-1]
            allowed = spec.get("extra_values", (0, -1, 0xFF, 0xFFFF, 0xFFFFFFFF))
            if extra not in allowed:
                return None, [f"extra flag {extra} is not an allowed pad/sentinel"]
            values = values[node_offset:node_offset + 2 * n]
        if any(v not in (0, 1) for v in values):
            return None, ["parenthesis flags must be 0 or 1"]
        parents = [None] * n
        stack = []
        opened = 0
        closed = 0
        for bit in values:
            if bit:
                if opened >= n:
                    return None, ["too many open flags"]
                node = opened
                opened += 1
                if stack:
                    parents[node] = stack[-1]
                stack.append(node)
            else:
                if not stack:
                    return None, ["close flag without matching open"]
                stack.pop()
                closed += 1
        if opened != n or closed != n or stack:
            return None, ["parenthesis traversal is unbalanced"]
        if parents[0] is not None or any(parents[i] is None for i in range(1, n)):
            return None, ["parenthesis traversal did not encode one rooted tree"]
        return parents, []
    else:
        if len(values) not in (n, n + 1) and not is_fcns:
            return None, [f"value count {len(values)} is not N or N+1 ({n})"]
        if is_fcns:
            nodes = list(values)
        elif len(values) == n:
            if node_offset != 0:
                return None, ["prefix/suffix node_offset requires an N+1 window"]
            nodes = list(values)
        else:
            if node_offset not in (0, 1):
                return None, ["node_offset must be 0 (extra suffix) or 1 (extra prefix)"]
            extra = values[0] if node_offset else values[-1]
            allowed = spec.get("extra_values", (0, -1, 0xFF, 0xFFFF, 0xFFFFFFFF))
            if extra not in allowed:
                return None, [f"extra cell {extra} is not an allowed pad/sentinel"]
            nodes = list(values[node_offset:node_offset + n])
    root_sentinels = set(spec.get("root_sentinels", (-1, 0)))
    parents: list[int | None] = [None] * n
    problems = []
    if family in ("parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward"):
        width = spec.get("width")
        if width and not spec.get("signed", True):
            root_sentinels.update((1 << (8 * width)) - 1 for x in tuple(root_sentinels) if x == -1)
        if nodes[0] not in root_sentinels:
            problems.append(f"root value {nodes[0]} is not a configured root sentinel")
        for child in range(1, n):
            value = nodes[child]
            if family == "parent_abs0":
                parent = value
            elif family == "parent_abs1":
                parent = value - 1
            elif family == "parent_rel_back":
                parent = child + value
            else:
                parent = child - value
            invalid = (parent < 0 or parent >= n or parent == child)
            if spec.get("preorder", True):
                invalid = invalid or parent >= child
            if invalid:
                problems.append(f"child {child} has non-preorder parent value {value}")
                continue
            parents[child] = parent
    elif family == "depth":
        if not spec.get("preorder", True):
            return None, ["depth encoding requires preorder node order"]
        base = int(spec.get("base", 0))
        nodes = [value - base for value in nodes]
        if nodes[0] != 0:
            problems.append("root depth does not match the configured base")
        stack: list[int] = [0]
        for child, depth in enumerate(nodes):
            if depth < 0 or depth > child:
                problems.append(f"invalid depth {depth} at node {child}")
                continue
            if child == 0:
                continue
            if depth < 1:
                problems.append(f"non-root node {child} has depth {depth}")
                continue
            if depth > len(stack):
                problems.append(f"depth jumps by more than one at node {child}")
                continue
            parent = stack[depth - 1]
            parents[child] = parent
            stack = stack[:depth]
            stack.append(child)
    elif family in ("subtree_size", "descendant_count", "subtree_end_inclusive", "subtree_end_exclusive"):
        if not spec.get("preorder", True):
            return None, ["subtree interval encoding requires preorder node order"]
        if family in ("subtree_size", "descendant_count"):
            sizes = [v if family == "subtree_size" else v + 1 for v in nodes]
            ends = [i + v - 1 for i, v in enumerate(sizes)]
            if any(v < 1 for v in sizes):
                problems.append("subtree size must be at least one")
        elif family == "subtree_end_inclusive":
            ends = [v - int(spec.get("index_base", 0)) for v in nodes]
        else:
            ends = [v - 1 - int(spec.get("index_base", 0)) for v in nodes]
        if not problems:
            if ends[0] != n - 1:
                problems.append("root subtree does not end at the final node")
            stack: list[int] = []
            for child, end in enumerate(ends):
                while stack and child > ends[stack[-1]]:
                    stack.pop()
                if end < child or end >= n:
                    problems.append(f"invalid subtree end {end} at node {child}")
                    continue
                if child:
                    if not stack:
                        problems.append(f"node {child} is outside root subtree")
                        continue
                    parents[child] = stack[-1]
                if stack and end > ends[stack[-1]]:
                    problems.append(f"crossing subtree interval at node {child}")
                stack.append(child)
    elif family in ("first_child_next_sibling_split", "first_child_next_sibling_interleaved"):
        if not spec.get("preorder", True):
            return None, ["FCNS encoding requires preorder node order"]
        if len(values) not in (2 * n, 2 * n + 1):
            return None, [f"FCNS requires 2N or 2N+1 values, got {len(values)}"]
        if len(values) == 2 * n + 1:
            extra = values[0] if node_offset else values[-1]
            allowed = spec.get("extra_values", (0, -1, 0xFF, 0xFFFF, 0xFFFFFFFF))
            if extra not in allowed:
                return None, [f"extra FCNS cell {extra} is not an allowed pad/sentinel"]
            nodes = list(values[node_offset:node_offset + 2 * n])
        none_values = set(spec.get("none_values", (-1, 0, n, n + 1, 0xFF, 0xFFFF, 0xFFFFFFFF)))
        if int(spec.get("index_base", 0)) == 1:
            # Slot value N is the real final named node in 1-based layouts;
            # N+1 is the first out-of-range value and can act as sentinel.
            none_values.discard(n)
            none_values.add(n + 1)
        if spec.get("width") and not spec.get("signed", True):
            none_values.update((1 << (8 * spec["width"])) - 1 for x in tuple(none_values) if x == -1)
        if family.endswith("split"):
            first, sibling = nodes[:n], nodes[n:]
        else:
            first, sibling = nodes[0::2], nodes[1::2]
        index_base = int(spec.get("index_base", 0))
        if index_base:
            first = [v if v in none_values else v - index_base for v in first]
            sibling = [v if v in none_values else v - index_base for v in sibling]
        if sibling[0] not in none_values:
            problems.append("root has a next-sibling pointer")
        owner = [-1] * n
        visiting = set()
        for p in range(n):
            c = first[p]
            if c in none_values:
                continue
            seen = set()
            while c not in none_values:
                if c < 0 or c >= n or c == 0 or c in seen or c in visiting:
                    problems.append(f"invalid/cyclic child-sibling chain at parent {p}")
                    break
                seen.add(c)
                visiting.add(c)
                if owner[c] != -1:
                    problems.append(f"node {c} appears under multiple parents")
                    break
                owner[c] = p
                c = sibling[c]
        for node in range(1, n):
            if owner[node] < 0:
                problems.append(f"node {node} is not reachable from root")
            else:
                parents[node] = owner[node]
    elif family == "ancestor_mask":
        bits = int(spec.get("word_bits", 0))
        if bits not in (8, 16, 32):
            return None, ["ancestor_mask word_bits must be 8, 16, or 32"]
        words = (n + bits - 1) // bits
        masks = []
        for node in range(n):
            mask = 0
            for word in range(words):
                mask |= nodes[node * words + word] << (word * bits)
            masks.append(mask)
        for node, mask in enumerate(masks):
            if node == 0:
                if mask:
                    problems.append("root ancestor mask is nonzero")
                continue
            prior = [a for a in range(n) if (mask >> a) & 1]
            if not prior:
                problems.append(f"node {node} has no ancestor bit")
                continue
            parent = max(prior, key=lambda a: masks[a].bit_count())
            parents[node] = parent
        if not problems:
            for node, mask in enumerate(masks):
                expected_mask = 0
                p = parents[node]
                seen = set()
                while p is not None and p not in seen:
                    seen.add(p)
                    expected_mask |= 1 << p
                    p = parents[p]
                if mask != expected_mask:
                    problems.append(f"node {node} ancestor mask is not its full ancestor chain")
    elif family == "child_mask":
        bits = int(spec.get("word_bits", 0))
        if bits not in (8, 16, 32) or n > bits:
            return None, ["child_mask requires N <= word_bits (8, 16, or 32)"]
        if len(nodes) != n:
            return None, ["child_mask requires N words"]
        owner = [-1] * n
        allowed_bits = (1 << n) - 1
        for p, mask in enumerate(nodes):
            if mask & ~allowed_bits:
                problems.append(f"child mask at parent {p} has out-of-range bits")
                continue
            child = 0
            while mask:
                if mask & 1:
                    if child == 0:
                        problems.append("root is listed as a child")
                    elif owner[child] != -1:
                        problems.append(f"node {child} appears in multiple child masks")
                    else:
                        owner[child] = p
                        parents[child] = p
                mask >>= 1
                child += 1
        if any(owner[child] < 0 for child in range(1, n)):
            problems.append("one or more nodes have no parent in child masks")
    else:
        return None, [f"unknown encoding family {family}"]

    if problems:
        return None, problems
    valid, why = _validate_tree(parents, preorder=bool(spec.get("preorder", True)))
    if not valid:
        return None, [why]
    return parents, []


def _parse_spec(encoding, n, node_offset=0):
    if isinstance(encoding, str):
        family = encoding
        spec = {"family": family}
    else:
        spec = dict(encoding)
        family = spec.get("family")
        if not family:
            raise ValueError("encoding spec needs a family")
    spec.setdefault("node_offset", node_offset)
    spec.setdefault("expected", None)
    return spec


def validate_candidate(values: Sequence[int], expected_parent_indices: Sequence[int | None],
                       encoding="parent_abs0", *, offset=0, width=None,
                       endian=None, node_offset=0, spec=None, preorder=True,
                       expected_preorder=False, candidate_preorder=None,
                       anchor_pairs=None):
    """Validate one decoded numeric sequence against a reference hierarchy.

    Returns stable result keys: ``encoding``, ``offset``, ``edges``, ``hits``,
    ``score``, ``valid``, ``problems``, and ``decoded_parent_indices``. A
    structurally valid but different tree is retained with its edge score.
    ``expected_preorder`` controls validation of the reference vector;
    ``candidate_preorder`` controls validation of the decoded candidate (strict
    DFS preorder by default). The reference may be a different but rooted,
    acyclic inferred tree used only for scoring. ``spec`` overrides/extends an
    encoding dictionary; ``node_offset=1`` tests a prefix-extra layout.
    """
    raw_spec = _parse_spec(encoding, len(expected_parent_indices), node_offset)
    if spec:
        raw_spec.update(spec)
    if candidate_preorder is None:
        candidate_preorder = preorder
    raw_spec.setdefault("preorder", candidate_preorder)
    expected = _normalize_expected(expected_parent_indices,
                                   preorder=expected_preorder)
    raw_spec["expected"] = expected
    raw_spec["width"] = width
    raw_spec["signed"] = (spec or {}).get("signed", True)
    if raw_spec["family"] in ("ancestor_mask", "child_mask") and not raw_spec.get("word_bits") and width:
        raw_spec["word_bits"] = width * 8
    family = raw_spec["family"]
    # FCNS has a 2N representation. Other families accept N or N+1.
    decoded, problems = _decode_parent_values(list(values), raw_spec, len(expected))
    edges = len(expected) - 1
    hits = 0
    if decoded is not None:
        hits = sum(decoded[i] == expected[i] for i in range(1, len(expected)))
    anchor_pairs = tuple(anchor_pairs or ())
    for child, parent in anchor_pairs:
        if child < 0 or child >= len(expected) or parent < 0 or parent >= len(expected):
            raise ValueError("anchor pair indices must be in the candidate ordering")
    anchor_hits = sum(decoded is not None and decoded[child] == parent
                      for child, parent in anchor_pairs)
    return {
        "encoding": family,
        "validator": family,
        "offset": offset,
        "provenance": None,
        "width": width,
        "endian": endian,
        "edges": edges,
        "hits": hits,
        "score": (hits / edges) if edges else 1.0,
        "anchor_edges": len(anchor_pairs),
        "anchor_hits": anchor_hits,
        "anchor_score": (anchor_hits / len(anchor_pairs)) if anchor_pairs else None,
        "valid": decoded is not None,
        "problems": problems,
        "decoded_parent_indices": decoded,
    }


def _default_specs(n):
    specs = []
    for family in ("parent_abs0", "parent_abs1"):
        for root_sentinels in ((-1,), (0,), (1,), (-1, 0), (0, 1)):
            specs.append({"family": family, "root_sentinels": root_sentinels})
    for family in ("parent_rel_back", "parent_rel_forward"):
        for root_sentinels in ((-1,), (0,), (-1, 0)):
            specs.append({"family": family, "root_sentinels": root_sentinels})
    specs.extend({"family": "depth", "base": base} for base in (0, 1))
    specs.extend({"family": f} for f in (
        "subtree_size", "descendant_count", "preorder_parentheses"))
    for family in ("subtree_end_inclusive", "subtree_end_exclusive"):
        specs.extend({"family": family, "index_base": base} for base in (0, 1))
    for family in ("first_child_next_sibling_split", "first_child_next_sibling_interleaved"):
        for none_values in ((-1,), (n,), (0, -1), (0, n), (0xFF, 0xFFFF, 0xFFFFFFFF)):
            for index_base in (0, 1):
                specs.append({"family": family, "none_values": none_values,
                              "index_base": index_base})
    specs.extend({"family": "ancestor_mask", "word_bits": bits} for bits in (8, 16, 32))
    if n <= 32:
        specs.extend({"family": "child_mask", "word_bits": bits} for bits in (8, 16, 32) if n <= bits)
    return specs


def _unpack_values(data: bytes, offset: int, count: int, width: int, endian: str,
                   signed: bool):
    fmt_char = {1: "b" if signed else "B", 2: "h" if signed else "H",
                4: "i" if signed else "I"}[width]
    prefix = "<" if endian == "little" else ">"
    return struct.unpack_from(prefix + str(count) + fmt_char, data, offset)


def scan_bytes(data: bytes, expected_parent_indices: Sequence[int | None], *,
               encodings: Iterable[str | dict] | None = None,
               lengths: Iterable[int] | None = None, widths=(1, 2, 4),
               endians=("little", "big"), signed_options=(True, False),
               start=0, stop=None, step=1, keep_best=10, max_windows=None,
               candidate_offsets: Iterable[int] | None = None, provenance=None,
               preorder=True, expected_preorder=False, candidate_preorder=None,
               anchor_pairs=None):
    """Exhaustively scan a bounded byte range for structurally valid arrays.

    ``start``/``stop`` are byte offsets (stop exclusive); ``step=1`` covers
    every alignment. ``candidate_offsets`` can provide an explicit bounded
    set of start offsets (still clipped to start/stop). ``lengths`` counts decoded values, not bytes. By default
    both N and N+1 are scanned; FCNS specs need 2N values and can be requested
    explicitly with a dictionary spec and ``lengths=[2*N]``. Integer widths
    1/2/4 and both endians are supported. Signed and unsigned forms are both
    tried; decoded encodings decide which interpretation is meaningful.

    Only structurally valid candidates are returned. Results aggregate
    identical windows and retain the best ``keep_best`` unique candidates per
    encoding family, ordered by score then byte offset. ``max_windows`` is an
    optional hard cap over offset/width/endian/signed/length combinations; no
    cap is applied unless explicitly supplied.
    """
    expected = _normalize_expected(expected_parent_indices, preorder=expected_preorder)
    if candidate_preorder is None:
        candidate_preorder = preorder
    n = len(expected)
    stop = len(data) if stop is None else min(stop, len(data))
    start = max(0, start)
    step = max(1, int(step))
    if stop < start:
        raise ValueError("stop must be >= start")
    specs = list(encodings) if encodings is not None else _default_specs(n)
    if candidate_offsets is not None and iter(candidate_offsets) is candidate_offsets:
        # One-shot generators must be replayable for all format rows. Compact
        # reusable ranges (the prefilter's OffsetRanges) stay lazy.
        candidate_offsets = tuple(int(o) for o in candidate_offsets)
    if lengths is None:
        lengths = (n, n + 1)
    lengths = tuple(int(x) for x in lengths)
    best = {}
    seen = OrderedDict()
    tested = 0
    by_family = Counter()
    data_view = memoryview(data)
    for width in widths:
        if width not in (1, 2, 4):
            raise ValueError("widths must be drawn from 1, 2, 4")
        for endian in endians:
            if endian not in ("little", "big"):
                raise ValueError("endians must be 'little' or 'big'")
            for signed in signed_options:
                for count in lengths:
                    nbytes = width * count
                    if nbytes == 0 or nbytes > stop - start:
                        continue
                    fmt_char = {1: "b" if signed else "B", 2: "h" if signed else "H",
                                4: "i" if signed else "I"}[width]
                    prefix = "<" if endian == "little" else ">"
                    fmt = prefix + str(count) + fmt_char
                    if candidate_offsets is None:
                        positions = range(start, stop - nbytes + 1, step)
                    else:
                        positions = (o for o in candidate_offsets
                                     if start <= o <= stop - nbytes and (o - start) % step == 0)
                    for byte_offset in positions:
                        tested += 1
                        if max_windows is not None and tested > max_windows:
                            return sorted(best.values(), key=lambda r: (-r["anchor_hits"], -r["score"], r["byte_offset"], r["encoding"]))
                        raw = data_view[byte_offset:byte_offset + nbytes]
                        if not raw.readonly:
                            raw = bytes(raw)
                        dedup = (count, width, endian, signed, raw)
                        if dedup in seen:
                            for record in seen[dedup]:
                                record.setdefault("offsets", [record["byte_offset"]]).append(byte_offset)
                            seen.move_to_end(dedup)
                            continue
                        seen[dedup] = []
                        if len(seen) > 65536:
                            seen.popitem(last=False)
                        values = struct.unpack(fmt, raw)
                        window_records = []
                        for encoding in specs:
                            try:
                                spec = _parse_spec(encoding, n)
                            except (TypeError, ValueError):
                                continue
                            family = spec["family"]
                            if family.startswith("first_child_next_sibling") and count not in (2 * n, 2 * n + 1):
                                continue
                            if family in ("ancestor_mask", "child_mask"):
                                bits = int(spec.get("word_bits", width * 8))
                                if bits != width * 8:
                                    continue
                                required = n * ((n + bits - 1) // bits) if family == "ancestor_mask" and bits in (8, 16, 32) else (n if family == "child_mask" and bits in (8, 16, 32) and n <= bits else -1)
                                if count != required:
                                    continue
                            elif family == "preorder_parentheses":
                                if count not in (2 * n, 2 * n + 1):
                                    continue
                            elif family not in ("first_child_next_sibling_split", "first_child_next_sibling_interleaved") and count not in (n, n + 1):
                                continue
                            # N+1 can mean a prefix or suffix sentinel/pad.
                            if family in ("first_child_next_sibling_split", "first_child_next_sibling_interleaved") and count == 2 * n + 1:
                                offsets = (0, 1)
                            elif family == "preorder_parentheses" and count == 2 * n + 1:
                                offsets = (0, 1)
                            else:
                                offsets = (0, 1) if count == n + 1 else (0,)
                            for node_offset in offsets:
                                result = validate_candidate(
                                    values, expected, encoding,
                                    offset=byte_offset, width=width, endian=endian,
                                    node_offset=node_offset,
                                    spec={"signed": signed, "preorder": candidate_preorder},
                                    expected_preorder=expected_preorder,
                                    candidate_preorder=candidate_preorder,
                                    anchor_pairs=anchor_pairs)
                                by_family[family] += 1
                                if result["valid"]:
                                    result.update({"byte_offset": byte_offset,
                                                   "validator": family,
                                                   "provenance": provenance,
                                                   "value_count": count,
                                                   "signed": signed,
                                                   "node_offset": node_offset,
                                                   "candidate_values": list(values)})
                                    signature = (family, width, endian, signed, node_offset,
                                                 tuple(result["candidate_values"]))
                                    existing = best.get(signature)
                                    if existing is not None:
                                        existing["offsets"].append(byte_offset)
                                        window_records.append(existing)
                                        continue
                                    result["offsets"] = [byte_offset]
                                    family_records = [(key, rec) for key, rec in best.items()
                                                      if rec["encoding"] == family]
                                    if keep_best is None or len(family_records) < keep_best:
                                        best[signature] = result
                                        window_records.append(result)
                                    else:
                                        worst_key, worst = min(family_records,
                                                               key=lambda item: (item[1]["anchor_hits"], item[1]["score"], -item[1]["byte_offset"]))
                                        if (result["anchor_hits"], result["score"], -result["byte_offset"]) > (
                                                worst["anchor_hits"], worst["score"], -worst["byte_offset"]):
                                            del best[worst_key]
                                            best[signature] = result
                                            window_records.append(result)
                        seen[dedup] = window_records
                        if len(seen) > 65536:
                            seen.popitem(last=False)
    result = list(best.values())
    result.sort(key=lambda r: (-r["anchor_hits"], -r["score"], r["byte_offset"], r["encoding"]))
    if keep_best is not None:
        selected = []
        for family in sorted({r["encoding"] for r in result}):
            selected.extend([r for r in result if r["encoding"] == family][:keep_best])
        result = sorted(selected, key=lambda r: (-r["anchor_hits"], -r["score"], r["byte_offset"], r["encoding"]))
    return result


def scan_fcns_bytes(data: bytes, expected_parent_indices: Sequence[int | None], *,
                    widths=(1, 2, 4), endians=("little", "big"),
                    signed_options=(True, False), layouts=("split", "interleaved"),
                    index_bases=(0, 1), lengths=None, start=0, stop=None, step=1,
                    batch_windows=8192, max_windows=None, keep_best=10,
                    provenance=None, anchor_pairs=None, expected_preorder=False):
    """Vectorized bounded scan for first-child/next-sibling tree references.

    Tests every byte alignment (or only the requested ``step`` lattice) for
    arrays of 2N and 2N+1 cells. The extra cell may prefix or suffix the FCNS
    fields and must be a recognized sentinel/padding value. A vectorized
    necessary-condition filter checks pointer ranges, forward preorder order,
    and the N-1 total child/sibling edges; surviving distinct rows are passed
    through :func:`validate_candidate` for full reachability/cycle checking.
    Repeated identical rows are validated once and their offsets are grouped.

    Returns valid records, including partial tree scores. This can find a
    structurally valid alternate tree, unlike exact-byte template searches.
    """
    try:
        import numpy as np
    except ImportError as exc:  # optional dependency for this fast path
        raise RuntimeError("scan_fcns_bytes requires numpy") from exc
    expected = _normalize_expected(expected_parent_indices, preorder=expected_preorder)
    n = len(expected)
    stop = len(data) if stop is None else min(int(stop), len(data))
    start = max(0, int(start))
    step = max(1, int(step))
    if stop < start:
        raise ValueError("stop must be >= start")
    if lengths is None:
        lengths = (2 * n, 2 * n + 1)
    lengths = tuple(int(x) for x in lengths)
    records = []
    dedup = {}
    recent = {}
    tested = 0
    plausible = 0
    valid_occurrences = 0
    layouts = tuple(layouts)
    for width in widths:
        if width not in (1, 2, 4):
            raise ValueError("widths must be drawn from 1, 2, 4")
        for endian in endians:
            if endian not in ("little", "big"):
                raise ValueError("endians must be 'little' or 'big'")
            for signed in signed_options:
                code = {1: "i1" if signed else "u1", 2: "i2" if signed else "u2",
                        4: "i4" if signed else "u4"}[width]
                dtype = np.dtype(("<" if endian == "little" else ">") + code)
                max_value = (1 << (8 * width)) - 1
                extra_values = {-1, 0, n, n + 1, max_value}
                if signed:
                    extra_values.discard(max_value)
                for count in lengths:
                    if count not in (2 * n, 2 * n + 1):
                        continue
                    nbytes = count * width
                    if nbytes > stop - start:
                        continue
                    for phase in range(start, min(start + width, stop)):
                        if phase + nbytes > stop:
                            continue
                        values = np.frombuffer(data, dtype=dtype, count=(stop - phase) // width,
                                               offset=phase)
                        if len(values) < count:
                            continue
                        windows = np.lib.stride_tricks.sliding_window_view(values, count)
                        for batch_start in range(0, len(windows), batch_windows):
                            batch = windows[batch_start:batch_start + batch_windows]
                            row_start_offsets = phase + (batch_start + np.arange(len(batch))) * width
                            row_keep = ((row_start_offsets - start) % step) == 0
                            if not np.any(row_keep):
                                continue
                            batch = batch[row_keep]
                            row_start_offsets = row_start_offsets[row_keep]
                            tested += len(batch)
                            if max_windows is not None and tested > max_windows:
                                break
                            for layout in layouts:
                                if layout not in ("split", "interleaved"):
                                    raise ValueError("layouts must be split or interleaved")
                                for index_base in index_bases:
                                    none_values = {-1, 0, n + 1, max_value}
                                    if not signed:
                                        none_values.discard(max_value)
                                    if index_base == 0:
                                        none_values.add(n)
                                    for node_offset in ((0, 1) if count == 2 * n + 1 else (0,)):
                                        if count == 2 * n + 1:
                                            extras = batch[:, 0] if node_offset else batch[:, -1]
                                            extra_ok = np.isin(extras, tuple(extra_values))
                                            nodes = batch[:, node_offset:node_offset + 2 * n]
                                        else:
                                            extra_ok = np.ones(len(batch), dtype=bool)
                                            nodes = batch
                                        if layout == "split":
                                            first_raw = nodes[:, :n]
                                            sibling_raw = nodes[:, n:]
                                        else:
                                            first_raw = nodes[:, 0::2]
                                            sibling_raw = nodes[:, 1::2]
                                        # Very selective necessary anchor before
                                        # the full per-node vector predicates.
                                        if n > 1:
                                            root_keep = (first_raw[:, 0] == 1 + index_base) & np.isin(
                                                sibling_raw[:, 0], tuple(none_values))
                                        else:
                                            root_keep = np.isin(first_raw[:, 0], tuple(none_values)) & np.isin(
                                                sibling_raw[:, 0], tuple(none_values))
                                        root_keep &= extra_ok
                                        if not np.any(root_keep):
                                            continue
                                        nodes = nodes[root_keep]
                                        candidate_batch = batch[root_keep]
                                        first_raw = first_raw[root_keep]
                                        sibling_raw = sibling_raw[root_keep]
                                        extra_ok = extra_ok[root_keep]
                                        candidate_offsets_array = row_start_offsets[root_keep]
                                        first_none = np.isin(first_raw, tuple(none_values))
                                        sibling_none = np.isin(sibling_raw, tuple(none_values))
                                        first_idx = first_raw.astype(np.int64) - int(index_base)
                                        sibling_idx = sibling_raw.astype(np.int64) - int(index_base)
                                        indices = np.arange(n, dtype=np.int64)[None, :]
                                        # In a preorder slot list, a parent's first child is
                                        # exactly the following slot (root -> slot 1).
                                        first_ok = first_none | ((first_idx == indices + 1) & (first_idx < n))
                                        sibling_ok = sibling_none | ((sibling_idx > indices) & (sibling_idx < n))
                                        edge_counts = np.count_nonzero(~first_none, axis=1) + np.count_nonzero(~sibling_none, axis=1)
                                        mask = extra_ok & np.all(first_ok, axis=1) & np.all(sibling_ok, axis=1)
                                        mask &= sibling_none[:, 0]
                                        mask &= edge_counts == n - 1
                                        # Require a root child for any nontrivial tree.
                                        if n > 1:
                                            mask &= (~first_none[:, 0]) & (first_idx[:, 0] == 1)
                                        else:
                                            mask &= first_none[:, 0]
                                        candidate_rows = np.flatnonzero(mask)
                                        plausible += len(candidate_rows)
                                        family = ("first_child_next_sibling_split" if layout == "split"
                                                  else "first_child_next_sibling_interleaved")
                                        for ri in candidate_rows:
                                            byte_offset = int(candidate_offsets_array[ri])
                                            row_values = tuple(int(v) for v in candidate_batch[ri])
                                            key = (family, width, endian, signed, index_base,
                                                   node_offset, row_values)
                                            if key in dedup:
                                                dedup[key]["offsets"].append(byte_offset)
                                                valid_occurrences += 1
                                                continue
                                            if key in recent:
                                                if recent[key]:
                                                    valid_occurrences += 1
                                                continue
                                            spec = {"family": family,
                                                    "index_base": index_base,
                                                    "none_values": tuple(none_values),
                                                    "extra_values": tuple(extra_values),
                                                    "node_offset": node_offset,
                                                    "signed": signed}
                                            result = validate_candidate(
                                                row_values, expected, spec,
                                                width=width, endian=endian, offset=byte_offset,
                                                expected_preorder=expected_preorder,
                                                candidate_preorder=True,
                                                anchor_pairs=anchor_pairs)
                                            if not result["valid"]:
                                                recent[key] = False
                                                continue
                                            valid_occurrences += 1
                                            recent[key] = True
                                            if len(recent) > 65536:
                                                recent.clear()
                                            result.update({"byte_offset": byte_offset,
                                                           "validator": family,
                                                           "provenance": provenance,
                                                           "width": width,
                                                           "endian": endian,
                                                           "signed": signed,
                                                           "index_base": index_base,
                                                           "node_offset": node_offset,
                                                           "value_count": count,
                                                           "candidate_values": list(row_values),
                                                           "offsets": [byte_offset]})
                                            family_records = [r for r in dedup.values() if r["encoding"] == family]
                                            if keep_best is None or len(family_records) < keep_best:
                                                dedup[key] = result
                                            else:
                                                worst = min(family_records, key=lambda r: (r["anchor_hits"], r["score"], -r["byte_offset"]))
                                                if (result["anchor_hits"], result["score"], -result["byte_offset"]) > (worst["anchor_hits"], worst["score"], -worst["byte_offset"]):
                                                    old_key = next(k for k, v in dedup.items() if v is worst)
                                                    del dedup[old_key]
                                                    dedup[key] = result
                            if max_windows is not None and tested > max_windows:
                                break
                        if max_windows is not None and tested > max_windows:
                            break
                    if max_windows is not None and tested > max_windows:
                        break
                if max_windows is not None and tested > max_windows:
                    break
            if max_windows is not None and tested > max_windows:
                break
        if max_windows is not None and tested > max_windows:
            break
    records = sorted(dedup.values(), key=lambda r: (-r["anchor_hits"], -r["score"], r["byte_offset"], r["encoding"]))
    if keep_best is not None:
        selected = []
        for family in sorted({r["encoding"] for r in records}):
            selected.extend([r for r in records if r["encoding"] == family][:keep_best])
        records = sorted(selected, key=lambda r: (-r["anchor_hits"], -r["score"], r["byte_offset"], r["encoding"]))
    return {"records": records,
            "stats": {"windows_tested": tested, "pre_filter_candidates": plausible,
                      "valid_candidate_occurrences": valid_occurrences,
                      "unique_valid_retained": len(dedup), "all_offsets": step == 1,
                      "start": start, "stop": stop}}


def _rolling_minimum(values, window, np):
    """O(n) minimum for each length-window interval (block prefix/suffix)."""
    size = len(values)
    if window <= 0 or window > size:
        return np.empty(0, dtype=values.dtype)
    block_count = (size + window - 1) // window
    padded = np.empty(block_count * window, dtype=values.dtype)
    padded[:size] = values
    if size < len(padded):
        padded[size:] = values[-1]
    blocks = padded.reshape(block_count, window)
    prefix = np.minimum.accumulate(blocks, axis=1).reshape(-1)
    suffix = np.minimum.accumulate(blocks[:, ::-1], axis=1)[:, ::-1].reshape(-1)
    starts = np.arange(size - window + 1)
    return np.minimum(suffix[starts], prefix[starts + window - 1])


def _balanced_starts(flags, window, np):
    """Return starts of balanced parentheses with nonnegative prefixes."""
    if len(flags) < window:
        return np.empty(0, dtype=np.int64)
    delta = np.asarray(flags, dtype=np.int32) * 2 - 1
    prefix = np.empty(len(delta) + 1, dtype=np.int32)
    prefix[0] = 0
    np.cumsum(delta, dtype=np.int32, out=prefix[1:])
    total = prefix[window:] - prefix[:-window]
    minimum = _rolling_minimum(prefix[1:], window, np)
    return np.flatnonzero((total == 0) & (minimum >= prefix[:-window]))


def _unpack_bit_range(data, start_bit, stop_bit, bitorder, np):
    """Unpack only a requested half-open bit interval."""
    first_byte = start_bit // 8
    last_byte = (stop_bit + 7) // 8
    bits = np.unpackbits(np.frombuffer(data[first_byte:last_byte], dtype=np.uint8),
                         bitorder=bitorder)
    local_start = start_bit - first_byte * 8
    return bits[local_start:local_start + (stop_bit - start_bit)]


def scan_parentheses_flags(data: bytes, expected_parent_indices: Sequence[int | None], *,
                           packed=True, bitorders=("little", "big"),
                           open_values=(1, 0), start=0, stop=None, step=1,
                           batch_windows=8192, max_windows=None, keep_best=10,
                           provenance=None, extra_byte_values=(0xFF, 0),
                           anchor_pairs=None, expected_preorder=False):
    """Vectorized scan of byte-valued or bit-packed balanced-parenthesis flags.

    Open/close polarity and LSB/MSB bit order are explicit output fields.
    Windows must encode exactly N opens and N closes with no negative
    prefix-depth. Byte flags also accept one prefix/suffix padding byte. Packed
    scans examine every bit offset in the bounded region; returned records
    identify both byte and bit offset. Candidate intervals are verified by the
    general tree validator, and repeated flag sequences are aggregated.
    """
    try:
        import numpy as np
    except ImportError as exc:
        raise RuntimeError("scan_parentheses_flags requires numpy") from exc
    expected = _normalize_expected(expected_parent_indices, preorder=expected_preorder)
    n = len(expected)
    flag_count = 2 * n
    step = max(1, int(step))
    batch_windows = max(1, int(batch_windows))
    records_by_key = {}
    recent = {}
    tested = 0
    plausible = 0
    valid_occurrences = 0

    def offer(key, result, location_key, location):
        nonlocal valid_occurrences
        valid_occurrences += 1
        existing = records_by_key.get(key)
        if existing is not None:
            existing.setdefault(location_key, [existing.get(location_key[:-1], location)]).append(location)
            return
        if keep_best is None:
            records_by_key[key] = result
            return
        same_family = [r for r in records_by_key.values() if r["encoding"] == result["encoding"]]
        if len(same_family) < keep_best:
            records_by_key[key] = result
            return
        worst = min(same_family, key=lambda r: (r["anchor_hits"], r["score"], -r.get("byte_offset", 0)))
        if (result["anchor_hits"], result["score"], -result.get("byte_offset", 0)) > (worst["anchor_hits"], worst["score"], -worst.get("byte_offset", 0)):
            old_key = next(k for k, v in records_by_key.items() if v is worst)
            del records_by_key[old_key]
            records_by_key[key] = result

    if packed:
        stop = len(data) * 8 if stop is None else min(int(stop), len(data) * 8)
        start = max(0, int(start))
        if stop < start:
            raise ValueError("stop must be >= start")
        last_start = stop - flag_count
        for bitorder in bitorders:
            if bitorder not in ("little", "big"):
                raise ValueError("bitorders must be 'little' or 'big'")
            for open_value in open_values:
                for chunk_start in range(start, last_start + 1, batch_windows):
                    candidate_count = min(batch_windows, last_start - chunk_start + 1)
                    bit_end = chunk_start + candidate_count + flag_count - 1
                    bits = _unpack_bit_range(data, chunk_start, bit_end, bitorder, np)
                    flags = bits if open_value == 1 else 1 - bits
                    valid_offsets = _balanced_starts(flags, flag_count, np)
                    starts = chunk_start + valid_offsets
                    if step > 1:
                        starts = starts[((starts - start) % step) == 0]
                    tested += candidate_count
                    if max_windows is not None and tested > max_windows:
                        starts = starts[:max(0, max_windows - (tested - candidate_count))]
                    plausible += len(starts)
                    for bit_offset in starts:
                        bit_offset = int(bit_offset)
                        local = bit_offset - chunk_start
                        row = tuple(int(v) for v in flags[local:local + flag_count])
                        normalized = row if open_value == 1 else tuple(1 - v for v in row)
                        key = ("packed", bitorder, open_value, normalized)
                        if key in recent:
                            if recent[key]:
                                valid_occurrences += 1
                                existing = records_by_key.get(key)
                                if existing is not None:
                                    existing["bit_offsets"].append(bit_offset)
                            continue
                        result = validate_candidate(normalized, expected, "preorder_parentheses",
                                                    offset=bit_offset // 8,
                                                    expected_preorder=expected_preorder,
                                                    candidate_preorder=True,
                                                    anchor_pairs=anchor_pairs)
                        if not result["valid"]:
                            recent[key] = False
                            continue
                        result.update({"validator": "preorder_parentheses", "provenance": provenance,
                                       "packed": True, "bitorder": bitorder,
                                       "open_value": open_value, "bit_offset": bit_offset,
                                       "byte_offset": bit_offset // 8,
                                       "candidate_values": list(normalized),
                                       "bit_offsets": [bit_offset]})
                        recent[key] = True
                        if len(recent) > 65536:
                            recent.clear()
                        offer(key, result, "bit_offsets", bit_offset)
                    if max_windows is not None and tested >= max_windows:
                        break
                if max_windows is not None and tested >= max_windows:
                    break
            if max_windows is not None and tested >= max_windows:
                break
    else:
        stop = len(data) if stop is None else min(int(stop), len(data))
        start = max(0, int(start))
        if stop < start:
            raise ValueError("stop must be >= start")
        values = np.frombuffer(data, dtype=np.uint8)
        values = values[start:stop]
        for node_offset in (0, 1):
            for padded in (False, True):
                count = flag_count + int(padded)
                if count > len(values):
                    continue
                last_start = len(values) - count
                for chunk_start in range(0, last_start + 1, batch_windows):
                    candidate_count = min(batch_windows, last_start - chunk_start + 1)
                    flag_start = chunk_start + node_offset if padded else chunk_start
                    flag_count_here = candidate_count
                    source_start = flag_start
                    source_stop = flag_start + flag_count_here + flag_count - 1
                    if source_stop > len(values):
                        continue
                    flag_stream = values[source_start:source_stop]
                    for open_value in open_values:
                        polarity_ok = np.isin(flag_stream, (0, 1))
                        flags_stream = flag_stream if open_value == 1 else 1 - flag_stream
                        valid_offsets = _balanced_starts(flags_stream, flag_count, np)
                        all_starts = start + chunk_start + np.arange(candidate_count)
                        if padded:
                            pad_positions = (chunk_start + np.arange(candidate_count) if node_offset
                                             else chunk_start + np.arange(candidate_count) + flag_count)
                            valid_offsets = valid_offsets[np.isin(values[pad_positions[valid_offsets]], extra_byte_values)]
                        if step > 1:
                            valid_offsets = valid_offsets[((all_starts[valid_offsets] - start) % step) == 0]
                        starts = all_starts[valid_offsets]
                        tested += candidate_count
                        if max_windows is not None and tested > max_windows:
                            starts = starts[:max(0, max_windows - (tested - candidate_count))]
                        plausible += len(starts)
                        for byte_offset in starts:
                            byte_offset = int(byte_offset)
                            row_start = chunk_start + (node_offset if padded else 0) + (byte_offset - (start + chunk_start))
                            row = tuple(int(v) for v in values[row_start:row_start + flag_count])
                            normalized = row if open_value == 1 else tuple(1 - v for v in row)
                            key = ("byte", open_value, node_offset if padded else 0, normalized)
                            if key in recent:
                                if recent[key]:
                                    valid_occurrences += 1
                                    existing = records_by_key.get(key)
                                    if existing is not None:
                                        existing["offsets"].append(byte_offset)
                                continue
                            result = validate_candidate(normalized, expected, "preorder_parentheses",
                                                        offset=byte_offset,
                                                        expected_preorder=expected_preorder,
                                                        candidate_preorder=True,
                                                        anchor_pairs=anchor_pairs)
                            if not result["valid"]:
                                recent[key] = False
                                continue
                            result.update({"validator": "preorder_parentheses", "provenance": provenance,
                                           "packed": False, "open_value": open_value,
                                           "node_offset": node_offset if padded else 0,
                                           "byte_offset": byte_offset,
                                           "candidate_values": list(normalized), "offsets": [byte_offset]})
                            recent[key] = True
                            if len(recent) > 65536:
                                recent.clear()
                            offer(key, result, "offsets", byte_offset)
                    if max_windows is not None and tested >= max_windows:
                        break
                if max_windows is not None and tested >= max_windows:
                    break
            if max_windows is not None and tested >= max_windows:
                break
    records = sorted(records_by_key.values(), key=lambda r: (-r["anchor_hits"], -r["score"], r.get("byte_offset", 0), r["encoding"]))
    return {"records": records,
            "stats": {"windows_tested": tested, "pre_filter_candidates": plausible,
                      "valid_candidate_occurrences": valid_occurrences,
                      "unique_valid_retained": len(records), "bitpacked": packed,
                      "start": start, "stop": stop, "step": step}}


def _encode_parent(parents, family, width, endian, signed=True, root_sentinel=-1,
                   word_bits=None, index_base=0, depth_base=0, none_value=-1):
    n = len(parents)
    children = _children(parents)
    vals = []
    if family in ("parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward"):
        vals = [root_sentinel]
        for child in range(1, n):
            p = parents[child]
            if family == "parent_abs0":
                value = p
            elif family == "parent_abs1":
                value = p + 1
            elif family == "parent_rel_back":
                value = p - child
            else:
                value = child - p
            vals.append(value)
    elif family == "depth":
        vals = [d + depth_base for d in _expected_depths(parents)]
    elif family == "subtree_size":
        vals = [e - i + 1 for i, e in enumerate(_expected_ends(parents))]
    elif family == "descendant_count":
        vals = [e - i for i, e in enumerate(_expected_ends(parents))]
    elif family == "subtree_end_inclusive":
        vals = [e + index_base for e in _expected_ends(parents)]
    elif family == "subtree_end_exclusive":
        vals = [x + 1 + index_base for x in _expected_ends(parents)]
    elif family.startswith("first_child_next_sibling"):
        first = [kids[0] + index_base if kids else none_value for kids in children]
        sibling = [none_value] * n
        for kids in children:
            for a, b in zip(kids, kids[1:]):
                sibling[a] = b + index_base
        vals = first + sibling if family.endswith("split") else [v for pair in zip(first, sibling) for v in pair]
    elif family == "ancestor_mask":
        bits = word_bits or width * 8
        words = (n + bits - 1) // bits
        vals = []
        for node in range(n):
            mask = 0
            p = parents[node]
            while p is not None:
                mask |= 1 << p
                p = parents[p]
            vals.extend((mask >> (w * bits)) & ((1 << bits) - 1) for w in range(words))
    elif family == "child_mask":
        bits = word_bits or width * 8
        if n > bits:
            raise ValueError("child_mask only fits in one word per parent")
        vals = []
        for kids in children:
            vals.append(sum(1 << child for child in kids))
    elif family == "preorder_parentheses":
        vals = []

        def emit(node):
            vals.append(1)
            for child in children[node]:
                emit(child)
            vals.append(0)

        emit(0)
    else:
        raise ValueError("unsupported synthetic encoder family")
    fmt_char = {1: "b" if signed else "B", 2: "h" if signed else "H",
                4: "i" if signed else "I"}[width]
    return struct.pack(("<" if endian == "little" else ">") + str(len(vals)) + fmt_char, *vals)


def self_test():
    """Synthetic positive and negative fixtures; no files or game data used."""
    tree = [None, 0, 1, 1, 0, 4, 4, 0]
    families = ("parent_abs0", "parent_abs1", "parent_rel_back", "parent_rel_forward",
                "depth", "subtree_size", "descendant_count", "subtree_end_inclusive", "subtree_end_exclusive",
                "first_child_next_sibling_split", "first_child_next_sibling_interleaved",
                "preorder_parentheses", "ancestor_mask", "child_mask")
    checks = []
    for family in families:
        width = 2 if family == "ancestor_mask" else 1
        count = (2 * len(tree) if family.startswith("first_child") or family == "preorder_parentheses"
                 else len(tree) * ((len(tree) + 15) // 16) if family == "ancestor_mask"
                 else len(tree))
        value_fmt = "H" if width == 2 else "B" if family == "child_mask" else "b"
        values = struct.unpack("<" + str(count) + value_fmt,
                               _encode_parent(tree, family, width, "little", signed=family != "child_mask",
                                              word_bits=16 if family == "ancestor_mask" else None))
        result = validate_candidate(values, tree, family,
                                    spec={"root_sentinels": (-1,), "none_values": (-1,),
                                          "word_bits": 16 if family == "ancestor_mask" else 8 if family == "child_mask" else None,
                                          "signed": family != "child_mask"})
        assert result["valid"] and result["hits"] == len(tree) - 1, (family, result)
        checks.append((family, result["score"]))
    depth1 = [d + 1 for d in _expected_depths(tree)]
    assert validate_candidate(depth1, tree, "depth", spec={"base": 1})["score"] == 1
    for family in ("subtree_end_inclusive", "subtree_end_exclusive"):
        vals = _encode_parent(tree, family, 1, "little", signed=False, index_base=1)
        values = struct.unpack("<8B", vals)
        assert validate_candidate(values, tree, family, spec={"index_base": 1, "signed": False}, width=1)["score"] == 1
    fcns1 = _encode_parent(tree, "first_child_next_sibling_split", 1, "little", signed=False,
                           index_base=1, none_value=0)
    fcns1values = struct.unpack("<16B", fcns1)
    assert validate_candidate(fcns1values, tree, "first_child_next_sibling_split",
                              spec={"index_base": 1, "none_values": (0,), "signed": False}, width=1)["score"] == 1
    id_to_slot = [0, 4, 1, 7, 2, 5, 6, 3]
    slot_to_id = {slot: jid for jid, slot in enumerate(id_to_slot)}
    id_order = [None if slot == 0 else slot_to_id[tree[slot]] for slot in id_to_slot]
    id_values = struct.unpack("<8b", _encode_parent(id_order, "parent_abs0", 1, "little"))
    id_result = validate_candidate(id_values, id_order, "parent_abs0", preorder=False,
                                   spec={"root_sentinels": (-1,)})
    assert id_result["valid"] and id_result["score"] == 1
    anchor_pairs = [(7, 0)]
    high_tree = [None, 0, 1, 1, 0, 4, 4, 4]
    low_tree = [None, 0, 0, 0, 0, 0, 0, 0]
    high_values = _encode_parent(high_tree, "parent_abs0", 1, "little")
    low_values = _encode_parent(low_tree, "parent_abs0", 1, "little")
    anchor_ranked = scan_bytes(high_values + low_values, tree,
                               encodings=[{"family": "parent_abs0", "root_sentinels": (-1,)}],
                               lengths=(len(tree),), widths=(1,), endians=("little",),
                               signed_options=(True,), candidate_offsets=(0, len(tree)),
                               anchor_pairs=anchor_pairs, keep_best=1)
    assert len(anchor_ranked) == 1 and anchor_ranked[0]["score"] < 6 / 7
    assert anchor_ranked[0]["anchor_hits"] == 1 and anchor_ranked[0]["byte_offset"] == len(tree)
    flag_ranked = scan_parentheses_flags(_encode_parent(high_tree, "preorder_parentheses", 1, "little") +
                                         b"\xff" + _encode_parent(low_tree, "preorder_parentheses", 1, "little"),
                                         tree, packed=False, open_values=(1,), keep_best=1,
                                         anchor_pairs=anchor_pairs)
    assert len(flag_ranked["records"]) == 1
    assert flag_ranked["records"][0]["anchor_hits"] == 1
    assert flag_ranked["records"][0]["score"] < 6 / 7
    # Negative topology: a valid but incorrect parent tree scores below 1.
    other = [None, 0, 0, 0, 0, 0, 0, 0]
    vals = struct.unpack("<8b", _encode_parent(other, "parent_abs0", 1, "little"))
    result = validate_candidate(vals, tree, "parent_abs0", spec={"root_sentinels": (-1,)})
    assert result["valid"] and result["hits"] < len(tree) - 1
    incorrect_score = result["score"]
    other_child_mask = struct.unpack("<8B", _encode_parent(other, "child_mask", 1, "little",
                                                            signed=False, word_bits=8))
    child_mask_alt = validate_candidate(other_child_mask, tree, "child_mask", width=1,
                                        spec={"word_bits": 8, "signed": False})
    assert child_mask_alt["valid"] and child_mask_alt["score"] < 1
    # Malformed topology and invalid branch-only hints must fail closed.
    bad = (-1, 1, 1, 1, 0, 4, 4, 0)
    result = validate_candidate(bad, tree, "parent_abs0", spec={"root_sentinels": (-1,)})
    assert not result["valid"]
    nonpreorder = [None, 0, 0, 1, 0, 4, 4, 0]
    nonpreorder_values = struct.unpack("<8b", _encode_parent(nonpreorder, "parent_abs0", 1, "little"))
    assert not validate_candidate(nonpreorder_values, tree, "parent_abs0",
                                  spec={"root_sentinels": (-1,)})["valid"]
    reference_score = validate_candidate(vals, nonpreorder, "parent_abs0",
                                         spec={"root_sentinels": (-1,)},
                                         expected_preorder=False,
                                         candidate_preorder=True)
    assert reference_score["valid"] and reference_score["decoded_parent_indices"] == other
    reference_scan = scan_bytes(_encode_parent(other, "parent_abs0", 1, "little"), nonpreorder,
                                encodings=[{"family": "parent_abs0", "root_sentinels": (-1,)}],
                                lengths=(len(tree),), widths=(1,), endians=("little",),
                                signed_options=(True,), candidate_offsets=(0,),
                                expected_preorder=False, candidate_preorder=True)
    assert len(reference_scan) == 1 and reference_scan[0]["valid"]
    assert not validate_candidate([0] * len(tree), tree, "leaf_flags")["valid"]
    packed = struct.unpack("<8b", _encode_parent(tree, "parent_abs0", 1, "little"))
    assert validate_candidate((0x7E,) + packed, tree, "parent_abs0", node_offset=1,
                              spec={"root_sentinels": (-1,), "extra_values": (0x7E,)} )["score"] == 1
    assert validate_candidate(packed + (0x7E,), tree, "parent_abs0", node_offset=0,
                              spec={"root_sentinels": (-1,), "extra_values": (0x7E,)} )["score"] == 1
    for width in (1, 2, 4):
        for endian in ("little", "big"):
            blob = _encode_parent(tree, "parent_abs0", width, endian)
            fmt = ("<" if endian == "little" else ">") + str(len(tree)) + {1: "b", 2: "h", 4: "i"}[width]
            candidate = struct.unpack(fmt, blob)
            checked = validate_candidate(candidate, tree, "parent_abs0", width=width, endian=endian,
                                         spec={"root_sentinels": (-1,)})
            assert checked["valid"] and checked["hits"] == len(tree) - 1
    # Bounded scan tests every alignment and aggregates repeated copies.
    payload = b"x" + _encode_parent(tree, "parent_abs0", 1, "little") + b"xx" + _encode_parent(tree, "parent_abs0", 1, "little")
    hits = scan_bytes(payload, tree, encodings=[{"family": "parent_abs0", "root_sentinels": (-1,)}],
                      widths=(1,), endians=("little",), signed_options=(True,),
                      lengths=(len(tree),), keep_best=None)
    exact = next(h for h in hits if h["score"] == 1.0)
    assert exact["offsets"] == [1, 11], exact["offsets"]
    # Vectorized FCNS search finds alternate structural encodings and both
    # prefix/suffix pad positions; byte and bit-packed flags cover unaligned starts.
    import numpy as np
    fcns = _encode_parent(tree, "first_child_next_sibling_split", 1, "little")
    fcns_scan = scan_fcns_bytes(b"\xff" + fcns + b"\xff", tree, widths=(1,), endians=("little",),
                                signed_options=(True,), layouts=("split",), index_bases=(0,),
                                lengths=(2 * len(tree) + 1,), keep_best=None)
    assert any(r["score"] == 1.0 and r["node_offset"] == 1 for r in fcns_scan["records"])
    assert any(r["score"] == 1.0 and r["node_offset"] == 0 for r in fcns_scan["records"])
    fcns1_scan = scan_fcns_bytes(fcns1, tree, widths=(1,), endians=("little",),
                                 signed_options=(False,), layouts=("split",), index_bases=(1,),
                                 lengths=(2 * len(tree),), keep_best=None)
    assert any(r["score"] == 1.0 for r in fcns1_scan["records"]), fcns1_scan
    alternate_fcns = _encode_parent(other, "first_child_next_sibling_interleaved", 1, "little")
    alt_scan = scan_fcns_bytes(alternate_fcns, tree, widths=(1,), endians=("little",),
                               signed_options=(True,), layouts=("interleaved",), index_bases=(0,),
                               lengths=(2 * len(tree),), keep_best=None)
    assert any(r["valid"] and r["score"] < 1.0 for r in alt_scan["records"]), alt_scan
    repeated_fcns = scan_fcns_bytes(fcns + fcns, tree, widths=(1,), endians=("little",),
                                    signed_options=(True,), layouts=("split",), index_bases=(0,),
                                    lengths=(2 * len(tree),), keep_best=None)
    assert any(r["score"] == 1.0 and r["offsets"] == [0, 2 * len(tree)]
               for r in repeated_fcns["records"]), repeated_fcns
    parens = _encode_parent(tree, "preorder_parentheses", 1, "little")
    paren_values = struct.unpack("<" + str(2 * len(tree)) + "b", parens)
    byte_flags = bytes((1,)) + bytes(paren_values) + bytes((0xFF,))
    byte_scan = scan_parentheses_flags(byte_flags, tree, packed=False, open_values=(1,), keep_best=None)
    assert any(r["score"] == 1.0 and r["node_offset"] in (0, 1) for r in byte_scan["records"])
    bits = np.concatenate((np.asarray([0, 1], dtype=np.uint8), np.asarray(paren_values, dtype=np.uint8)))
    packed_flags = np.packbits(bits, bitorder="little").tobytes()
    bit_scan = scan_parentheses_flags(packed_flags, tree, packed=True, bitorders=("little",),
                                      open_values=(1,), start=0, stop=2 + len(paren_values), keep_best=None)
    assert any(r["score"] == 1.0 and r["bit_offset"] == 2 for r in bit_scan["records"])
    return {"positive_families": checks, "incorrect_tree_score": incorrect_score,
            "scan_exact_offsets": exact["offsets"],
            "padded_fcns_offsets": sorted({r["byte_offset"] for r in fcns_scan["records"] if r["score"] == 1.0}),
            "one_based_fcns_score": max(r["score"] for r in fcns1_scan["records"]),
            "alternate_fcns_best_score": max(r["score"] for r in alt_scan["records"]),
            "id_order_score": id_result["score"],
            "anchor_first_score": anchor_ranked[0]["score"],
            "flag_anchor_first_score": flag_ranked["records"][0]["score"],
            "repeated_fcns_offsets": next(r["offsets"] for r in repeated_fcns["records"] if r["score"] == 1.0),
            "byte_flag_offsets": sorted({r["byte_offset"] for r in byte_scan["records"] if r["score"] == 1.0}),
            "bit_flag_offsets": sorted({r["bit_offset"] for r in bit_scan["records"] if r["score"] == 1.0})}


if __name__ == "__main__":
    import json
    print(json.dumps(self_test(), indent=2))
