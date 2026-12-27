"""FC 26 multi-LOD conversion. Input objects are in rest pose."""
from collections import Counter, defaultdict
from contextlib import contextmanager
from math import dist
from pathlib import Path
import bpy
from mathutils import Matrix
from mathutils.kdtree import KDTree
from .importer import populate, hairlod_file, fc_name
from . import VERSION
from .models import eye_templates, model_parts, scalp_part
from .eyes import fit_eyes
from .reader import Part, parse, source_year
from .sources import inspect_file, player_id
from .files import export_paths, find_texture
from .textures import load_maps, render_maps
from .neck import PIVOT, SCALE
from .neck_match import matched_weights
from .reconstruct import fit_neck, head_lods, reference_lods
from .uv_match import complete_matches, logical_vertices


def layout(mesh):
    uv = [None] * len(mesh.vertices)
    neighbors = [set() for _ in uv]
    groups = defaultdict(list)
    for loop in mesh.loops:
        i = loop.vertex_index
        point = tuple(mesh.uv_layers[0].uv[loop.index].vector)
        if uv[i] not in (None, point):
            raise ValueError("Split UV seam required before projection")
        uv[i] = point
    for i, point in enumerate(uv):
        if point is None:
            raise ValueError("Loose vertex in head")
        groups[point].append(i)
    for edge in mesh.edges:
        i, j = edge.vertices
        neighbors[i].add(uv[j])
        neighbors[j].add(uv[i])
    return uv, neighbors, {p: ids for p, ids in groups.items() if len(ids) > 1}


def separate(source, reference):
    a, na, pairs = layout(source)
    b, nb, targets = layout(reference)
    # OBJ writers commonly round UVs to six decimals. Only snap a pair to
    # a mutually unique reference pair, and only on the temporary projection.
    near = {p: [q for q in targets if dist(p, q) <= 1e-6] for p in pairs}
    claims = Counter(q for candidates in near.values() for q in candidates)
    # Separate recognizable pairs only. Leave other overlaps for the
    # connectivity check, including pairs moved away from the reference UV.
    separated = 0
    for point, ids in pairs.items():
        if len(ids) != 2 or len(near[point]) != 1:
            continue
        p = near[point][0]
        if claims[p] != 1 or len(targets[p]) != 2:
            continue
        i, j = ids
        k, l = targets[p]
        # Compare both assignments using adjacent UVs, independent of vertex order.
        def shared(x, y):
            return sum(sum(dist(u, v) <= 1e-6 for v in nb[y]) == 1 for u in na[x])

        direct = shared(i, k) + shared(j, l)
        reverse = shared(i, l) + shared(j, k)
        if direct == reverse:
            continue
        if reverse > direct:
            k, l = l, k
        if sum(v-p[1] for _, v in na[i]) > sum(v-p[1] for _, v in na[j]):
            i, j, k, l = j, i, l, k
        a[i] = b[k] = (p[0], p[1]-1e-5)
        a[j] = b[l] = (p[0], p[1]+1e-5)
        separated += 1
    print(f"Separated {separated} UV pairs")
    return a, b


def project(obj, uv):
    work = obj.copy()
    work.data = obj.data.copy()
    bpy.context.collection.objects.link(work)
    if work.data.shape_keys:
        work.shape_key_clear()
    work.shape_key_add(name="Basis")
    key = work.shape_key_add(name="UV plane")
    for vertex, (u, v) in zip(key.data, uv):
        vertex.co = (u, 0, v)
    key.value = 1
    return work, [v.co.copy() for v in key.data]


def point_tree(points):
    tree = KDTree(len(points))
    for i, point in enumerate(points):
        tree.insert(point, i)
    tree.balance()
    return tree


def nearest(points, queries):
    tree = point_tree(points)
    return [tree.find(q)[1] for q in queries]


def unique_anchors(points, queries):
    tree = point_tree(points)
    hits = {}
    for i, query in enumerate(queries):
        first, second = tree.find_n(query, 2)
        if first[2] <= .0005 and first[2] < second[2]:
            hits[i] = first[1]
    # If multiple source vertices claim a target, none can safely anchor it.
    counts = Counter(hits.values())
    return {i: j for i, j in hits.items() if counts[j] == 1}


