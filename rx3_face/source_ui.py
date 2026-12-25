"""One editable source list per queued player. Operations never change source files."""
from pathlib import Path
import bpy
from bpy.props import BoolProperty, EnumProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from .convert import source_year
from .files import output_name
from .reader import parse
from .sources import FALLBACKS, LABELS, IMAGES, MODELS, TEXTURES, Source, inspect_file, preview_name, visible_roles

ROLE_ITEMS = [("AUTO", "Detect all", "Use all recognized entries in the selected file")] + [
    (key, name, f"Use the file for {name} only") for key, name in LABELS.items()]
YEAR_ITEMS = [("AUTO", "Auto", "Use RX3 layout or FC coordinates for loose models"),
              ("14", "FIFA 14", ""), ("15", "FIFA 15", ""), ("16", "FIFA 16", ""),
              ("FC", "FC 26", "Already in target coordinates")]


class RX3Source(bpy.types.PropertyGroup):
    role: StringProperty()
    path: StringProperty()
    member: StringProperty()
    issue: StringProperty()
    tooltip: StringProperty()


def _entries(job):
    return {f.role: Source(f.path, f.member, f.issue) for f in job.files if f.path or f.issue}


def plan(job):
    if not job.name.isdigit():
        raise ValueError("Enter a numeric player ID")
    if not job.files:
        raise ValueError("Scan the folder again to build Source files")
    for item in job.files:
        if item.issue:
            raise ValueError(item.issue)
    return {f.role: f.path for f in job.files if f.path}


def refresh(job, sources, focus=""):
    if "expression" not in sources:
        sources.pop("ambient", None)
    skipped = job.status == "Skipped"
    job.files.clear()
    job.file_index = 0
    for role in visible_roles(sources):
        item = sources.get(role, Source())
        row = job.files.add()
        row.role, row.path, row.member, row.issue = role, item.path, item.member, item.issue
        row.name = preview_name(job.name, role, item.path)
        origin = item.issue or item.path or FALLBACKS.get(role, "Choose file")
        member = f" ({item.member})" if item.member else ""
        row.tooltip = f"{origin}{member}\n→ {output_name(job.name or 'ID', role)}"
        if role == focus:
            job.file_index = len(job.files) - 1
    for key in ("head", "hair", "hairlod"):
        setattr(job, key, sources.get(key, Source()).path)
    job.year = "FC"
    try:
        plan(job)
        if job.head.lower().endswith(".rx3"):
            job.year = source_year(*parse(Path(job.head).read_bytes()))
    except (OSError, ValueError) as exc:
        job.status, job.detail, job.enabled = "Skipped", str(exc), False
    else:
        if skipped or not job.status:
            job.enabled = True
        job.status, job.detail = "Ready", ""


def active_job(s):
    if not s.running and 0 <= s.index < len(s.jobs):
        return s.jobs[s.index]
    return None


def summary(s):
    ready = sum(j.status != "Skipped" for j in s.jobs)
    s.summary = f"{ready} ready  /  {len(s.jobs) - ready} need attention" if s.jobs else "No supported files found"


