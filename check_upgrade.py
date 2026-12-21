"""Install two ZIP versions in one isolated Blender session and check active operators."""
import ast
import os
from pathlib import Path
import sys
import tempfile
from zipfile import ZipFile

with tempfile.TemporaryDirectory() as folder:
    os.environ["BLENDER_USER_SCRIPTS"] = folder
    os.environ["BLENDER_USER_CONFIG"] = str(Path(folder) / "config")
    # Avoid importing the repository checkout instead of the installed package.
    sys.path = [p for p in sys.path if Path(p).resolve() != Path(__file__).parent.resolve()]
    import bpy
    old, new = sys.argv[1:]
    previous = None
    for path in (old, new):
        with ZipFile(path) as archive:
            name, = {item.split("/")[0] for item in archive.namelist() if item.endswith("/__init__.py")}
            if path == new:
                # Cached metadata and operators can agree while both are stale.
                source = ast.parse(archive.read(f"{name}/__init__.py"))
                info = next(node.value for node in source.body if isinstance(node, ast.Assign)
                            and any(isinstance(t, ast.Name) and t.id == "bl_info" for t in node.targets))
                expected_version = ast.literal_eval(info)["version"]
        if previous and previous != name:
            assert bpy.ops.preferences.addon_disable(module=previous) == {"FINISHED"}
        assert bpy.ops.preferences.addon_install(filepath=str(Path(path).resolve()),
                                                overwrite=True) == {"FINISHED"}
        assert bpy.ops.preferences.addon_enable(module=name) == {"FINISHED"}
        previous = name
    assert name == "rx3_frostbite_face_converter"
    rx3_face = sys.modules[name]
    assert Path(rx3_face.__file__).is_relative_to(folder)
    assert rx3_face.bl_info["version"] == expected_version
    version = ".".join(map(str, expected_version))
    operator = bpy.ops.rx3.convert_fc26.get_rna_type()
    assert version in operator.name and "hairlod" in operator.properties
    assert "include_lod" in bpy.ops.import_scene.rx3_face.get_rna_type().properties
    assert rx3_face.bl_info["author"] == "Chliper"
    for menu in (bpy.types.TOPBAR_MT_file_import, bpy.types.TOPBAR_MT_file_export):
        callbacks = getattr(menu.draw, "_draw_funcs", ())
        assert not any(fn.__module__.startswith(("rx3_face.", name + ".")) for fn in callbacks)
    assert bpy.ops.import_scene.rx3_face.get_rna_type().name == "Only Import .rx3"
    assert bpy.ops.rx3.scan.get_rna_type().description == "Search for the meshes in specified folder(s)"
    assert bpy.ops.rx3.batch.get_rna_type().description == "Convert all meshes at once"
    assert operator.description == "Convert one player"
    assert bpy.types.RX3_PT_converter.bl_region_type == "UI"
    print(bpy.app.version_string, operator.name, "upgrade OK")
