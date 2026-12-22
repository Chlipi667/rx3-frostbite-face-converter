import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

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

    def test_variant_names(self):
        names = {
            "head": "head_164835_0_0_mesh.fbx",
            "hair": "hair_164835_0_0_mesh.fbx",
            "haircap": "haircap_164835_0_0_mesh.fbx",
            "color": "face_164835_0_0_color.dds",
            "normal": "face_164835_0_0_normal.dds",
            "specmask": "face_164835_0_0_specmask.dds",
            "coeff": "hair_164835_0_0_coeff.dds",
            "haircolor": "hair_164835_0_0_color.dds",
        }
        folder = self.root / "164835"
        folder.mkdir()
        old = folder / "hair_164835_1612202609173000.fbx"
        old.write_bytes(b"existing")
        for i in range(3):
            textures = ("color", "normal", "specmask", "coeff", "haircolor")
            with export_paths(self.root, "164835", textures) as paths:
                variant = folder / f"var_{i}"
                self.assertEqual(paths, {role: variant / name for role, name in names.items()})
                for path in paths.values():
                    path.write_text(str(i))
        self.assertEqual(old.read_bytes(), b"existing")
        for i in range(3):
            self.assertEqual((folder / f"var_{i}" / names["head"]).read_text(), str(i))

    def test_player_folders(self):
        for player in ("12", "00123"):
            with export_paths(self.root, player) as paths:
                self.assertEqual(set(paths), {"head", "hair", "haircap"})
                self.assertEqual({p.parent for p in paths.values()}, {self.root / player / "var_0"})
        with self.assertRaises(ValueError):
            with export_paths(self.root, "../invalid"):
                self.fail("Invalid player ID accepted")

    def test_concurrent_variants_and_rollback(self):
        folder = self.root / "23"
        (folder / "var_0").mkdir(parents=True)
        with export_paths(self.root, "23") as first:
            self.assertEqual(first["head"].parent, folder / "var_1")
            with self.assertRaises(RuntimeError):
                with export_paths(self.root, "23", ("coeff",)) as second:
                    self.assertEqual(second["head"].parent, folder / "var_2")
                    second["head"].write_bytes(b"partial")
                    second["coeff"].write_bytes(b"partial")
                    raise RuntimeError("interrupted")
            self.assertFalse((folder / "var_2").exists())
            with export_paths(self.root, "23") as retry:
                self.assertEqual(retry["head"].parent, folder / "var_2")


if __name__ == "__main__":
    unittest.main()
