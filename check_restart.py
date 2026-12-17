"""Exercise installation and cold loading in separate Python processes with bpy."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
NORMAL = "rx3_face"
RECOVERY = "rx3_frostbite_face_converter"


def run(mode, name):
    import bpy
    import addon_utils
    import importlib
    scripts = Path(os.environ["BLENDER_USER_SCRIPTS"])
    if mode == "broken":
        (scripts / "addons" / NORMAL).mkdir(parents=True)
        bpy.utils.refresh_script_paths()
        assert importlib.import_module(NORMAL).__file__ is None
    if mode != "restart":
        archive = "RX3_Face_Recovery.zip" if name == RECOVERY else "RX3_Face_Importer.zip"
        status = bpy.ops.preferences.addon_install(filepath=str(ROOT / archive),
                                                   overwrite=True, enable_on_install=True)
        assert status == {"FINISHED"}
    else:
        assert name in {m.__name__ for m in addon_utils.modules()}
        assert bpy.ops.wm.read_userpref() == {"FINISHED"}
    assert addon_utils.check(name)[1]
    if mode != "restart":
        assert Path(bpy.utils.user_resource("CONFIG")).parent == scripts
        assert bpy.ops.wm.save_userpref() == {"FINISHED"}
    module = sys.modules[name]
    assert Path(module.__file__).resolve() == (scripts / "addons" / name / "__init__.py").resolve()
    assert Path(module.sidebar.default_path()).is_file()
    assert bpy.types.RX3_PT_converter.bl_region_type == "UI"
    print(bpy.app.version_string, mode, name, module.VERSION, "OK")


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(*sys.argv[1:])
    else:
        for mode, name in (("install", NORMAL), ("broken", RECOVERY)):
            with tempfile.TemporaryDirectory() as temp:
                env = dict(os.environ, BLENDER_USER_SCRIPTS=temp, BLENDER_USER_CONFIG=temp+"/config")
                for step in (mode, "restart"):
                    subprocess.run([sys.executable, "-P", str(ROOT / "check_restart.py"), step, name],
                                   env=env, cwd=temp, check=True)
