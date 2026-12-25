"""Reconsider a stalled UV patch using only the original, uncontested anchors."""
from math import dist


MAX_SHIFT = .02
MIN_NEIGHBORS = 3
MAX_PATCH = 16
MAX_STATES = 20000


def _patches(failed, domains, src):
    # Roll back previous guesses on adjacent vertices and any competitors for
    # the same reference points. No assignment outside this patch can affect it.
    remaining = set(failed)
    while remaining:
        group = {remaining.pop()}
        available = set()
        while True:
            if len(group) > MAX_PATCH:
                raise ValueError(f"Head UV patch exceeds {MAX_PATCH} vertices")
            for i in group:
                available.update(domains[i])
            linked = {i for i in domains.keys() - group
                      if src[i] & group or domains[i] & available}
            if not linked:
                break
            group.update(linked)
        if len(available) != len(group):
            raise ValueError("Head UV patch has no one-to-one assignment")
        remaining -= group
        yield group, available


def _winding(uv, face):
    if len(face) != 3:
        return 0
    (x, y), (u, v), (s, t) = (uv[i] for i in face)
    area = (u - x) * (t - y) - (v - y) * (s - x)
    return int(area > 1e-10) - int(area < -1e-10)


def _chart(source, target, faces, reference_faces, anchors, group, available):
    patch = [f for f in faces if group.intersection(f)]
    border = set().union(*patch) - group
    ring = [f for f in faces if len(border.intersection(f)) >= 2
            and all(i in anchors for i in f)]
    reference = [f for f in reference_faces if available.intersection(f)]
    if (len(ring) < 2 or not group.issubset(set().union(*patch))
            or not available.issubset(set().union(*reference))):
        raise ValueError("Incomplete triangles around head UV patch")
    # Infer the direction locally. Flipped, flat or mixed charts cannot
    # certify a solution, even if one assignment has a higher edge score.
    signs = {_winding(source, f) for f in ring}
    signs.update(_winding(target, tuple(anchors[i] for i in f)) for f in ring)
    signs.update(_winding(target, f) for f in reference)
    if len(signs) != 1 or 0 in signs:
        raise ValueError("Inconsistent triangle winding around head UV patch")
    return patch, signs.pop()


def _assignments(group, domains, src, ref, anchors, budget):
    """Enumerate all viable bijections. A partial search can never certify a result."""
    mapping = dict(anchors)
    taken = set()

    def supported(i, j):
        # Count even tentative neighbors, but only when they could still
        # contribute an edge. At a leaf this is the exact count.
        return sum(mapping[k] in ref[j] if k in mapping else bool((domains[k] - taken) & ref[j])
                   for k in src[i]) >= MIN_NEIGHBORS

    def search():
        if next(budget, None) is None:
            raise ValueError("Head UV patch search limit exceeded")
        if any(not supported(i, mapping[i]) for i in group if i in mapping):
            return
        options = {i: [j for j in domains[i] - taken if supported(i, j)]
                   for i in group if i not in mapping}
        if not options:
            yield mapping
            return
        i = min(options, key=lambda k: len(options[k]))
        for j in options[i]:
            mapping[i] = j
            taken.add(j)
            yield from search()
            taken.remove(j)
            del mapping[i]

    yield from search()


def recover_patches(source, target, src, ref, anchors, failed, source_faces, target_faces):
    free = set(range(len(target))) - set(anchors.values())
    domains = {i: {j for j in free if dist(source[i], target[j]) <= MAX_SHIFT}
               for i in range(len(source)) if i not in anchors}
    faces, reference = list(source_faces), list(target_faces)
    budget = iter(range(MAX_STATES))
    result = {}
    for group, available in _patches(failed, domains, src):
        patch, sign = _chart(source, target, faces, reference, anchors, group, available)
        edges = {(min(i, k), max(i, k)) for i in group for k in src[i]}
        best_score = -1
        best = oriented = None
        for mapping in _assignments(group, domains, src, ref, anchors, budget):
            # Compare edge agreement across ALL assignments, including ones
            # that fail the separate winding test. The two winners must agree.
            score = sum(mapping[i] in ref[mapping[k]] for i, k in edges)
            if score > best_score:
                best_score = score
                best = {i: mapping[i] for i in group}
            elif score == best_score:
                best = None
            if all(_winding(target, tuple(mapping[i] for i in f)) == sign for f in patch):
                if oriented is not None:
                    raise ValueError("Multiple head UV assignments preserve triangle winding")
                oriented = {i: mapping[i] for i in group}
        if best is None or best != oriented:
            raise ValueError(f"Cannot confirm head UV patch around vertex {min(group)} uniquely")
        result.update(best)
    return result
