import unittest

from rx3_face.uv_match import complete_matches


class UVMatch(unittest.TestCase):
    def setUp(self):
        self.target = [(0, 0), (.1, 0), (0, .1), (.1, .1), (.2, 0), (.2, .1),
                       (.09, .05), (.11, .05)]
        self.edges = [(6, 0), (6, 1), (6, 2), (6, 3), (6, 7),
                      (7, 1), (7, 3), (7, 4), (7, 5)]
        self.anchors = {i: i for i in range(6)}

    def test_displaced_patch(self):
        # Both edited UVs are closest to vertex 7. Source order is reversed.
        source = self.target[:6] + [(.126, .05), (.101, .05)]
        reverse = {6: 7, 7: 6}
        edges = [(reverse.get(i, i), reverse.get(j, j)) for i, j in self.edges]
        original = source.copy()
        self.assertEqual(complete_matches(source, self.target, edges, self.edges, self.anchors),
                         [0, 1, 2, 3, 4, 5, 7, 6])
        self.assertEqual(source, original)

    def test_reject_ambiguous_or_distant_matches(self):
        for points, links in [
                ([(.1, .05)] * 2, [(i, j) for i in (6, 7) for j in (1, 3)]),
                ([(.115, .05), (.135, .05)], self.edges),
                ([(.09, .05), (.11, .05)], self.edges[:2] + self.edges[5:])]:
            with self.subTest(points=points), self.assertRaises(ValueError):
                complete_matches(self.target[:6]+points, self.target, links, self.edges, self.anchors)
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            complete_matches(self.target, self.target, self.edges, self.edges,
                             {**self.anchors, 5: 4})

    def test_split_corner(self):
        import bpy
        from rx3_face.convert import bind
        from rx3_face.importer import populate
        from rx3_face.reader import Part

        def make_head(points, faces):
            mesh = bpy.data.meshes.new("test_head")
            self.addCleanup(bpy.data.meshes.remove, mesh)
            obj = bpy.data.objects.new("test_head", mesh)
            self.addCleanup(bpy.data.objects.remove, obj, do_unlink=True)
            bpy.context.collection.objects.link(obj)
            populate(obj, Part([(x, y, 0) for x, y in points], faces, {"t0": points}))
            return obj

        corners = self.target[:4]
        ref = make_head(corners, [(0, 1, 2), (1, 3, 2)])
        head = make_head(corners + [corners[1]], [(0, 1, 2), (4, 3, 2)])
        ref.vertex_groups.new(name="Head").add([0, 2, 3], 1, "REPLACE")
        ref.vertex_groups.new(name="Corner").add([1], 1, "REPLACE")
        bind(head, ref)
        self.assertEqual(len(head.data.vertices), 5)
        for i in (1, 4):
            self.assertEqual(head.vertex_groups["Corner"].weight(i), 1)
        head.data.vertices[4].co.z = .01
        with self.assertRaisesRegex(ValueError, "Unexpected overlapping"):
            bind(head, ref)


if __name__ == "__main__":
    unittest.main()
