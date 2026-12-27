"""Check the head FBX picker on local originals and generated LOD edge cases."""
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
import os
import re
import sys

import numpy as np


def meshes(objects, material):
    # FIFA 17–20 puts the material after the colon instead of before it.
    return [o for o in objects if o.type == "MESH" and material in o.name.lower().split(":")]


def mesh_state(obj):
    mesh = obj.data
    xyz = np.array([tuple(obj.matrix_world @ v.co) for v in mesh.vertices])
    uv = {layer.name: np.array([loop.vector[:] for loop in layer.uv]) for layer in mesh.uv_layers}
    weights = [{obj.vertex_groups[g.group].name: g.weight for g in v.groups if g.weight}
               for v in mesh.vertices]
    return xyz, [p.vertices[:] for p in mesh.polygons], uv, weights


def inspect(path, converted=False):
    with temporary_data(bpy.context):
        objects = import_objects(path)
        eyes = meshes(objects, "eyes_mat")
        heads = meshes(objects, "head_mat")
        assert heads and eyes, (path, [o.name for o in objects])
        rig = heads[0].find_armature()
        assert rig and all(o.find_armature() == rig for o in heads)
        if converted:
            assert len(eyes) == 2 and len(heads) + 2 == sum(o.type == "MESH" for o in objects)
            for i, obj in enumerate(sorted(eyes, key=lambda o: o.name)):
                assert obj.name.endswith(f"_lod.{i:03d}"), obj.name
                assert obj.find_armature() == rig
                assert len(obj.data.polygons) == (320, 32)[i]
                assert obj.data.uv_layers.keys() == ["UVChannel0", "UVChannel1"]
                assert all(len(v.groups) == 1 and v.groups[0].weight == 1
                           and obj.vertex_groups[v.groups[0].group].name == "Head"
                           for v in obj.data.vertices)
        bones = {b.name: b.parent.name if b.parent else "" for b in rig.data.bones}
        return bones, {o.name: mesh_state(o) for o in heads}


def compare(source, output):
    before, heads = inspect(source)
    after, result = inspect(output, converted=True)
    assert before == after and heads.keys() == result.keys()
    delta = 0
    for name in heads:
        xyz, faces, uv, weights = heads[name]
        new_xyz, new_faces, new_uv, new_weights = result[name]
        delta = max(delta, abs(new_xyz - xyz).max())
        assert delta < 1e-6 and faces == new_faces, (name, delta)
        assert uv.keys() == new_uv.keys()
        for layer in uv:
            np.testing.assert_allclose(uv[layer], new_uv[layer], rtol=0, atol=1e-6)
        for a, b in zip(weights, new_weights, strict=True):
            assert all(abs(a.get(k, 0) - b.get(k, 0)) < 1e-6 for k in a.keys() | b.keys())
    print(f"PASS {source.name}, {len(heads)} head LODs, {len(before)} bones, "
          f"largest head coordinate change {delta * 1000:.7f} mm")


def check_picker(source, folder):
    folder.mkdir()
    original = Path(copyfile(source, folder / source.name))
    expected = folder / "converted" / source.name
    with temporary_data(bpy.context):
        # Exercise the case where Blender would rename the new pair to .002/.003.
        import_objects(original)
        before = {o: (o.name, o.data.name if o.data else "") for o in bpy.data.objects}
        selected = set(bpy.context.selected_objects)
        active = bpy.context.active_object
        assert bpy.ops.rx3.convert_eye_heads(filepath=str(original)) == {"FINISHED"}
        assert Path(settings.last_head) == expected
        assert before == {o: (o.name, o.data.name if o.data else "") for o in bpy.data.objects}
        assert selected == set(bpy.context.selected_objects) and active == bpy.context.active_object
    assert source.read_bytes() == original.read_bytes()
    compare(original, expected)


def check_full_lods(source, folder):
    folder.mkdir()
    with temporary_data(bpy.context):
        objects = import_objects(source)
        high, low = detect_eyes(objects)
        heads = meshes(objects, "head_mat")
        rig = high.find_armature()
        if not low:
            low = high.copy()
            low.name = re.sub(r"lod[.]?0+(?=:|$)", "lod.001", high.name)
            bpy.context.collection.objects.link(low)
        low.data = high.data.copy()
        assert detect_eyes([low, high]) == (high, low)
        assert detect_eyes([high, low], [low]) == (high, low)
        export_group(folder / "Full.FBX", rig, [low, *heads, high])
        export_group(folder / "Single.fbx", rig, [*heads, high])
        export_group(folder / "EyesOnly.fbx", rig, [high, low])
        export_group(folder / "LowOnly.fbx", rig, [*heads, low])
        world = high.matrix_world.copy()
        high.modifiers.clear()
        high.parent = None
        high.matrix_world = world
        high.vertex_groups.clear()
        assert high.find_armature() is None
        export_group(folder / "Unbound.fbx", rig, [*heads, high])
    chosen = ["EyesOnly.fbx", "Full.FBX", "LowOnly.fbx", "Single.fbx", "Unbound.fbx"]
    assert bpy.ops.rx3.convert_eye_heads(directory=str(folder), files=[{"name": name} for name in chosen]) == {"FINISHED"}
    dest = folder / "converted"
    assert {p.name for p in dest.iterdir()} == {"Full.FBX", "Single.fbx", "Unbound.fbx"}
    for path in dest.iterdir():
        compare(folder / path.name, path)
    saved = (dest / "Full.FBX").read_bytes()
    assert bpy.ops.rx3.convert_eye_heads(filepath=str(folder / "Full.FBX")) == {"FINISHED"}
    assert (dest / "Full.FBX").read_bytes() == saved
    assert Path(settings.last_head) == dest / "var_1" / "Full.FBX"


if __name__ == "__main__":
    package, *files = [Path(p).resolve() for p in sys.argv[1:]]
    assert files and all(path.is_file() for path in files)
    with TemporaryDirectory() as temp:
        os.environ.update(BLENDER_USER_SCRIPTS=temp, BLENDER_USER_CONFIG=temp + "/config")
        import bpy
        assert bpy.ops.preferences.addon_install(filepath=str(package), enable_on_install=True) == {"FINISHED"}
        from rx3_frostbite_face_converter.convert import export_group
        from rx3_frostbite_face_converter.eye_tool import detect_eyes
        from rx3_frostbite_face_converter.models import temporary_data, import_objects
        settings = bpy.context.scene.rx3_settings.tools
        assert settings.eye_mode == "HEAD"
        for i, path in enumerate(files):
            check_picker(path, Path(temp) / str(i))
        check_full_lods(files[0], Path(temp) / "lods")
        print("Head FBX tests passed", bpy.app.version_string)
