import unittest
from unittest.mock import patch

from rx3_face.uv_match import complete_matches


def edges(faces):
    return {(min(i, j), max(i, j)) for f in faces for i, j in zip(f, f[1:] + f[:1])}


class UVPatch(unittest.TestCase):
    def setUp(self):
        # Two collapsed pairs inside a ring. Each inner vertex touches only
        # two anchors, so the ordinary neighbor pass cannot start.
        self.uv = [(.496, .496), (.504, .496), (.504, .504), (.496, .504),
                   (.50, .46), (.54, .50), (.50, .54), (.46, .50),
                   (.54, .46), (.54, .54), (.46, .54), (.46, .46),
                   (.50, .42), (.58, .50), (.50, .58), (.42, .50)]
        self.faces = [(0, 1, 2), (0, 2, 3)]
        for i in range(4):
            j = (i + 1) % 4
            self.faces.extend([(i, 4+i, j), (j, 4+i, 4+j), (4+i, 8+i, 4+j),
                               (4+i, 12+i, 8+i)])
        self.anchors = {i: i for i in range(4, 16)}
        self.edited = [self.uv[0]] * 2 + [self.uv[2]] * 2 + self.uv[4:]

    def solve(self, order=(0, 1, 2, 3), ref_edges=None, faces=None):
        indices = list(order) + list(range(4, 16))
        triangles = [tuple(indices[i] for i in f) for f in self.faces]
        sample = [self.edited[indices.index(i)] for i in range(16)]
        return complete_matches(sample, self.uv, edges(triangles), ref_edges or edges(self.faces),
                                self.anchors, source_faces=triangles,
                                target_faces=self.faces if faces is None else faces)

    def test_patch_without_a_local_start(self):
        with self.assertRaisesRegex(ValueError, "uniquely"):
            complete_matches(self.edited, self.uv, edges(self.faces), edges(self.faces), self.anchors)
        self.assertEqual(self.solve(), list(range(16)))
        self.assertEqual(self.solve((2, 0, 3, 1)), [1, 3, 0, 2] + list(range(4, 16)))

    def test_reject_incomplete_or_inconsistent_charts(self):
        for invalid in [[], [self.faces[0][::-1], *self.faces[1:]]]:
            with self.subTest(faces=invalid), self.assertRaises(ValueError):
                self.solve(faces=invalid)
        self.uv[1] = self.uv[0]
        with self.assertRaisesRegex(ValueError, "winding"):
            self.solve()

    def test_reject_tied_edge_scores(self):
        # Even with a unique winding, equal scores cannot certify a match.
        full = {(i, j) for i in range(4) for j in range(i+1, 8)}
        with self.assertRaisesRegex(ValueError, "uniquely"):
            self.solve(ref_edges=full)

    def test_reject_when_edges_and_winding_disagree(self):
        swapped = {0: 1, 1: 0}
        ref = [(swapped.get(i, i), swapped.get(j, j)) for i, j in edges(self.faces)]
        with self.assertRaisesRegex(ValueError, "uniquely"):
            self.solve(ref_edges=ref)

    def test_reject_incomplete_search(self):
        with patch("rx3_face.uv_patch.MAX_STATES", 5):
            with self.assertRaisesRegex(ValueError, "search limit"):
                self.solve()
        with patch("rx3_face.uv_patch.MAX_PATCH", 3):
            with self.assertRaisesRegex(ValueError, "exceeds"):
                self.solve()


if __name__ == "__main__":
    unittest.main()
