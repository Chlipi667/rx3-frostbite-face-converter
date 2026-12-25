"""File discovery and exclusive allocation of matching FBX and DDS paths."""
from collections import defaultdict
from contextlib import contextmanager, suppress
from itertools import count
from pathlib import Path
import re
from struct import unpack_from
from .reader import RASTER

RX3 = re.compile(r"(head|hair|hairlod)_(\d+)(?:_\d+)*\.rx3", re.I)


def _texture_container(path):
    # Avoid loading the full image just to distinguish a renamed hair texture
    # container from a geometry file with a similar name.
    with path.open("rb") as stream:
        header = stream.read(1024)
    if header.startswith(b"chunkzip"):
        return True
    if len(header) < 16 or not header.startswith(b"RX3l"):
        return False
    count = min(unpack_from("<I", header, 12)[0], len(header)//16 - 1)
    return any(unpack_from("<I", header, 16 + 16*i)[0] == RASTER for i in range(count))


def find_texture(model, player, kind):
    """Stay within this player's edition/variant, preferring the game layout."""
    model = Path(model)
    parent = model.parent
    root = parent.parent if parent.name.lower() in {"heads", "head", "hair"} else parent
    dedicated = {"face", "faces"} if kind == "face" else {"hair"}
    folders = [p for p in root.iterdir() if p.name.lower() in dedicated and p.is_dir()]
    ranked = defaultdict(list)
    for folder in dict.fromkeys([*folders, parent, root]):
        for path in folder.iterdir():
            if path.suffix.lower() != ".rx3" or path == model or not path.is_file():
                continue
            stem = path.stem.lower()
            tokens = re.split("[^a-z0-9]+", stem)
            if tokens[0] in ("eyes", "hairlod") or (tokens[0] in ("face", "hair") and tokens[0] != kind):
                continue
            ids = [t for t in tokens if t.isdigit()]
            if ids and ids[0] != player:
                continue
            if folder not in folders and kind not in tokens:
                continue
            if _texture_container(path):
                rank = (bool(ids), folder in folders, kind in tokens, "textures" in tokens)
                ranked[rank].append(path)
    if not ranked:
        return None
    rank = max(ranked)
    best = ranked[rank]
    if not rank[0] and any(RX3.fullmatch(other.name) and other != model and
                           other.stem.lower().split("_")[0] == model.stem.lower().split("_")[0]
                           for other in parent.iterdir()):
        raise ValueError(f"Unnumbered {kind} texture shared by multiple models. Use Single player.")
    if len(best) > 1:
        raise ValueError(f"Ambiguous {kind} textures. Choose the RX3 in Single player.")
    return best[0]


def discover(root):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("Choose a valid source directory")
    by_id = defaultdict(lambda: defaultdict(list))
    for path in sorted(root.rglob("*")):
        match = RX3.fullmatch(path.name)
        if match and path.is_file() and not (match[1].lower() == "hair" and _texture_container(path)):
            by_id[match[2]][match[1].lower()].append(path)
    for player, parts in by_id.items():
        for head in parts["head"]:
            files = [head]
            issues = []
            for part in ("hair", "hairlod"):
                candidates = parts[part]
                # Keep each edition together when scanning several game folders.
                for folder in head.parents:
                    local = [p for p in candidates if folder in p.parents]
                    if local or folder == root or any(
                            other != head and folder in other.parents for other in parts["head"]):
                        break
                if len(local) == 1 and not (len(parts["head"]) > 1 and
                        any(other != head and folder in other.parents for other in parts["head"])):
                    files.append(local[0])
                else:
                    issues.append(("Ambiguous " if local else "Missing ") + part)
            yield player, files, ", ".join(issues)


def output_name(player, role):
    """Keep the sidebar preview and the reserved path in sync."""
    if role in ("head", "hair", "hairlod", "haircap"):
        part = "hair" if role == "hairlod" else role
        return f"{part}_{player}_0_0_mesh.fbx"
    if role in ("expression", "ambient"):
        suffix = "normal" if role == "expression" else "ambient"
        return f"face_expression_{player}_0_0_{suffix}.dds"
    part = {"color": "face", "specmask": "face", "normal": "face",
            "haircolor": "hair", "coeff": "hair"}[role]
    return f"{part}_{player}_0_0_{'color' if role == 'haircolor' else role}.dds"


@contextmanager
def export_paths(folder, player, textures=(), meshes=("head", "hair", "haircap")):
    """Reserve a whole variant before any writer opens its first file."""
    if not player.isdigit():
        raise ValueError("Expected a numeric player ID")
    names = {role: output_name(player, role) for role in (*meshes, *textures)}
    folder = Path(folder) / player
    folder.mkdir(exist_ok=True, parents=True)
    for index in count():
        variant = folder / f"var_{index}"
        try:
            variant.mkdir()
        except FileExistsError:
            continue
        break
    paths = {role: variant / name for role, name in names.items()}
    try:
        yield paths
    except BaseException:
        for path in paths.values():
            path.unlink(missing_ok=True)
        # Leave unrelated files alone if another program added any.
        with suppress(OSError):
            variant.rmdir()
        raise
