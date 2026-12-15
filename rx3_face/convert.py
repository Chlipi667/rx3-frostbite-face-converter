"""FC 26 LOD0 conversion. Input objects are in rest pose."""
from collections import defaultdict
from pathlib import Path
import bpy
from mathutils.kdtree import KDTree
from .importer import populate
from .reader import parse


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
    if pairs.keys() != targets.keys() or len(a) != len(b):
        raise ValueError("Incompatible head UV layouts")
    for p, ids in pairs.items():
        i, j = ids
        k, l = targets[p]
        # Compare both assignments using adjacent UVs, independent of vertex order.
        direct = len(na[i] & nb[k]) + len(na[j] & nb[l])
        reverse = len(na[i] & nb[l]) + len(na[j] & nb[k])
        if direct == reverse:
            raise ValueError(f"Ambiguous mouth pair at {p}")
        if reverse > direct:
            k, l = l, k
        if sum(v-p[1] for _, v in na[i]) > sum(v-p[1] for _, v in na[j]):
            i, j, k, l = j, i, l, k
        a[i] = b[k] = (p[0], p[1]-1e-5)
        a[j] = b[l] = (p[0], p[1]+1e-5)
    print(f"Separated {len(pairs)} UV pairs")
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


def nearest(points, queries, strict=False):
    tree = KDTree(len(points))
    for i, point in enumerate(points):
        tree.insert(point, i)
    tree.balance()
    hits = [tree.find(q) for q in queries]
    indices = [i for _, i, _ in hits]
    if strict:
        if len(set(indices)) != len(points) or max(d for _, _, d in hits) > 0.0005:
            raise ValueError(f"UV correspondence failed: {len(set(indices))} unique matches")
    return indices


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
    src, queries = project(head, a)
    target, points = project(ref, b)
    try:
        transfer(target, src, nearest(points, queries, strict=True))
        # The duplicate has identical topology and vertex indices.
        transfer(src, head, range(len(head.data.vertices)))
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


def hairlod_file(hair, explicit):
    if explicit:
        return Path(explicit)
    name = "hairlod" + hair.name[4:]
    for folder in (hair.parent, hair.parent.parent / "hairlod"):
        if (folder / name).is_file():
            return folder / name
    raise FileNotFoundError("Select the Hair LOD RX3 file")


def prepare_eyes(part, year, offset, uv_offset):
    if year == "AUTO":
        year = "16" if "t1" in part.channels else "14"
    factor = {"14": 2, "15": 2, "16": 0.4}[year]
    # RX3 stores V upside down. Apply the user offset in Blender coordinates.
    part.channels["t0"] = [
        (.5 + (u-.5)*factor + uv_offset[0], .5 + (v-.5)*factor - uv_offset[1])
        for u, v in part.channels["t0"]]
    part.positions = [tuple(x+d for x, d in zip(p, offset)) for p in part.positions]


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


