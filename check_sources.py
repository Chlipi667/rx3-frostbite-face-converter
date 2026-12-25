"""Install the add-on ZIP, edit individual mappings, then check actual FBX and DDS output."""
from pathlib import Path
from struct import unpack_from
import os
import shutil
import sys
import tempfile

root, face, output = (Path(s).resolve() for s in sys.argv[1:4])
temp = tempfile.TemporaryDirectory()
os.environ.update(BLENDER_USER_SCRIPTS=temp.name, BLENDER_USER_CONFIG=temp.name+"/config")
import bpy
import numpy as np

assert bpy.ops.preferences.addon_install(filepath=str(Path("RX3_Face_Importer.zip").resolve()),
                                         enable_on_install=True) == {"FINISHED"}
from rx3_frostbite_face_converter.texture_rx3 import read_textures
from rx3_frostbite_face_converter.images import read_image
from rx3_frostbite_face_converter.files import output_name

player = "158023"
source = Path(temp.name) / "Test" / "faces"
source.mkdir(parents=True)
sample = source / face.name
shutil.copyfile(face, sample)
s = bpy.context.scene.rx3_settings
s.source = str(source.parent)
s.output = str(output)
assert bpy.ops.rx3.scan() == {"FINISHED"} and len(s.jobs) == 1
job = s.jobs[0]
assert job.name == player and job.status == "Ready"


def rows():
    return {f.role: f for f in job.files}


def remove(role):
    job.file_index = list(rows()).index(role)
    assert bpy.ops.rx3.source_remove() == {"FINISHED"}


def assign(role, path):
    assert bpy.ops.rx3.source_file(role=role, filepath=str(path)) == {"FINISHED"}


def verify_files(variant, optional, count):
    folder = output / player / f"var_{variant}"
    roles = {"head", "haircap", "color", "specmask", "haircolor", "coeff"} | set(optional)
    assert {p.name for p in folder.iterdir()} == {output_name(player, key) for key in roles}, folder
    for role, fmt in {"color": 72, "normal": 83, "expression": 83, "ambient": 80,
                      "specmask": 80, "haircolor": 78, "coeff": 98}.items():
        if role in roles:
            data = (folder/output_name(player, role)).read_bytes()
            assert data[:4] == b"DDS " and unpack_from("<I", data, 128)[0] == fmt
            h, w = unpack_from("<II", data, 12)
            assert unpack_from("<I", data, 28)[0] == max(w, h).bit_length()
    assert len(roles) == count
    return folder


assert rows()["color"].name == "face_158023_0_0_color (faces folder)"
assert rows()["expression"].member == "head_wkl_nm"
assert not rows()["ambient"].path
assert "hair" not in rows()
for pattern in ("head_*.rx3", "hair_*_0_0.rx3", "hairlod_*.rx3", "hair_*_textures.rx3"):
    assign("AUTO", next(root.rglob(pattern)))
assert "hair" in rows() and rows()["haircap"].path == rows()["hair"].path
assert bpy.ops.rx3.batch() == {"FINISHED"} and job.status == "Done", job.detail
folder = verify_files(0, {"normal", "expression", "ambient", "hair"}, 10)
maps = {r.name: r for r in read_textures(sample)}
for role, name in (("normal", "head_nm"), ("expression", "head_wkl_nm")):
    data = (folder/output_name(player, role)).read_bytes()
    assert data[148:] == b"".join(maps[name].levels)
ambient = read_image(folder/output_name(player, "ambient")).pixels()[:, :, 0]
assert ambient.min() < 90 and ambient.max() == 255 and np.std(ambient) > 5
remove("normal")
remove("hair")
remove("hairlod")
assert "normal" not in rows() and "expression" in rows() and rows()["haircap"].path
assign("ambient", folder/output_name(player, "ambient"))
assert bpy.ops.rx3.convert_fc26(use_sources=True, output=str(output)) == {"FINISHED"}
second = verify_files(1, {"expression", "ambient"}, 8)
assert (second/output_name(player, "ambient")).read_bytes() == (folder/output_name(player, "ambient")).read_bytes()
remove("expression")
assert "ambient" not in rows()
remove("color")
remove("haircolor")
remove("coeff")
remove("haircap")
remove("head")
remove("specmask")
assert len(job.files) == 6 and all(not row.path for row in job.files)
assert bpy.ops.rx3.batch() == {"FINISHED"} and job.status == "Done", job.detail
verify_files(2, set(), 6)
assert sample.read_bytes() == face.read_bytes()
print("Verified editable mappings, defaults, 11 BC5 mips and ambient", bpy.app.version_string)
