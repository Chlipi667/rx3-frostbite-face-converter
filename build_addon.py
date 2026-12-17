"""Build fresh install archives without caches or unrelated files."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "rx3_face"


def build(filename, module):
    files = sorted(SOURCE.glob("*.py")) + [SOURCE / "basehead_0_mesh.fbx"]
    if not (SOURCE / "__init__.py").is_file():
        raise FileNotFoundError("Missing add-on entry point")
    with ZipFile(ROOT / filename, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.writestr(f"{module}/{path.name}", path.read_bytes())


if __name__ == "__main__":
    build("RX3_Face_Importer.zip", "rx3_face")
    build("RX3_Face_Recovery.zip", "rx3_frostbite_face_converter")
