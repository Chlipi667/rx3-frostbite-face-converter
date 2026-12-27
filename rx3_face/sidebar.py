"""Viewport controls and an interruptible, one-player-at-a-time export queue."""
from pathlib import Path
from textwrap import wrap
import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatVectorProperty,
                       IntProperty, PointerProperty, StringProperty)
from .convert import HAIR_MODES, convert
from .models import temporary_data
from .sources import scan_sources
from . import source_ui, tools_ui

TITLE = "RX3 Frostbite Face Converter"


HELP = {
    "Specmask Generator": "Choose a face color image or face RX3. Save a BC4 specmask beside it. "
                          "Existing files are kept.",
    "Coeff Mask Generator": "Use hair color RGB to replace coeff alpha with a High Pass mask in a "
                            "new BC7 DDS. Choose both files or a single hair RX3. RX3 channels "
                            "are converted automatically.",
    "Eye Converter": "For FIFA 17 to FC 25, choose complete head FBXs. Both eye LODs are fitted "
                     "automatically. Open the converted folder to use the updated heads in FIFER. "
                     "Use Other file for loose eyes or Scene to work on visible meshes.",
    "Source models": "Select a folder with RX3 assets, loose textures or models. Review the detected players below.",
    "Source files": "Each output is followed by its source folder. Select a row to replace or remove one input. Choose a role before adding an unrecognized file. A wrench marks generated outputs.",
    "FC 26 reference": 'Select FC 26 basehead to be used for conversion. "Default" uses FC 26 basehead provided with the tool.',
    "Export settings": "Select folder to export. You can also select weights transfer method and XYZ offset.",
}


class RX3_OT_info(bpy.types.Operator):
    bl_idname = "rx3.section_info"
    bl_label = "Section help"
    bl_options = {"INTERNAL"}

    section: StringProperty(options={"SKIP_SAVE"})

    @classmethod
    def description(cls, context, properties):
        return HELP.get(properties.section, cls.bl_label)

    def execute(self, context):
        message = HELP[self.section]

        def draw(popup, context):
            for line in wrap(message, 44):
                popup.layout.label(text=line)

        context.window_manager.popup_menu(draw, title=self.section, icon="INFO")
        return {"FINISHED"}


def section_header(layout, title, icon):
    row = layout.row(align=True)
    row.label(text=title, icon=icon)
    row.operator("rx3.section_info", text="", icon="INFO", emboss=False).section = title
    return row


def default_path():
    return str(Path(__file__).with_name("basehead_0_mesh.fbx"))


def draw_reference(layout, settings):
    row = section_header(layout, "FC 26 reference", "ARMATURE_DATA")
    row.prop(settings, "use_default")
    if settings.use_default:
        layout.label(text=Path(default_path()).name, icon="FILE_3D")
    else:
        layout.prop(settings, "reference", text="Head FBX")


class RX3Job(bpy.types.PropertyGroup):
    files: CollectionProperty(type=source_ui.RX3Source)
    file_index: IntProperty(default=0)
    base: StringProperty()
    add_role: EnumProperty(items=source_ui.ROLE_ITEMS, default="AUTO")
    game: EnumProperty(items=source_ui.YEAR_ITEMS, default="AUTO")
    head: StringProperty()
    hair: StringProperty()
    hairlod: StringProperty()
    year: StringProperty()
    status: StringProperty()
    detail: StringProperty()
    enabled: BoolProperty(default=True)


def invalidate(settings, context):
    settings.jobs.clear()
    settings.summary = ""


class RX3Settings(bpy.types.PropertyGroup):
    tab: EnumProperty(name="Workspace", items=[
        ("CONVERTER", "Converter", "Convert players and their textures"),
        ("TOOLS", "Tools", "Generate masks or convert eyes separately")], default="CONVERTER")
    tools: PointerProperty(type=tools_ui.RX3Tools)
    source: StringProperty(name="Source folder", subtype="DIR_PATH", update=invalidate)
    output: StringProperty(name="Output directory", subtype="DIR_PATH")
    export_dds: BoolProperty(name="Export DDS textures", default=True,
                            description="Include matching face and hair textures. Generate missing specmasks from face color")
    use_default: BoolProperty(name="Default", default=True)
    reference: StringProperty(name="FC 26 head", subtype="FILE_PATH")
    hair_mode: EnumProperty(name="Hair weights", items=HAIR_MODES, default="POLYINTERP_NEAREST")
    model_offset: FloatVectorProperty(name="XYZ offset", size=3, precision=5)
    jobs: CollectionProperty(type=RX3Job)
    index: IntProperty()
    summary: StringProperty()
    running: BoolProperty(default=False, options={"SKIP_SAVE"})


