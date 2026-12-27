import unittest
from math import dist

from rx3_face.eyes import _Chart, _raw_frostbite_eyes, _sides, fit_bundled_low, fit_eyes
from rx3_face.reader import Part


def pair(width=.04, tile=-2):
    points, uv, faces = [], [], []
    for x, u in ((.035, 0), (-.035, tile)):
        i = len(points)
        for a, b in ((0, 0), (1, 0), (1, 1), (0, 1)):
            points.append((x+(a-.5)*width, -.115, 1.73+(b-.5)*width))
            uv.append((u+a, b))
        faces.extend([(i, i+1, i+2), (i, i+2, i+3)])
    return Part(points, faces, {"t0": uv, "t1": [(u+2 if u < 0 else u, v) for u, v in uv]})


def clipped_pair(edge=.375):
    """Trim the positive-X eye without changing the map from UV to XYZ."""
    source = pair()
    for i in (0, 1):
        x, y, z = source.positions[i]
        source.positions[i] = (x, y, z + .04 * edge)
        for uv in source.channels.values():
            uv[i] = (uv[i][0], edge)
    return source


class Eyes(unittest.TestCase):
    def test_bundled_low_only_adjusts_central_uv(self):
        source = pair()
        source.channels["t0"][1:3] = [(.49, .5), (.5, .61)]
        result = fit_bundled_low(source)
        self.assertEqual(source.positions, result.positions)
        self.assertEqual(source.faces, result.faces)
        self.assertEqual(source.channels["t1"], result.channels["t1"])
        self.assertEqual(source.channels["t0"][3:], result.channels["t0"][3:])
        self.assertEqual(source.channels["t0"][2], (.5, .61))
        self.assertAlmostEqual(result.channels["t0"][2][1], .58085)

    def test_original_frostbite_grid_and_pre_scaled_exports(self):
        points, faces, uv, grid = [], [], [], []
        for side in (-1, 1):
            for row in range(6):
                for col in range(11):
                    i = len(points)
                    u, v = col / 10 - .5, row / 5 - .5
                    points.append((side*.032 + u*.036, -.11, 1.73 + v*.018))
                    uv.append((.5 + u*1.2, .5 + v*.6))
                    grid.append((.5 + u + .0001, .5 + v - .0001))
                    if col and row:
                        faces.extend([(i-12, i-11, i), (i-12, i, i-1)])
        raw = Part(points, faces, {"t0": uv, "t1": grid})
        sides = _sides(raw)
        self.assertTrue(_raw_frostbite_eyes(raw, sides))
        scaled = [(.5 + .75*(u-.5), .5 + .75*(v-.5)) for u, v in uv]
        prior = Part(points, faces, {"t0": scaled, "t1": grid})
        self.assertFalse(_raw_frostbite_eyes(prior, sides))
        self.assertFalse(_raw_frostbite_eyes(Part(points, faces, {"t0": uv, "t1": uv}), sides))
        self.assertFalse(_raw_frostbite_eyes(Part(points, faces, {"t0": uv}), sides))
        templates = pair(), pair(.03, 0)
        self.assertEqual(fit_eyes(raw, None, templates, "FC"),
                         fit_eyes(raw, None, templates, "16"))
        high, low = fit_eyes(raw, None, templates, "FC")
        previous, previous_low = fit_eyes(prior, None, templates, "FC")
        self.assertEqual(high.channels, previous.channels)
        for a, b in ((high, previous), (low, previous_low)):
            self.assertLess(max(map(dist, a.positions, b.positions)), 1e-10)

    def test_center_on_triangle_edge_and_negative_tile(self):
        source = pair()
        for side, x in enumerate((-.035, .035)):
            eye = _Chart(source, _sides(source), side)
            self.assertEqual(eye.center, -1.5 if not side else .5)
            self.assertLess(dist(eye.point(), (x, -.115, 1.73)), 1e-10)
            self.assertAlmostEqual(eye.span(1, .15), .012)

    def test_unscaled_templates_and_unmodified_second_uv(self):
        high, low = pair(), pair(.03, 0)
        source = pair(.066, 0)
        source.positions = [(x+.002, y-.001, z+.003) for x, y, z in source.positions]
        result = fit_eyes(source, None, (high, low), "15")
        for template, output in zip((high, low), result):
            self.assertEqual(output.channels["t1"], template.channels["t1"])
            self.assertEqual(output.faces, template.faces)
            for i, j, k in output.faces:
                for a, b in ((i, j), (j, k), (k, i)):
                    self.assertAlmostEqual(dist(output.positions[a], output.positions[b]),
                                           dist(template.positions[a], template.positions[b]))
        for i in range(8):
            a, b = result
            self.assertLess(dist([v-w for v, w in zip(a.positions[i], high.positions[i])],
                                 [v-w for v, w in zip(b.positions[i], low.positions[i])]), 1e-10)
        self.assertNotEqual(result[0].channels["t0"], high.channels["t0"])
        self.assertEqual(result[1].channels, low.channels)

    def test_missing_source_uses_reference_pair(self):
        high, low = pair(), pair(.03, 0)
        self.assertEqual(fit_eyes(None, None, (high, low), "FC"), (high, low))

    def test_clipped_eye_preserves_center_and_scale(self):
        source = clipped_pair()
        eye = _Chart(source, _sides(source), 1)
        with self.assertRaisesRegex(ValueError, "outside"):
            eye.point(0, -.15)
        templates = pair(.036), pair(.03, 0)
        expected = fit_eyes(pair(), None, templates, "FC")
        result = fit_eyes(source, None, templates, "FC")
        for a, b in zip(expected, result):
            self.assertLess(max(map(dist, a.positions, b.positions)), 1e-10)
            self.assertLess(max(map(dist, a.channels["t0"], b.channels["t0"])), 1e-10)

    def test_missing_center_or_insufficient_coverage_is_rejected(self):
        for edge, error in ((.52, "outside"), (.41, "coverage.*height")):
            with self.subTest(edge=edge), self.assertRaisesRegex(ValueError, error):
                fit_eyes(clipped_pair(edge), None, (pair(), pair()), "FC")

    def test_clipping_does_not_hide_ambiguous_opposite_endpoint(self):
        source = clipped_pair()
        source.positions.extend([(.034, -.13, 1.73), (.036, -.13, 1.73), (.035, -.13, 1.74)])
        source.channels["t0"].extend([(.49, .64), (.51, .64), (.5, .66)])
        source.faces.append((8, 9, 10))
        with self.assertRaisesRegex(ValueError, "unique iris"):
            fit_eyes(source, None, (pair(), pair()), "FC")

    def test_ambiguous_uv_center_is_rejected(self):
        source = pair()
        source.positions.append((.035, -.15, 1.73))
        source.channels["t0"].append((.5, .5))
        source.faces.append((0, 1, 8))
        with self.assertRaisesRegex(ValueError, "unique iris"):
            _Chart(source, _sides(source), 1).point()

    def test_joined_eyes_are_rejected(self):
        source = pair()
        source.faces.append((0, 1, 6))
        with self.assertRaisesRegex(ValueError, "separate"):
            _sides(source)


if __name__ == "__main__":
    unittest.main()
