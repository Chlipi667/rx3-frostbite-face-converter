"""Install the ZIP and run an isolated mixed-edition sidebar batch."""
from pathlib import Path
from struct import unpack_from
import tempfile
import sys
import os

root, package = [Path(p).resolve() for p in sys.argv[1:]]
with tempfile.TemporaryDirectory() as temp:
    os.environ["BLENDER_USER_SCRIPTS"] = temp
    sys.path = [p for p in sys.path if Path(p).resolve() != Path(__file__).parent.resolve()]
    import bpy
    assert bpy.ops.preferences.addon_install(filepath=str(package), enable_on_install=True) == {"FINISHED"}
    s = bpy.context.scene.rx3_settings
    assert not s.reference
    assert s.use_default and s.export_dds and s.hair_mode == "POLYINTERP_NEAREST"
    s.source = str(root)
    out = Path(temp)/"output"
    out.mkdir()
    s.output = str(out)
    (out/"head.fbx").write_bytes(b"old")
    original = set(bpy.data.objects)
    assert bpy.ops.rx3.scan() == {"FINISHED"}
    # This fixture also contains the FC 26 reference FBX. Loose models are
    # now discovered, so restrict this legacy regression to the RX3 rows.
    for job in s.jobs:
        job.enabled = job.head.lower().endswith(".rx3")
    legacy = [j for j in s.jobs if j.enabled]
    assert sorted(j.year for j in legacy) == ["14", "15", "16"]
    assert bpy.ops.rx3.batch() == {"FINISHED"}
    assert all(j.status == "Done" for j in legacy), [(j.name,j.detail) for j in legacy]
    assert set(bpy.data.objects) == original
    assert (out/"head.fbx").read_bytes() == b"old"
    player = out / "164835"
    with_textures = any(root.rglob("face_*_textures.rx3"))
    assert sorted(p.name for p in player.iterdir()) == ["var_0", "var_1", "var_2"]
    for i, job in enumerate(legacy):
        variant = player / f"var_{i}"
        assert f"164835/var_{i}" in job.detail
        assert len(list(variant.glob("*.dds"))) == 4
        assert len(list(variant.glob("*.fbx"))) == 3
        for kind in ("head", "hair", "haircap"):
            assert (variant / f"{kind}_164835_0_0_mesh.fbx").stat().st_size > 0
        if with_textures:
            for kind, fmt in (("face_164835_0_0_color", 72), ("face_164835_0_0_specmask", 80),
                              ("hair_164835_0_0_color", 78), ("hair_164835_0_0_coeff", 98)):
                dds = variant / (kind + ".dds")
                with dds.open("rb") as stream:
                    assert unpack_from("<I", stream.read(148), 128) == (fmt,)
                image = bpy.data.images.load(str(dds))
                assert min(image.size) >= 256
                bpy.data.images.remove(image)
    if with_textures:
        assert all(("Generated specmask" if j.year == "14" else "RX3 specmask") in j.detail
                   for j in legacy)
        assert all("High Pass coeff mask" in j.detail for j in legacy)
    print(bpy.app.version_string, s.summary)
    single = out / "single"
    job = legacy[0]
    assert bpy.ops.rx3.convert_fc26(head=job.head, hair=job.hair, hairlod=job.hairlod,
                                    output=str(single)) == {"FINISHED"}
    assert len(list((single / "164835/var_0").glob("*.fbx"))) == 3
    assert len(list((single / "164835/var_0").glob("*.dds"))) == 4
    if with_textures:
        fbx_only = out / "fbx_only"
        assert bpy.ops.rx3.convert_fc26(head=job.head, hair=job.hair, hairlod=job.hairlod,
                                       output=str(fbx_only), export_dds=False) == {"FINISHED"}
        assert len(list((fbx_only / "164835/var_0").glob("*.fbx"))) == 3
        assert not list(fbx_only.rglob("*.dds"))
