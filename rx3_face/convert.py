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


def convert(head_path, hair_path, reference, output):
    output = Path(output)
    output.mkdir(exist_ok=True, parents=True)
    names = ("head", "hair", "haircap")
    if any((output / (name+".fbx")).exists() for name in names):
        raise FileExistsError("Choose a new output directory")
    before = set(bpy.data.objects)
    bpy.ops.wm.fbx_import(filepath=str(reference))
    candidates = [o for o in set(bpy.data.objects)-before if o.type == "MESH"
            and o.name.startswith("head_mat:") ]
    if not candidates:
        raise ValueError("Missing head_mat: mesh in reference")
    ref = max(candidates, key=lambda o: len(o.data.vertices))
    rig = ref.find_armature()
    if not rig or not ref.vertex_groups:
        raise ValueError("Missing FC 26 armature or weights")
    parts = [parse(Path(head_path).read_bytes())[0], *parse(Path(hair_path).read_bytes())]
    if len(parts) != 3:
        raise ValueError("Expected hair and haircap in hair RX3")
    result = []
    for name, part in zip(names, parts):
        mesh = bpy.data.meshes.new(name)
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.collection.objects.link(obj)
        populate(obj, part)
        if name == "head":
            bind(obj, ref)
            head = obj
        else:
            transfer(head, obj, nearest([v.co for v in head.data.vertices],
                                        [v.co for v in mesh.vertices]))
            color = mesh.color_attributes.new(name="VColor1", type="BYTE_COLOR", domain="CORNER")
            color.data.foreach_set("color", [1.0] * (4*len(mesh.loops)))
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        mesh.uv_layers[0].name = "UVChannel0"
        if len(mesh.uv_layers) == 1:
            mesh.uv_layers.new(name="UVChannel1", do_init=True)
        else:
            mesh.uv_layers[1].name = "UVChannel1"
        result.append(obj)
    for obj, name in zip(result, names):
        bpy.ops.object.select_all(action="DESELECT")
        rig.select_set(True)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        status = bpy.ops.export_scene.fbx(filepath=str(output / (name+".fbx")),
                    use_selection=True, add_leaf_bones=False, bake_anim=False,
                    use_mesh_modifiers=False, mesh_smooth_type="OFF")
        if status != {"FINISHED"}:
            raise RuntimeError(f"Export failed: {name}")
    return result


class RX3_OT_convert(bpy.types.Operator):
    bl_idname = "rx3.convert_fc26"
    bl_label = "Convert RX3 to FC 26"
    bl_options = {"UNDO"}

    head: bpy.props.StringProperty(name="Head RX3", subtype="FILE_PATH")
    hair: bpy.props.StringProperty(name="Hair RX3", subtype="FILE_PATH")
    reference: bpy.props.StringProperty(name="FC 26 Head FBX", subtype="FILE_PATH")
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
                               (self.head, self.hair, self.reference, self.output)))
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
