"""Build the unified add-on under the former Recovery module name."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / "rx3_face"
MODULE = "rx3_frostbite_face_converter"
ARCHIVE = "RX3_Face_Importer.zip"


def build():
    files = sorted(SOURCE.glob("*.py")) + [SOURCE / "basehead_0_mesh.fbx"]
    if not (SOURCE / "__init__.py").is_file():
        raise FileNotFoundError("Missing add-on entry point")
    with ZipFile(ROOT / ARCHIVE, "w", compression=ZIP_DEFLATED) as archive:
        for path in files:
            archive.writestr(f"{MODULE}/{path.name}", path.read_bytes())


if __name__ == "__main__":
    build()
