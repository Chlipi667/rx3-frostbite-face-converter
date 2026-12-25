"""Recover local UV edits using matched neighbors, without changing mesh UVs."""
from collections import Counter, defaultdict
from math import dist

from .uv_patch import MAX_SHIFT, MIN_NEIGHBORS, recover_patches


def logical_vertices(source, target, positions):
    """Return one representative per logical vertex and a map back to that list."""
    if len(source) == len(target):
        return range(len(source)), range(len(source))
    counts = Counter(source)
    expected = Counter(target)
    copies = {}
    representatives = []
    remap = []
    for i, (point, position) in enumerate(zip(source, positions, strict=True)):
        # A UV shared by different 3D points is not a split corner.
        if counts[point] > max(1, expected[point]):
            key = point, tuple(position)
        else:
            key = i
        if key not in copies:
            copies[key] = len(representatives)
            representatives.append(i)
        remap.append(copies[key])
    if len(copies) != len(target):
        raise ValueError(f"Incompatible head UV layouts: {len(copies)} distinct source "
                         f"vertices for {len(target)} reference vertices")
    return representatives, remap


def _links(count, edges):
    links = [set() for _ in range(count)]
    for i, j in edges:
        if i == j:
            continue
        links[i].add(j)
        links[j].add(i)
    return links


def _best(scores):
    """Return the unique strongest candidate, leaving ties unresolved."""
    high = max(scores.values())
    winners = [key for key, score in scores.items() if score == high]
    if len(winners) == 1:
        return winners[0]


def _forced_overlaps(groups, forward, reverse):
    """Solve isolated groups where only one full assignment is possible."""
    step = {}
    for group in groups:
        if not group.issubset(forward.keys()):
            continue
        choices = {i: set(forward[i]) for i in group}
        targets = set().union(*choices.values())
        if len(targets) != len(group) or any(reverse[j].keys() - group for j in targets):
            continue
        # A greedy best match could take another vertex's only option.
        # Every option here already has at least three supporting neighbors.
        forced = {}
        while choices:
            i = next((i for i, options in choices.items() if len(options) == 1), None)
            if i is None:
                break
            j = choices.pop(i).pop()
            forced[i] = j
            for options in choices.values():
                options.discard(j)
        if not choices:
            step.update(forced)
    return step


def complete_matches(source, target, source_edges, target_edges, anchors, *,
                     source_faces=None, target_faces=None):
    """Extend a partial one-to-one UV map over locally displaced patches."""
    matches = dict(anchors)
    used = set(matches.values())
    if (len(source) != len(target) or len(used) != len(matches)
            or len(matches) < .75 * len(source)):
        raise ValueError("Incompatible or ambiguous head UV anchors")
    src = _links(len(source), source_edges)
    ref = _links(len(target), target_edges)
    pending = set(range(len(source))) - matches.keys()
    moved = pending.copy()
    source_counts = Counter(source)
    target_counts = Counter(target)
    overlaps = defaultdict(set)
    for i in pending:
        if source_counts[source[i]] > 1:
            overlaps[source[i]].add(i)
    while pending:
        proposals = defaultdict(list)
        forward = defaultdict(dict)
        reverse = defaultdict(dict)
        for i in pending:
            # Triangulation can differ between games. Look for common neighbors
            # instead of requiring identical edges or vertex order.
            support = defaultdict(list)
            for k in src[i]:
                if k in matches:
                    for j in ref[matches[k]] - used:
                        support[j].append(k)
            candidates = []
            for j, shared in support.items():
                if len(shared) < 2 or dist(source[i], target[j]) > MAX_SHIFT:
                    continue
                if len(shared) >= MIN_NEIGHBORS:
                    forward[i][j] = reverse[j][i] = len(shared)
                # When UVs coincide, the translation cannot tell the vertices apart.
                if source_counts[source[i]] > 1 or target_counts[target[j]] > 1:
                    continue
                # Predict local translation. Keep the error below half the
                # shortest supporting edge, even in dense regions of the face.
                predicted = tuple(source[i][d] + sum(target[matches[k]][d] - source[k][d]
                                  for k in shared) / len(shared) for d in (0, 1))
                spacing = min(dist(target[j], target[matches[k]]) for k in shared)
                if dist(predicted, target[j]) < .4 * spacing:
                    candidates.append(j)
            if len(candidates) == 1:
                proposals[candidates[0]].append(i)
        # Commit only uncontested pairs, then use them as anchors in the next pass.
        step = {ids[0]: j for j, ids in proposals.items() if len(ids) == 1}
        if not step:
            step = _forced_overlaps(overlaps.values(), forward, reverse)
        if not step:
            # Outside fully determined groups, require mutual preference.
            for i, scores in forward.items():
                j = _best(scores)
                if j is not None and _best(reverse[j]) == i:
                    step[i] = j
        if not step:
            break
        matches.update(step)
        used.update(step.values())
        pending.difference_update(step)
    failed = pending | {i for i in moved - pending
                        if sum(matches.get(k) in ref[matches[i]] for k in src[i]) < MIN_NEIGHBORS}
    if failed:
        if source_faces is None or target_faces is None:
            i = min(failed)
            raise ValueError(f"Cannot resolve {len(failed)} head UVs uniquely "
                             f"(vertex {i} at {source[i]})")
        repairs = recover_patches(source, target, src, ref, anchors, failed,
                                  source_faces, target_faces)
        matches.update(repairs)
        print(f"Verified {len(repairs)} head UV matches by triangle winding and edges")
    return [matches[i] for i in range(len(source))]
