"""Integration test with extracted Fabiański fixtures, run in a fresh bpy process."""
from pathlib import Path
import sys
import bpy
import rx3_face
from rx3_face.reader import parse

root, output = map(Path, sys.argv[1:3])
mode = sys.argv[3] if len(sys.argv) > 3 else "NEAREST"
rx3_face.register()
for year in ("14", "15", "16"):
    head = next((root/year).rglob("head_*.rx3"))
    hair = next((root/year).rglob("hair_*.rx3"))
    ref = next((root/"26").glob("head*.fbx"))
    folder = output/year
    status = bpy.ops.rx3.convert_fc26(head=str(head), hair=str(hair),
                                    reference=str(ref), output=str(folder), hair_mode=mode)
    assert status == {"FINISHED"}
    parts = [parse(head.read_bytes())[0], *parse(hair.read_bytes())]
    for name, part in zip(("head", "hair", "haircap"), parts):
        before = set(bpy.data.objects)
        bpy.ops.wm.fbx_import(filepath=str(folder/(name+".fbx")))
        obj, = [o for o in set(bpy.data.objects)-before if o.type == "MESH"]
        mesh = obj.data
        assert len(obj.find_armature().data.bones) == 368
        assert len(mesh.vertices) == len(part.positions)
        assert len(mesh.polygons) == len(part.faces)
        assert mesh.uv_layers.keys() == ["UVChannel0", "UVChannel1"]
        assert not mesh.shape_keys
        for v, point in zip(mesh.vertices, part.positions):
            assert max(abs(x-y) for x,y in zip(obj.matrix_world @ v.co, point)) < 1e-5
            assert v.groups and abs(sum(g.weight for g in v.groups)-1) < .01
        for j, layer in enumerate(mesh.uv_layers):
            channel = part.channels.get(f"t{j}", part.channels["t0"])
            for loop in mesh.loops:
                u, v = channel[loop.vertex_index]
                x, y = layer.uv[loop.index].vector
                assert abs(x-u) < 1e-6 and abs(y-(1-v)) < 1e-6
        if name == "head":
            assert not mesh.color_attributes and len(obj.vertex_groups) == 151
        else:
            c = mesh.color_attributes["VColor1"]
            assert (c.domain, c.data_type) == ("CORNER", "BYTE_COLOR")
    print("Verified", year, bpy.app.version_string)
rx3_face.unregister()
