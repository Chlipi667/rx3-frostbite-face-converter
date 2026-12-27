"""Install the add-on ZIP and compare all three sidebar tools on local fixtures."""
from pathlib import Path
from shutil import copy
from struct import unpack_from
import os
import sys
import tempfile

import numpy as np


def snapshot(pair, *, native_input=False):
    result = []
    for level, obj in enumerate(pair):
        mesh = obj.data
        assert obj.name == f"eyes_mat:head_164835_0_0_mesh_lod.{level:03d}", obj.name
        assert obj.find_armature() and obj.find_armature() == pair[0].find_armature()
        # Fabiański's original FC 26 LOD 001 is bound to Face. Both outputs use Head.
        assert obj.vertex_groups.keys() == ["Face" if native_input and level else "Head"]
        assert all(len(v.groups) == 1 and v.groups[0].weight == 1 for v in mesh.vertices)
        assert mesh.uv_layers.keys() == ["UVChannel0", "UVChannel1"]
        assert len(mesh.polygons) == (320, 32)[level]
        result.append((np.array([tuple(obj.matrix_world @ v.co) for v in mesh.vertices]),
                       np.array([p.vertices[:] for p in mesh.polygons]),
                       np.array([[item.vector[:] for item in layer.uv] for layer in mesh.uv_layers])))
    return result


def compare(current, expected):
    for (xyz, triangles, uv), (ref, faces, maps) in zip(current, expected, strict=True):
        np.testing.assert_allclose(xyz, ref, rtol=0, atol=1e-6)
        np.testing.assert_array_equal(triangles, faces)
        np.testing.assert_allclose(uv, maps, rtol=0, atol=1e-6)


def pair():
    eyes = sorted((o for o in bpy.context.visible_objects
                   if o.type == "MESH" and o.name.startswith("eyes_mat:")),
                  key=lambda o: o.name)
    assert len(eyes) == 2
    return eyes


def read(path, heads):
    with temporary_data(bpy.context):
        objects = import_objects(path)
        assert sum(o.name.startswith("head_mat:") for o in objects) == heads
        return snapshot(pair())


def file_tool(source):
    before = set(bpy.data.objects), set(bpy.context.selected_objects), bpy.context.active_object
    t.eye_mode, t.model = "FILE", str(source)
    assert bpy.ops.rx3.convert_eyes() == {"FINISHED"}
    assert before == (set(bpy.data.objects), set(bpy.context.selected_objects), bpy.context.active_object)
    result = Path(t.last_eyes)
    if source.suffix.lower() == ".fbx":
        assert result == source.parent / "converted" / source.name
    else:
        assert result.parent == source.parent and result != source
    return result


def check_eyes(year, folder):
    head = Path(copy(next((root / year).rglob("head_*.rx3")), folder))
    with temporary_data(bpy.context):
        convert(head, None, default_path(), folder, export_dds=False)
    expected = read(next(folder.glob("*/*/head*.fbx")), 3)
    output = file_tool(head)
    compare(read(output, 0), expected)
    with temporary_data(bpy.context):
        assert bpy.ops.import_scene.rx3_face(filepath=str(head)) == {"FINISHED"}
        bpy.context.view_layer.update()
        original = next(o for o in bpy.context.visible_objects if o.name.startswith("eyes_mat:"))
        assert original.get("rx3_eye_year") == year
        t.eye_mode = "SCENE"
        assert bpy.ops.rx3.convert_eyes() == {"FINISHED"}
        assert original.hide_get() and original.hide_render
        assert set(bpy.context.selected_objects) == set(pair())
        compare(snapshot(pair()), expected)
    print("Both eye modes match Converter for FIFA", year)


