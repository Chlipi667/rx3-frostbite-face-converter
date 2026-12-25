"""Fit the neck in rest space and carry the player's face to native FC 26 LODs."""
import re

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

from .neck_match import NECK_LIMIT, face_fraction


def fit_neck(head, ref, indices, mask):
    """Use the verified binding map even when the source neck is folded over."""
    to_head = head.matrix_world.inverted() @ ref.matrix_world
    for vertex, j in zip(head.data.vertices, indices, strict=True):
        if mask[j] >= 1:
            continue
        target = to_head @ ref.data.vertices[j].co
        if mask[j] <= NECK_LIMIT:
            vertex.co = target
        else:
            vertex.co = target.lerp(vertex.co, face_fraction(mask[j]))
    head.data.update()


def reference_lods(candidates, ref, rig):
    """Select the rig's lower levels before scene objects are renamed."""
    levels = {}
    for obj in candidates:
        if obj == ref or obj.find_armature() != rig or not obj.vertex_groups or not obj.data.uv_layers:
            continue
        # Blender may rename .000/.001/.002 to .003/.004/.005 on import.
        level = {1410: 1, 636: 2}.get(len(obj.data.loop_triangles))
        if not level:
            match = re.search(r"_lod\.(00[12])$", obj.name)
            if not match:
                continue
            level = int(match[1])
        if level in levels:
            raise ValueError(f"Ambiguous reference head LOD {level}")
        levels[level] = obj
    return levels


def _limit_folds(points, offsets, triangles):
    """Relax only lower-LOD triangles that flip or nearly collapse in projection.

    The two sides of an eyelid can project onto different LOD 0 surfaces.
    Share corrections across coincident UV seams. A pinned point has no offset.
    """
    faces = []
    for tri in triangles:
        a, b, c = (points[i] for i in tri.vertices)
        normal = (b-a).cross(c-a)
        if normal.length_squared:
            faces.append((a, b, c, normal))
    for _ in range(8):
        changed = False
        for a, b, c, normal in faces:
            da, db, dc = offsets[a], offsets[b], offsets[c]
            moved = (b+db-a-da).cross(c+dc-a-da)
            if moved.dot(normal) >= .05 * normal.length_squared:
                continue
            average = (da+db+dc) / 3
            for point in (a, b, c):
                if offsets[point].length_squared:
                    offsets[point] = offsets[point].lerp(average, .30)
            changed = True
        if not changed:
            break


def head_lods(head, ref, indices, mask, levels):
    """Interpolate displacements on the undistorted reference surface.

    Lower FC meshes have their own points, UVs and weights. Projecting their
    positions directly onto LOD 0 would discard the original neck profile.
    """
    if not levels:
        return {}
    points = [ref.matrix_world @ v.co for v in ref.data.vertices]
    triangles = [tuple(t.vertices) for t in ref.data.loop_triangles]
    surface = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    deltas = [None] * len(points)
    for vertex, j in zip(head.data.vertices, indices, strict=True):
        deltas[j] = head.matrix_world @ vertex.co - points[j]

    def displacement(point):
        hit, _, face, _ = surface.find_nearest(point)
        if face is None:
            raise ValueError("Cannot project head LOD onto FC 26 reference")
        a, b, c = triangles[face]
        u, v, w = barycentric_transform(hit, points[a], points[b], points[c],
                                        Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
        if u * mask[a] + v * mask[b] + w * mask[c] <= NECK_LIMIT:
            return Vector((0, 0, 0))
        return deltas[a] * u + deltas[b] * v + deltas[c] * w

    result = {}
    for level, low in levels.items():
        mesh = low.data.copy()
        obj = bpy.data.objects.new(low.name, mesh)
        bpy.context.collection.objects.link(obj)
        # Keep the native skin and UVs, recalculate normals on the new face.
        if mesh.shape_keys:
            obj.shape_key_clear()
        for name in ("custom_normal", "sharp_edge"):
            if name in mesh.attributes:
                mesh.attributes.remove(mesh.attributes[name])
        for color in list(mesh.color_attributes):
            mesh.color_attributes.remove(color)
        rest = [(low.matrix_world @ vertex.co).freeze() for vertex in mesh.vertices]
        offsets = {p: displacement(p) for p in rest}
        _limit_folds(rest, offsets, mesh.loop_triangles)
        for vertex, point in zip(mesh.vertices, rest, strict=True):
            vertex.co = point + offsets[point]
        mesh.update()
        result[level] = obj
    return result
