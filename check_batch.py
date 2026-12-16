"""Install the ZIP and run an isolated mixed-edition sidebar batch."""
from pathlib import Path
import tempfile
import sys
import os

root, package = [Path(p).resolve() for p in sys.argv[1:]]
with tempfile.TemporaryDirectory() as temp:
    os.environ["BLENDER_USER_SCRIPTS"] = temp
    sys.path = [p for p in sys.path if Path(p).resolve() != Path(__file__).parent.resolve()]
    import bpy
    assert bpy.ops.preferences.addon_install(filepath=str(package)) == {"FINISHED"}
    assert bpy.ops.preferences.addon_enable(module="rx3_face") == {"FINISHED"}
    s = bpy.context.scene.rx3_settings
    assert not s.reference
    assert s.use_default and s.hair_mode == "POLYINTERP_NEAREST"
    s.source = str(root)
    out = Path(temp)/"output"
    out.mkdir()
    s.output = str(out)
    (out/"head.fbx").write_bytes(b"old")
    original = set(bpy.data.objects)
    assert bpy.ops.rx3.scan() == {"FINISHED"}
    assert sorted(j.year for j in s.jobs) == ["14", "15", "16"]
    assert bpy.ops.rx3.batch() == {"FINISHED"}
    assert all(j.status == "Done" for j in s.jobs), [(j.name,j.detail) for j in s.jobs]
    assert set(bpy.data.objects) == original
    assert (out/"head.fbx").read_bytes() == b"old"
    assert len(list(out.glob("*_*.fbx"))) == 9
    for head in out.glob("head_*.fbx"):
        assert len(head.stem.split("_")[-1]) == 16
        for kind in ("hair", "haircap"):
            assert (out/head.name.replace("head",kind)).stat().st_size > 0
    print(bpy.app.version_string, s.summary)
    single = out / "single"
    job = s.jobs[0]
    assert bpy.ops.rx3.convert_fc26(head=job.head, hair=job.hair, hairlod=job.hairlod,
                                    output=str(single)) == {"FINISHED"}
    assert len(list(single.glob("*.fbx"))) == 3
