"""Resolve the legacy neck mask in RX3 UV space without editing the input."""
from math import dist

from .neck import INFLUENCE

UV_TOLERANCE = 0.0001
GRID = 65536

# The first jaw controls appear above 0.30 in the calibrated scale mask.
# Include the stationary collar and the adjoining lower neck in the exact fit.
NECK_LIMIT = 0.30


def face_fraction(weight):
    """Retain the source face, easing from zero at the last fixed neck row."""
    t = max(0.0, min(1.0, (weight - NECK_LIMIT) / (1.0 - NECK_LIMIT)))
    return t * t * (3 - 2 * t)


def matched_weights(reference_uvs, indices, source_uvs):
    """Resolve once in reference order, including for split source corners."""
    try:
        return neck_weights(reference_uvs)
    except ValueError:
        # A custom reference may have edited neck UVs. Collapse source splits
        # through the same complete correspondence that was used for binding.
        original = [None] * len(reference_uvs)
        for i, j in enumerate(indices):
            point = source_uvs[i]
            if original[j] is not None and original[j] != point:
                raise ValueError(f"Conflicting source UVs for reference vertex {j}")
            original[j] = point
        if None in original:
            raise ValueError("Incomplete neck correspondence")
        return neck_weights(original)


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
