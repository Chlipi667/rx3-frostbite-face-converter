from pathlib import Path

import bpy
from bpy_extras.io_utils import ImportHelper

from .reader import parse, source_year


def hairlod_file(hair, explicit):
    if explicit:
        return Path(explicit)
    name = "hairlod" + hair.name[4:]
    for folder in (hair.parent, hair.parent.parent / "hairlod"):
        if (folder / name).is_file():
            return folder / name
    raise FileNotFoundError("Select the Hair LOD RX3 file")


def fc_name(player, kind, level):
    file = {"eyes": "head", "hairlod": "hair"}.get(kind, kind)
    return f"{kind}_mat:{file}_{player}_0_0_mesh_lod.{level:03d}"


def raw_parts(paths, strip, include_lod, *, eye_years=None):
    sources = dict.fromkeys(paths)
    if include_lod:
        for path in paths:
            if path.stem.lower().startswith("hair_"):
                try:
                    sources[hairlod_file(path, None)] = None
                except FileNotFoundError:
                    pass  # Raw inspection is also available for standalone files.
    parsed = {path: parse(path.read_bytes(), strip,
                          hair=path.stem.lower().split("_")[0] in {"hair", "hairlod", "haircap"})
              for path in sources}
    for path, parts in parsed.items():
        fields = path.stem.lower().split("_")
        kind = fields[0]
        roles = {"head": ("head", "eyes"), "hair": ("hair", "haircap")[-len(parts):],
                 "haircap": ("haircap",), "hairlod": ("hairlod",)}.get(kind, ())
        for i, part in enumerate(parts):
            name = f"{path.stem}_{i}"
            if i < len(roles) and len(fields) > 1 and fields[1].isdigit():
                level = 0
                if kind == "hairlod":
                    main = "hair" + path.name[7:].lower()
                    level = int(any(p.name.lower() == main and len(items) == 2
                                    for p, items in parsed.items()))
                name = fc_name(fields[1], roles[i], level)
            if eye_years is not None and kind == "head" and i == 1:
                try:
                    eye_years[name] = source_year(parts[0], part)
                except ValueError:
                    pass  # Raw import also supports models of unknown edition.
            yield name, part


def populate(obj, part):
    mesh = obj.data
    mesh.from_pydata(part.positions, [], part.faces)
    mesh.shade_smooth()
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
    mesh.update()


class IMPORT_SCENE_OT_rx3_face(bpy.types.Operator, ImportHelper):
    bl_idname = "import_scene.rx3_face"
    bl_label = "Only Import .rx3"
    bl_description = "Import RX3 geometry and UVs without converting or exporting"
    bl_options = {"REGISTER", "UNDO", "INTERNAL"}
    filename_ext = ".rx3"
    filter_glob: bpy.props.StringProperty(default="*.rx3", options={"HIDDEN"})
    files: bpy.props.CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN"})
    include_lod: bpy.props.BoolProperty(name="Include matching Hair LOD", default=True)
    strip: bpy.props.BoolProperty(name="Triangle strip", default=False)

    def execute(self, context):
        path = Path(self.filepath)
        paths = [path.parent / f.name for f in self.files] or [path]
        objects, meshes, eye_years = [], [], {}
        try:
            for name, part in raw_parts(paths, self.strip, self.include_lod, eye_years=eye_years):
                mesh = bpy.data.meshes.new(name)
                meshes.append(mesh)
                obj = bpy.data.objects.new(name, mesh)
                objects.append(obj)
                populate(obj, part)
                if name in eye_years:
                    obj["rx3_eye_year"] = eye_years[name]
            for obj in objects:
                context.collection.objects.link(obj)
        except Exception as error:
            for obj in objects:
                bpy.data.objects.remove(obj, do_unlink=True)
            for mesh in meshes:
                bpy.data.meshes.remove(mesh)
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Imported {len(objects)} RX3 meshes")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(IMPORT_SCENE_OT_rx3_face)


def unregister():
    bpy.utils.unregister_class(IMPORT_SCENE_OT_rx3_face)
