"""Independent tools in the RX3 sidebar. No queue or export folder required."""
from pathlib import Path

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from .eye_tool import convert_eyes, detect_eyes
from .source_ui import YEAR_ITEMS
from .tool_files import coeff_file, specmask_file


class RX3Tools(bpy.types.PropertyGroup):
    color: StringProperty(name="Face color", subtype="FILE_PATH")
    haircolor: StringProperty(name="Hair color", subtype="FILE_PATH")
    coeff: StringProperty(name="Coeff", subtype="FILE_PATH")
    legacy: BoolProperty(name="Legacy coeff RGB", default=False,
                         description="Convert old FIFA channels to red, blue and white. "
                                     "Leave off to keep the current RGB channels")
    eye_mode: EnumProperty(name="Input", default="HEAD", items=[
        ("HEAD", "Head FBX · FIFA 17 to FC 25", "Update the eyes in one or more complete head FBXs", 2),
        ("FILE", "Other file", "Extract eyes or use a custom source game and player ID", 0),
        ("SCENE", "Scene", "Fit selected or detected eyes and hide the original meshes", 1)])
    model: StringProperty(name="Head or eyes", subtype="FILE_PATH")
    year: EnumProperty(name="Source game", items=[
        (key, "FIFA 17 to FC 26" if key == "FC" else name, note)
        for key, name, note in YEAR_ITEMS], default="AUTO")
    player: StringProperty(name="Player ID", description="Leave blank to detect from the model or use 0")
    use_default: BoolProperty(name="Default", default=True)
    reference: StringProperty(name="FC 26 reference", subtype="FILE_PATH")
    last_spec: StringProperty(options={"SKIP_SAVE"})
    last_coeff: StringProperty(options={"SKIP_SAVE"})
    last_head: StringProperty(options={"SKIP_SAVE"})
    last_eyes: StringProperty(options={"SKIP_SAVE"})


def _input(value, label):
    path = Path(bpy.path.abspath(value))
    if not value or not path.is_file():
        raise ValueError(f"Choose a valid {label} file")
    return path.resolve()


class _Tool:
    bl_options = {"INTERNAL"}

    @classmethod
    def poll(cls, context):
        return not context.scene.rx3_settings.running

    def execute(self, context):
        settings = context.scene.rx3_settings.tools
        try:
            path, note = self.run(context, settings)
        except Exception as error:
            self.report({"ERROR"}, str(error))
            return {"CANCELLED"}
        setattr(settings, self.result_field, str(path) if path else "")
        self.report({"INFO"}, (f"Saved {path}" if path else "Created FC 26 eyes in scene") + note)
        return {"FINISHED"}


class RX3_OT_specmask(_Tool, bpy.types.Operator):
    bl_idname = "rx3.generate_specmask"
    bl_label = "Generate Specmask"
    bl_description = "Create a BC4_UNORM DDS from face color beside the source file"
    result_field = "last_spec"

    def run(self, context, s):
        return specmask_file(_input(s.color, "face color")), ""


class RX3_OT_coeff_mask(_Tool, bpy.types.Operator):
    bl_idname = "rx3.generate_coeff_mask"
    bl_label = "Generate Coeff Mask"
    bl_description = "Write a new BC7_UNORM coeff DDS with High Pass alpha beside the coeff input"
    result_field = "last_coeff"

    def run(self, context, s):
        hair = _input(s.haircolor, "hair color")
        coeff = hair if not s.coeff and hair.suffix.lower() == ".rx3" else _input(s.coeff, "coeff")
        return coeff_file(hair, coeff, legacy=s.legacy), ""


def _eye_reference(context, s):
    from .sidebar import default_path
    if context.mode != "OBJECT":
        raise ValueError("Switch to Object Mode to convert eyes")
    return _input(default_path() if s.use_default else s.reference, "FC 26 reference")


