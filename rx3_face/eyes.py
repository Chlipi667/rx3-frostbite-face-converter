"""Transfer iris landmarks from aligned player eyes to rigid FC 26 templates."""
from math import dist, floor
from statistics import median

from .reader import Part


# Calibration from the same player in FIFA 14, 15, 16 and FC 26. Each row
# gives the residual center displacement in meters and the ratio of measured
# horizontal/vertical spans. Sides are ordered by X, independent of vertex IDs.
# See check_eyes.py for the independent measurements on the original FBX.
_EARLY = (
    ((.00000794, .00062769, .00001193), (1.01674, .99325)),
    ((-.00003319, .00074022, .00000422), (1.01611, .99660)),
)
_LATE = (
    ((.00001218, .00038083, .00000018), (.97460, .94941)),
    ((-.00003049, .00043398, -.00000553), (.97489, .95189)),
)
_RADIUS = .15  # UV probe radius, independent of the actual common texture.
_RAW_RADIUS = _RADIUS / .75  # FIFA 16 and the original FIFA 17–19 FBX layout.
_EYE_GRID = {(u / 10, v / 5) for u in range(11) for v in range(6)}


def _sides(part):
    """Split across the gap between eyes. LOD 001 has three islands per eye."""
    xs = [p[0] for p in part.positions]
    if len(xs) < 6:
        raise ValueError("Expected two eye surfaces")
    middle = (min(xs)+max(xs))/2
    labels = [int(p[0] > middle) for p in part.positions]
    if len(set(labels)) != 2 or any(labels[i] != labels[j] or labels[i] != labels[k]
                                    for i, j, k in part.faces):
        raise ValueError("Cannot separate the left and right eye surfaces")
    return labels


def _raw_frostbite_eyes(part, sides):
    """Distinguish FIFA 17–19 from older converter FBXs with pre-scaled UV0."""
    if len(part.faces) != 200 or len(part.positions) != 132 or "t1" not in part.channels:
        return False
    for side in (0, 1):
        indices = [i for i, label in enumerate(sides) if label == side]
        # Half-precision UV1 is an 11 by 6 grid on each original eye.
        grid = {tuple(round(x, 3) for x in part.channels["t1"][i]) for i in indices}
        if grid != _EYE_GRID:
            return False
        # The old converter kept the grid but shrank UV0 by 0.75. Test the
        # extent on each island, independent of vertex order and tile offset.
        u, v = zip(*(part.channels["t0"][i] for i in indices))
        if max(u) - min(u) <= 1 or max(v) - min(v) <= .5:
            return False
    return True


def fit_bundled_low(part):
    """Fit the bundled base head's central LOD 001 UV islands only."""
    # Mean horizontal and vertical UV factors measured at radius .10 on the
    # bundled mesh versus the identical Fabiański low eyes in FIFA 21–FC 26.
    # The outer islands end at U=.227 and start at U=.752. Their UVs stay put.
    uv = [(.5 + (u - .5) * 1.004, .5 + (v - .5) * .735) if .3 < u < .7 else (u, v)
          for u, v in part.channels["t0"]]
    return Part(part.positions, part.faces, {**part.channels, "t0": uv})


