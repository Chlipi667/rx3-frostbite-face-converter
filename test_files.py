import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from rx3_face.files import discover, export_paths


class Files(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_sets(self):
        for name in ("head_23_0.rx3", "hair_23_0_0.rx3", "HAIRLOD_23_0_0.RX3",
                     "head_42_0.rx3", "hair_42_0_0.rx3", "hairlod_42_0_0.rx3",
                     "head_5_0.rx3", "head_diffuse_7.rx3"):
            (self.root/name).touch()
        sets = list(discover(self.root))
        self.assertEqual(len(sets), 3)
        for player, files, issue in sets:
            if player == "5":
                self.assertIn("Missing", issue)
            else:
                self.assertFalse(issue)
                self.assertEqual(len(files), 3)
                self.assertTrue(all(f"_{player}_" in p.name for p in files))
        (self.root/"hair_23_1_0.rx3").touch()
        self.assertIn("Ambiguous", next(error for player, _, error in discover(self.root)
                                        if player == "23"))

    def test_collision(self):
        with patch("rx3_face.files.datetime") as clock:
            clock.now.return_value = datetime(2026, 12, 16, 9, 17, 30)
            old = self.root/"hair_164835_1612202609173000.fbx"
            old.write_bytes(b"existing")
            with export_paths(self.root, "164835") as paths:
                self.assertEqual(paths["head"].name, "head_164835_1612202609173001.fbx")
            self.assertEqual(old.read_bytes(), b"existing")
            with self.assertRaises(RuntimeError):
                with export_paths(self.root, "164835"):
                    raise RuntimeError("interrupted")
            self.assertEqual(len(list(self.root.iterdir())), 4)


if __name__ == "__main__":
    unittest.main()
