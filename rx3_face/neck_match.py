"""Resolve the legacy neck mask in RX3 UV space without editing the input."""
from math import dist

from .neck import INFLUENCE

UV_TOLERANCE = 0.0001
GRID = 65536


def neck_weights(uvs, mask=INFLUENCE):
    weights = [1.0] * len(uvs)
    matched = set()
    used = set()
    # Reserve the original quantized matches before considering nearby UVs.
    for index, (u, v) in enumerate(uvs):
        key = round(u * GRID), round(v * GRID)
        if key not in mask:
            continue
        if key in matched:
            raise ValueError(f"Ambiguous neck UV: duplicate mask point {key}")
        matched.add(key)
        used.add(index)
        weights[index] = mask[key]

    for key in mask.keys() - matched:
        target = (key[0] / GRID, key[1] / GRID)
        # Compare actual UVs, not rounded grid distances. Never guess when
        # several vertices fall inside the tolerance or two points share a hit.
        hits = [i for i, uv in enumerate(uvs) if dist(uv, target) <= UV_TOLERANCE]
        if not hits:
            raise ValueError(f"Missing neck UV within {UV_TOLERANCE} of {target}")
        if len(hits) != 1 or hits[0] in used:
            raise ValueError(f"Ambiguous neck UV near {target}")
        index = hits[0]
        used.add(index)
        weights[index] = mask[key]
    return weights