class RX3_UL_jobs(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        row = layout.row(align=True)
        if item.status != "Skipped":
            row.prop(item, "enabled", text="")
        row.label(text=item.name or "Set ID")
        year = item.year if item.game == "AUTO" else item.game
        row.label(text="FC 26" if year == "FC" else "FIFA " + year)
        row.label(text=item.status, icon={"Done": "CHECKMARK", "Skipped": "ERROR",
                                        "Failed": "ERROR"}.get(item.status, "TIME"))


class RX3_OT_scan(bpy.types.Operator):
    bl_idname = "rx3.scan"
    bl_label = "Scan RX3 Folder"
    bl_description = "Search for the meshes in specified folder(s)"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        s = context.scene.rx3_settings
        if not s.source or s.running:
            return {"CANCELLED"}
        invalidate(s, context)
        s.index = 0
        try:
            for player, base, sources in scan_sources(bpy.path.abspath(s.source)):
                job = s.jobs.add()
                job.name, job.base = player, str(base)
                source_ui.refresh(job, sources)
        except (OSError, ValueError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        source_ui.summary(s)
        return {"FINISHED"}


def export_job(context, job, reference, output, mode, offset, export_dds):
    with temporary_data(context):
        notes = []
        convert(job.head, job.hair, reference, output, mode, job.hairlod, job.game, offset,
                export_dds=export_dds, notes=notes, sources=source_ui.plan(job), player=job.name)
        job.detail = " / ".join(notes)


class RX3_OT_batch(bpy.types.Operator):
    bl_idname = "rx3.batch"
    bl_label = "Convert selected"
    bl_description = "Convert all meshes at once"
    bl_options = {"INTERNAL"}
    _timer = None

    def execute(self, context):
        s = context.scene.rx3_settings
        if s.running or context.mode != "OBJECT":
            self.report({"ERROR"}, "Use Object Mode and finish the active batch first")
            return {"CANCELLED"}
        ref = default_path() if s.use_default else s.reference
        if not ref or not Path(bpy.path.abspath(ref)).is_file() or not s.output:
            self.report({"ERROR"}, "Choose a valid FC 26 reference and an output folder")
            return {"CANCELLED"}
        self.queue = [j for j in s.jobs if j.enabled and j.status != "Skipped"]
        if not self.queue:
            self.report({"WARNING"}, "Scan the source folder and select a complete set")
            return {"CANCELLED"}
        self.job_args = (bpy.path.abspath(ref), bpy.path.abspath(s.output),
                        s.hair_mode, tuple(s.model_offset), s.export_dds)
        self.done = self.failed = 0
        for job in self.queue:
            job.status, job.detail = "Queued", ""
        s.running = True
        if bpy.app.background:
            while self.step(context):
                pass
            return self.finish(context)
        wm = context.window_manager
        self._timer = wm.event_timer_add(.1, window=context.window)
        wm.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def step(self, context):
        job = self.queue[self.done + self.failed]
        try:
            export_job(context, job, *self.job_args)
            job.status = "Done"
            self.done += 1
        except Exception as exc:
            job.status, job.detail = "Failed", str(exc)
            self.failed += 1
            print(f"RX3 {job.head}: {exc}")
        count = self.done + self.failed
        context.scene.rx3_settings.summary = f"{count} / {len(self.queue)} processed"
        return count < len(self.queue)

    def modal(self, context, event):
        if event.type == "ESC":
            return self.finish(context)
        if event.type == "TIMER":
            if not self.step(context):
                return self.finish(context)
            if context.area:
                context.area.tag_redraw()
        return {"RUNNING_MODAL"}

    def finish(self, context):
        if self._timer:
            context.window_manager.event_timer_remove(self._timer)
            self._timer = None
        s = context.scene.rx3_settings
        s.running = False
        left = self.queue[self.done + self.failed:]
        for job in left:
            job.status = "Ready"
        s.summary = f"{self.done} exported / {self.failed} failed / {len(left)} pending"
        self.report({"WARNING"} if self.failed else {"INFO"}, s.summary)
        if context.area:
            context.area.tag_redraw()
        return {"FINISHED"}

    def cancel(self, context):
        self.finish(context)


class RX3_PT_converter(bpy.types.Panel):
    bl_idname = "RX3_PT_converter"
    bl_label = TITLE
    bl_category = TITLE
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"

    def draw(self, context):
        s = context.scene.rx3_settings
        layout = self.layout
        col = layout.column()
        col.enabled = not s.running
        tabs = col.row(align=True)
        tabs.scale_y = 1.2
        tabs.prop(s, "tab", expand=True)
        if s.tab == "TOOLS":
            tools_ui.draw(col, context, s.tools)
            return
        box = col.box()
        section_header(box, "Source models", "MESH_DATA")
        box.prop(s, "source", text="")
        box.operator("rx3.scan", text="Scan folder", icon="VIEWZOOM")
        if s.jobs:
            box.template_list("RX3_UL_jobs", "", s, "jobs", s, "index", rows=4)
            if 0 <= s.index < len(s.jobs):
                job = s.jobs[s.index]
                if job.head and s.source:
                    box.label(text=bpy.path.relpath(job.head, start=bpy.path.abspath(s.source)), icon="FILE")
                if job.detail:
                    box.label(text=job.detail, icon="INFO" if job.status == "Done" else "ERROR")
        col.operator("import_scene.rx3_face", icon="IMPORT")
        box = col.box()
        section_header(box, "Source files", "FILE_FOLDER")
        source_ui.draw_sources(box, s)
        draw_reference(col.box(), s)
        box = col.box()
        section_header(box, "Export settings", "EXPORT")
        box.prop(s, "export_dds")
        box.prop(s, "hair_mode", text="")
        box.prop(s, "model_offset")
        box.label(text="Output directory")
        box.prop(s, "output", text="")
        col.operator("rx3.convert_fc26", text="Single player...", icon="USER")
        count = sum(j.enabled for j in s.jobs)
        row = col.row()
        row.enabled = bool(s.output and count and not s.running)
        row.scale_y = 1.5
        row.operator("rx3.batch", text=f"Convert selected ({count})", icon="PLAY")
        if s.summary:
            layout.label(text=s.summary)
        if s.running:
            layout.label(text="Esc stops after this player")


CLASSES = (*source_ui.CLASSES, *tools_ui.CLASSES, RX3_OT_info, RX3Job, RX3Settings,
           RX3_UL_jobs, RX3_OT_scan, RX3_OT_batch, RX3_PT_converter)


def register():
    for cls in CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.rx3_settings = PointerProperty(type=RX3Settings)


def unregister():
    del bpy.types.Scene.rx3_settings
    for cls in reversed(CLASSES):
        bpy.utils.unregister_class(cls)
