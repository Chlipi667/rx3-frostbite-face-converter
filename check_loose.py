"""Round-trip loose models and check texture loading in Blender's Python."""
from math import dist
from pathlib import Path
import sys
import tempfile

import bpy
import numpy as np
from mathutils.kdtree import KDTree

from rx3_face.convert import convert
from rx3_face.images import read_image
from rx3_face.importer import populate
from rx3_face.reader import parse
from rx3_face.sources import scan_sources
from rx3_face.textures import load_maps, render_maps


def check_images(root):
    folder = root / "99001"
    folder.mkdir()
    im = bpy.data.images.new("rgba", 33, 25, alpha=True)
    im.colorspace_settings.name = "Non-Color"
    im.alpha_mode = "CHANNEL_PACKED"
    pixels = np.empty((25, 33, 4), np.float32)
    pixels[:] = [.8, .4, .1, 1]
    pixels[12:] = [.3, .55, .9, 0]
    im.pixels.foreach_set(pixels.ravel())
    for name, fmt in (("face.png", "PNG"), ("hair.tga", "TARGA"), ("normal.hdr", "HDR"),
                      ("specmask.jpg", "JPEG"), ("coeff.jpeg", "JPEG"),
                      ("face_expression_normal.png", "PNG")):
        path = folder / name
        im.filepath_raw = str(path)
        im.file_format = fmt
        im.save()
        info = read_image(path).pixels()
        assert info.shape == (25, 33, 4)
        assert info[0, 0, 2] > 200 and info[-1, 0, 0] > 190
        if fmt in ("PNG", "TARGA"):
            assert info[0, 0, 3] == 0 and info[-1, 0, 3] == 255
    bpy.data.images.remove(im)
    (player, _, entries), = scan_sources(root)
    assert player == "99001"
    maps, _ = render_maps(load_maps({k: v.path for k, v in entries.items()}))
    assert set(maps) == {"color", "haircolor", "specmask", "coeff", "normal", "expression", "ambient"}
    for role, payload in maps.items():
        path = root / f"{role}.dds"
        path.write_bytes(payload)
        assert read_image(path).pixels().shape == (25, 33, 4)
    print("Verified loose image formats, odd dimensions, alpha and orientation")


def snapshot(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.fbx_import(filepath=str(path))
    obj = bpy.data.objects["head_mat:head_999_0_0_mesh_lod.000"]
    assert obj.find_armature() and len(obj.data.vertices) == 3157
    # OBJ rounds positions to six decimals. Vertex order can change on import.
    groups = obj.vertex_groups.keys()
    uv = {loop.vertex_index: tuple(obj.data.uv_layers[0].uv[loop.index].vector)
          for loop in obj.data.loops}
    return [(obj.matrix_world @ vertex.co, uv[vertex.index],
             {groups[g.group]: g.weight for g in vertex.groups}) for vertex in obj.data.vertices]


def verify_weights(original, current):
    tree = KDTree(len(original))
    for i, (xyz, _, _) in enumerate(original):
        tree.insert(xyz, i)
    tree.balance()
    unused = set(range(len(original)))
    for xyz, uv, weights in current:
        candidates = [i for _, i, _ in tree.find_range(xyz, 2e-6) if i in unused
                      and dist(uv, original[i][1]) < 1e-6 and weights == original[i][2]]
        assert candidates, (xyz, uv, weights)
        unused.remove(candidates[0])
    assert not unused


def check_models(head_file, root):
    reference = Path("rx3_face/basehead_0_mesh.fbx").resolve()
    head, eyes = parse(head_file.read_bytes())
    for ext in ("rx3", "fbx", "obj", "glb", "gltf"):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        folder = root / ext
        folder.mkdir()
        path = folder / f"head_999_0.{ext}"
        if ext == "rx3":
            path.write_bytes(head_file.read_bytes())
        else:
            for label, part in (("head", head), ("eyes", eyes)):
                obj = bpy.data.objects.new(label, bpy.data.meshes.new(label))
                bpy.context.collection.objects.link(obj)
                populate(obj, part)
            if ext == "fbx":
                bpy.ops.export_scene.fbx(filepath=str(path), bake_anim=False)
            elif ext == "obj":
                bpy.ops.wm.obj_export(filepath=str(path), export_materials=False)
            else:
                fmt = "GLB" if ext == "glb" else "GLTF_SEPARATE"
                bpy.ops.export_scene.gltf(filepath=str(path), export_format=fmt)
        (player, _, entries), = scan_sources(folder)
        assert player == "999" and set(entries) == {"head"}
        convert(path, None, reference, folder, sources={"head": path},
                year="16", export_dds=False)
        variant = folder / "999/var_0"
        assert sorted(p.name for p in variant.iterdir()) == ["haircap_999_0_0_mesh.fbx", "head_999_0_0_mesh.fbx"]
        snapshot_now = snapshot(variant / "head_999_0_0_mesh.fbx")
        if ext == "rx3":
            original = snapshot_now
        else:
            verify_weights(original, snapshot_now)
        print("Verified model", ext, bpy.app.version_string)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as temp:
        check_images(Path(temp))
        check_models(next(Path(sys.argv[1]).rglob("head_*.rx3")), Path(temp))
