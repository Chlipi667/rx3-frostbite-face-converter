"""Identify modded player maps and convert their data to FC 26 DDS textures."""
import re

import numpy as np

from .dds import make_dds
from .texture_rx3 import read_textures


def _local_sum(channel, radius):
    """Sum a square neighborhood using a padded integral image."""
    data = np.pad(channel, radius, mode="edge")
    integral = np.pad(data.cumsum(0, dtype=np.float64).cumsum(1), ((1, 0), (1, 0)))
    size = 2 * radius + 1
    strips = integral[size:] - integral[:-size]
    return strips[:, size:] - strips[:, :-size]


def generate_specmask(color):
    """Estimate skin coverage on the shared FIFA face UV layout, in color byte space."""
    rgb = color[:, :, :3]
    height, width = rgb.shape[:2]
    # Match the legacy 512 mask resolution without upscaling small custom faces.
    sy, sx = max(1, height // 512), max(1, width // 512)
    rgb = rgb.reshape(height//sy, sy, width//sx, sx, 3).mean(axis=(1, 3), dtype=np.float32)
    y, x = np.ogrid[:len(rgb), :rgb.shape[1]]
    y = (y + .5) / len(rgb)
    x = np.abs((x + .5) / rgb.shape[1] - .5)
    # Estimate the baseline independently for each skin tone. The cheeks,
    # central forehead and lower neck avoid the eyes, eyebrows and facial hair.
    skin = (((y > .36) & (y < .43) & (x > .11) & (x < .18)) |
            ((y > .18) & (y < .24) & (x < .08)) |
            ((y > .75) & (y < .82) & (x < .25)))
    samples = rgb[skin] if skin.any() else rgb.reshape(-1, 3)
    red, green, _ = np.median(samples, axis=0)
    # Relative red retains fine dark hair and brow detail. Desaturated highlights
    # on hair can be brighter than skin, so also compare the local red/green bias.
    r, g = rgb[:, :, 0], rgb[:, :, 1]
    strength = r / max(red, 1)
    if red - green > 8:
        chroma = (r - g) / (red - green)
        strength = np.minimum(strength, .49 + .50 * chroma)
        # Light hair may be brighter than the sampled skin. Compare normalized
        # color over several strands to avoid turning each highlight into skin.
        radius = max(1, min(rgb.shape[:2]) // 96)
        saturation = _local_sum(r - g, radius) / np.maximum(_local_sum(r, radius), 1)
        relative = saturation * red / (red - green)
        strength = np.minimum(strength, .08 + 1.10 * relative)
    mask = np.clip((strength - .39) / .48, 0, 1)
    mask = mask * mask * (3 - 2 * mask)
    # Keep baked shadows on the eyelids and lips from reading as facial hair.
    lids = ((x - .118) / .083)**2 + ((y - .326) / .029)**2
    lips = (x / .088)**2 + ((y - .514) / .03)**2
    relief = np.clip((1 - np.minimum(lids, lips)) * 2, 0, 1)
    mask += (1 - mask) * relief * np.clip((strength - .16) * 5, 0, 1)
    # The bottom strip contains separate mouth/teeth islands, dark even on bare skin.
    mouth = np.clip((y - .83) / .03, 0, 1)
    return np.rint(255 * mask + 240 * (1 - mask) * mouth).astype(np.uint8)


def _sample(pixels):
    h, w = pixels.shape[:2]
    return pixels[::max(1, h//128), ::max(1, w//128), :3].astype(np.float32).transpose(2, 0, 1)


def _face_role(name, pixels, single):
    r, g, b = _sample(pixels)
    # A FIFA 14 bump/normal can occupy the same slot as head_sk in later games.
    if re.search(r"bump|normal|(?:^|_)(?:bm|nm|nrm)(?:_|$)", name):
        return "normal"
    if b.mean() > 185:
        # Tangent-space normals decode to unit vectors. Packed skin masks can
        # also have a bright blue plane, but their RGB vectors vary in length.
        norm2 = (r/127.5 - 1)**2 + (g/127.5 - 1)**2 + (b/127.5 - 1)**2
        if np.mean(abs(norm2 - 1) < .12) > .75:
            return "normal"
    if (r.mean() > 248 or r.mean() < 7) and b.mean() < 7 and abs(g.mean()-128) < 30:
        return "normal"  # DXT5 normal with X in alpha and Y in green
    if single and re.search(r"color|diffuse|(?:^|_)cm(?:_|$)", name):
        return "color"
    # FIFA 16 packs additional information in blue. R and G still agree.
    if np.mean(abs(r - g)) < 7:
        return "specmask"
    if re.search(r"spec|(?:^|_)sk(?:_|$)", name) and not (r.mean() > g.mean() > b.mean()):
        return "specmask"
    return "color"


def _face_maps(rasters):
    selected = {}
    for raster in rasters:
        pixels = raster.pixels()
        role = _face_role(raster.name, pixels, len(rasters) == 1)
        if role in selected:
            raise ValueError(f"Ambiguous face {role} maps")
        selected[role] = (raster, pixels)
    outputs = {}
    if "normal" in selected:
        normal, pixels = selected["normal"]
        outputs["normal"] = make_dds("normal", pixels, normal)
    if "color" in selected:
        source, color = selected["color"]
        outputs["color"] = make_dds("color", color, source)
    elif "normal" not in selected:
        raise ValueError("Missing face color map")
    if "specmask" in selected:
        # BC4 stores one scalar. Use R for both the grayscale and packed layouts.
        mask = selected["specmask"][1][:, :, 0]
        origin = "RX3 specmask"
    elif "color" in selected:
        mask = generate_specmask(color)
        origin = "Generated specmask"
    else:
        return outputs, "RX3 normal only"
    outputs["specmask"] = make_dds("specmask", mask)
    if "normal" in outputs:
        origin += " / RX3 normal"
    return outputs, origin


def _coeff_score(raster, pixels):
    # A constant green channel (0 in older files, 255 in newer ones) is a
    # stronger indicator than names, which some editors swap or omit.
    r, g, b = _sample(pixels)
    score = 0
    if np.mean((g == 0) | (g == 255)) > .9 and np.mean(abs(r-g) + abs(b-g)) > 20:
        score += 8
    if "coeff" in raster.name:
        score += 2
    if "color" in raster.name or "_cm" in raster.name:
        score -= 2
    if raster.fmt == 0:
        score += 1
    return score


def _hair_maps(rasters):
    if len(rasters) != 2:
        raise ValueError("Expected hair color and coefficient maps")
    entries = [(raster, raster.pixels()) for raster in rasters]
    scores = [_coeff_score(*entry) for entry in entries]
    if scores[0] == scores[1]:
        raise ValueError("Ambiguous hair texture roles")
    coeff = int(scores[1] > scores[0])
    source, hair = entries[1-coeff]
    coeff_source, coefficients = entries[coeff]
    return {"haircolor": make_dds("haircolor", hair, source),
            "coeff": make_dds("coeff", coefficients, coeff_source)}


def convert_textures(face_path=None, hair_path=None):
    outputs = {}
    notes = []
    if face_path:
        face, origin = _face_maps(read_textures(face_path))
        outputs.update(face)
        notes.append(origin)
    if hair_path:
        outputs.update(_hair_maps(read_textures(hair_path)))
    if outputs:
        notes.insert(0, f"{len(outputs)} DDS")
    return outputs, " / ".join(notes)
