"""Per-player input assignments shared by scan, sidebar and conversion."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import re

from .files import _texture_container, output_name
from .images import IMAGES
from .reader import parse
from .texture_rx3 import read_textures
from .textures import TEXTURES, identify_maps

MODELS = {".obj", ".fbx", ".glb", ".gltf"}
LABELS = {
    "head": "Head and eyes", "haircap": "Haircap", "hair": "Hair", "hairlod": "Hair LOD",
    "color": "Face color", "specmask": "Specmask", "normal": "Face normal",
    "expression": "Expression normal", "ambient": "Expression ambient",
    "haircolor": "Hair color", "coeff": "Hair coeff",
}
FALLBACKS = {
    "head": "FC 26 reference", "haircap": "generated scalp", "color": "neutral color",
    "haircolor": "neutral hair", "specmask": "from face color", "coeff": "from hair color",
    "ambient": "from expression",
}
FOLDERS = {"heads", "head", "faces", "face", "hair", "haircap", "hairlod", "textures",
           "data", "sceneassets", "models", "meshes", "mesh", "maps", "dds", "images", "hairtextures", "facemaps"}


@dataclass(frozen=True)
class Source:
    path: str = ""
    member: str = ""
    issue: str = ""


def preview_name(player, role, path):
    folder = Path(path).parent.name + " folder" if path else FALLBACKS.get(role, "choose file")
    name = Path(output_name(player or "ID", role)).stem
    return f"{name} ({folder})" + (" · LOD" if role == "hairlod" else "")


def visible_roles(sources):
    for role in LABELS:
        if role == "ambient" and "expression" not in sources:
            continue
        if role in FALLBACKS or role in sources:
            yield role


def _stem(path):
    return re.sub("[^a-z0-9]+", "_", path.stem.lower()).strip("_")


def player_id(path):
    # Avoid reading a resolution such as 2K or a variant suffix as a player.
    match = re.search(r"(?:^|_)([1-9][0-9]*|0[0-9]+)(?:_|$)", _stem(path))
    return match[1] if match else ""


def guess_role(path):
    """Infer loose roles from tokenized names and the nearest game folder."""
    name = _stem(path)
    tokens = set(name.split("_"))
    folder = path.parent.name.lower()
    hair = "hair" in name or (folder in {"hair", "hairtextures"} and "face" not in name)
    if path.suffix.lower() in IMAGES:
        if tokens & {"eyes", "eye", "lashes", "eyelash", "preview", "portrait", "thumbnail"}:
            return None
        if "ambient" in name or "ao" in tokens:
            return "ambient"
        if re.search("expression|wrinkle|wkl", name) or "expr" in tokens:
            return "expression"
        if "coeff" in name:
            return "coeff"
        if "spec" in name or tokens & {"sk", "specular"}:
            return "specmask"
        if "normal" in name or "bump" in name or tokens & {"nm", "bm", "nrm", "norm"}:
            return "normal" if not hair else None
        if hair:
            return "haircolor"
        if tokens & {"face", "skin", "head", "color", "colour", "cm", "diff", "diffuse", "albedo"} or name in {"facecolor", "facecolour", "headcolor", "facecm"}:
            return "color"
        return None
    if "haircap" in name or "hair_cap" in name or folder == "haircap":
        return "haircap"
    if "hairlod" in name or "hair_lod" in name or folder == "hairlod":
        return "hairlod"
    if name.startswith(("head", "face", "basehead")) or folder in ("head", "heads"):
        return "head"
    if hair:
        return "hair"
    return None


def inspect_file(path, role=None):
    """Read an RX3 once to identify its logical inputs, or label a loose file."""
    path = Path(path)
    suffix = path.suffix.lower()
    guessed = guess_role(path)
    if suffix in IMAGES or suffix in MODELS:
        expected = TEXTURES if suffix in IMAGES else set(LABELS) - set(TEXTURES)
        if role and role not in expected:
            raise ValueError(f"Choose a compatible file for {LABELS[role]}")
        return {role or guessed: Source(str(path))} if role or guessed else {}
    if suffix != ".rx3":
        raise ValueError(f"Unsupported extension {suffix}")
    if _texture_container(path):
        hair = role in ("haircolor", "coeff") if role else guessed in ("hair", "haircap")
        kind = "hair" if hair else "face"
        maps = identify_maps(read_textures(path), kind)
        items = {key: Source(str(path), value.name) for key, value in maps.items()}
    else:
        selected = guessed or role
        if selected == "head":
            parts = parse(path.read_bytes())
            if len(parts) != 2:
                raise ValueError("Expected a head and eyes")
            items = {"head": Source(str(path))}
        elif selected in ("hair", "haircap", "hairlod"):
            parts = parse(path.read_bytes(), hair=True)
            if selected == "hairlod":
                if len(parts) != 1:
                    raise ValueError("Expected one hair LOD mesh")
                items = {"hairlod": Source(str(path))}
            elif len(parts) in (1, 2):
                items = {"haircap": Source(str(path))}
                if len(parts) == 2:
                    items["hair"] = Source(str(path))
            else:
                raise ValueError("Expected haircap with optional hair")
        else:
            raise ValueError("Expected an RX3 texture container")
    if role and role not in items:
        raise ValueError(f"{path.name} has no {LABELS[role]}")
    return {role: items[role]} if role else items


def _base(path, root):
    base = path.parent
    while base != root and base.name.lower() in FOLDERS:
        base = base.parent
    return base


def scan_sources(root):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("Choose a valid source directory")
    groups = defaultdict(lambda: defaultdict(list))
    for path in sorted(root.rglob("*")):
        ext = path.suffix.lower()
        if ext not in IMAGES | MODELS | {".rx3"} or not path.is_file():
            continue
        # A converted head keeps the input's exact name. Avoid scanning it twice.
        if ext == ".fbx" and "converted" in (p.lower() for p in path.parent.relative_to(root).parts):
            continue
        name = _stem(path)
        if (name.startswith(("eyes", "basehead", "reference"))
                or ext == ".fbx" and re.search(r"_eyes_fc26(_\d+)?$", name)):
            continue
        guessed = guess_role(path)
        if not guessed and not (ext == ".rx3" and path.parent.name.lower() in {"face", "faces"}):
            continue
        base = _base(path, root)
        player = player_id(path)
        if not player:
            if base.name.isdigit() and base.name not in {"14", "15", "16", "26"}:
                player = base.name
            elif base.name.startswith("var_") and base.parent.name.isdigit():
                player = base.parent.name
        groups[base][player].append(path)
    for base, buckets in groups.items():
        common = buckets.pop("", [])
        if not buckets:
            buckets[""] = common
        elif len(buckets) == 1:
            next(iter(buckets.values())).extend(common)
        for player, paths in buckets.items():
            ranked = defaultdict(list)
            for path in paths:
                try:
                    items = inspect_file(path)
                except (ValueError, OSError) as exc:
                    role = guess_role(path) or "color"
                    if path.suffix.lower() == ".rx3" and ("texture" in path.stem.lower()
                            or path.parent.name.lower() == "faces"):
                        role = "haircolor" if role == "hair" else "color"
                    items = {role: Source(str(path), issue=str(exc))}
                for role, item in items.items():
                    # A loose replacement can override just one RX3 member.
                    masked_copy = role == "coeff" and re.search(r"_masked(_\d+)?$", _stem(path))
                    rank = (bool(player_id(path)), not masked_copy, path.suffix.lower() != ".rx3",
                            path.parent.name.lower() in FOLDERS, "bump" not in _stem(path))
                    ranked[role].append((rank, item))
            result = {}
            for role, candidates in ranked.items():
                highest = max(rank for rank, _ in candidates)
                best = [v for rank, v in candidates if rank == highest]
                result[role] = best[0] if len(best) == 1 else Source(issue=f"Choose one of {len(best)} {LABELS[role]} files")
            if len(buckets) > 1:
                for path in common:
                    role = guess_role(path)
                    if role and role not in result:
                        result[role] = Source(issue=f"Unnumbered {path.name} shared by several IDs")
            if result:
                yield player, base, result