def check_native(folder):
    source = Path(copy(next((root / "26").glob("head*.fbx")), folder))
    with temporary_data(bpy.context):
        import_objects(source)
        expected = snapshot(pair(), native_input=True)
    compare(read(file_tool(source), 3), expected)
    with temporary_data(bpy.context):
        import_objects(source)
        high, low = pair()
        bpy.data.objects.remove(low, do_unlink=True)
        high.name = "Eyes"
        t.player, t.eye_mode = "164835", "SCENE"
        t.use_default, t.reference = False, str(source)
        assert bpy.ops.rx3.convert_eyes() == {"FINISHED"}
        compare(snapshot(pair()), expected)
        t.player, t.use_default = "", True
    with temporary_data(bpy.context):
        import_objects(source)
        high, low = pair()
        rig = high.find_armature()
        t.eye_mode = "SCENE"
        assert bpy.ops.rx3.convert_eyes() == {"FINISHED"}
        assert high.hide_get() and low.hide_get()
        assert pair()[0].find_armature() == rig
        compare(snapshot(pair()), expected)
        # A foreign object occupying a target name must leave the scene untouched.
        blocker = bpy.data.objects.new("eyes_mat:head_99_0_0_mesh_lod.000", None)
        bpy.context.collection.objects.link(blocker)
        before = set(bpy.data.objects)
        t.player = "99"
        try:
            bpy.ops.rx3.convert_eyes()
        except RuntimeError as error:
            assert "already belongs" in str(error)
        else:
            raise AssertionError("Conflicting names were accepted")
        t.player = ""
        assert set(bpy.data.objects) == before
        compare(snapshot(pair()), expected)
    print("Rigged FC 26 head and scene checks passed")


def check_detection(source):
    with temporary_data(bpy.context):
        objects = import_objects(source)
        high, low = pair()
        high.name = high.data.name = "Mesh A"
        low.name = low.data.name = "Mesh B"
        assert detect_eyes(objects) == (high, low)
        second = high.copy()
        bpy.context.collection.objects.link(second)
        objects.add(second)
        try:
            detect_eyes(objects)
        except ValueError as error:
            assert "Multiple eye pairs" in str(error)
        else:
            raise AssertionError("An ambiguous player was picked automatically")
        assert detect_eyes(objects, [second]) == (second, low)
        assert detect_eyes([high]) == (high, None)


def check_textures(folder):
    t.color = copy(next((root / "14").rglob("face_*textures.rx3")), folder)
    t.haircolor = copy(next((root / "14").rglob("hair_*textures.rx3")), folder)
    for op, field, fmt in ((bpy.ops.rx3.generate_specmask, "last_spec", 80),
                           (bpy.ops.rx3.generate_coeff_mask, "last_coeff", 98)):
        assert op() == {"FINISHED"}
        path = Path(getattr(t, field))
        payload = path.read_bytes()
        assert path.parent == folder and unpack_from("<I", payload, 128)[0] == fmt
        assert op() == {"FINISHED"}
        again = Path(getattr(t, field))
        assert again != path and again.read_bytes() == path.read_bytes() == payload
    print("Standalone RX3 textures and repeated writes passed")


with tempfile.TemporaryDirectory() as temp:
    root, package = [Path(p).resolve() for p in sys.argv[1:]]
    os.environ.update(BLENDER_USER_SCRIPTS=temp, BLENDER_USER_CONFIG=temp + "/config")
    import bpy
    assert bpy.ops.preferences.addon_install(filepath=str(package), enable_on_install=True) == {"FINISHED"}
    from rx3_frostbite_face_converter.convert import convert
    from rx3_frostbite_face_converter.eye_tool import detect_eyes
    from rx3_frostbite_face_converter.models import temporary_data, import_objects
    from rx3_frostbite_face_converter.sidebar import default_path
    s = bpy.context.scene.rx3_settings
    assert s.tab == "CONVERTER"
    s.source = str(root / "14")
    assert bpy.ops.rx3.scan() == {"FINISHED"}
    queue = [(job.name, job.head) for job in s.jobs]
    assert queue
    s.tab = "TOOLS"
    t = s.tools
    assert not s.output and t.use_default and t.eye_mode == "HEAD"
    s.running = True
    assert not any(op.poll() for op in (bpy.ops.rx3.generate_specmask, bpy.ops.rx3.generate_coeff_mask,
                                        bpy.ops.rx3.convert_eyes, bpy.ops.rx3.convert_eye_heads))
    s.running = False
    check_textures(Path(temp))
    for year in ("14", "15", "16"):
        folder = Path(temp) / year
        folder.mkdir()
        check_eyes(year, folder)
    check_native(Path(temp))
    check_detection(next((root / "26").glob("head*.fbx")))
    s.tab = "CONVERTER"
    assert [(job.name, job.head) for job in s.jobs] == queue and not s.output
    print("Tools passed", bpy.app.version_string)
