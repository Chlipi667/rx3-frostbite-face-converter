from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory
import unittest

import rx3_face
from rx3_face.reader import NAMES, Part, _repair_hair_faces, parse


def sample(bad_index=False, half=False, strip=False):
    desc = b"p0:00:00:0001:3f32 n0:0C:00:0001:3s10n t0:10:00:0001:2f16 i0:14:00:0001:4u8 w0:18:00:0001:4u8\0"
    if half:
        desc = desc.replace(b"3f32", b"4f16")
    verts = b""
    for xyz in [(0,0,0), (100,0,0), (0,100,200), (100,100,0)]:
        verts += pack("<4e4x", *xyz, 1) if half else pack("<3f", *xyz)
        verts += pack("<I2e8B", 1023, .25, .75, 7,0,0,0,255,0,0,0)
    indices = pack("<4I", 0,1,2,3) if strip else pack("<3H", 0,1,9 if bad_index else 2)
    table = body = b""
    for kind, count, stride, chunk in [(3263271920,len(desc),0,desc), (5798561,4,28,verts),
                                        (5798132,4 if strip else 3,4 if strip else 2,indices)]:
        length = len(chunk)+16
        table += pack("<4I", kind,64+len(body),length,0)
        body += pack("<4I", length,count,stride,0)+chunk
    return pack("<4s3I", b"RX3l",4,64+len(body),3)+table+body


class TestRX3(unittest.TestCase):
    def test_hair_buffers(self):
        # Two distinct mesh buffers, with the cap first in the RX3 name table.
        data = sample()
        names = b"geo_haircap_lashShape.VertexBuffer.0\0geo_hairShape.VertexBuffer.0\0"
        body = data[64:] + data[64:].replace(pack("<3f", 0, 100, 200), pack("<3f", 0, 100, 300))
        table = b""
        for start in (128, 128 + len(data) - 64):
            for pos in (16, 32, 48):
                kind, offset, length = unpack_from("<3I", data, pos)
                table += pack("<4I", kind, start+offset-64, length, 0)
        table += pack("<4I", NAMES, 128+len(body), 16+len(names), 0)
        body += bytes(16) + names
        data = pack("<4s3I", b"RX3l", 4, 128+len(body), 7) + table + body
        cap, strand = parse(data)
        self.assertNotEqual(cap.positions, strand.positions)
        self.assertEqual(parse(data, hair=True), [strand, cap])
        self.assertEqual(parse(data.replace(b"geo_", b"xyz_"), hair=True), [cap, strand])

    def test_repeated_hair_faces(self):
        part = Part([(0,0,0), (1,0,0), (0,1,0)],
                    [(0,1,2), (1,2,0), (0,2,1), (2,1,0)],
                    {"t0": [(0,0), (1,0), (0,1)], "t1": [(1,1), (0,1), (1,0)]})
        _repair_hair_faces(part)
        self.assertEqual(part.faces, [(0,1,2), (3,4,5)])
        for values in (part.positions, *part.channels.values()):
            self.assertEqual(values[3:], [values[0], values[2], values[1]])

    def test_strip(self):
        part, = parse(sample(half=True, strip=True), True)
        self.assertEqual(part.positions[2], (0,-2,1))
        self.assertEqual(part.faces, [(0,1,2),(3,2,1)])

    def test_invalid(self):
        for data in [sample()[:-1], sample(True), b"chunkzip", sample().replace(b"3f32", b"????")]:
            with self.assertRaises(ValueError):
                parse(data)

    def test_blender(self):
        import bpy
        print(bpy.app.version_string)
        rx3_face.register()
        self.addCleanup(rx3_face.unregister)
        with TemporaryDirectory() as folder:
            files = [{"name": name+".rx3"} for name in ("head", "haircap", "hair")]
            for f in files:
                (Path(folder)/f["name"]).write_bytes(sample())
            path = str(Path(folder)/"head.rx3")
            self.assertEqual(bpy.ops.import_scene.rx3_face(filepath=path, files=files), {"FINISHED"})
            for name in ("head_0", "haircap_0", "hair_0"):
                obj = bpy.data.objects[name]
                self.assertEqual(tuple(obj.data.vertices[2].co), (0,-2,1))
                self.assertEqual(tuple(obj.data.uv_layers[0].uv[1].vector), (.25,.25))
                self.assertEqual(len(obj.vertex_groups), 0)
                self.assertEqual(len(obj.data.color_attributes), 0)
            before = len(bpy.data.objects), len(bpy.data.meshes)
            (Path(folder)/"hair.rx3").write_bytes(sample(True))
            with self.assertRaisesRegex(RuntimeError, "index outside"):
                bpy.ops.import_scene.rx3_face(filepath=path, files=files)
            self.assertEqual(before, (len(bpy.data.objects), len(bpy.data.meshes)))


if __name__ == "__main__":
    unittest.main()