def convert(head_path, hair_path, reference, output, hair_mode="NEAREST",
            hairlod_path=None, year="AUTO", eye_offset=(0, 0, 0), uv_offset=(0, 0)):
    if hair_mode not in {item[0] for item in HAIR_MODES}:
        raise ValueError(f"Unknown hair transfer mode: {hair_mode}")
    output = Path(output)
    output.mkdir(exist_ok=True, parents=True)
    groups = {"head": [], "hair": [], "haircap": []}
    if any((output / (name+".fbx")).exists() for name in groups):
        raise FileExistsError("Choose a new output directory")
    head_path, hair_path = Path(head_path), Path(hair_path)
    tokens = head_path.stem.split("_")
    if len(tokens) < 2 or not tokens[1].isdigit():
        raise ValueError("Expected head_ID_0.rx3")
    player = tokens[1]
    head_part, eyes = parse(head_path.read_bytes())
    prepare_eyes(eyes, year, eye_offset, uv_offset)
    hair = parse(hair_path.read_bytes())
    if len(hair) not in (1, 2):
        raise ValueError("Expected haircap with optional hair in hair RX3")
    lod, = parse(hairlod_file(hair_path, hairlod_path).read_bytes())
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
    for obj in imported:
        if obj.type == "MESH":
            obj.name = "Reference_" + obj.name
            obj.data.name = "Reference_" + obj.data.name

    def add(kind, level, part=None, base=None, triangles=None):
        file = {"eyes": "head", "hairlod": "hair"}.get(kind, kind)
        name = f"{kind}_mat:{file}_{player}_0_0_mesh_lod.{level:03d}"
        if base is None:
            mesh = bpy.data.meshes.new(name)
            obj = bpy.data.objects.new(name, mesh)
        else:
            obj = base.copy()
            obj.data = base.data.copy()
            obj.modifiers.clear()
        bpy.context.collection.objects.link(obj)
        if base is not None:
            reduce_mesh(obj, triangles)
        else:
            populate(obj, part)
            if kind == "head":
                bind(obj, ref)
            elif kind == "eyes":
                obj.vertex_groups.new(name="Head").add(list(range(len(mesh.vertices))), 1, "REPLACE")
            else:
                transfer_hair(head, obj, hair_mode)
                obj.data.color_attributes.new(name="VColor1", type="BYTE_COLOR", domain="CORNER")
            layers = obj.data.uv_layers
            layers[0].name = "UVChannel0"
            if len(layers) == 1:
                layers.new(name="UVChannel1", do_init=True)
            else:
                layers[1].name = "UVChannel1"
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        groups[file].append(obj)
        names[obj] = name
        return obj

    names = {}
    head = add("head", 0, head_part)
    add("head", 1, base=head, triangles=1410)
    add("head", 2, base=head, triangles=636)
    eye = add("eyes", 0, eyes)
    add("eyes", 1, base=eye, triangles=32)
    if len(hair) == 2:
        add("hair", 0, hair[0])
    add("hairlod", len(hair)-1, lod)
    add("haircap", 0, hair[-1])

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
        for file, objects in groups.items():
            export_group(output / (file+".fbx"), rig, objects)
    finally:
        for block, name in occupied:
            block.rename(name, mode="ALWAYS")
    return list(names)


class RX3_OT_convert(bpy.types.Operator):
    bl_idname = "rx3.convert_fc26"
    bl_label = "Convert RX3 to FC 26"
    bl_options = {"UNDO"}

    head: bpy.props.StringProperty(name="Head RX3", subtype="FILE_PATH")
    hair: bpy.props.StringProperty(name="Hair RX3", subtype="FILE_PATH")
    hairlod: bpy.props.StringProperty(name="Hair LOD RX3 (auto if empty)", subtype="FILE_PATH")
    year: bpy.props.EnumProperty(name="Source game", items=[
        ("AUTO", "Auto (eye UV layers)", ""), ("14", "FIFA 14", ""),
        ("15", "FIFA 15", ""), ("16", "FIFA 16", "")])
    eye_offset: bpy.props.FloatVectorProperty(name="Eye XYZ offset", size=3, precision=5)
    uv_offset: bpy.props.FloatVectorProperty(name="Eye UV offset", size=2, precision=5)
    reference: bpy.props.StringProperty(name="FC 26 Head FBX", subtype="FILE_PATH")
    hair_mode: bpy.props.EnumProperty(name="Hair & Haircap Weights", items=HAIR_MODES, default="NEAREST")
    output: bpy.props.StringProperty(name="Output directory", subtype="DIR_PATH")

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self, width=600)

    def execute(self, context):
        if not all((self.head, self.hair, self.reference, self.output)):
            self.report({"ERROR"}, "Select all files and an output directory")
            return {"CANCELLED"}
        before = set(bpy.data.objects)
        try:
            result = convert(*(bpy.path.abspath(p) for p in
                               (self.head, self.hair, self.reference, self.output)),
                             hair_mode=self.hair_mode, year=self.year,
                             hairlod_path=bpy.path.abspath(self.hairlod) if self.hairlod else None,
                             eye_offset=self.eye_offset, uv_offset=self.uv_offset)
        except Exception as error:
            for obj in set(bpy.data.objects)-before:
                bpy.data.objects.remove(obj, do_unlink=True)
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        keep = {*result, result[0].find_armature()}
        for obj in set(bpy.data.objects)-before-keep:
            if obj.type == "MESH":
                obj.hide_set(True)
        self.report({"INFO"}, "Exported head.fbx, hair.fbx and haircap.fbx")
        return {"FINISHED"}


def menu(self, context):
    self.layout.operator(RX3_OT_convert.bl_idname)
