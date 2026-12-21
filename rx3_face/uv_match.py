"""Recover local UV edits using matched neighbors, without changing mesh UVs."""
from collections import defaultdict
from math import dist


def _links(count, edges):
    links = [set() for _ in range(count)]
    for i, j in edges:
        links[i].add(j)
        links[j].add(i)
    return links


def complete_matches(source, target, source_edges, target_edges, anchors):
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
    while pending:
        proposals = defaultdict(list)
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
                if len(shared) < 2 or dist(source[i], target[j]) > .02:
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
            raise ValueError(f"Cannot resolve {len(pending)} displaced head UVs uniquely")
        matches.update(step)
        used.update(step.values())
        pending.difference_update(step)
    for i in moved:
        if sum(matches[k] in ref[matches[i]] for k in src[i]) < 3:
            raise ValueError(f"Insufficient neighboring matches for head vertex {i}")
    return [matches[i] for i in range(len(source))]
