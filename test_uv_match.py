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

    def test_reject_tied_connectivity(self):
        source = self.target[:6] + [(.1, .05)] * 2
        # Both candidates have four matching neighbors in both directions.
        edges = [(i, j) for i in (6, 7) for j in (0, 1, 2, 3)]
        for src, ref in [(edges, edges), (edges, self.edges), (self.edges, edges)]:
            with self.subTest(src=src, ref=ref), self.assertRaisesRegex(ValueError, "uniquely"):
                complete_matches(source, self.target, src, ref, self.anchors)

    def test_only_complete_assignment_overrides_greedy_choice(self):
        source = self.target[:6] + [(.1, .05)] * 2
        # Vertex 6 has three supporting neighbors for target 6 and none for 7.
        # Vertex 7 has four for 6 but only three for 7. Both need their own match.
        ref = [(6, i) for i in (0, 1, 2, 3)] + [(7, i) for i in (3, 4, 5)]
        edges = [(6, i) for i in (0, 1, 2)] + [(7, i) for i in range(6)]
        self.assertEqual(complete_matches(source, self.target, edges, ref, self.anchors),
                         list(range(8)))

    def make_head(self, points, faces, positions=None):
        import bpy
        from rx3_face.importer import populate
        from rx3_face.reader import Part

        mesh = bpy.data.meshes.new("test_head")
        self.addCleanup(bpy.data.meshes.remove, mesh)
        obj = bpy.data.objects.new("test_head", mesh)
        self.addCleanup(bpy.data.objects.remove, obj, do_unlink=True)
        bpy.context.collection.objects.link(obj)
        populate(obj, Part([(x, y, 0) for x, y in positions or points], faces, {"t0": points}))
        return obj

    def test_overlapping_vertices_keep_distinct_weights(self):
        from rx3_face.convert import bind, layout

        target = self.target[:6] + [(.095, .05), (.105, .05)]
        faces = [(6, 1, 0), (6, 0, 2), (6, 2, 3), (6, 3, 7),
                 (7, 3, 5), (7, 5, 4), (7, 4, 1), (7, 1, 6)]
        ref = self.make_head(target, faces)
        ref.vertex_groups.new(name="Left").add(list(range(7)), 1, "REPLACE")
        ref.vertex_groups.new(name="Right").add([7], 1, "REPLACE")
        for delta, split in [(0, False), (.0001, False), (0, True)]:
            with self.subTest(delta=delta, split=split):
                # Reverse the edited vertices. Both claim the same reference UV.
                positions = target[:6] + [target[7], target[6]]
                uv = target[:6] + [(.095 + delta, .05), target[6]]
                triangles = [tuple({6: 7, 7: 6}.get(i, i) for i in face) for face in faces]
                if split:
                    # The two copies need their combined neighbors to match.
                    positions.append(positions[7])
                    uv.append(uv[7])
                    triangles[1] = (8, 0, 2)
                    triangles[2] = (8, 2, 3)
                head = self.make_head(uv, triangles, positions)
                original = layout(head.data)[0]
                coords = [tuple(v.co) for v in head.data.vertices]
                _, matches = bind(head, ref)
                self.assertEqual(matches, [0, 1, 2, 3, 4, 5, 7, 6] + ([6] if split else []))
                self.assertEqual(layout(head.data)[0], original)
                self.assertEqual([tuple(v.co) for v in head.data.vertices], coords)
                self.assertEqual(head.vertex_groups["Right"].weight(6), 1)
                self.assertEqual(head.vertex_groups["Left"].weight(7), 1)
                if split:
                    self.assertEqual(head.vertex_groups["Left"].weight(8), 1)

    def test_split_corner(self):
        from rx3_face.convert import bind

        corners = self.target[:4]
        ref = self.make_head(corners, [(0, 1, 2), (1, 3, 2)])
        head = self.make_head(corners + [corners[1]], [(0, 1, 2), (4, 3, 2)])
        ref.vertex_groups.new(name="Head").add([0, 2, 3], 1, "REPLACE")
        ref.vertex_groups.new(name="Corner").add([1], 1, "REPLACE")
        bind(head, ref)
        self.assertEqual(len(head.data.vertices), 5)
        for i in (1, 4):
            self.assertEqual(head.vertex_groups["Corner"].weight(i), 1)
        head.data.vertices[4].co.z = .01
        with self.assertRaisesRegex(ValueError, "5 distinct source vertices for 4 reference"):
            bind(head, ref)

    def test_reference_overlap_with_edited_source(self):
        from rx3_face.convert import bind

        # A modder moved just one of two originally coincident UVs.
        faces = [(6, 1, 0), (6, 0, 2), (6, 2, 3), (6, 3, 7),
                 (7, 3, 5), (7, 5, 4), (7, 4, 1), (7, 1, 6)]
        ref = self.make_head(self.target[:6] + [(.1, .05)] * 2, faces, self.target)
        ref.vertex_groups.new(name="Head").add(list(range(8)), 1, "REPLACE")
        head = self.make_head(self.target[:6] + [(.1, .05), (.11, .05)], faces)
        _, matches = bind(head, ref)
        self.assertEqual(matches, list(range(8)))

    def test_split_neck_protection(self):
        from rx3_face.convert import align_legacy
        from rx3_face.neck import INFLUENCE
        from rx3_face.neck_match import GRID, matched_weights
        from rx3_face.reader import Part

        uv = [(u / GRID, v / GRID) for u, v in INFLUENCE]
        fixed = list(INFLUENCE.values()).index(0)
        indices = [len(uv), fixed, len(uv) + 1, len(uv) + 2, fixed]
        uv.extend([(.1, .1), (.2, .2), (.3, .3)])
        points = [uv[i] for i in indices]
        faces = [(0, 1, 2), (4, 3, 2)]
        head = self.make_head(points, faces)
        part = Part([(x, y, 0) for x, y in points], faces, {"t0": points})
        mask = matched_weights(uv, indices, points)
        align_legacy([("head", 0, part)], [head], "15", indices, mask)
        for i in (1, 4):
            self.assertEqual(tuple(head.data.vertices[i].co), part.positions[i])
        self.assertNotEqual(tuple(head.data.vertices[0].co), part.positions[0])

    def test_neck_in_world_space_with_split_and_shuffled_points(self):
        from mathutils import Matrix
        from rx3_face.reconstruct import fit_neck

        ref = self.make_head(self.target[:4], [(0, 1, 2), (1, 3, 2)])
        head = self.make_head(self.target[:5], [(0, 1, 2), (4, 3, 1)])
        ref.matrix_world = Matrix.Translation((.3, -.2, .4)) @ Matrix.Rotation(.4, 4, "X")
        head.matrix_world = Matrix.Translation((-.2, .5, .6))
        old = [v.co.copy() for v in head.data.vertices]
        fit_neck(head, ref, [2, 1, 0, 3, 2], [1, .2, 0, 1])
        for i, j in [(0, 2), (1, 1), (4, 2)]:
            target = ref.matrix_world @ ref.data.vertices[j].co
            self.assertLess((head.matrix_world @ head.data.vertices[i].co - target).length, 1e-6)
        for i in [2, 3]:
            self.assertEqual(head.data.vertices[i].co, old[i])

    def test_lower_lod_fold_keeps_fixed_points(self):
        from mathutils import Vector
        from rx3_face.reconstruct import _limit_folds

        obj = self.make_head(self.target[:3], [(0, 1, 2)])
        points = [v.co.copy().freeze() for v in obj.data.vertices]
        a, b, c = points
        offsets = {a: Vector(), b: Vector(), c: Vector((0, -.12, 0))}
        _limit_folds(points, offsets, obj.data.loop_triangles)
        self.assertEqual(offsets[a], Vector())
        self.assertEqual(offsets[b], Vector())
        self.assertGreater((c + offsets[c]).y, 0)


if __name__ == "__main__":
    unittest.main()
