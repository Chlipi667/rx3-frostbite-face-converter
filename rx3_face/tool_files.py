"""Standalone texture operations and collision-safe output paths."""
from contextlib import contextmanager
from itertools import count
from pathlib import Path
import re

from .dds import make_dds
from .files import output_name
from .sources import player_id
from .textures import generate_coeff_mask, generate_specmask, load_maps


@contextmanager
def reserve_output(path, *, variants=False):
    """Keep the original filename in numbered subfolders for head FBXs."""
    for index in count():
        if variants:
            folder = path.parent / f"var_{index}" if index else path.parent
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / path.name
        else:
            target = path if not index else path.with_stem(f"{path.stem}_{index}")
        try:
            target.touch(exist_ok=False)
        except FileExistsError:
            continue
        break
    try:
        yield target
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def texture_target(path, role):
    if path.suffix.lower() == ".rx3" and (player := player_id(path)):
        return path.with_name(output_name(player, role))
    if role == "specmask":
        stem = re.sub(r"(?i)(^|[_. -])(color|colour|cm)$", r"\1specmask", path.stem)
        if stem == path.stem:
            stem += "_specmask"
    else:
        stem = path.stem + "_masked"
    return path.with_name(stem + ".dds")


def specmask_file(color_path):
    path = Path(color_path)
    color = load_maps({"color": path})["color"].pixels()
    payload = make_dds("specmask", generate_specmask(color))
    with reserve_output(texture_target(path, "specmask")) as target:
        target.write_bytes(payload)
    return target


def coeff_file(hair_path, coeff_path, *, legacy=False):
    hair_path, coeff_path = Path(hair_path), Path(coeff_path)
    if hair_path.samefile(coeff_path) and coeff_path.suffix.lower() != ".rx3":
        raise ValueError("Choose different hair color and coeff images")
    maps = load_maps({"haircolor": hair_path, "coeff": coeff_path})
    coeff = maps["coeff"]
    pixels = coeff.pixels()
    mask = generate_coeff_mask(maps["haircolor"].pixels(), pixels.shape[:2])
    # This tool explicitly regenerates the mask even for an already masked BC7.
    keep = coeff_path.suffix.lower() != ".rx3" and not legacy
    payload = make_dds("coeff", pixels, coeff, coeff_mask=mask, keep_coeff_rgb=keep)
    with reserve_output(texture_target(coeff_path, "coeff")) as target:
        target.write_bytes(payload)
    return target
