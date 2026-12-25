"""Loose asset discovery and data-preserving expression exports."""
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
import unittest

import numpy as np

from rx3_face.dds import decode
from rx3_face.files import export_paths, output_name
from rx3_face.images import ImageMap, read_image
from rx3_face.sources import guess_role, inspect_file, preview_name, scan_sources, visible_roles
from rx3_face.textures import convert_textures, expression_ambient, render_maps
from test_textures import container, MASK, SKIN


class Sources(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_loose_names(self):
        for role, files in {
            "color": ["color.png", "FACE.JPG", "head_cm.tga", "face_32_0_0_color.dds"],
            "normal": ["bump.jpg", "head_nm.tga", "face_32_normal.png"],
            "expression": ["wrinkles.hdr", "head_wkl_nm.dds", "face_expression_32_0_0_normal.dds"],
            "ambient": ["face_expression_32_0_0_ambient.dds", "ambient.png"],
            "specmask": ["head_sk.jpeg", "specmask.tga"],
            "haircolor": ["hair.png", "hair/color.TGA", "hair_32_0_0_color.dds"],
            "coeff": ["hair_coeff.dds", "coeff.jpeg"],
            "head": ["head_32.obj", "head_32_0_0_mesh.fbx"],
            "hair": ["hair_32.glb"], "haircap": ["haircap.gltf"], "hairlod": ["hair_lod.fbx"],
            None: ["eyes_32_color.png", "preview.jpg", "unknown.png"],
        }.items():
            for name in files:
                with self.subTest(name=name):
                    self.assertEqual(guess_role(self.root/name), role)

    def test_destinations_and_optional_roles(self):
        self.assertEqual(set(visible_roles({})), {"head", "haircap", "color", "specmask", "haircolor", "coeff"})
        self.assertIn("ambient", visible_roles({"expression": 1}))
        self.assertNotIn("ambient", visible_roles({"ambient": 1}))
        self.assertEqual(preview_name("123", "color", self.root/"faces"/"a.png"),
                         "face_123_0_0_color (faces folder)")
        self.assertEqual(output_name("123", "expression"), "face_expression_123_0_0_normal.dds")
        self.assertEqual(output_name("123", "ambient"), "face_expression_123_0_0_ambient.dds")
        with export_paths(self.root, "123", ("expression", "ambient"), ("head", "haircap")) as paths:
            self.assertNotIn("hair", paths)
            self.assertEqual(paths["expression"].name, output_name("123", "expression"))

    def test_keep_editions_separate(self):
        for variant in ("a", "b"):
            base = self.root / variant
            for name in ("models/head_91.fbx", "faces/face.png", "hair/hair_91.tga"):
                path = base / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.touch()
        jobs = list(scan_sources(self.root))
        self.assertEqual(len(jobs), 2)
        for player, base, sources in jobs:
            self.assertEqual(player, "91")
            self.assertEqual(set(sources), {"head", "color", "haircolor"})
            self.assertTrue(all(Path(item.path).is_relative_to(base) for item in sources.values()))

    def test_ambiguity_and_manual_assignment(self):
        for name in ("head_23.obj", "head_31.obj", "face.png"):
            (self.root/name).touch()
        jobs = list(scan_sources(self.root))
        self.assertEqual(len(jobs), 2)
        self.assertTrue(all(items["color"].issue for _, _, items in jobs))
        manual = inspect_file(self.root/"unusual.jpeg", "haircolor")
        self.assertIn("haircolor", manual)
        with self.assertRaises(ValueError):
            inspect_file(self.root/"face.png", "head")

    def test_preserve_bc5_and_generated_pair(self):
        regular = bytes([33, 33, 0, 0, 0, 0, 0, 0, 149, 149, 0, 0, 0, 0, 0, 0])
        wrinkle = bytes([128, 128, 0, 0, 0, 0, 0, 0])*2
        path = self.root/"face_31_0_textures.rx3"
        path.write_bytes(container(("head_wkl_nm", 7, wrinkle), ("head_sk", 0, MASK),
                                   ("head_nm", 7, regular), ("head_cm", 0, SKIN)))
        maps, _ = convert_textures(path)
        self.assertEqual(set(maps), {"normal", "expression", "ambient", "color", "specmask"})
        for key, block in (("normal", regular), ("expression", wrinkle)):
            self.assertEqual(maps[key][148:164], block)
            self.assertEqual(unpack_from("<I", maps[key], 128)[0], 83)
        self.assertEqual(unpack_from("<I", maps["ambient"], 128)[0], 80)
        np.testing.assert_array_equal(decode(7, 4, 4, regular)[0, 0], [33, 149, 255, 255])
        self.assertTrue(np.all(decode(4, 4, 4, maps["ambient"][148:156]) == 255))
        (self.root/"face_31_0_0_normal.dds").write_bytes(maps["normal"])
        (_, _, sources), = scan_sources(self.root)
        self.assertTrue(sources["normal"].path.endswith(".dds"))
        self.assertEqual(sources["expression"].member, "head_wkl_nm")

    def test_ambient_responds_to_crease_and_accepts_replacement(self):
        pixels = np.full((32, 32, 4), 128, dtype=np.uint8)
        pixels[:, 12:16, 0], pixels[:, 16:20, 0] = 170, 86
        normal = ImageMap("expression", pixels)
        ambient = expression_ambient(normal, pixels)
        self.assertTrue(np.all(ambient[:, 15:17] < ambient[:, :2]))
        path = self.root / "ambient.dds"
        path.write_bytes(render_maps({"expression": normal})[0]["ambient"])
        result, _ = render_maps({"expression": normal, "ambient": read_image(path)})
        self.assertEqual(result["ambient"], path.read_bytes())
        self.assertNotIn("ambient", render_maps({"ambient": read_image(path)})[0])
