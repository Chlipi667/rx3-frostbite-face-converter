from pathlib import Path

import bpy
from bpy_extras.io_utils import ImportHelper

from .reader import parse


def populate(obj, part):
    mesh = obj.data
    mesh.from_pydata(part.positions, [], part.faces)
    if mesh.validate():
        raise ValueError(f"Invalid topology in {obj.name}")
    for key, values in part.channels.items():
        if key.startswith("t"):
            layer = mesh.uv_layers.new(name="map" + key[1:], do_init=False)
            if layer is None:
                raise ValueError("Too many UV layers")
            for loop in mesh.loops:
                u, v = values[loop.vertex_index]
                layer.uv[loop.index].vector = (u, 1-v)
        elif key.startswith(("n", "g", "b")) and len(values[0]) == 1:
            attr = mesh.color_attributes.new(name="rx3_" + key, type="FLOAT_COLOR", domain="POINT")
            for item, (packed,) in zip(attr.data, values):
                item.color = (*(((packed >> shift) & 1023)/1023 for shift in (20, 10, 0)), 1)
        elif key.startswith("i") and "w"+key[1:] in part.channels:
            groups = {}
            weights = part.channels["w"+key[1:]]
            for index, (bones, amounts) in enumerate(zip(values, weights)):
                for bone, amount in zip(bones, amounts):
                    if amount:
                        if bone not in groups:
                            groups[bone] = obj.vertex_groups.new(name=f"bone_{bone}")
                        groups[bone].add([index], amount/255, "ADD")
    mesh.update()


class IMPORT_SCENE_OT_rx3_face(bpy.types.Operator, ImportHelper):
    bl_idname = "import_scene.rx3_face"
    bl_label = "Import FIFA RX3"
    bl_options = {"REGISTER", "UNDO"}
    filename_ext = ".rx3"
    filter_glob: bpy.props.StringProperty(default="*.rx3", options={"HIDDEN"})
    files: bpy.props.CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN"})
    strip: bpy.props.BoolProperty(name="Triangle strip", default=False)

    def execute(self, context):
        path = Path(self.filepath)
        paths = [path.parent / f.name for f in self.files] or [path]
        objects, meshes = [], []
        try:
            for source in paths:
                for index, part in enumerate(parse(source.read_bytes(), self.strip)):
                    name = f"{source.stem}_{index}"
                    mesh = bpy.data.meshes.new(name)
                    meshes.append(mesh)
                    obj = bpy.data.objects.new(name, mesh)
                    objects.append(obj)
                    populate(obj, part)
            for obj in objects:
                context.collection.objects.link(obj)
        except Exception as error:
            for obj in objects:
                bpy.data.objects.remove(obj, do_unlink=True)
            for mesh in meshes:
                bpy.data.meshes.remove(mesh)
            self.report({"ERROR"}, f"{source.name}: {error}")
            return {"CANCELLED"}
        self.report({"INFO"}, f"Imported {len(objects)} RX3 meshes")
        return {"FINISHED"}


def menu(self, context):
    self.layout.operator(IMPORT_SCENE_OT_rx3_face.bl_idname, text="FIFA Face / Hair (.rx3)")


def register():
    bpy.utils.register_class(IMPORT_SCENE_OT_rx3_face)
    bpy.types.TOPBAR_MT_file_import.append(menu)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(menu)
    bpy.utils.unregister_class(IMPORT_SCENE_OT_rx3_face)
