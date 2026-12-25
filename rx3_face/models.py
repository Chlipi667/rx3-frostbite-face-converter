"""Model inputs for the existing RX3 binding and LOD pipeline."""
from pathlib import Path

import bpy

from .reader import Part, parse
from .sources import MODELS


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


def _external(path, role):
    before = set(bpy.data.objects)
    try:
        if path.suffix.lower() == ".fbx":
            bpy.ops.wm.fbx_import(filepath=str(path))
        elif path.suffix.lower() == ".obj":
            bpy.ops.wm.obj_import(filepath=str(path))
        else:
            bpy.ops.import_scene.gltf(filepath=str(path))
        meshes = [o for o in set(bpy.data.objects) - before if o.type == "MESH"]
        # FC FBX stores LODs in one file. Use the most detailed part of each type.
        result = {}
        for obj in sorted(meshes, key=lambda o: (-len(o.data.polygons), o.name)):
            kind = _kind(obj)
            if kind == "eye":
                kind = "eyes"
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
        include = {role, "eyes"} if role == "head" else {role}
        if role == "hair":
            include.add("hairlod")
        return {key: _part(obj) for key, obj in result.items() if key in include}
    finally:
        for obj in set(bpy.data.objects) - before:
            bpy.data.objects.remove(obj, do_unlink=True)


def model_parts(paths, reference, imported):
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
    reference_eyes = "eyes" not in parts
    if reference_eyes:
        eyes = [obj for obj in imported if obj.type == "MESH" and _kind(obj) == "eyes"]
        if not eyes:
            raise ValueError("Choose a head or reference that includes eyes")
        parts["eyes"] = _part(max(eyes, key=lambda obj: len(obj.data.polygons)))
    return parts, reference_eyes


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