def transfer(src, dest, indices):
    groups = [dest.vertex_groups.new(name=g.name) for g in src.vertex_groups]
    for i, j in enumerate(indices):
        weights = src.data.vertices[j].groups
        if not weights:
            raise ValueError(f"Missing weights on vertex {j}")
        for w in weights:
            groups[w.group].add([i], w.weight, "REPLACE")


def bind(head, ref):
    a, b = separate(head.data, ref.data)
    unique, remap = logical_vertices(a, b, (v.co for v in head.data.vertices))
    src, queries = project(head, a)
    target, points = project(ref, b)
    try:
        # Split corners share a logical vertex and contribute all their edges.
        anchors = unique_anchors(points, (queries[i] for i in unique))
        if len(anchors) < len(b):
            edges = ((remap[e.vertices[0]], remap[e.vertices[1]]) for e in head.data.edges)
            matches = complete_matches(
                [a[i] for i in unique], b, edges, (e.vertices for e in ref.data.edges), anchors,
                source_faces=(tuple(remap[i] for i in f.vertices) for f in head.data.polygons),
                target_faces=(tuple(f.vertices) for f in ref.data.polygons))
            print(f"Recovered {len(b) - len(anchors)} head UV matches using neighboring vertices")
        else:
            matches = anchors
        indices = [matches[i] for i in remap]
        if len(set(indices)) != len(b):
            raise ValueError(f"UV correspondence failed: {len(set(indices))} unique matches")
        transfer(target, src, indices)
        # The duplicate has identical topology and vertex indices.
        transfer(src, head, range(len(head.data.vertices)))
        # Resolve the neck on the reference before expanding split vertices.
        return [(u, 1 - v) for u, v in b], indices
    finally:
        for obj in (src, target):
            mesh = obj.data
            bpy.data.objects.remove(obj, do_unlink=True)
            bpy.data.meshes.remove(mesh)


HAIR_MODES = (
    ("NEAREST", "Nearest Vertex", "Copy weights from the closest head vertex"),
    ("EDGEINTERP_NEAREST", "Nearest Edge Interpolated", "Blend along the closest edge"),
    ("POLYINTERP_NEAREST", "Nearest Face Interpolated", "Blend on the closest face"),
)


def transfer_hair(head, obj, mode):
    if mode == "NEAREST":
        transfer(head, obj, nearest([v.co for v in head.data.vertices],
                                    [v.co for v in obj.data.vertices]))
        return
    for group in head.vertex_groups:
        obj.vertex_groups.new(name=group.name)
    modifier = obj.modifiers.new("Hair weights", "DATA_TRANSFER")
    modifier.object = head
    modifier.use_vert_data = True
    modifier.data_types_verts = {"VGROUP_WEIGHTS"}
    modifier.vert_mapping = mode
    modifier.layers_vgroup_select_src = "ALL"
    modifier.layers_vgroup_select_dst = "NAME"
    with bpy.context.temp_override(object=obj, active_object=obj):
        if bpy.ops.object.modifier_apply(modifier=modifier.name) != {"FINISHED"}:
            raise RuntimeError("Hair weight transfer failed")
    if any(not v.groups for v in obj.data.vertices):
        raise ValueError("Missing hair weights after interpolation")


def aligned_position(point, year, weight=1):
    if year in ("16", "FC"):
        return point
    shift = -.02787 if year == "14" else 0
    x, y, z = point
    return tuple(v + weight*(SCALE-1)*(v-center)
                 for v, center in zip((x, y+shift, z), PIVOT))


def converted_eyes(source, source_low, imported, rig, year, *, reference_low=False):
    templates, default_eyes = eye_templates(imported, rig)
    if source and year in ("14", "15") and len(source.faces) != 320:
        source = Part([aligned_position(p, year) for p in source.positions],
                      source.faces, source.channels)
    high, low = fit_eyes(source, source_low, templates, year)
    if reference_low:
        # Frostbite LOD 001 has its own rest position, independent of LOD 000.
        low = templates[1]
    return high, low, default_eyes


def weight_eyes(obj):
    obj.vertex_groups.new(name="Head").add(list(range(len(obj.data.vertices))), 1, "REPLACE")


def align_legacy(originals, objects, year, indices, mask):
    if year in ("16", "FC"):
        return
    for (kind, _, part), obj in zip(originals, objects, strict=True):
        if kind == "eyes":
            continue  # Both eye levels already use unscaled FC 26 geometry.
        if kind == "head":
            weights = [mask[j] for j in indices]
        else:
            weights = [1] * len(part.positions)
        for i, (point, weight) in enumerate(zip(part.positions, weights, strict=True)):
            obj.data.vertices[i].co = aligned_position(point, year, weight)
        obj.data.update()


