"""Measure both eyes in the reimported Fabiański FBXs from FIFA 17 to FC 25."""
from pathlib import Path
import csv
import os
import shutil
import sys
import tempfile

import numpy as np


PROBES = [(0, .10), (0, .15), (0, .20), (1, .05), (1, .075), (1, .10)]


def read(path):
    with temporary_data(bpy.context):
        objects = import_objects(path)
        eyes = sorted((obj for obj in objects if obj.name.startswith("eyes_mat:")),
                      key=lambda obj: obj.name)
        assert len(eyes) == 2 and all(o.find_armature() for o in eyes)
        return [snapshot(o) for o in eyes]


def compare(path, original, template, writer, player_reference, year):
    pair = read(path)
    for level, radius in PROBES:
        actual = landmarks(pair[level], radius, low=bool(level))
        expected = landmarks(original[level], radius, low=bool(level))
        diff = actual - expected
        centers = np.linalg.norm(diff[:, :3], axis=1)
        for side, values in enumerate(actual):
            writer.writerow([year, "player" if player_reference else "default", level, radius,
                             ("-X", "+X")[side], *values, *diff[side], centers[side]])
        if level == 0:
            limit = .004 if radius == .15 else .15
            assert np.max(centers) < .012 and np.abs(diff[:, 3:]).max() < limit, (path, diff)
        elif year < 21:
            # The bundled template adjusts only the central island on UV0.
            xyz, faces, uv, uv1 = pair[1]
            old_xyz, old_faces, old_uv, old_uv1 = template[1]
            np.testing.assert_allclose(xyz, old_xyz, rtol=0, atol=.001)
            np.testing.assert_array_equal(faces, old_faces)
            np.testing.assert_array_equal(uv1, old_uv1)
            outer = abs(old_uv[:, :, 0] - .5) >= .2
            np.testing.assert_array_equal(uv[outer], old_uv[outer])
            assert centers.max() < .13 and np.abs(diff[:, 3:]).max() < .07
            if player_reference:
                np.testing.assert_array_equal(uv, old_uv)
                assert centers.max() < .001 and np.abs(diff[:, 3:]).max() < .001
        else:
            assert centers.max() < .001 and np.abs(diff[:, 3:]).max() < .001
        if radius == .15 or (level == 1 and radius == .10):
            print(year, path.parent.parent.parent.name, level, "center / width / height (mm)",
                  np.round([centers.max(), *np.abs(diff[:, 3:]).max(axis=0)], 7))


def check(source, reference, output):
    original = read(reference)
    default = read(Path(default_path()))
    settings = bpy.context.scene.rx3_settings.tools
    settings.reference = str(reference)
    output.mkdir(parents=True, exist_ok=False)
    with (output / "iris.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["edition", "reference", "lod", "uv_radius", "side", "x_mm", "y_mm", "z_mm",
                         "width_mm", "height_mm", "dx_mm", "dy_mm", "dz_mm",
                         "dwidth_mm", "dheight_mm", "center_distance_mm"])
        for label in ("default", "player"):
            settings.use_default = label == "default"
            template = default if settings.use_default else original
            for year in range(17, 26):
                src, = (source / str(year)).glob("head_164835*.fbx")
                folder = output / label / str(year)
                folder.mkdir(parents=True)
                model = folder / src.name
                shutil.copyfile(src, model)
                assert bpy.ops.rx3.convert_eye_heads(filepath=str(model)) == {"FINISHED"}
                result = folder / "converted" / model.name
                assert result == Path(settings.last_head)
                compare(result, original, template, writer, not settings.use_default, year)


if __name__ == "__main__":
    package, source, reference, output = [Path(p).resolve() for p in sys.argv[1:]]
    with tempfile.TemporaryDirectory() as temp:
        os.environ.update(BLENDER_USER_SCRIPTS=temp, BLENDER_USER_CONFIG=temp + "/config")
        import bpy
        assert bpy.ops.preferences.addon_install(filepath=str(package), enable_on_install=True) == {"FINISHED"}
        from rx3_frostbite_face_converter.models import temporary_data, import_objects
        from rx3_frostbite_face_converter.sidebar import default_path
        from check_eyes import snapshot, landmarks
        check(source, reference, output)
        print("Iris comparisons passed", bpy.app.version_string)
