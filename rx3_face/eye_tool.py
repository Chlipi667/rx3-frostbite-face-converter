"""Replace the eye pair in a Frostbite head without rebuilding its head meshes."""
from contextlib import contextmanager
from pathlib import Path
import re

import bpy

from .convert import converted_eyes, export_group, export_names, prepare_uvs, weight_eyes
from .eyes import _sides, fit_bundled_low
from .importer import fc_name, populate
from .models import _kind, _part, import_objects, temporary_data
from .reader import parse, source_year
from .sources import player_id
from .tool_files import reserve_output


_EYE_NAME = re.compile(r"(?:^|[^a-z])eyes?(?:lod|[^a-z]|$)", re.I)
_HEAD_NAME = re.compile(r"(?:^|[^a-z])(?:base)?head(?:lod|[^a-z]|$)", re.I)
_LOD = re.compile(r"lod[ ._-]*(\d+)(?!\d)", re.I)
_EYE_SIZES = {(132, 200), (198, 320), (42, 32)}


def _id(obj):
    match = re.search(r"(?:head|eyes?)[_-](\d+)(?:\D|$)", obj.name, re.I)
    return match[1] if match else ""


def _matches(obj, pattern):
    return (pattern.search(obj.name) or pattern.search(obj.data.name)
            or any(pattern.search(slot.name) for slot in obj.material_slots))


def _level(obj):
    # The LOD 001 in a Frostbite FBX can have as many triangles as LOD 000.
    for name in (obj.name, obj.data.name):
        match = _LOD.search(name)
        if match:
            return int(match[1])
    # A generic Blender duplicate such as Mesh.001 is not an explicit eye LOD.
    match = re.search(r"\.(00[01])$", obj.name)
    if match and _EYE_NAME.search(obj.name):
        return int(match[1])
    return None


def _same_player(obj, other):
    a, b = _id(obj), _id(other)
    rig, other_rig = obj.find_armature(), other.find_armature()
    return (not a or not b or a == b) and (not rig or not other_rig or rig == other_rig)


@contextmanager
def _input_names(path):
    """Keep Blender from renumbering incoming LODs if this head is open already."""
    saved = []
    try:
        if path and path.suffix.lower() == ".fbx":
            for pool in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures):
                for block in list(pool):
                    if block.library or not (_EYE_NAME.search(block.name)
                                             or _HEAD_NAME.search(block.name)
                                             or block.name in {"Reference", "Armature"}):
                        continue
                    saved.append((block, block.name))
                    block.name = "RX3_existing"
        yield
    finally:
        for block, name in saved:
            block.name = name


def detect_eyes(objects, selected=(), *, file=False):
    """Prefer selected eyes. Never combine LODs from different players or rigs."""
    selected = set(selected)
    named, generic = [], []
    for obj in objects:
        if obj.type != "MESH" or obj.name.startswith("RX3 original "):
            continue
        if _matches(obj, _EYE_NAME):
            named.append(obj)
        elif not _kind(obj) and obj.data.uv_layers:
            mesh = obj.data
            # Only triangulate an arbitrary scene mesh when its size is plausible.
            if file or obj in selected or len(mesh.vertices) in (132, 198, 42):
                count = len(mesh.loop_triangles)
                if ((len(mesh.vertices), count) in _EYE_SIZES
                        or (file or obj in selected) and count in (200, 320, 32)):
                    generic.append(obj)
    if selected.intersection(generic) and not selected.intersection(named):
        candidates = generic
    else:
        candidates = named or generic
    levels = {obj: _level(obj) for obj in candidates}
    high = [o for o in candidates if levels[o] == 0 or
            (levels[o] is None and len(o.data.loop_triangles) >= 100)]
    selected_high = [o for o in high if o in selected]
    if selected_high:
        high = selected_high
    elif selected:
        ids = {_id(o) for o in selected if _id(o)}
        rigs = {o.find_armature() for o in selected if o.type == "MESH" and o.find_armature()}
        if ids:
            high = [o for o in high if _id(o) in ids]
        if rigs:
            high = [o for o in high if o.find_armature() in rigs]
    if not high:
        raise ValueError("No eye mesh found. The head needs a pair of eyes at LOD 000")
    if len(high) != 1:
        raise ValueError("Multiple eye pairs found. Select one LOD 000 in the scene")
    eye = high[0]
    lower = [o for o in candidates if _same_player(o, eye) and
             (levels[o] == 1 or (levels[o] is None and len(o.data.loop_triangles) < 100))]
    if len(lower) > 1:
        explicit = [o for o in lower if levels[o] == 1]
        lower = explicit or lower
    if len(lower) > 1:
        lower = [o for o in lower if o in selected]
        if len(lower) != 1:
            raise ValueError("Select the matching eye LOD 001 as well")
    return eye, lower[0] if lower else None


def _rx3(path, year):
    parts = parse(path.read_bytes())
    if len(parts) == 2:
        head, eyes = parts
        if year == "AUTO":
            year = source_year(head, eyes)
    elif len(parts) == 1 and len(parts[0].faces) in (200, 320):
        eyes = parts[0]
        if year == "AUTO":
            if "t1" not in eyes.channels:
                raise ValueError("Select the FIFA edition for this eyes-only RX3")
            year = "16"
    else:
        raise ValueError("Choose a head RX3 containing eyes or an eyes-only mesh")
    return eyes, year


def _build_pair(parts, rig):
    pair = []
    for part in parts:
        obj = bpy.data.objects.new("RX3 eyes", bpy.data.meshes.new("RX3 eyes"))
        bpy.context.collection.objects.link(obj)
        populate(obj, part)
        weight_eyes(obj)
        prepare_uvs(obj.data)
        obj.modifiers.new("Armature", "ARMATURE").object = rig
        pair.append(obj)
    return pair


