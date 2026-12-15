from pathlib import Path
from struct import pack
from tempfile import TemporaryDirectory
import unittest

import rx3_face
from rx3_face.reader import parse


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
                self.assertEqual(obj.vertex_groups["bone_7"].weight(1), 1)
                self.assertEqual(tuple(obj.data.color_attributes["rx3_n0"].data[0].color), (0,0,1,1))
            before = len(bpy.data.objects), len(bpy.data.meshes)
            (Path(folder)/"hair.rx3").write_bytes(sample(True))
            with self.assertRaisesRegex(RuntimeError, "index outside"):
                bpy.ops.import_scene.rx3_face(filepath=path, files=files)
            self.assertEqual(before, (len(bpy.data.objects), len(bpy.data.meshes)))


if __name__ == "__main__":
    unittest.main()