class RX3_OT_eye_heads(_Tool, bpy.types.Operator, ImportHelper):
    bl_idname = "rx3.convert_eye_heads"
    bl_label = "Convert Head FBX"
    bl_description = "Select one or more heads. Replace the eyes and save each complete FBX in converted"
    filename_ext = ".fbx"
    filter_glob: StringProperty(default="*.fbx;*.FBX", options={"HIDDEN"})
    directory: StringProperty(subtype="DIR_PATH", options={"SKIP_SAVE", "HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"SKIP_SAVE", "HIDDEN"})
    result_field = "last_head"

    def run(self, context, s):
        ref = _eye_reference(context, s)
        folder = Path(self.directory) if self.directory else Path(self.filepath).parent
        inputs = [folder / entry.name for entry in self.files] or [Path(self.filepath)]
        results, errors = [], []
        for path in dict.fromkeys(inputs):
            try:
                target, fallback = convert_eyes(context, ref, _input(str(path), "head FBX"),
                                                year="FC", require_head=True)
                results.append(target)
            except Exception as error:
                errors.append(f"{path.name} — {error}")
        if not results:
            raise ValueError("\n".join(errors))
        if errors:
            self.report({"WARNING"}, "\n".join(errors))
        note = " / Bundled FC 26 eyes" if fallback else ""
        if len(inputs) > 1:
            note += f" / {len(results)} converted, {len(errors)} skipped"
        return results[-1], note


class RX3_OT_eyes(_Tool, bpy.types.Operator):
    bl_idname = "rx3.convert_eyes"
    bl_label = "Convert Eyes"
    bl_description = "Use native FC 26 eye LODs, preserve their scale and fit the iris landmarks"
    bl_options = {"INTERNAL", "UNDO"}
    result_field = "last_eyes"

    def run(self, context, s):
        ref = _eye_reference(context, s)
        model = None if s.eye_mode == "SCENE" else _input(s.model, "head or eyes")
        path, fallback = convert_eyes(context, ref, model, s.year, s.player.strip())
        return path, " / Bundled FC 26 eyes" if fallback else ""


def _action(box, operator, enabled, last):
    row = box.row()
    row.enabled = bool(enabled)
    row.scale_y = 1.15
    row.operator(operator, icon="PLAY")
    if last:
        row = box.row(align=True)
        row.label(text=f"Last • {Path(last).name}", icon="CHECKMARK")
        row.operator("wm.path_open", text="", icon="FILE_FOLDER").filepath = str(Path(last).parent)


def draw(layout, context, s):
    from .sidebar import section_header
    box = layout.box()
    section_header(box, "Specmask Generator", "IMAGE_DATA")
    box.prop(s, "color")
    _action(box, "rx3.generate_specmask", s.color, s.last_spec)

    box = layout.box()
    section_header(box, "Coeff Mask Generator", "MOD_MASK")
    box.prop(s, "haircolor")
    box.prop(s, "coeff")
    container = s.haircolor.lower().endswith(".rx3")
    if container and not s.coeff:
        box.label(text="Use coeff from hair RX3", icon="INFO")
    elif not s.coeff.lower().endswith(".rx3"):
        box.prop(s, "legacy")
    _action(box, "rx3.generate_coeff_mask", s.haircolor and (s.coeff or container), s.last_coeff)

    box = layout.box()
    section_header(box, "Eye Converter", "HIDE_OFF")
    box.prop(s, "eye_mode", text="")
    if s.eye_mode == "HEAD":
        box.label(text="Select one or more heads", icon="FILE_3D")
        box.label(text="Save to converted / original name", icon="FILE_FOLDER")
        ready = True
    elif s.eye_mode == "FILE":
        box.prop(s, "model")
        ready = s.model
    else:
        try:
            high, low = detect_eyes(context.visible_objects, context.selected_objects)
            box.label(text=high.name, icon="MESH_DATA")
            box.label(text="LOD 001 detected" if low else "LOD 001 will be added")
            ready = True
        except ValueError as exc:
            box.label(text=str(exc).split(".")[0], icon="INFO")
            ready = False
    if s.eye_mode != "HEAD":
        box.prop(s, "year")
        box.prop(s, "player", placeholder="Auto")
    row = box.row()
    row.label(text="FC 26 reference")
    row.prop(s, "use_default")
    if not s.use_default:
        box.prop(s, "reference", text="")
    if s.eye_mode == "HEAD":
        _action(box, "rx3.convert_eye_heads", s.use_default or s.reference, s.last_head)
    else:
        _action(box, "rx3.convert_eyes", ready and (s.use_default or s.reference),
                s.last_eyes if s.eye_mode == "FILE" else "")


CLASSES = (RX3Tools, RX3_OT_specmask, RX3_OT_coeff_mask, RX3_OT_eye_heads, RX3_OT_eyes)
