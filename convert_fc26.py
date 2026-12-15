"""Run in a separate Blender process with --background --factory-startup."""
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rx3_face.convert import convert

if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    if len(args) not in (4, 5, 6, 7) or not bpy.app.background:
        raise SystemExit("Expected background mode and -- head.rx3 hair.rx3 head.fbx output_dir [hair_mode [hairlod.rx3 [14|15|16]]]")
    convert(*args)