def _check_names(old, player):
    for level in (0, 1):
        name = fc_name(player, "eyes", level)
        existing = bpy.data.objects.get(name)
        if existing and existing not in old:
            raise ValueError(f"{name} already belongs to another object. Choose a different ID")


def _scene_replace(context, old, names):
    # Keep a reversible copy. The user can also undo the complete operation.
    for obj in old:
        obj.name = "RX3 original " + obj.name
        if obj.data.users == 1:
            obj.data.name = "RX3 original " + obj.data.name
        obj.hide_set(True)
        obj.hide_render = True
    for obj, name in names.items():
        obj.name = obj.data.name = name
    bpy.ops.object.select_all(action="DESELECT")
    for obj in names:
        obj.select_set(True)
    context.view_layer.objects.active = next(iter(names))


def _head_parts(objects, high, low):
    """Use the source rig, even if the eyes themselves were never bound."""
    heads = [o for o in objects if o.type == "MESH" and o not in (high, low)
             and not _matches(o, _EYE_NAME) and _matches(o, _HEAD_NAME)]
    ids = {_id(o) for o in [*heads, high] if _id(o)}
    rigs = {obj.find_armature() for obj in [*heads, high, low] if obj and obj.find_armature()}
    if len(ids) > 1 or len(rigs) > 1:
        raise ValueError("The FBX contains different players or skeletons. Choose one head per file")
    if not rigs:
        rigs = {o for o in objects if o.type == "ARMATURE" and "Head" in o.data.bones}
        if len(rigs) > 1:
            raise ValueError("More than one head skeleton in this FBX")
    heads.sort(key=lambda o: (_level(o) if _level(o) is not None else 999,
                              -len(o.data.loop_triangles)))
    return heads, next(iter(rigs), None), next(iter(ids), "")


def _eye_name(heads, player, level):
    # Keep the original variation and mesh stem when the FBX uses EA names.
    if heads:
        match = re.search(r"(head_(\d+)_.*?_mesh_lod)[._-]?\d+$", heads[0].name, re.I)
        if match and match[2] == player:
            return f"eyes_mat:{match[1]}.{level:03d}"
    return fc_name(player, "eyes", level)


def convert_eyes(context, reference, path=None, year="AUTO", player="", *, require_head=False):
    """Replace eyes in a complete head, extract a loose pair or update the scene."""
    scene = path is None
    fbx = bool(path and path.suffix.lower() == ".fbx")
    if require_head and not fbx:
        raise ValueError("Select a FIFA 17 to FC 25 head FBX")
    if player and not player.isdigit():
        raise ValueError("Enter a numeric player ID or leave it blank")
    override = bool(player)
    with _input_names(path), temporary_data(context) as keep:
        rig, low, heads = None, None, []
        reference_low = False
        if not scene and path.suffix.lower() == ".rx3":
            source, year = _rx3(path, year)
        else:
            objects = context.visible_objects if scene else import_objects(path)
            high_obj, low_obj = detect_eyes(objects, context.selected_objects if scene else (),
                                            file=not scene)
            source = _part(high_obj)
            if (len(source.faces) == 320 and low_obj and len(low_obj.data.uv_layers) >= 2
                    and len(low_obj.data.loop_triangles) == 32):
                low = _part(low_obj)
            if year == "AUTO":
                year = high_obj.get("rx3_eye_year", "FC")
            # Original FIFA 17–20 FBXs only contain LOD 000. The lower level
            # has its own UV islands and placement in the FC 26 skeleton.
            reference_low = year == "FC" and low_obj is None and (fbx or scene)
            if not scene:
                heads, rig, detected = _head_parts(objects, high_obj, low_obj)
                if require_head and not heads:
                    raise ValueError("Missing head meshes. Choose the complete head FBX")
                player = player or detected
            else:
                player = player or _id(high_obj)
                rig = high_obj.find_armature()
            if rig and "Head" not in rig.data.bones:
                raise ValueError("The source armature has no Head bone")

        _sides(source)
        player = player or (player_id(path) if path else "") or "0"
        if scene:
            old = [o for o in (high_obj, low_obj) if o]
            _check_names(old, player)
        imported = import_objects(reference)
        rigs = [o for o in imported if o.type == "ARMATURE" and "Head" in o.data.bones]
        if len(rigs) != 1:
            raise ValueError("Choose an FC 26 reference with one armature and a Head bone")
        high, low, fallback = converted_eyes(source, low, imported, rigs[0], year,
                                             reference_low=reference_low)
        bundled = Path(__file__).with_name("basehead_0_mesh.fbx")
        if reference_low and (fallback or bundled.samefile(reference)):
            low = fit_bundled_low(low)
        rig = rig or rigs[0]
        pair = _build_pair((high, low), rig)
        names = {obj: _eye_name(heads, player, i) for i, obj in enumerate(pair)}
        if not scene:
            complete = fbx and bool(heads)
            if override or not complete:
                names.update({obj: fc_name(player, "head", i) for i, obj in enumerate(heads)})
            output = (path.parent / "converted" / path.name if complete else
                      path.with_name(path.stem + "_eyes_fc26.fbx"))
            with export_names(names), reserve_output(output, variants=complete) as target:
                export_group(target, rig, [*heads, *pair])
            return target, fallback
        keep.update((rig, rig.data, *pair, *(obj.data for obj in pair)))
    _scene_replace(context, old, names)
    return None, fallback
