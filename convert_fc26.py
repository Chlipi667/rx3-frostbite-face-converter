"""Run in a separate Blender process with --background --factory-startup."""
import argparse
import sys
from pathlib import Path
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rx3_face.convert import convert

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("paths", nargs=4)
    parser.add_argument("hair_mode", nargs="?", default="POLYINTERP_NEAREST")
    parser.add_argument("hairlod", nargs="?")
    parser.add_argument("year", nargs="?", default="AUTO", choices=["AUTO", "14", "15", "16"])
    parser.add_argument("--offset", type=float, nargs=3, default=(0, 0, 0))
    parser.add_argument("--no-dds", action="store_true", help="Export FBX only")
    parser.add_argument("--face-textures", help="Override the detected face texture RX3")
    parser.add_argument("--hair-textures", help="Override the detected hair texture RX3")
    if not bpy.app.background or "--" not in sys.argv:
        parser.error("Expected background mode and -- head.rx3 hair.rx3 head.fbx output_dir")
    args = parser.parse_args(sys.argv[sys.argv.index("--")+1:])
    convert(*args.paths, args.hair_mode, args.hairlod, args.year, model_offset=args.offset,
            export_dds=not args.no_dds, face_textures=args.face_textures, hair_textures=args.hair_textures)
