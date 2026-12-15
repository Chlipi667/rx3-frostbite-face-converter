"""Install two ZIP versions in one isolated Blender session and check active operators."""
import os
from pathlib import Path
import sys
import tempfile

with tempfile.TemporaryDirectory() as folder:
    os.environ["BLENDER_USER_SCRIPTS"] = folder
    # Avoid importing the repository checkout instead of the installed package.
    sys.path = [p for p in sys.path if Path(p).resolve() != Path(__file__).parent.resolve()]
    import bpy
    old, new = sys.argv[1:]
    for path in (old, new):
        assert bpy.ops.preferences.addon_install(filepath=str(Path(path).resolve()),
                                                overwrite=True) == {"FINISHED"}
        assert bpy.ops.preferences.addon_enable(module="rx3_face") == {"FINISHED"}
    import rx3_face
    assert Path(rx3_face.__file__).is_relative_to(folder)
    version = ".".join(map(str, rx3_face.bl_info["version"]))
    operator = bpy.ops.rx3.convert_fc26.get_rna_type()
    assert version in operator.name and "hairlod" in operator.properties
    assert "include_lod" in bpy.ops.import_scene.rx3_face.get_rna_type().properties
    print(bpy.app.version_string, operator.name, "upgrade OK")
