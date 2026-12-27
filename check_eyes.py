"""Compare exported FIFA 14–16 eyes against the FC 26 Fabiański fixture."""
from pathlib import Path
import sys

import bpy
import numpy as np

from rx3_face.convert import convert


def read_pair(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.fbx_import(filepath=str(path.resolve()))
    eyes = sorted((o for o in bpy.data.objects if o.name.startswith("eyes_mat:")),
                  key=lambda o: o.name)
    assert len(eyes) == 2
    for level, obj in enumerate(eyes):
        assert obj.name.endswith(f"_lod.{level:03d}")
        assert obj.find_armature()
        assert obj.data.uv_layers.keys() == ["UVChannel0", "UVChannel1"]
        assert (len(obj.data.vertices), len(obj.data.polygons)) == [(198, 320), (42, 32)][level]
    return eyes


def snapshot(obj):
    mesh = obj.data
    xyz = np.array([tuple(obj.matrix_world @ v.co) for v in mesh.vertices])*1000
    faces = np.array([p.vertices[:] for p in mesh.polygons])
    uv = [np.array([item.vector[:] for item in layer.uv]).reshape(-1, 3, 2)
          for layer in mesh.uv_layers]
    return xyz, faces, *uv


def landmarks(mesh, radius, *, low=False):
    """Solve independently on exported FBX face corners, in millimeters."""
    points, triangles, uv, _ = mesh
    results = []
    # LOD 001 uses a small central island in the same UV tile on both sides.
    for sign, center in [(-1, .5 if low else -1.5), (1, .5)]:
        selected = points[triangles[:, 0], 0]*sign > 0
        xyz = points[triangles[selected]]
        basis = np.concatenate((uv[selected], np.ones((*xyz.shape[:2], 1))), axis=2)
        inverse = np.linalg.inv(basis)
        samples = []
        for u, v in [(0, 0), (-radius, 0), (radius, 0), (0, -radius), (0, radius)]:
            weights = np.array([center+u, .5+v, 1]) @ inverse
            i = weights.min(axis=1).argmax()
            assert weights[i].min() >= -1e-6
            samples.append(weights[i] @ xyz[i])
        center_xyz, left, right, bottom, top = samples
        results.append([*center_xyz, np.linalg.norm(left-right), np.linalg.norm(top-bottom)])
    return np.array(results)


def check_rigid(pair, templates):
    shifts = []
    for i, (obj, template) in enumerate(zip(pair, templates, strict=True)):
        assert obj.vertex_groups.keys() == ["Head"]
        assert all(len(v.groups) == 1 and v.groups[0].weight == 1 for v in obj.data.vertices)
        xyz, faces, uv, uv1 = snapshot(obj)
        original, topology, old_uv, old_uv1 = template
        assert np.array_equal(faces, topology)
        assert np.array_equal(uv1, old_uv1)
        if i:
            assert np.array_equal(uv, old_uv)
        for side, sign in enumerate((-1, 1)):
            delta = (xyz-original)[original[:, 0]*sign > 0]
            assert np.abs(delta-delta.mean(axis=0)).max() < .001
            if not i:
                shifts.append(delta.mean(axis=0))
            else:
                assert np.abs(delta-shifts[side]).max() < .001


def check(root, out):
    original = next((root / "26").glob("head*.fbx"))
    target = [snapshot(obj) for obj in read_pair(original)]
    default = Path("rx3_face/basehead_0_mesh.fbx").resolve()
    for label, ref in [("default", default), ("player", original)]:
        templates = [snapshot(obj) for obj in read_pair(ref)]
        for year in ("14", "15", "16"):
            source = next((root / year).rglob("head_*.rx3"))
            folder = out / label / year
            bpy.ops.wm.read_factory_settings(use_empty=True)
            convert(source, None, ref, folder, export_dds=False, sources={"head": source})
            pair = read_pair(folder / "164835/var_0/head_164835_0_0_mesh.fbx")
            check_rigid(pair, templates)
            high = snapshot(pair[0])
            if label == "player":
                assert np.array_equal(high[2], target[0][2])
            for radius in (.10, .15, .20):
                delta = landmarks(high, radius) - landmarks(target[0], radius)
                center = np.linalg.norm(delta[:, :3], axis=1).max()
                span = np.abs(delta[:, 3:]).max()
                assert center < .001 and span < (.001 if radius == .15 else .20)
                print(f"{label} FIFA {year} r={radius} center {center:.6f} mm span {span:.6f} mm")


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
