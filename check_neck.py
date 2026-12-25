"""Reimport the two modified FIFA 16 heads and check their FC 26 necks in meters."""
from math import dist
from pathlib import Path
import sys

import bpy
from mathutils.geometry import area_tri
from mathutils.kdtree import KDTree

from rx3_face.convert import convert, layout
from rx3_face.neck_match import neck_weights
from rx3_face.reader import parse


def heads(path):
    before = set(bpy.data.objects)
    bpy.ops.wm.fbx_import(filepath=str(path))
    meshes = [o for o in set(bpy.data.objects)-before if o.type == "MESH"]
    result = sorted((o for o in meshes if o.name.startswith("head_mat:")),
                    key=lambda o: -len(o.data.vertices))
    assert [len(o.data.vertices) for o in result] == [3157, 764, 352]
    return result


def world(obj):
    return [obj.matrix_world @ v.co for v in obj.data.vertices]


def lower_mask(ref, low, weights):
    # Independent check using Blender's mesh query and triangle areas.
    inverse = ref.matrix_world.inverted()
    result = []
    for xyz in world(low):
        ok, hit, _, face = ref.closest_point_on_mesh(inverse @ xyz)
        assert ok
        indices = ref.data.polygons[face].vertices
        a, b, c = (ref.data.vertices[i].co for i in indices)
        areas = area_tri(hit, b, c), area_tri(a, hit, c), area_tri(a, b, hit)
        result.append(sum(weights[i]*s for i, s in zip(indices, areas)) / sum(areas))
    return result


def check(source, output, reference):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    refs = heads(reference)  # Keep the original in the scene to trigger name collisions.
    part, eyes = parse(source.read_bytes())
    assert "t1" in eyes.channels
    player = source.stem.split("_")[1]
    objects = convert(source, None, reference, output, sources={"head": source}, export_dds=False)
    live = sorted((o for o in objects if o.name.startswith("head_mat:")),
                  key=lambda o: -len(o.data.vertices))
    exported = heads(output / player / "var_0" / f"head_{player}_0_0_mesh.fbx")
    uv = [(u, 1-v) for u, v in layout(refs[0].data)[0]]
    weights = neck_weights(uv)
    tree = KDTree(len(uv))
    for i, point in enumerate(uv):
        tree.insert((*point, 0), i)
    tree.balance()
    for level, (ref, mesh, fbx) in enumerate(zip(refs, live, exported, strict=True)):
        target, actual, saved = world(ref), world(mesh), world(fbx)
        assert fbx.find_armature() and fbx.data.uv_layers.keys() == ["UVChannel0", "UVChannel1"]
        assert all(v.groups for v in fbx.data.vertices)
        if level == 0:
            mask = neck_weights(part.channels["t0"])
            indices = [tree.find((*p, 0))[1] for p in part.channels["t0"]]
            assert {indices[i] for i, w in enumerate(mask) if w <= .30} == {
                i for i, w in enumerate(weights) if w <= .30}
            target = [target[j] for j in indices]
            assert [tuple(p.vertices) for p in fbx.data.polygons] == part.faces
            for i, point in enumerate(part.positions):
                if mask[i] == 1:
                    assert dist(saved[i], point) < 1e-6
        else:
            mask = lower_mask(refs[0], ref, weights)
            assert any(dist(x, y) > .001 for x, y in zip(saved, target))
        neck = [i for i, w in enumerate(mask) if w <= .30]
        assert len(neck) == (324, 160, 77)[level]
        assert all(tuple(actual[i]) == tuple(target[i]) for i in neck)
        error = max(dist(saved[i], target[i]) for i in neck)
        assert error < 1e-6
        for polygon in fbx.data.polygons:
            i, j, k = polygon.vertices
            if level or min(mask[i], mask[j], mask[k]) < 1:
                n = (target[j]-target[i]).cross(target[k]-target[i])
                m = (saved[j]-saved[i]).cross(saved[k]-saved[i])
                assert n.dot(m) > 0, (player, level, polygon.index)
        print(f"{player} LOD {level:03d} · {len(neck)} neck points · max {error*1000:.7f} mm")


if __name__ == "__main__":
    output = Path(sys.argv[1]).resolve()
    for path in sys.argv[2:]:
        check(Path(path).resolve(), output, Path("rx3_face/basehead_0_mesh.fbx").resolve())
