"""Small generated RX3 containers. No game assets or Blender imports needed."""
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
import unittest
import zlib

import numpy as np

from rx3_face.dds import decode, make_dds
from rx3_face.files import discover, find_texture, export_paths
from rx3_face.reader import NAMES, RASTER
from rx3_face.texture_rx3 import parse_textures
from rx3_face.textures import convert_textures, generate_specmask


def container(*maps, names=True):
    sections = []
    strings = bytearray()
    for name, fmt, block in maps:
        # Each synthetic image is one 4x4 level.
        level = pack("<4I", len(block), 1, len(block), 0) + block
        header = pack("<IBB5H", 16+len(level), 1, fmt, 1, 4, 4, 1, 1)
        sections.append((RASTER, header+level))
        strings += pack("<2I", RASTER, len(name)+1) + name.encode() + b"\0"
    if names:
        sections.append((NAMES, pack("<4I", len(strings)+16, len(maps), 0, 0) + strings))
    start = 16 + 16 * len(sections)
    table, body = bytearray(), bytearray()
    for kind, data in sections:
        table += pack("<4I", kind, start+len(body), len(data), 0)
        body += data
    return pack("<4s3I", b"RX3l", 4, start+len(body), len(sections)) + table + body


def chunkzip(data):
    chunks = [data[i:i+89] for i in range(0, len(data), 89)]
    result = pack(">8s5I4x", b"chunkzip", 2, len(data), 89, len(chunks), 16)
    for chunk in chunks:
        compressed = zlib.compress(chunk, wbits=-15)
        result += bytes(-len(result) % 4) + pack(">8xII", len(compressed), 1) + compressed
    return result


SKIN = pack("<HHI", 0xbc2a, 0x92c4, 0xe4e4e4e4)
MASK = pack("<HHI", 0xffff, 0x001f, 0xaaaaaaaa)  # R/G = 170, B = 255
NORMAL = pack("<HHI", 0x841f, 0x841f, 0)
COEFF = pack("<HHI", 0xffff, 0x07e0, 0xe4e4e4e4)
HAIR = bytes([123, 51, 0, 0, 0, 0, 0, 0]) + SKIN


class TextureTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_renamed_and_reordered_rasters(self):
        face, hair = self.root / "face.rx3", self.root / "hair.rx3"
        for names in (False, True):
            face.write_bytes(chunkzip(container(("head_cm", 0, MASK), ("head_sk", 0, SKIN), names=names)))
            hair.write_bytes(container(("hair_coeff", 2, HAIR), ("hair_cm", 0, COEFF), names=names))
            maps, note = convert_textures(face, hair)
            self.assertIn("RX3 specmask", note)
            self.assertEqual(maps["color"][148:156], SKIN)
            self.assertEqual(maps["haircolor"][148:164], HAIR)
            self.assertEqual(maps["specmask"][148:150], bytes([170, 170]))
            self.assertEqual(set(maps), {"color", "specmask", "coeff", "haircolor"})
            for name, fmt in (("color", 72), ("specmask", 80), ("coeff", 71), ("haircolor", 77)):
                dds = maps[name]
                self.assertEqual(dds[:4], b"DDS ")
                self.assertEqual(dds[84:88], b"DX10")
                self.assertEqual(unpack_from("<5I", dds, 128), (fmt, 3, 0, 1, 0))
                self.assertEqual(unpack_from("<I", dds, 28)[0], 3)
                self.assertEqual(len(dds), 148 + 3 * (16 if fmt == 77 else 8))

    def test_optional_normal_is_independent_of_generated_mask(self):
        path = self.root / "face.rx3"
        path.write_bytes(container(("head_cm", 0, SKIN)))
        expected, note = convert_textures(path)
        self.assertEqual(set(expected), {"color", "specmask"})
        self.assertIn("Generated", note)
        for name, block in [("modded", NORMAL), ("head_bump", MASK), ("normal", NORMAL)]:
            path.write_bytes(container((name, 0, block), ("face", 0, SKIN)))
            maps, note = convert_textures(path)
            self.assertIn("RX3 normal", note)
            self.assertEqual(maps.pop("normal")[148:156], block)
            self.assertEqual(maps, expected)

    def test_normal_preserves_format_alpha_and_existing_mask(self):
        path = self.root / "face.rx3"
        path.write_bytes(container(("head_cm", 0, SKIN), ("head_sk", 0, MASK)))
        expected, _ = convert_textures(path)
        for fmt, dxgi, block in [(0, 71, NORMAL), (1, 74, b"\x77"*8 + NORMAL),
                                 (2, 77, bytes([119, 51, 0, 0, 0, 0, 0, 0]) + NORMAL)]:
            with self.subTest(fmt=fmt):
                path.write_bytes(chunkzip(container(("head_sk", 0, MASK), ("head_nm", fmt, block),
                                                    ("head_cm", 0, SKIN))))
                maps, note = convert_textures(path)
                self.assertIn("RX3 specmask", note)
                normal = maps.pop("normal")
                self.assertEqual(maps, expected)
                self.assertEqual(unpack_from("<I", normal, 128)[0], dxgi)
                self.assertEqual(unpack_from("<I", normal, 28)[0], 3)
                self.assertEqual(len(normal), 148 + 3*len(block))
                self.assertEqual(normal[148:148+len(block)], block)
                if fmt:
                    self.assertEqual(decode(fmt, 1, 1, normal[-16:])[0, 0, 3], 119)

    def test_unnamed_packed_normal_only(self):
        path = self.root / "face.rx3"
        packed = bytes(range(8)) + pack("<HHI", 0xfc00, 0xfc00, 0)
        path.write_bytes(container(("", 2, packed), names=False))
        maps, _ = convert_textures(path)
        self.assertEqual(set(maps), {"normal"})
        self.assertEqual(maps["normal"][148:164], packed)

    def test_normal_keeps_supplied_mips(self):
        source, = parse_textures(container(("head_nm", 0, NORMAL)))
        # Distinct lower levels reveal any unwanted mip regeneration.
        source.levels.extend([MASK, SKIN])
        dds = make_dds("normal", source.pixels(), source)
        self.assertEqual(dds[148:], NORMAL + MASK + SKIN)

    def test_generated_mask(self):
        color = np.full((512, 512, 3), [160, 125, 97], dtype=np.uint8)
        color[:60] = [32, 24, 19]
        mask = generate_specmask(color)
        self.assertGreater(mask[100, 256], 240)
        self.assertLess(mask[20, 256], 10)
        color[:60] = [190, 184, 145]
        self.assertLess(generate_specmask(color)[20, 256], 10)

    def test_coeff_rgb_and_bc1_endpoint_order(self):
        for fmt, data in [
            (0, COEFF), (0, pack("<HHI", 0x001f, 0x07e0, 0x24242424)),
            (2, bytes(8) + pack("<HHI", 0x0000, 0x07ff, 0xe4e4e4e4)),
            (2, bytes(8) + pack("<HHI", 0x07e0, 0x07e0, 0xffffffff)),
        ]:
            raster, = parse_textures(container(("hair_coeff", fmt, data)))
            rgba = raster.pixels()
            expected = rgba[:, :, [0, 2, 1]].copy()
            expected[:, :, 2] = 255 - expected[:, :, 2]
            dds = make_dds("coeff", rgba, raster)
            result = decode(0, 4, 4, dds[148:156])
            self.assertTrue(np.all(result[:, :, 3] == 255))
            np.testing.assert_allclose(result[:, :, :3], expected, atol=5)

    def test_truncation_and_invalid_mips(self):
        data = container(("head_cm", 0, SKIN))
        for bad in [data[:-1], chunkzip(data)[:-1], b"chunkzip", b"RX3l",
                    data.replace(pack("<4I", 8, 1, 8, 0), pack("<4I", 8, 1, 7, 0))]:
            with self.assertRaises(ValueError):
                parse_textures(bad)

    def test_discovery_and_rollback(self):
        head = self.root / "heads/head_23_0.rx3"
        hair = self.root / "hair/hair_23_0_0.rx3"
        face = self.root / "faces/mod.rx3"
        for directory in (head.parent, hair.parent, face.parent):
            directory.mkdir()
        head.touch()
        hair.touch()
        (self.root / "hairlod_23_0.rx3").touch()
        face.write_bytes(container(("changed", 0, SKIN)))
        custom = hair.with_name("hair_23_0.rx3")
        custom.write_bytes(container(("a", 0, COEFF), ("b", 2, HAIR)))
        self.assertEqual(find_texture(head, "23", "face"), face)
        self.assertEqual(find_texture(hair, "23", "hair"), custom)
        self.assertEqual(list(discover(self.root))[0][2], "")
        (face.parent / "other.rx3").write_bytes(face.read_bytes())
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            find_texture(head, "23", "face")
        with self.assertRaises(RuntimeError):
            with export_paths(self.root, "23", ("coeff", "color")) as paths:
                self.assertEqual(len(paths), 5)
                self.assertEqual(len({p.stem.split("_")[-1] for p in paths.values()}), 1)
                raise RuntimeError("interrupted")
        self.assertFalse(list((self.root / "23").iterdir()))


if __name__ == "__main__":
    unittest.main()
