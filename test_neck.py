import unittest

from rx3_face.neck import INFLUENCE
from rx3_face.neck_match import (GRID, NECK_LIMIT, UV_TOLERANCE, face_fraction,
                                 matched_weights, neck_weights)


class NeckMask(unittest.TestCase):
    def test_exact_collar_and_transition(self):
        self.assertEqual(sum(w <= NECK_LIMIT for w in INFLUENCE.values()), 324)
        self.assertEqual(face_fraction(0), 0)
        self.assertEqual(face_fraction(NECK_LIMIT), 0)
        self.assertAlmostEqual(face_fraction((NECK_LIMIT+1)/2), .5)
        self.assertEqual(face_fraction(1), 1)
        values = [face_fraction(i / 100) for i in range(101)]
        self.assertEqual(values, sorted(values))

    def test_custom_reference_and_split_corner(self):
        original = [(u / GRID, v / GRID) for u, v in INFLUENCE]
        edited = original.copy()
        edited[0] = (.51, .5)
        indices = list(reversed(range(len(original)))) + [0]
        source = [original[i] for i in indices]
        self.assertEqual(matched_weights(edited, indices, source), list(INFLUENCE.values()))
        source[-1] = (.52, .5)
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            matched_weights(edited, indices, source)

    def test_modded_uvs(self):
        points = list(reversed(INFLUENCE))
        uvs = [(x/GRID, y/GRID) for x, y in points]
        # Six two-unit, three three-unit and four four-unit shifts as in 176264.
        for i, shift in enumerate([2]*6 + [3]*3 + [4]*4):
            u, v = uvs[i]
            uvs[i] = (u - shift/GRID, v)
        uvs.extend([(0.5, 0.5)] * 2)
        original = uvs.copy()
        self.assertEqual(neck_weights(uvs), [INFLUENCE[p] for p in points] + [1, 1])
        self.assertEqual(uvs, original)

    def test_radius(self):
        mask = {(0, 0): 0}
        self.assertEqual(neck_weights([(0, UV_TOLERANCE)], mask), [0])
        for point in [(0, .000101), (.00008, .00008)]:
            with self.assertRaisesRegex(ValueError, "Missing neck UV"):
                neck_weights([point], mask)

    def test_ambiguity_and_reuse(self):
        mask = {(0, 0): 0}
        for points in [[(0, 0)]*2, [(0, .00003), (0, .00006)]]:
            with self.assertRaisesRegex(ValueError, "Ambiguous neck UV"):
                neck_weights(points, mask)
        for point in [(0, 0), (3/GRID, 0)]:
            with self.assertRaisesRegex(ValueError, "Ambiguous neck UV"):
                neck_weights([point], {(0, 0): 0, (6, 0): .5})


if __name__ == "__main__":
    unittest.main()