def prepare_uvs(mesh):
    layers = mesh.uv_layers
    layers[0].name = "UVChannel0"
    if len(layers) == 1:
        layers.new(name="UVChannel1", do_init=True)
    else:
        layers[1].name = "UVChannel1"


def reduce_mesh(obj, triangles):
    mesh = obj.data
    if len(mesh.polygons) <= triangles:
        return
    dec = obj.modifiers.new("LOD", "DECIMATE")
    dec.ratio = triangles / len(mesh.polygons)
    dec.use_collapse_triangulate = True
    with bpy.context.temp_override(object=obj, active_object=obj):
        if bpy.ops.object.modifier_apply(modifier=dec.name) != {"FINISHED"}:
            raise RuntimeError("LOD reduction failed")
    for vertex in obj.data.vertices:
        total = sum(g.weight for g in vertex.groups)
        if not total:
            raise ValueError("Missing weights after LOD reduction")
        for group in vertex.groups:
            group.weight /= total


@contextmanager
def export_names(names):
    # Temporarily free exact FBX names when the same player is already in the scene.
    occupied = []
    try:
        for obj, name in names.items():
            for block, blocks in ((obj, bpy.data.objects), (obj.data, bpy.data.meshes)):
                existing = blocks.get(name)
                if existing and existing != block:
                    occupied.append((existing, name))
                    existing.name = "RX3_previous"
                block.name = name
                if block.name != name:
                    raise ValueError(f"Cannot assign FBX name {name}")
        yield
    finally:
        for block, name in occupied:
            block.rename(name, mode="ALWAYS")


def export_group(path, rig, objects):
    bpy.ops.object.select_all(action="DESELECT")
    rig.select_set(True)
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    status = bpy.ops.export_scene.fbx(filepath=str(path), use_selection=True,
                add_leaf_bones=False, bake_anim=False, use_mesh_modifiers=False,
                mesh_smooth_type="FACE")
    if status != {"FINISHED"}:
        raise RuntimeError(f"Export failed: {path.name}")