class RX3_UL_sources(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        layout.enabled = item.role not in TEXTURES or context.scene.rx3_settings.export_dds
        symbol = "ERROR" if item.issue else ("MODIFIER" if not item.path else
                 ("IMAGE_DATA" if item.role in TEXTURES else "MESH_DATA"))
        layout.label(text=item.name if not item.issue else LABELS[item.role] + " (choose file)", icon=symbol)


class RX3_OT_source_player(bpy.types.Operator):
    bl_idname = "rx3.source_player"
    bl_label = "Player ID"
    bl_description = "Create a player or edit the output ID for the current player"
    bl_options = {"INTERNAL"}
    create: BoolProperty(default=False, options={"HIDDEN"})
    player: StringProperty(name="Player ID", options={"SKIP_SAVE"})

    def invoke(self, context, event):
        job = active_job(context.scene.rx3_settings)
        self.player = "" if self.create or job is None else job.name
        return context.window_manager.invoke_props_dialog(self)

    def execute(self, context):
        s = context.scene.rx3_settings
        if s.running or not self.player.isdigit():
            self.report({"ERROR"}, "Enter a numeric player ID")
            return {"CANCELLED"}
        if self.create:
            s.jobs.add()
            s.index = len(s.jobs) - 1
        job = active_job(s)
        if job is None:
            return {"CANCELLED"}
        job.name = self.player
        refresh(job, _entries(job))
        summary(s)
        return {"FINISHED"}


class RX3_OT_source_file(bpy.types.Operator, ImportHelper):
    bl_idname = "rx3.source_file"
    bl_label = "Assign source file"
    bl_description = "Choose a file for this output, or detect all entries in a container"
    bl_options = {"INTERNAL"}
    filter_glob: StringProperty(default=";".join("*" + x for x in sorted(IMAGES | MODELS | {".rx3"})),
                                options={"HIDDEN"})
    role: EnumProperty(items=ROLE_ITEMS, name="Use for", options={"SKIP_SAVE"})

    def execute(self, context):
        s = context.scene.rx3_settings
        job = active_job(s)
        if job is None:
            return {"CANCELLED"}
        try:
            path = Path(bpy.path.abspath(self.filepath))
            if not path.is_file():
                raise ValueError("Choose a source file")
            items = inspect_file(path, None if self.role == "AUTO" else self.role)
            if not items:
                raise ValueError("Choose an output role for this file")
            current = _entries(job)
            current.update(items)
            if "ambient" in items and "expression" not in current:
                raise ValueError("Add the expression normal before its ambient map")
            refresh(job, current, next(iter(items)))
            summary(s)
        except (ValueError, OSError) as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        return {"FINISHED"}


class RX3_OT_source_remove(bpy.types.Operator):
    bl_idname = "rx3.source_remove"
    bl_label = "Remove source"
    bl_description = "Unassign only this source. Required outputs return to their fallback. Files on disk stay intact"
    bl_options = {"INTERNAL"}

    def execute(self, context):
        s = context.scene.rx3_settings
        job = active_job(s)
        if job is None or not 0 <= job.file_index < len(job.files):
            return {"CANCELLED"}
        role = job.files[job.file_index].role
        current = _entries(job)
        current.pop(role, None)
        refresh(job, current, role)
        summary(s)
        return {"FINISHED"}


def draw_sources(box, s):
    job = active_job(s)
    if job is None and not s.running:
        box.label(text="Scan a folder or add a player")
        box.operator("rx3.source_player", text="Add player", icon="ADD").create = True
        return
    if job is None:
        return
    row = box.row(align=True)
    row.operator("rx3.source_player", text="ID " + (job.name or "required"), icon="GREASEPENCIL").create = False
    row.operator("rx3.source_player", text="", icon="ADD").create = True
    row.prop(job, "game", text="")
    if job.base:
        box.label(text=Path(job.base).name, icon="FILE_FOLDER")
    box.template_list("RX3_UL_sources", "", job, "files", job, "file_index",
                      item_dyntip_propname="tooltip", rows=7, sort_lock=True)
    if 0 <= job.file_index < len(job.files):
        item = job.files[job.file_index]
        box.label(text=output_name(job.name or "ID", item.role), icon="FORWARD")
        if item.issue:
            box.label(text=item.issue, icon="ERROR")
        elif item.path:
            box.label(text=Path(item.path).name, icon="FILE")
            directory = box.row()
            directory.enabled = False
            directory.prop(item, "path", text="")
            if item.member:
                box.label(text=item.member, icon="IMAGE_DATA")
        else:
            box.label(text=FALLBACKS[item.role], icon="MODIFIER")
        row = box.row(align=True)
        row.operator("rx3.source_file", text="Replace", icon="FILE_FOLDER").role = item.role
        remove = row.row(align=True)
        remove.enabled = bool(item.path or item.issue)
        remove.operator("rx3.source_remove", text="Remove", icon="REMOVE")
    row = box.row(align=True)
    row.prop(job, "add_role", text="")
    row.operator("rx3.source_file", text="Add", icon="ADD").role = job.add_role


CLASSES = (RX3Source, RX3_UL_sources, RX3_OT_source_player, RX3_OT_source_file, RX3_OT_source_remove)
