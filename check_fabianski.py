"""Run with bpy and the extracted FABIAŃSKI directory as the first argument."""
from pathlib import Path
import sys
import bpy
import rx3_face
from rx3_face.reader import parse

root = Path(sys.argv[1])
expected = {
    "head": [(3157, 6014, 1), (132, 200, 1)],
    "hair": [(1925, 2340, 2), (545, 972, 2)],
    "hairlod": [(427, 652, 2)],
}

rx3_face.register()
heads = {}
try:
    for year in ("14", "15", "16"):
        paths = sorted((root / year).rglob("*.rx3"))
        assert len(paths) == 3
        for path in paths:
            kind = path.stem.split("_")[0]
            if kind == "hairlod":
                continue  # Automatically loaded with hair.
            assert bpy.ops.import_scene.rx3_face(filepath=str(path)) == {"FINISHED"}
        for path in paths:
            kind = path.stem.split("_")[0]
            parts = parse(path.read_bytes())
            assert len(parts) == len(expected[kind])
            roles = {"head": ["head", "eyes"], "hair": ["hair", "haircap"], "hairlod": ["hairlod"]}
            for i, part in enumerate(parts):
                role = roles[kind][i]
                file = {"eyes": "head", "hairlod": "hair"}.get(role, role)
                level = 1 if role == "hairlod" else 0
                name = f"{role}_mat:{file}_164835_0_0_mesh_lod.{level:03d}"
                obj = bpy.data.objects[name]
                assert obj.data.name == name and all(p.use_smooth for p in obj.data.polygons)
                mesh = obj.data
                nv, nf, nu = expected[kind][i]
                if year == "16" and kind == "head" and i == 1:
                    nu = 2
                assert (len(mesh.vertices), len(mesh.polygons), len(mesh.uv_layers)) == (nv, nf, nu)
                assert not obj.vertex_groups and not mesh.color_attributes
                assert [tuple(p.vertices) for p in mesh.polygons] == part.faces
                for v, pos in zip(mesh.vertices, part.positions):
                    assert max(abs(x-y) for x, y in zip(v.co, pos)) < 1e-6
                for j, layer in enumerate(mesh.uv_layers):
                    for loop in mesh.loops:
                        u, v = part.channels[f"t{j}"][loop.vertex_index]
                        assert tuple(layer.uv[loop.index].vector) == (u, 1-v)
                if kind == "head" and i == 0:
                    heads[year] = {tuple(x.vector) for x in mesh.uv_layers[0].uv}
        for obj in list(bpy.data.objects):
            if obj.type == "MESH" and "_mat:" in obj.name:
                mesh = obj.data
                bpy.data.objects.remove(obj, do_unlink=True)
                bpy.data.meshes.remove(mesh)
finally:
    rx3_face.unregister()

targets = sorted((root / "26").glob("*.fbx"))
assert len(targets) == 3
for path in targets:
    assert bpy.ops.wm.fbx_import(filepath=str(path)) == {"FINISHED"}
target = bpy.data.objects["head_mat:head_164835_0_0_mesh_lod.000"].data
assert (len(target.vertices), len(target.polygons), len(target.uv_layers)) == (3157, 6014, 2)
uv = {tuple(x.vector) for x in target.uv_layers[0].uv}
for year, source in heads.items():
    assert (len(source), len(uv), len(uv & source)) == (3146, 3146, 3140)
print(bpy.app.version_string, "OK: 9 RX3, 15 meshes, 3 FBX")