def convert(head_path, hair_path, reference, output, hair_mode="POLYINTERP_NEAREST",
            hairlod_path=None, year="AUTO", model_offset=(0, 0, 0), *,
            export_dds=True, face_textures=None, hair_textures=None, notes=None,
            sources=None, player=None):
    if hair_mode not in {item[0] for item in HAIR_MODES}:
        raise ValueError(f"Unknown hair transfer mode: {hair_mode}")
    output = Path(output)
    groups = {"head": [], "hair": [], "haircap": []}
    player = player or player_id(Path(head_path))
    if not player.isdigit():
        raise ValueError("Enter a numeric player ID")
    # Explicit plans are authoritative, including intentionally removed RX3 members.
    if sources is None:
        sources = {"head": head_path}
        if hair_path:
            path = Path(hair_path)
            if path.suffix.lower() == ".rx3":
                hair = parse(path.read_bytes(), hair=True)
                if len(hair) not in (1, 2):
                    raise ValueError("Expected haircap with optional hair in hair RX3")
                sources["haircap"] = path
                if len(hair) == 2:
                    sources["hair"] = path
            else:
                sources["hair"] = path
            if not hairlod_path:
                try:
                    hairlod_path = hairlod_file(path, None)
                except FileNotFoundError:
                    pass
        if hairlod_path:
            sources["hairlod"] = hairlod_path
        if export_dds:
            for kind, explicit, model in (("face", face_textures, head_path),
                                          ("hair", hair_textures, hair_path or head_path)):
                path = explicit or find_texture(model, player, kind)
                if path:
                    sources.update({key: value.path for key, value in inspect_file(Path(path)).items()})
    dds, texture_status = {}, ""
    if export_dds:
        dds, texture_status = render_maps(load_maps(sources), required=True)
    before = set(bpy.data.objects)
    bpy.ops.wm.fbx_import(filepath=str(reference))
    imported = set(bpy.data.objects)-before
    candidates = [o for o in imported if o.type == "MESH" and o.name.startswith("head_mat:")]
    if not candidates:
        raise ValueError("Missing head_mat: mesh in reference")
    ref = max(candidates, key=lambda o: len(o.data.vertices))
    rig = ref.find_armature()
    if not rig or not ref.vertex_groups or "Head" not in rig.data.bones:
        raise ValueError("Missing FC 26 armature, Head bone or weights")
    levels = reference_lods(candidates, ref, rig)
    parts = model_parts(sources, ref)
    if year == "AUTO":
        year = (source_year(parts["head"], parts["eyes"]) if
                str(sources.get("head", "")).lower().endswith(".rx3") else "FC")
    high, low, default_eyes = converted_eyes(parts.get("eyes"), parts.get("eyes_low"),
                                             imported, rig, year)
    for obj in imported:
        if obj.type == "MESH":
            obj.name = "Reference_" + obj.name
            obj.data.name = "Reference_" + obj.data.name

    originals = [("head", 0, parts["head"]), ("eyes", 0, high), ("eyes", 1, low)]
    originals.extend((kind, int(kind == "hairlod" and "hair" in parts), parts[kind])
                     for kind in ("hair", "hairlod", "haircap") if kind in parts)
    names = {}
    for kind, level, part in originals:
        name = fc_name(player, kind, level)
        obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.collection.objects.link(obj)
        populate(obj, part)
        names[obj] = name

    head = next(iter(names))
    reference_uvs, indices = bind(head, ref)
    if sources.get("head"):
        mask = matched_weights(reference_uvs, indices, parts["head"].channels["t0"])
    else:
        # A texture-only job already uses the selected reference at every level.
        mask = [0.0] * len(reference_uvs)
    align_legacy(originals, names, year, indices, mask)
    fit_neck(head, ref, indices, mask)
    native = head_lods(head, ref, indices, mask, levels)
    if "haircap" not in parts:
        cap = scalp_part(head)
        name = fc_name(player, "haircap", 0)
        obj = bpy.data.objects.new(name, bpy.data.meshes.new(name))
        bpy.context.collection.objects.link(obj)
        populate(obj, cap)
        originals.append(("haircap", 0, cap))
        names[obj] = name

    for (kind, level, _), obj in zip(originals, list(names), strict=True):
        file = {"eyes": "head", "hairlod": "hair"}.get(kind, kind)
        if kind == "eyes":
            weight_eyes(obj)
        elif kind != "head":
            transfer_hair(head, obj, hair_mode)
            obj.data.color_attributes.new(name="VColor1", type="BYTE_COLOR", domain="CORNER")
        prepare_uvs(obj.data)
        groups[file].append(obj)
        targets = (1410, 636) if kind == "head" else ()
        for index, triangles in enumerate(targets, 1):
            if kind == "head" and index in native:
                reduced = native[index]
                prepare_uvs(reduced.data)
            else:
                reduced = obj.copy()
                reduced.data = obj.data.copy()
                bpy.context.collection.objects.link(reduced)
                reduce_mesh(reduced, triangles)
            names[reduced] = fc_name(player, kind, index)
            groups[file].append(reduced)

    for obj in names:
        obj.data.shade_smooth()
        obj.modifiers.new("Armature", "ARMATURE").object = rig

    # Translate once after LOD generation and weight transfer to keep both invariant.
    if any(model_offset):
        translation = Matrix.Translation(model_offset)
        for obj in names:
            obj.data.transform(translation)
            obj.data.update()

    with export_names(names):
        groups = {k: v for k, v in groups.items() if v}
        with export_paths(output, player, dds, groups) as paths:
            for file, objects in groups.items():
                export_group(paths[file], rig, objects)
            for role, data in dds.items():
                paths[role].write_bytes(data)
    target = f"{player}/{paths['head'].parent.name}"
    status = f"{target} / {texture_status}" if texture_status else target
    if len(native) < 2:
        status += " / Simplified missing head LODs"
    if default_eyes:
        status += " / Bundled FC 26 eyes"
    if not sources.get("head"):
        status += " / Reference head"
    if not sources.get("haircap"):
        status += " / Generated haircap"
    print(f"RX3 {status}")
    if notes is not None:
        notes.append(status)
    return list(names)