class _Chart:
    """Locate a point inside a UV triangle, even on a translated UV tile."""

    def __init__(self, part, sides, side):
        uv = part.channels["t0"]
        self.center = floor(median(u for (u, _), s in zip(uv, sides) if s == side)) + .5
        self.triangles = []
        for i, j, k in part.faces:
            if sides[i] != side:
                continue
            (u, v), (p, q), (r, s) = uv[i], uv[j], uv[k]
            det = (p-u)*(s-v) - (q-v)*(r-u)
            if abs(det) < 1e-12:
                continue
            xyz = (part.positions[i], part.positions[j], part.positions[k])
            self.triangles.append((u, v, (s-v)/det, (u-r)/det, (v-q)/det, (p-u)/det, xyz))

    def point(self, du=0, dv=0, *, allow_missing=False):
        hits = []
        for u, v, a, b, c, d, xyz in self.triangles:
            x, y = self.center+du-u, .5+dv-v
            j, k = a*x+b*y, c*x+d*y
            if min(1-j-k, j, k) >= -1e-7:
                hits.append(tuple((1-j-k)*p+j*q+k*r for p, q, r in zip(*xyz)))
        if not hits:
            if allow_missing:
                return None
            raise ValueError("Iris point falls outside the eye surface on UVChannel0")
        if any(dist(hits[0], hit) > 1e-6 for hit in hits[1:]):
            raise ValueError("Cannot locate a unique iris point on overlapping eye UVChannel0 triangles")
        return hits[0]

    def span(self, axis, radius, *, allow_missing=False):
        du, dv = (radius, 0) if axis == 0 else (0, radius)
        # Check both ends even if one is missing. A conflicting hit is fatal.
        a = self.point(-du, -dv, allow_missing=allow_missing)
        b = self.point(du, dv, allow_missing=allow_missing)
        return None if a is None or b is None else dist(a, b)

    def uv_factor(self, axis, wanted, fraction=1.0):
        # Solve on the actual curved surface. No scaling of vertices or UVChannel1.
        radius = _RADIUS * fraction
        if abs(self.span(axis, radius)-wanted) < 1e-6:
            return 1.0
        lo, hi = .10 * fraction, .22 * fraction
        if not self.span(axis, lo) <= wanted <= self.span(axis, hi):
            raise ValueError("Iris dimensions outside the FC 26 eye surface")
        for _ in range(16):
            mid = (lo+hi)/2
            if self.span(axis, mid) < wanted:
                lo = mid
            else:
                hi = mid
        return radius / ((lo+hi)/2)


def _fit_axis(src, dst, axis, radius, ratio):
    # A legacy eyelid may cut off one probe. Match the same inner fraction
    # on both surfaces, keeping the center and the other axis independent.
    # Require at least the inner two thirds of the normal measurement.
    for fraction in (1.0, .9, .8, .7, 2/3):
        span = src.span(axis, radius * fraction, allow_missing=True)
        if span is not None:
            return dst.uv_factor(axis, span * ratio, fraction)
    raise ValueError("Insufficient eye UVChannel0 coverage to measure iris "
                     + ("width" if axis == 0 else "height"))


def _translate(part, sides, shifts):
    return [tuple(x+d for x, d in zip(point, shifts[side]))
            for point, side in zip(part.positions, sides, strict=True)]


def fit_eyes(source, source_low, templates, year):
    """Use one translation per eye for both native LODs, in world meters."""
    high, low = templates
    if source is None:
        return high, low
    native = len(source.faces) == 320 and "t1" in source.channels
    if native and source_low is not None and "t1" in source_low.channels:
        return source, source_low
    original, target = _sides(source), _sides(high)
    # Original Frostbite heads are already aligned in 3D. Only the UV sample
    # radius changes for the old chart. Do not scale the native FC 26 eyes.
    if year == "FC":
        early = source.channels.get("t1") == source.channels["t0"]
        radius = _RAW_RADIUS if _raw_frostbite_eyes(source, original) else _RADIUS
    else:
        early = year in ("14", "15")
        radius = .09 if early else _RAW_RADIUS
    calibration = _EARLY if early else _LATE
    shifts, transforms = [], []
    for side in (0, 1):
        src, dst = _Chart(source, original, side), _Chart(high, target, side)
        offset, ratios = calibration[side]
        if native:
            offset = (0, 0, 0)
        shifts.append(tuple(x+d-y for x, d, y in zip(src.point(), offset, dst.point())))
        if not native:
            factors = [_fit_axis(src, dst, axis, radius, ratios[axis])
                       for axis in (0, 1)]
            transforms.append((dst.center, *factors))
    if native:
        result = source
    else:
        uv = []
        for (u, v), side in zip(high.channels["t0"], target, strict=True):
            center, su, sv = transforms[side]
            uv.append((center+(u-center)*su, .5+(v-.5)*sv))
        result = Part(_translate(high, target, shifts), high.faces, {**high.channels, "t0": uv})
    reduced = Part(_translate(low, _sides(low), shifts), low.faces, low.channels)
    return result, reduced
