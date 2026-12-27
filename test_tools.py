"""Standalone DDS operations on generated fixtures, without Blender."""
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from rx3_face.dds import make_dds
from rx3_face.images import read_image
from rx3_face.sources import scan_sources
from rx3_face.textures import generate_coeff_mask, generate_specmask, load_maps
from rx3_face.tool_files import coeff_file, reserve_output, specmask_file, texture_target
from test_textures import COEFF, HAIR, SKIN, bc7_tile, container


class ToolTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_sibling_names(self):
        for src, name in (("face_95_0_0_COLOR.png", "face_95_0_0_specmask.dds"),
                          ("color.jpg", "specmask.dds"), ("face.tga", "face_specmask.dds"),
                          ("head_cm.dds", "head_specmask.dds")):
            self.assertEqual(texture_target(self.root / src, "specmask"), self.root / name)

    def test_no_overwrite_on_failure(self):
        path = self.root / "eyes.fbx"
        path.write_bytes(b"existing")
        with self.assertRaises(RuntimeError):
            with reserve_output(path) as output:
                self.assertEqual(output.name, "eyes_1.fbx")
                output.write_bytes(b"partial")
                raise RuntimeError("export failed")
        self.assertEqual(list(self.root.iterdir()), [path])
        self.assertEqual(path.read_bytes(), b"existing")

    def test_scanner_keeps_inputs_after_tools(self):
        for name in ("head_95_eyes_fc26.fbx", "head_95_eyes_fc26_1.fbx",
                     "hair_95_coeff.dds", "hair_95_coeff_masked.dds", "hair_95_coeff_masked_1.dds"):
            (self.root / name).touch()
        (_, _, sources), = scan_sources(self.root)
        self.assertEqual(set(sources), {"coeff"})
        self.assertEqual(Path(sources["coeff"].path).name, "hair_95_coeff.dds")

    def test_complete_head_preserves_name_and_scan(self):
        source = self.root / "head_95_0_0_mesh.fbx"
        source.write_bytes(b"original")
        dest = self.root / "converted" / source.name
        for i in range(3):
            with reserve_output(dest, variants=True) as target:
                self.assertEqual(target, dest if not i else dest.parent / f"var_{i}" / dest.name)
                target.write_bytes(bytes([i]))
        self.assertEqual(source.read_bytes(), b"original")
        self.assertEqual(dest.read_bytes(), bytes([0]))
        (_, _, sources), = scan_sources(self.root)
        self.assertEqual(Path(sources["head"].path), source)
        self.assertEqual(len(list(scan_sources(dest.parent))), 3)

    def test_specmask(self):
        path = self.root / "face_123_0_textures.rx3"
        path.write_bytes(container(("head_cm", 0, SKIN)))
        first, again = specmask_file(path), specmask_file(path)
        self.assertEqual(first.name, "face_123_0_0_specmask.dds")
        self.assertEqual(again.name, "face_123_0_0_specmask_1.dds")
        pixels = load_maps({"color": path})["color"].pixels()
        self.assertEqual(first.read_bytes(), make_dds("specmask", generate_specmask(pixels)))
        self.assertEqual(first.read_bytes(), again.read_bytes())
        self.assertEqual(unpack_from("<I", first.read_bytes(), 128)[0], 80)

    def test_coeff_replaces_existing_alpha_and_keeps_channel_order(self):
        hair, coeff = self.root / "hair.dds", self.root / "coeff.dds"
        rgb = np.full((8, 8, 4), [42, 80, 120, 0], np.uint8)
        rgb[:, ::2, :3] = 220
        hair.write_bytes(make_dds("haircolor", rgb))
        payload = make_dds("haircolor", np.full((4, 4, 4), [140, 50, 180, 253], np.uint8))
        coeff.write_bytes(payload)
        mask = generate_coeff_mask(read_image(hair).pixels(), (4, 4))
        for legacy in (False, True):
            output = coeff_file(hair, coeff, legacy=legacy)
            data = output.read_bytes()
            self.assertEqual(unpack_from("<I", data, 128)[0], 98)
            self.assertEqual(unpack_from("<I", data, 28)[0], 3)
            actual = bc7_tile(data[148:164])
            expected = read_image(coeff).pixels()
            if legacy:
                expected[:, :, 1] = expected[:, :, 2]
                expected[:, :, 2] = 255
            expected[:, :, 3] = mask
            np.testing.assert_allclose(actual, expected, atol=4)
        self.assertEqual(coeff.read_bytes(), payload)
        self.assertEqual(output.name, "coeff_masked_1.dds")
        with self.assertRaisesRegex(ValueError, "different"):
            coeff_file(hair, hair)

    def test_combined_hair_container(self):
        path = self.root / "hair_123_0_textures.rx3"
        path.write_bytes(container(("hair_cm", 2, HAIR), ("hair_coeff", 0, COEFF)))
        output = coeff_file(path, path)
        self.assertEqual(output.name, "hair_123_0_0_coeff.dds")
        rgba = bc7_tile(output.read_bytes()[148:164])
        self.assertTrue((rgba[:, :, 2] == 255).all())
        self.assertTrue((rgba[:, :, 3] < 160).all())
        path.write_bytes(container(("hair_cm", 2, HAIR)))
        with self.assertRaisesRegex(ValueError, "No coeff"):
            coeff_file(path, path)
