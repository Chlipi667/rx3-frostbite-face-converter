"""Verify all transfer modes against a triangle with three distinct influences."""
import unittest
import bpy
from rx3_face.convert import transfer_hair


class HairTransfer(unittest.TestCase):
    def make_object(self, vertices, faces):
        mesh = bpy.data.meshes.new("test_mesh")
        self.addCleanup(bpy.data.meshes.remove, mesh)
        mesh.from_pydata(vertices, [], faces)
        obj = bpy.data.objects.new("test_object", mesh)
        bpy.context.collection.objects.link(obj)
        self.addCleanup(bpy.data.objects.remove, obj, do_unlink=True)
        return obj

    def test_interpolation(self):
        head = self.make_object([(0, 0, 0), (1, 0, 0), (0, 1, 0)], [(0, 1, 2)])
        for i in range(3):
            head.vertex_groups.new(name=str(i)).add([i], 1, "REPLACE")
        for mode, expected in [
            ("NEAREST", (1, 0, 0)),
            ("EDGEINTERP_NEAREST", (.75, .25, 0)),
            ("POLYINTERP_NEAREST", (.65, .25, .1)),
        ]:
            with self.subTest(mode=mode):
                hair = self.make_object([(.25, .1, .01)], [])
                transfer_hair(head, hair, mode)
                weights = {g.group: g.weight for g in hair.data.vertices[0].groups}
                for i, value in enumerate(expected):
                    self.assertAlmostEqual(weights.get(i, 0), value, places=5)


if __name__ == "__main__":
    unittest.main()
