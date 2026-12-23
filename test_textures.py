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
from rx3_face.textures import convert_textures, generate_coeff_mask, generate_specmask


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


def bc5_tile(data):
    """Read one 16-byte BC5_UNORM tile independently of the exporter."""
    def channel(block):
        a, b = block[:2]
        n = 7 if a > b else 5
        palette = [a, b] + [((n-i)*a + i*b)//n for i in range(1, n)]
        if a <= b:
            palette.extend((0, 255))
        bits = int.from_bytes(block[2:], "little")
        return [palette[(bits >> (3*i)) & 7] for i in range(16)]
    return np.array([channel(data[:8]), channel(data[8:])]).T.reshape(4, 4, 2)


def bc7_tile(data):
    """Scalar reader for BC7 modes 4 and 5, with no component rotation."""
    bits = int.from_bytes(data, "little")

    def read(n):
        nonlocal bits
        x = bits & ((1 << n) - 1)
        bits >>= n
        return x

    mode = read(8)
    if mode not in (16, 32, 144):
        raise ValueError("Unexpected BC7 mode, rotation or index selection")
    rgb, alpha, index = (7, 8, 2) if mode == 32 else (5, 6, 3)
    endpoints = []
    for precision in (rgb, rgb, rgb, alpha):
        ends = [read(precision) for _ in range(2)]
        endpoints.append([(v << (8 - precision)) | (v >> (2 * precision - 8)) for v in ends])
    colors = [read(1 if i == 0 else 2) for i in range(16)]
    masks = [read(index - 1 if i == 0 else index) for i in range(16)]
    weights = {2: [0, 21, 43, 64], 3: [0, 9, 18, 27, 37, 46, 55, 64]}
    pixels = []
    for c, a in zip(colors, masks):
        first, second = weights[2][c], weights[index][a]
        factors = [second] * 3 + [first] if mode == 144 else [first] * 3 + [second]
        pixels.append([((64 - w)*lo + w*hi + 32)//64 for w, (lo, hi) in zip(factors, endpoints)])
    return np.array(pixels).reshape(4, 4, 4)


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
            for name, fmt in (("color", 72), ("specmask", 80), ("coeff", 98), ("haircolor", 78)):
                dds = maps[name]
                self.assertEqual(dds[:4], b"DDS ")
                self.assertEqual(dds[84:88], b"DX10")
                self.assertEqual(unpack_from("<5I", dds, 128), (fmt, 3, 0, 1, 0))
                self.assertEqual(unpack_from("<I", dds, 28)[0], 3)
                self.assertEqual(len(dds), 148 + 3 * (16 if fmt in (78, 98) else 8))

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
            normal = maps.pop("normal")
            self.assertEqual(unpack_from("<I", normal, 128)[0], 83)
            np.testing.assert_array_equal(bc5_tile(normal[148:164]), decode(0, 4, 4, block)[:, :, :2])
            self.assertEqual(maps, expected)

    def test_normal_converts_rgb_to_bc5_and_preserves_existing_mask(self):
        path = self.root / "face.rx3"
        path.write_bytes(container(("head_cm", 0, SKIN), ("head_sk", 0, MASK)))
        expected, _ = convert_textures(path)
        for fmt, block in [(0, NORMAL), (1, b"\x77"*8 + NORMAL),
                           (2, bytes([119, 51, 0, 0, 0, 0, 0, 0]) + NORMAL)]:
            with self.subTest(fmt=fmt):
                path.write_bytes(chunkzip(container(("head_sk", 0, MASK), ("head_nm", fmt, block),
                                                    ("head_cm", 0, SKIN))))
                maps, note = convert_textures(path)
                self.assertIn("RX3 specmask", note)
                normal = maps.pop("normal")
                self.assertEqual(maps, expected)
                self.assertEqual(normal[84:88], b"DX10")
                self.assertEqual(unpack_from("<5I", normal, 128), (83, 3, 0, 1, 0))
                self.assertEqual(unpack_from("<I", normal, 20)[0], 16)
                self.assertEqual(unpack_from("<I", normal, 28)[0], 3)
                self.assertEqual(len(normal), 148 + 3*16)
                for start in (148, 164, 180):
                    tile = bc5_tile(normal[start:start+16])
                    np.testing.assert_array_equal(tile, decode(fmt, 4, 4, block)[:, :, :2])

    def test_unnamed_packed_normal_only(self):
        path = self.root / "face.rx3"
        packed = bytes([201, 49, 17, 83, 42, 66, 212, 3]) + pack("<HHI", 0xfc00, 0xfc00, 0)
        path.write_bytes(container(("", 2, packed), names=False))
        maps, _ = convert_textures(path)
        self.assertEqual(set(maps), {"normal"})
        tile = maps["normal"][148:164]
        self.assertEqual(tile[:8], packed[:8])
        np.testing.assert_array_equal(bc5_tile(tile), decode(2, 4, 4, packed)[:, :, [3, 1]])

    def test_normal_interleaves_xy_per_block(self):
        source, = parse_textures(container(("head_nm", 0, NORMAL)))
        source.width = 8
        source.levels = [NORMAL + MASK]
        pixels = source.pixels()
        dds = make_dds("normal", pixels, source)
        self.assertEqual(unpack_from("<I", dds, 20)[0], 32)
        self.assertEqual(len(dds), 148 + 32 + 3*16)
        for i in (0, 1):
            tile = bc5_tile(dds[148+16*i:164+16*i])
            np.testing.assert_array_equal(tile, pixels[:, i*4:i*4+4, :2])
        with self.assertRaises(ValueError):
            make_dds("normal", pixels)

    def test_packed_normal_uses_same_channels_for_every_mip(self):
        alpha = bytes([82, 45, 0, 0, 0, 0, 0, 0])
        packed = alpha + pack("<HHI", 0x0400, 0x0400, 0)
        source, = parse_textures(container(("head_nm", 2, packed)))
        # A supplied mip may have a different average green value.
        source.levels.append(alpha + pack("<HHI", 0x0600, 0x0600, 0))
        normal = make_dds("normal", source.pixels(), source)
        self.assertEqual(normal[164:172], alpha)
        self.assertEqual(bc5_tile(normal[164:180])[0, 0].tolist(), [82, 195])

    def test_normal_generated_mips_renormalize_vectors(self):
        # Alternate a forward and a sideways normal. Their normalized average
        # has X near 0.71, which is approximately 218 in UNORM8.
        block = pack("<HHI", 0xfc00, 0x841f, 0x44444444)
        source, = parse_textures(container(("head_nm", 0, block)))
        normal = make_dds("normal", source.pixels(), source)
        np.testing.assert_allclose(bc5_tile(normal[164:180])[0, 0], [218, 131], atol=3)

    def test_normal_keeps_supplied_mips(self):
        source, = parse_textures(container(("head_nm", 0, NORMAL)))
        # Distinct lower levels reveal any unwanted mip regeneration.
        source.levels.extend([MASK, pack("<HHI", 0x7bdf, 0x7bdf, 0)])
        dds = make_dds("normal", source.pixels(), source)
        for i, block in enumerate(source.levels):
            size = 4 >> i
            tile = bc5_tile(dds[148+16*i:164+16*i])
            np.testing.assert_array_equal(tile[:size, :size], decode(0, size, size, block)[:, :, :2])

    def test_generated_mask(self):
        color = np.full((512, 512, 3), [160, 125, 97], dtype=np.uint8)
        color[:60] = [32, 24, 19]
        mask = generate_specmask(color)
        patch = mask[90:115, 210:300]
        self.assertGreater(np.median(patch), 235)
        self.assertGreater(np.count_nonzero(patch < 160), 10)
        self.assertFalse(mask[:40].any())
        color[:60] = [190, 184, 145]
        color[20, 256] = [230, 200, 150]
        self.assertFalse(generate_specmask(color)[:40].any())

    def test_pores_and_hair_with_and_without_head_sk(self):
        source = np.full((128, 128), 255, dtype=np.uint8)
        source[48:56, 20:36] = 0  # Authored feature absent from the color map.
        for tone in ([185, 143, 125], [85, 61, 43]):
            color = np.full((256, 256, 3), tone, dtype=np.uint8)
            color[:32] = [24, 18, 12]
            color[50, 128] -= 6
            for guide in (None, source):
                mask = generate_specmask(color, guide)
                self.assertEqual(mask.shape, (256, 256))
                self.assertFalse(mask[:20].any())
                self.assertTrue(235 < np.median(mask[45:60, 110:145]) < 255)
                self.assertLess(mask[50, 128], 130)
                self.assertEqual(mask[102, 52] == 0, guide is not None)
                np.testing.assert_array_equal(mask, generate_specmask(color, guide))

    def test_detail_preserves_higher_resolution_coverage(self):
        color = np.full((64, 64, 3), [175, 140, 115], dtype=np.uint8)
        guide = np.full((128, 128), 255, dtype=np.uint8)
        guide[54:60, 35:39] = 0
        mask = generate_specmask(color, guide)
        self.assertEqual(mask.shape, guide.shape)
        self.assertFalse(mask[54:60, 35:39].any())
        self.assertGreater(np.median(mask[54:60, 39:41]), 210)

    def test_coeff_bc7_channels(self):
        for fmt, data in [
            (0, COEFF),
            (0, pack("<HHI", 0x0000, 0xffff, 0xffffffff)),  # transparent BC1
            (2, bytes(8) + pack("<HHI", 0x0000, 0x07ff, 0xe4e4e4e4)),
            (2, bytes(8) + pack("<HHI", 0x07e0, 0x07e0, 0xffffffff)),
        ]:
            raster, = parse_textures(container(("hair_coeff", fmt, data)))
            rgba = raster.pixels()
            expected = rgba[:, :, [0, 2, 1]].copy()
            expected[:, :, 2] = 255
            dds = make_dds("coeff", rgba, raster)
            result = bc7_tile(dds[148:164])
            np.testing.assert_array_equal(result[:, :, 3], rgba[:, :, 3])
            np.testing.assert_allclose(result[:, :, :3], expected, atol=5)

    def test_bc7_dxt1_midpoint_uses_finer_rgb_indices(self):
        block = pack("<HHI", 0x001f, 0x07e0, 0x24242424)
        raster, = parse_textures(container(("hair_coeff", 0, block)))
        dds = make_dds("coeff", raster.pixels(), raster)
        # Mode 4 with 3-bit color indices. Weight 27/64 is the closest
        # available interpolation to the DXT1 midpoint at 127.
        self.assertEqual(dds[148], 144)
        result = bc7_tile(dds[148:164])
        np.testing.assert_array_equal(result[0, :, 1], [255, 0, 108, 255])
        self.assertTrue(np.all(result[:, :, 2:] == 255))

    def test_bc7_independent_anchors_and_alpha_precision(self):
        pixels = np.zeros((4, 4, 4), dtype=np.uint8)
        pixels[:, :, 0] = [255, 0, 255, 0]
        for alpha, mode in (([0, 36, 72, 108, 147, 183, 219, 255], 16), ([89, 143], 32)):
            for values in (alpha, alpha[::-1]):
                pixels[:, :, 3] = np.resize(values, (4, 4))
                data = make_dds("coeff", pixels)
                self.assertEqual(data[148], mode)
                result = bc7_tile(data[148:164])
                np.testing.assert_array_equal(result[:, :, 0], pixels[:, :, 0])
                np.testing.assert_allclose(result[:, :, 3], pixels[:, :, 3], atol=1)

    def test_coeff_mask_from_unmasked_color(self):
        hair = np.full((32, 32, 4), 35, dtype=np.uint8)
        hair[:, 12:14, :3] = 155
        hair[:, 14:16, :3] = 4
        hair[:, :, 3] = 0
        for shape in ((16, 16), (32, 32), (64, 64)):
            mask = generate_coeff_mask(hair, shape)
            self.assertEqual(mask.shape, shape)
            self.assertEqual(mask[0, 0], 116)
            self.assertLess(mask.min(), 110)
            self.assertGreater(mask.max(), 130)
            visible = hair.copy()
            visible[:, :, 3] = 255
            np.testing.assert_array_equal(generate_coeff_mask(visible, shape), mask)

    def test_missing_and_supplied_coeff_masks(self):
        path = self.root / "hair.rx3"
        for fmt, block in ((0, COEFF), (1, bytes(8) + COEFF), (2, bytes([255])*8 + COEFF)):
            path.write_bytes(container(("hair_cm", 2, HAIR), ("hair_coeff", fmt, block)))
            maps, note = convert_textures(hair_path=path)
            self.assertIn("High Pass coeff mask", note)
            self.assertEqual(maps["haircolor"][148:164], HAIR)
            expected = generate_coeff_mask(decode(2, 4, 4, HAIR), (4, 4))
            np.testing.assert_allclose(bc7_tile(maps["coeff"][148:164])[:, :, 3], expected, atol=6)
        alpha = bytes([152, 86, 65, 16, 4, 65, 16, 4])
        block = alpha + COEFF
        path.write_bytes(container(("hair_cm", 2, HAIR), ("hair_coeff", 2, block)))
        maps, note = convert_textures(hair_path=path)
        self.assertIn("RX3 coeff mask", note)
        np.testing.assert_allclose(bc7_tile(maps["coeff"][148:164])[:, :, 3],
                                   decode(2, 4, 4, block)[:, :, 3], atol=2)

    def test_haircolor_missing_mips_average_srgb_and_linear_alpha(self):
        hair = np.zeros((2, 2, 4), dtype=np.uint8)
        hair[0] = 255
        dds = make_dds("haircolor", hair)
        rgba = decode(2, 1, 1, dds[164:180])
        np.testing.assert_allclose(rgba[0, 0, :3], [188, 188, 188], atol=4)
        self.assertEqual(rgba[0, 0, 3], 128)

    def test_authored_coeff_alpha_levels_are_preserved(self):
        source, = parse_textures(container(("hair_coeff", 2, bytes([116])*2 + bytes(6) + COEFF)))
        source.levels.append(bytes([147])*2 + bytes(6) + COEFF)
        dds = make_dds("coeff", source.pixels(), source)
        for i, value in enumerate((116, 147, 147)):
            self.assertTrue(np.all(bc7_tile(dds[148+16*i:164+16*i])[:, :, 3] == value))

    def test_coeff_blue_is_white_in_supplied_and_generated_mips(self):
        for green in (0x0000, 0x07e0):
            block = pack("<HHI", 0xf800 | green, 0x001f | green, 0xe4e4e4e4)
            source, = parse_textures(container(("hair_coeff", 0, block)))
            source.levels.append(pack("<HHI", 0x041f, 0x041f, 0))
            mask = np.array([[100, 140, 100, 140]] * 4, dtype=np.uint8)
            dds = make_dds("coeff", source.pixels(), source, coeff_mask=mask)
            for i, size in enumerate((4, 2, 1)):
                pixels = bc7_tile(dds[148+16*i:164+16*i])[:size, :size]
                self.assertTrue(np.all(pixels[:, :, 2] == 255))
                np.testing.assert_allclose(pixels[:, :, 3], mask if not i else 120, atol=1)
                if size < 4:
                    self.assertTrue(np.all(pixels[:, :, 1] == 255))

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
                self.assertEqual({p.parent for p in paths.values()}, {self.root / "23/var_0"})
                paths["color"].write_bytes(b"partial DDS")
                raise RuntimeError("interrupted")
        self.assertFalse(list((self.root / "23").iterdir()))


if __name__ == "__main__":
    unittest.main()
