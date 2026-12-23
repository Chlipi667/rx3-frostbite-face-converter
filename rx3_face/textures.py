"""Identify modded player maps and convert their data to FC 26 DDS textures."""
import re

import numpy as np

from .dds import is_dxt5nm, make_dds
from .texture_rx3 import read_textures


def _local_sum(channel, radius):
    """Sum a square neighborhood using a padded integral image."""
    data = np.pad(channel, radius, mode="edge")
    integral = np.pad(data.cumsum(0, dtype=np.float64).cumsum(1), ((1, 0), (1, 0)))
    size = 2 * radius + 1
    strips = integral[size:] - integral[:-size]
    return strips[:, size:] - strips[:, :-size]


def _blur(channel, radius):
    return (_local_sum(channel, radius) / (2 * radius + 1)**2).astype(np.float32)


def _smoothstep(low, high, values):
    t = np.clip((values - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _resize_plane(plane, shape):
    """Bilinear sampling at texel centers, e.g. 512 head_sk onto 1024 head_cm."""
    for axis, size in enumerate(shape):
        if size == plane.shape[axis]:
            continue
        coords = (np.arange(size, dtype=np.float32) + .5) * (plane.shape[axis] / size) - .5
        left = np.floor(coords).astype(int)
        weight = (coords - left).astype(np.float32)
        if axis == 0:
            weight = weight[:, None]
        plane = (np.take(plane, left, axis=axis, mode="clip") * (1 - weight)
                 + np.take(plane, left + 1, axis=axis, mode="clip") * weight)
    return plane


def _skin_coverage(rgb, tone, x, y, source):
    """Estimate skin coverage on the shared FIFA face UV layout."""
    red, green, _ = tone
    r, g = rgb[:, :, 0], rgb[:, :, 1]
    strength = r / max(red, 1)
    if red - green > 8:
        # Highlights on hair can be brighter than skin. Compare the red/green
        # bias both per texel and across neighboring strands.
        chroma = (r - g) / (red - green)
        strength = np.minimum(strength, .57 + .48 * chroma)
        radius = max(1, min(r.shape) // 96)
        saturation = _blur(r - g, radius) / np.maximum(_blur(r, radius), 1)
        relative = saturation * red / (red - green)
        strength = np.minimum(strength, .08 + 1.10 * relative)
    mask = _smoothstep(.39, .83, strength)
    # Keep baked shadows on the eyelids and lips from reading as facial hair.
    lids = ((x - .118) / .083)**2 + ((y - .326) / .029)**2
    lips = (x / .088)**2 + ((y - .514) / .03)**2
    relief = np.clip((1 - np.minimum(lids, lips)) * 2, 0, 1)
    mask += (1 - mask) * relief * np.clip((strength - .16) * 5, 0, 1)
    # Suppress isolated bright strands surrounded by hair, including blond hair.
    density = _blur(mask, max(2, min(r.shape) // 45))
    if source is not None:
        # Retain the authored edges and beard. Only force dense hair to black.
        height, width = source.shape
        shape = (max(height, r.shape[0]), max(width, r.shape[1]))
        coverage = _resize_plane(source.astype(np.float32) / 255, shape)
        coverage[_resize_plane(density, shape) < .04] = 0
        return coverage
    mask *= _smoothstep(.38, .62, density)
    return .6 * _blur(mask, max(1, min(r.shape) // 380)) + .4 * mask


def _skin_detail(value, relative):
    """Extract dark pores and stubble from color using two high-pass radii."""
    size = min(value.shape)
    fine = _blur(value, 1)
    broad = _blur(value, max(2, size // 200))
    dark = .7 * fine + .3 * broad - value
    # Reduce gain near strong edges and on flat DXT blocks. Amplifying the
    # small jumps between those blocks would draw contour lines across skin.
    contrast = _blur(np.abs(dark), max(2, size // 145))
    flat = _blur(np.abs(fine - value) < .12, max(2, size // 128))
    flat = _smoothstep(.10, .30, flat) * (1 - _smoothstep(3, 6, dark))
    gain = 3 + (1 - flat) * (8 + 36 / (1 + (contrast / 1.9)**3))
    pores = np.clip((dark - .45) * gain, 0, 315)
    # Where smoothing erased the fine texture, fill in sparse, repeatable pores.
    dots = np.random.default_rng(26).random(value.shape, dtype=np.float32)**15
    pores += flat * 195 * dots
    pores = .71 * pores + .29 * _blur(pores, 1)
    # Keep skin light gray with limited shading, independent of complexion.
    base = 246 - np.clip((.97 - relative) * 95, 0, 55)
    return np.clip(base - pores + np.clip(-dark * 7, 0, 18), 0, 255)


def generate_specmask(color, source=None):
    """Use head_sk for coverage when available and head_cm for skin detail."""
    height, width = color.shape[:2]
    # Tiny rasters cannot resolve facial features. Keep an authored mask intact.
    if source is not None and min(height, width) < 32:
        return source
    # Limit working memory for 2K and 4K mods while preserving larger head_sk maps.
    sy, sx = max(1, height // 1024), max(1, width // 1024)
    h, w = height // sy, width // sx
    rgb = color[:, :, :3].reshape(h, sy, w, sx, 3).mean(axis=(1, 3), dtype=np.float32)
    y = (np.arange(h, dtype=np.float32)[:, None] + .5) / h
    x = np.abs((np.arange(w, dtype=np.float32)[None, :] + .5) / w - .5)
    # The cheeks, central forehead and lower neck avoid eyes and facial hair.
    skin = (((y > .36) & (y < .43) & (x > .11) & (x < .18)) |
            ((y > .18) & (y < .24) & (x < .08)) |
            ((y > .75) & (y < .82) & (x < .25)))
    samples = rgb[skin] if skin.any() else rgb.reshape(-1, 3)
    tone = np.median(samples, axis=0)
    value = .5 * rgb[:, :, 0] + .4 * rgb[:, :, 1] + .1 * rgb[:, :, 2]
    relative = value / max(.5 * tone[0] + .4 * tone[1] + .1 * tone[2], 1)
    coverage = _skin_coverage(rgb, tone, x, y, source)
    detail = _resize_plane(_skin_detail(value, relative), coverage.shape)
    # Do not let pores or compression noise lighten solid hair.
    mask = np.where(coverage < .04, 0, coverage * detail)
    # The bottom strip contains separate dark mouth and teeth UV islands.
    mouth = _smoothstep(.83, .87, y) * np.maximum(_smoothstep(.93, .96, y),
                                                 1 - _smoothstep(.70, .92, relative))
    mask += _resize_plane(mouth, mask.shape) * (255 - mask)
    return np.rint(mask).astype(np.uint8)


def _sample(pixels):
    h, w = pixels.shape[:2]
    return pixels[::max(1, h//128), ::max(1, w//128), :3].astype(np.float32).transpose(2, 0, 1)


def _face_role(raster, pixels, single):
    name = raster.name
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
    if is_dxt5nm(raster, pixels):
        return "normal"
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
        role = _face_role(raster, pixels, len(rasters) == 1)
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
        if "color" in selected:
            mask = generate_specmask(color, mask)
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


def generate_coeff_mask(hair, shape):
    """Extract strand detail from unmasked hair RGB at the coefficient resolution."""
    # Work in stored color bytes, including texels hidden by the hair alpha.
    value = (.299 * hair[:, :, 0].astype(np.float32) +
             .587 * hair[:, :, 1].astype(np.float32) +
             .114 * hair[:, :, 2].astype(np.float32))
    h, w = value.shape
    sy, sx = max(1, h // shape[0]), max(1, w // shape[1])
    # Power-of-two RX3 maps. Average when reducing, interpolate when enlarging.
    if sy > 1 or sx > 1:
        value = value.reshape(h // sy, sy, w // sx, sx).mean(axis=(1, 3))
    value = np.sqrt(_resize_plane(value, shape))
    # Lightly suppress DXT noise before boosting high frequencies.
    value = .8 * value + .2 * _blur(value, 1)
    # Two box passes approximate a Gaussian. The square root above brings
    # out dark strands while the soft limit suppresses seams between UV islands.
    radius = max(1, min(shape) // 128)
    detail = value - _blur(_blur(value, radius), radius)
    # FC 26 reference alpha is centered near 116 with a range of about ±36.
    return np.rint(116 + 36 * np.tanh(detail * (19.5 / 36))).astype(np.uint8)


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
    alpha = coefficients[:, :, 3]
    mask = None
    if alpha.min() == alpha.max() and alpha[0, 0] in (0, 255):
        mask = generate_coeff_mask(hair, alpha.shape)
    maps = {"haircolor": make_dds("haircolor", hair, source),
            "coeff": make_dds("coeff", coefficients, coeff_source, coeff_mask=mask)}
    return maps, "RX3 coeff mask" if mask is None else "High Pass coeff mask"


def convert_textures(face_path=None, hair_path=None):
    outputs = {}
    notes = []
    if face_path:
        face, origin = _face_maps(read_textures(face_path))
        outputs.update(face)
        notes.append(origin)
    if hair_path:
        hair, origin = _hair_maps(read_textures(hair_path))
        outputs.update(hair)
        notes.append(origin)
    if outputs:
        notes.insert(0, f"{len(outputs)} DDS")
    return outputs, " / ".join(notes)
