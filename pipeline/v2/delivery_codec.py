"""Reversible delivery-only differences, retaining the source if unsuitable."""

import gzip
import json
from itertools import accumulate, pairwise


def expand(record):
    if "delta" not in record:
        return record
    value = dict(record)
    if value.pop("delta") != "ms-xy-v1":
        raise ValueError("Unknown delivery codec")
    cols = dict(value["columns"])
    for key in ("t", "x", "y"):
        if key in cols:
            scale = 1000 if key == "t" else 1
            cols[key] = [n / scale for n in accumulate(cols[key])]
    return dict(value, columns=cols)


def compact(record, original):
    if "delta" in record:
        raise ValueError("Expected original measurements")
    cols = dict(record["columns"])
    for key in ("t", "x", "y"):
        if key not in cols:
            continue
        scale = 1000 if key == "t" else 1
        values = [round(n * scale) for n in cols[key]]
        cols[key] = values[:1] + [b - a for a, b in pairwise(values)]
    encoded = dict(record, columns=cols, delta="ms-xy-v1")
    # No quantization. Fractional coordinates or sub-ms values fall back unchanged.
    if expand(encoded) != record:
        return original
    payload = gzip.compress(
        json.dumps(encoded, separators=(",", ":"), allow_nan=False).encode(),
        compresslevel=6,
        mtime=0,
    )
    return payload if len(payload) < len(original) else original