class RX3_OT_convert(bpy.types.Operator):
    bl_idname = "rx3.convert_fc26"
    bl_label = f"Convert RX3 to FC 26 (v{VERSION})"
    bl_description = "Convert one player"
    bl_options = {"UNDO", "INTERNAL"}

    use_sources: bpy.props.BoolProperty(name="Use Source files", default=False, options={"SKIP_SAVE"})
    head: bpy.props.StringProperty(name="Head model", subtype="FILE_PATH")
    hair: bpy.props.StringProperty(name="Hair model", subtype="FILE_PATH")
    hairlod: bpy.props.StringProperty(name="Hair LOD RX3 (auto if empty)", subtype="FILE_PATH")
    export_dds: bpy.props.BoolProperty(name="Export DDS textures", default=True)
    face_textures: bpy.props.StringProperty(name="Face textures RX3 (auto)", subtype="FILE_PATH")
    hair_textures: bpy.props.StringProperty(name="Hair textures RX3 (auto)", subtype="FILE_PATH")
    year: bpy.props.EnumProperty(name="Source game", items=[
        ("AUTO", "Auto (RX3 layout)", ""), ("14", "FIFA 14", ""),
        ("15", "FIFA 15", ""), ("16", "FIFA 16", ""), ("FC", "FC 26", "")])
    model_offset: bpy.props.FloatVectorProperty(name="Model XYZ offset", size=3, precision=5)
    use_default: bpy.props.BoolProperty(name="Default", default=True)
    reference: bpy.props.StringProperty(name="FC 26 Head FBX", subtype="FILE_PATH")
    hair_mode: bpy.props.EnumProperty(name="Hair & Haircap Weights", items=HAIR_MODES, default="POLYINTERP_NEAREST")
    output: bpy.props.StringProperty(name="Output directory", subtype="DIR_PATH")

    def draw(self, context):
        from .sidebar import draw_reference
        from .source_ui import active_job
        job = active_job(context.scene.rx3_settings)
        if job is not None:
            self.layout.prop(self, "use_sources", text=f"Use Source files for {job.name}")
        if not self.use_sources:
            for key in ("head", "hair", "hairlod", "year"):
                self.layout.prop(self, key)
        self.layout.prop(self, "export_dds")
        if self.export_dds and not self.use_sources:
            self.layout.prop(self, "face_textures")
            self.layout.prop(self, "hair_textures")
        draw_reference(self.layout.box(), self)
        self.layout.prop(self, "hair_mode")
        self.layout.prop(self, "model_offset")
        self.layout.prop(self, "output")

    def invoke(self, context, event):
        from .source_ui import active_job
        settings = context.scene.rx3_settings
        self.use_sources = active_job(settings) is not None
        for key in ("export_dds", "hair_mode", "model_offset", "use_default", "reference", "output"):
            setattr(self, key, getattr(settings, key))
        return context.window_manager.invoke_props_dialog(self, width=600)

    def execute(self, context):
        from .sidebar import default_path
        from .source_ui import active_job, plan
        job = active_job(context.scene.rx3_settings) if self.use_sources else None
        ref = default_path() if self.use_default and not (self.properties.is_property_set("reference")
              and not self.properties.is_property_set("use_default")) else self.reference
        if not (ref and self.output and (job is not None if self.use_sources else self.head)):
            self.report({"ERROR"}, "Select a player or head, a reference and an output directory")
            return {"CANCELLED"}
        before = set(bpy.data.objects)
        notes = []
        try:
            result = convert(*(bpy.path.abspath(p) for p in
                               (self.head, self.hair, str(ref), self.output)),
                             hair_mode=self.hair_mode, year=job.game if job else self.year,
                             sources=plan(job) if job else None, player=job.name if job else None,
                             hairlod_path=bpy.path.abspath(self.hairlod) if self.hairlod else None,
                             model_offset=self.model_offset, export_dds=self.export_dds,
                             face_textures=bpy.path.abspath(self.face_textures) if self.face_textures else None,
                             hair_textures=bpy.path.abspath(self.hair_textures) if self.hair_textures else None,
                             notes=notes)
        except Exception as error:
            for obj in set(bpy.data.objects)-before:
                bpy.data.objects.remove(obj, do_unlink=True)
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        keep = {*result, result[0].find_armature()}
        for obj in set(bpy.data.objects)-before-keep:
            if obj.type == "MESH":
                obj.hide_set(True)
        bpy.ops.object.select_all(action="DESELECT")
        for obj in result:
            obj.select_set(True)
        context.view_layer.objects.active = result[0]
        self.report({"INFO"}, " / ".join([f"Exported {len(result)} meshes", *notes]))
        return {"FINISHED"}
