"""Integration test with extracted Fabiański fixtures, run in a fresh bpy process."""
from pathlib import Path
import struct
import sys
import bpy
import rx3_face
from rx3_face.reader import parse, DESCRIPTION, VERTICES, INDICES

root, output = map(Path, sys.argv[1:3])
mode = sys.argv[3] if len(sys.argv) > 3 else "NEAREST"


def cap_only(data):
    # Hide the first mesh's geometry sections for the single-part RX3 test.
    data = bytearray(data)
    pending = {DESCRIPTION, VERTICES, INDICES}
    for i in range(struct.unpack_from("<I", data, 12)[0]):
        pos = 16 + 16*i
        kind = struct.unpack_from("<I", data, pos)[0]
        if kind in pending:
            struct.pack_into("<I", data, pos, 0)
            pending.remove(kind)
    assert not pending
    return data


def verify(obj, kind, part, year):
    mesh = obj.data
    assert len(obj.find_armature().data.bones) == 368
    assert mesh.uv_layers.keys() == ["UVChannel0", "UVChannel1"]
    assert not mesh.shape_keys and all(p.use_smooth for p in mesh.polygons)
    for vertex in mesh.vertices:
        assert vertex.groups and abs(sum(g.weight for g in vertex.groups)-1) < .01
    if kind == "eyes":
        assert obj.vertex_groups.keys() == ["Head"]
        assert all(v.groups[0].weight == 1 for v in mesh.vertices)
    elif kind == "head":
        assert not mesh.color_attributes
    else:
        c = mesh.color_attributes["VColor1"]
        assert (c.domain, c.data_type) == ("CORNER", "BYTE_COLOR")
    if isinstance(part, int):
        assert abs(len(mesh.polygons)-part) <= 2
        return
    if kind == "head":
        assert len(obj.vertex_groups) == 151
    assert len(mesh.vertices) == len(part.positions)
    assert len(mesh.polygons) == len(part.faces)
    for v, point in zip(mesh.vertices, part.positions):
        assert max(abs(x-y) for x,y in zip(obj.matrix_world @ v.co, point)) < 1e-5
    for j, layer in enumerate(mesh.uv_layers):
        channel = part.channels.get(f"t{j}", part.channels["t0"])
        for loop in mesh.loops:
            u, v = channel[loop.vertex_index]
            if kind == "eyes" and (j == 0 or "t1" not in part.channels):
                scale = .4 if year == "16" else 2
                u, v = .5+(u-.5)*scale, .5+(v-.5)*scale
            x, y = layer.uv[loop.index].vector
            assert abs(x-u) < 1e-6 and abs(y-(1-v)) < 1e-6, (kind, j, x, y, u, v)


def check(year, bald=False, shift=None):
    head = next((root/year).rglob("head_*.rx3"))
    hair = next((root/year).rglob("hair_*.rx3"))
    lod = next((root/year).rglob("hairlod_*.rx3"))
    ref = next((root/"26").glob("head*.fbx"))
    folder = output/("cap_only" if bald else year)
    face, eyes = parse(head.read_bytes())
    strands, cap = parse(hair.read_bytes())
    low, = parse(lod.read_bytes())
    if bald:
        path = output/"cap_only.rx3"
        path.write_bytes(cap_only(hair.read_bytes()))
        hair = path
    options = {}
    if shift:
        folder = output / (year + "_shift")
        options["model_offset"] = shift
    status = bpy.ops.rx3.convert_fc26(head=str(head), hair=str(hair),
            hairlod=str(lod) if bald else "", reference=str(ref),
            output=str(folder), hair_mode=mode, **options)
    assert status == {"FINISHED"}
    expected = {"head": [("head", 0, face), ("head", 1, 1410), ("head", 2, 636),
                         ("eyes", 0, eyes), ("eyes", 1, 32)],
                "hair": [("hairlod", 0, low)] if bald else
                        [("hair", 0, strands), ("hairlod", 1, low)],
                "haircap": [("haircap", 0, cap)]}
    positions = {}
    for file, entries in expected.items():
        # Clear object names so Blender cannot silently append suffixes on import.
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        bpy.ops.wm.fbx_import(filepath=str(folder/(file+".fbx")))
        assert len([o for o in bpy.data.objects if o.type == "MESH"]) == len(entries)
        for kind, level, part in entries:
            name = f"{kind}_mat:{file}_164835_0_0_mesh_lod.{level:03d}"
            obj = bpy.data.objects[name]
            positions[name] = [tuple(obj.matrix_world @ v.co) for v in obj.data.vertices]
            if not shift:
                verify(obj, kind, part, year)
    print("Verified", folder.name, bpy.app.version_string)
    return positions


rx3_face.register()
for year in ("14", "15", "16"):
    baseline = check(year)
    shift = (.012, -.023, .034)
    moved = check(year, shift=shift)
    assert baseline.keys() == moved.keys()
    for name in baseline:
        for a, b in zip(baseline[name], moved[name], strict=True):
            assert max(abs(y-x-d) for x, y, d in zip(a, b, shift)) < 1e-6, name
check("16", True)
rx3_face.unregister()
