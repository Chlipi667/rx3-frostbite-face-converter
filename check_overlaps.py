"""Reproduce the 30 overlap simulations from the original, unmodified FBX and RX3 files."""
from dataclasses import replace
from math import dist
from pathlib import Path
import random
import sys

import bpy

from rx3_face.convert import bind, layout, separate
from rx3_face.importer import populate
from rx3_face.reader import parse
from rx3_face.uv_match import _links, complete_matches


def make_mesh(part):
    obj = bpy.data.objects.new("Test", bpy.data.meshes.new("Test"))
    bpy.context.collection.objects.link(obj)
    populate(obj, part)
    return obj


def weights(obj):
    names = obj.vertex_groups.keys()
    return [{names[w.group]: w.weight for w in v.groups} for v in obj.data.vertices]


def choose_pairs(pool, original, src, ref):
    # Each endpoint has at least three supported edges when that one pair
    # alone is edited. Simultaneous edits can remove this support.
    seen = set()
    selected = []
    for i, j in pool:
        if i in seen or j in seen or min(len(src[i]), len(src[j])) < 4:
            continue
        if any(sum(original[k] in ref[original[v]] for k in src[v] - {i, j}) < 3
               for v in (i, j)):
            continue
        seen.update((i, j))
        selected.append((i, j))
        if len(selected) == 500:
            return selected
    raise AssertionError("Unexpected head fixture")


def check(root, extended=False):
    bpy.ops.wm.fbx_import(filepath=str(Path("rx3_face/basehead_0_mesh.fbx").resolve()))
    ref = max((o for o in bpy.data.objects if o.name.startswith("head_mat:")),
              key=lambda o: len(o.data.vertices))
    ref_edges = [tuple(e.vertices) for e in ref.data.edges]
    ref_faces = [tuple(f.vertices) for f in ref.data.polygons]
    target_links = _links(len(ref.data.vertices), ref_edges)
    rng = random.Random(123)
    for year in ("14", "15", "16"):
        part = parse(next((root / year).rglob("head_*.rx3")).read_bytes())[0]
        clean = make_mesh(part)
        source, target = separate(clean.data, ref.data)
        _, expected = bind(clean, ref)
        expected_weights = weights(clean)
        edges = [tuple(e.vertices) for e in clean.data.edges]
        links = _links(len(source), edges)
        pool = [(i, j) for i, j in edges if .001 < dist(source[i], source[j]) <= .0199]
        rng.shuffle(pool)
        pairs = choose_pairs(pool, expected, links, target_links)

        def projected(batch):
            sample = source.copy()
            anchors = dict(enumerate(expected))
            for i, j in batch:
                sample[j] = sample[i]
                del anchors[i], anchors[j]
            return complete_matches(sample, target, edges, ref_edges, anchors,
                                    source_faces=part.faces, target_faces=ref_faces)

        for start in range(0, 500, 50):
            batch = pairs[start:start+50]
            # First repeat the original experiment on the projected UVs.
            assert projected(batch) == expected, (year, start)
            # Then start before projection and let Blender find its own anchors.
            raw = part.channels["t0"].copy()
            for i, j in batch:
                raw[j] = raw[i]
            edited = make_mesh(replace(part, channels={**part.channels, "t0": raw}))
            before = layout(edited.data)[0]
            _, actual = bind(edited, ref)
            assert actual == expected, (year, start, "binding")
            assert weights(edited) == expected_weights, (year, start, "weights")
            assert layout(edited.data)[0] == before
            bpy.data.meshes.remove(edited.data, do_unlink=True)
            print(f"FIFA {year} test {start//50 + 1} verified {len(expected)} vertices")

        if extended:
            # The separate stress run samples eligible edges before shuffling.
            eligible = [(i, j) for i, j in edges if .001 < dist(source[i], source[j]) <= .0199
                        and all(sum(expected[k] in target_links[expected[v]]
                                    for k in links[v] - {i, j}) >= 3 for v in (i, j))]
            passed = refused = 0
            for seed in range(301, 361):
                pool = eligible.copy()
                random.Random(seed).shuffle(pool)
                pairs = choose_pairs(pool, expected, links, target_links)
                for start in range(0, 500, 50):
                    try:
                        actual = projected(pairs[start:start+50])
                    except ValueError as exc:
                        print(f"Refused FIFA {year}, seed {seed}, offset {start} ({exc})")
                        refused += 1
                    else:
                        assert actual == expected, (year, seed, start)
                        passed += 1
            print(f"Extended FIFA {year} verified {passed}, refused {refused}")


if __name__ == "__main__":
    check(Path(sys.argv[1]), "--extended" in sys.argv[2:])
