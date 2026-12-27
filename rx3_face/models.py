"""Model inputs for the existing RX3 binding and LOD pipeline."""
from contextlib import contextmanager
from pathlib import Path

import bpy

from .reader import Part, parse
from .sources import MODELS


@contextmanager
def temporary_data(context):
    # Only remove data created by this synchronous conversion.
    pools = (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.actions,
             bpy.data.materials, bpy.data.images, bpy.data.collections)
    before = [set(pool) for pool in pools]
    active, selected = context.view_layer.objects.active, list(context.selected_objects)
    keep = set()
    try:
        yield keep
    except BaseException:
        keep.clear()
        raise
    finally:
        created = [item for pool, old in zip(pools, before) for item in pool
                   if item not in old and item not in keep]
        if created:
            bpy.data.batch_remove(ids=created)
        for obj in selected:
            obj.select_set(True)
        context.view_layer.objects.active = active


def _part(obj):
    """Read an imported model in world meters and preserve split UV corners."""
    mesh = obj.data
    if not mesh.uv_layers:
        raise ValueError(f"{obj.name} has no UV map")
    mesh.calc_loop_triangles()
    vertices, positions, faces = {}, [], []
    layers = list(mesh.uv_layers)[:2]
    channels = {f"t{i}": [] for i in range(len(layers))}
    for triangle in mesh.loop_triangles:
        face = []
        for loop in triangle.loops:
            index = mesh.loops[loop].vertex_index
            uvs = tuple(tuple(layer.uv[loop].vector) for layer in layers)
            key = index, uvs
            if key not in vertices:
                vertices[key] = len(positions)
                positions.append(tuple(obj.matrix_world @ mesh.vertices[index].co))
                for i, (u, v) in enumerate(uvs):
                    channels[f"t{i}"].append((u, 1-v))
            face.append(vertices[key])
        faces.append(tuple(face))
    if not faces:
        raise ValueError(f"{obj.name} has no faces")
    return Part(positions, faces, channels)


def _kind(obj):
    name = obj.name.lower().replace("_", "")
    return next((role for role in ("haircap", "hairlod", "hair", "eyes", "eye", "head")
                 if name.startswith(role)), "")


def import_objects(path):
    before = set(bpy.data.objects)
    if path.suffix.lower() == ".fbx":
        bpy.ops.wm.fbx_import(filepath=str(path))
    elif path.suffix.lower() == ".obj":
        bpy.ops.wm.obj_import(filepath=str(path))
    elif path.suffix.lower() in (".gltf", ".glb"):
        bpy.ops.import_scene.gltf(filepath=str(path))
    else:
        raise ValueError(f"Unsupported model {path.name}")
    return set(bpy.data.objects) - before


def _external(path, role):
    before = set(bpy.data.objects)
    try:
        meshes = [o for o in import_objects(path) if o.type == "MESH"]
        # FC FBX stores LODs in one file. Use the most detailed part of each type.
        result = {}
        for obj in sorted(meshes, key=lambda o: (-len(o.data.polygons), o.name)):
            kind = _kind(obj)
            if kind == "eye":
                kind = "eyes"
            if kind == "eyes" and len(obj.data.loop_triangles) == 32:
                kind = "eyes_low"
            if kind and kind not in result:
                result[kind] = obj
        if role not in result:
            unnamed = [o for o in meshes if not _kind(o)]
            if len(unnamed) == 1:
                result[role] = unnamed[0]
            elif len(meshes) == 1:
                result[role] = meshes[0]
            else:
                raise ValueError(f"Cannot identify {role} in {path.name}")
        include = {role, "eyes", "eyes_low"} if role == "head" else {role}
        if role == "hair":
            include.add("hairlod")
        return {key: _part(obj) for key, obj in result.items() if key in include}
    finally:
        for obj in set(bpy.data.objects) - before:
            bpy.data.objects.remove(obj, do_unlink=True)


def model_parts(paths, reference):
    parts = {}
    rx3 = {}
    for kind in ("head", "haircap", "hair", "hairlod"):
        if not paths.get(kind):
            continue
        path = Path(paths[kind]).resolve()
        if path.suffix.lower() in MODELS:
            parts.update(_external(path, kind))
            continue
        if path.suffix.lower() != ".rx3":
            raise ValueError(f"Unsupported model {path.name}")
        if path not in rx3:
            rx3[path] = parse(path.read_bytes(), hair=kind != "head")
        models = rx3[path]
        if kind == "head":
            parts["head"], parts["eyes"] = models
        elif kind == "haircap":
            parts[kind] = models[-1]
        elif kind == "hairlod":
            parts[kind], = models
        elif len(models) == 2:
            parts[kind] = models[0]
        else:
            raise ValueError(f"No hair mesh in {path.name}")
    if "head" not in parts:
        parts["head"] = _part(reference)
    return parts


def eye_templates(imported, rig):
    """Keep both levels from one FC 26 pair, including the split low UV islands."""
    def pair(objects, armature):
        levels = {}
        for obj in objects:
            if obj.type != "MESH" or _kind(obj) not in {"eyes", "eye"}:
                continue
            if armature and obj.find_armature() != armature:
                continue
            count = len(obj.data.loop_triangles)
            if count in (320, 32) and len(obj.data.uv_layers) >= 2:
                if count in levels:
                    raise ValueError("Multiple FC 26 eye meshes at the same detail level")
                levels[count] = obj
        if 320 in levels and 32 in levels:
            return _part(levels[320]), _part(levels[32])

    selected = pair(imported, rig)
    if selected:
        return selected, False
    # Head-only and older custom FBX references may lack native FC 26 eyes.
    before = set(bpy.data.objects)
    try:
        bpy.ops.wm.fbx_import(filepath=str(Path(__file__).with_name("basehead_0_mesh.fbx")))
        default = pair(set(bpy.data.objects)-before, None)
        if not default:
            raise ValueError("Missing FC 26 eye templates in the bundled reference")
        return default, True
    finally:
        for obj in set(bpy.data.objects)-before:
            data = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            if data and not data.users:
                if isinstance(data, bpy.types.Mesh):
                    bpy.data.meshes.remove(data)
                elif isinstance(data, bpy.types.Armature):
                    bpy.data.armatures.remove(data)


def scalp_part(head):
    """A fitted substitute only when no haircap was supplied, after alignment."""
    mesh = head.data
    top = max(v.co.z for v in mesh.vertices)
    low = min(v.co.y for v in mesh.vertices)
    high = max(v.co.y for v in mesh.vertices)
    used, points, faces, uv = {}, [], [], []
    for polygon in mesh.polygons:
        # A higher hairline in front, dropping toward the nape.
        depth = (polygon.center.y-low)/max(high-low, 1e-6)
        if polygon.center.z < top - (.046 + .10*depth**2):
            continue
        face = []
        for li in polygon.loop_indices:
            i = mesh.loops[li].vertex_index
            if i not in used:
                used[i] = len(points)
                vertex = mesh.vertices[i]
                points.append(tuple(vertex.co + .0005 * vertex.normal))
                u, v = mesh.uv_layers[0].uv[li].vector
                uv.append((u, 1-v))
            face.append(used[i])
        faces.append(tuple(face))
    if not faces:
        raise ValueError("Cannot fit a haircap to this head")
    return Part(points, faces, {"t0": uv})
