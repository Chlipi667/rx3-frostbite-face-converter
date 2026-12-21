"""File discovery and exclusive allocation of three matching export paths."""
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
import re

RX3 = re.compile(r"(head|hair|hairlod)_(\d+)(?:_\d+)*\.rx3", re.I)


def discover(root):
    root = Path(root)
    if not root.is_dir():
        raise ValueError("Choose a valid source directory")
    by_id = defaultdict(lambda: defaultdict(list))
    for path in sorted(root.rglob("*")):
        match = RX3.fullmatch(path.name)
        if match and path.is_file():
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


@contextmanager
def export_paths(folder, player):
    if not player.isdigit():
        raise ValueError("Expected a numeric player ID")
    folder = Path(folder) / player
    folder.mkdir(exist_ok=True, parents=True)
    stamp = datetime.now()
    while True:
        suffix = stamp.strftime("%d%m%Y%H%M%S%f")[:16]
        paths = {part: folder / f"{part}_{player}_{suffix}.fbx"
                 for part in ("head", "hair", "haircap")}
        created = []
        try:
            for path in paths.values():
                with path.open("xb"):
                    created.append(path)
        except OSError as error:
            for path in created:
                path.unlink(missing_ok=True)
            if not isinstance(error, FileExistsError):
                raise
            stamp += timedelta(milliseconds=10)
        else:
            break
    try:
        yield paths
    except BaseException:
        for path in created:
            path.unlink(missing_ok=True)
        raise
