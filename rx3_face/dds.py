"""BC1, BC3, BC4, BC5 and BC7 texture blocks and DX10 DDS output. Uses Blender's NumPy."""
from struct import pack

import numpy as np


# DXGI_FORMAT values. The sRGB flag describes the stored color bytes.
BC1_SRGB, BC3_SRGB, BC4_UNORM, BC5_UNORM, BC7_UNORM = 72, 78, 80, 83, 98
FORMATS = {"color": BC1_SRGB, "specmask": BC4_UNORM, "normal": BC5_UNORM,
           "coeff": BC7_UNORM, "haircolor": BC3_SRGB,
           "expression": BC5_UNORM, "ambient": BC4_UNORM}


def _palette(endpoints, bc1):
    r = endpoints >> 11
    g = (endpoints >> 5) & 63
    b = endpoints & 31
    colors = np.empty((len(endpoints), 4, 4), dtype=np.int32)
    colors[:, :2, 0] = (r << 3) | (r >> 2)
    colors[:, :2, 1] = (g << 2) | (g >> 4)
    colors[:, :2, 2] = (b << 3) | (b >> 2)
    colors[:, :2, 3] = 255
    colors[:, 2] = (2 * colors[:, 0] + colors[:, 1]) // 3
    colors[:, 3] = (colors[:, 0] + 2 * colors[:, 1]) // 3
    if bc1:
        transparent = endpoints[:, 0] <= endpoints[:, 1]
        colors[transparent, 2] = (colors[transparent, 0] + colors[transparent, 1]) // 2
        colors[transparent, 3] = 0
    return colors


def _unpack_bc4(block):
    a, b = block[:, :2].astype(np.int32).T
    alpha = np.empty((len(block), 8), dtype=np.int32)
    alpha[:, :2] = block[:, :2]
    for j in range(1, 7):
        short = ((5 - j) * a + j * b) // 5 if j < 5 else (0 if j == 5 else 255)
        alpha[:, j+1] = np.where(a > b, ((7-j) * a + j * b) // 7, short)
    bits = block[:, :8].view("<u8") >> np.uint64(16)
    ix = (bits >> (3 * np.arange(16, dtype=np.uint64))) & 7
    return alpha[np.arange(len(block))[:, None], ix].astype(np.uint8)


def decode(fmt, width, height, payload):
    """Expand DXT1/3/5 and unsigned BC4/5 blocks in stored channel order."""
    columns, rows = (width + 3) // 4, (height + 3) // 4
    stride = 8 if fmt in (0, 4) else 16
    if fmt not in (0, 1, 2, 4, 7) or len(payload) != columns * rows * stride:
        raise ValueError("Invalid RX3 DXT level")
    block = np.frombuffer(payload, dtype=np.uint8).reshape(-1, stride)
    if fmt in (4, 7):
        x = _unpack_bc4(block)
        y = x if fmt == 4 else _unpack_bc4(block[:, 8:])
        z = x if fmt == 4 else np.full_like(x, 255)
        rgba = np.stack((x, y, z, np.full_like(x, 255)), axis=2)
        tiles = rgba.reshape(rows, columns, 4, 4, 4).transpose(0, 2, 1, 3, 4)
        return tiles.reshape(rows*4, columns*4, 4)[:height, :width]
    color = block[:, -8:]
    endpoints = color[:, :4].view("<u2").astype(np.int32)
    indices = ((color[:, 4:, None] >> np.arange(0, 8, 2, dtype=np.uint8)) & 3).reshape(-1, 16)
    number = np.arange(len(block))[:, None]
    rgba = _palette(endpoints, fmt == 0)[number, indices].astype(np.uint8)
    if fmt == 1:
        rgba[:, :, 3] = ((block[:, :8, None] >> np.array([0, 4])) & 15).reshape(-1, 16) * 17
    elif fmt == 2:
        rgba[:, :, 3] = _unpack_bc4(block)
    tiles = rgba.reshape(rows, columns, 4, 4, 4).transpose(0, 2, 1, 3, 4)
    return tiles.reshape(rows*4, columns*4, 4)[:height, :width]


def _bc4(channel):
    """Encode the scalar values of N blocks using the eight-value UNORM palette."""
    values = channel.astype(np.int32)
    high = values.max(axis=1)
    low = values.min(axis=1)
    span = high - low
    steps = ((high[:, None] - values) * 7 + span[:, None] // 2) // np.maximum(span[:, None], 1)
    indices = np.array([0, 2, 3, 4, 5, 6, 7, 1], dtype=np.uint64)[steps]
    bits = (indices << (16 + 3 * np.arange(16, dtype=np.uint64))).sum(axis=1)
    return (bits | (high + 256 * low).astype(np.uint64)).astype("<u8").view("u1").reshape(-1, 8)


def _bc1(rgb):
    # Project onto the longest color axis, then select an actual pixel at each end.
    values = rgb.astype(np.int32)
    axis = np.ptp(values, axis=1).argmax(axis=1)
    row = np.arange(len(values))
    order = values[row, :, axis]
    ends = values[row[:, None], np.stack([order.argmax(axis=1), order.argmin(axis=1)], axis=1)]
    r, g, b = ((ends * [31, 63, 31] + 127) // 255).transpose(2, 0, 1)
    endpoints = np.sort((r << 11) | (g << 5) | b, axis=1)[:, ::-1].astype(np.int32)
    # Descending order is opaque. On a flat block argmin always selects index zero.
    palette = _palette(endpoints, False)[:, :, :3]
    error = values[:, :, None, :] - palette[:, None, :, :]
    idx = np.einsum("...i,...i->...", error, error).argmin(axis=2).astype(np.uint32)
    bits = (idx << (2 * np.arange(16, dtype=np.uint32))).sum(axis=1, dtype=np.uint32)
    return np.column_stack((endpoints.astype("<u2").view("u1"), bits.astype("<u4").view("u1").reshape(-1, 4)))


def _bc7_plane(values, precision, weights):
    """Fit one independent BC7 index stream and pack its endpoints and indices."""
    # The longest axis gives the original endpoints for a DXT color line.
    axis = np.ptp(values, axis=1).argmax(axis=1)
    row = np.arange(len(values))
    order = values[row, :, axis]
    ends = values[row[:, None], np.stack([order.argmin(axis=1), order.argmax(axis=1)], axis=1)]
    ends = (ends * ((1 << precision) - 1) + 127) // 255
    expanded = (ends << (8 - precision)) | (ends >> (2 * precision - 8))
    w = np.array(weights, dtype=np.int32)[None, :, None]
    palette = (expanded[:, :1] * (64 - w) + expanded[:, 1:] * w + 32) >> 6
    delta = values[:, :, None, :] - palette[:, None, :, :]
    distance = np.einsum("...i,...i->...", delta, delta)
    indices = distance.argmin(axis=2)
    loss = distance.min(axis=2).sum(axis=1)

    # The first texel omits its high bit. Reverse the palette as needed to
    # keep the anchor in the lower half, independently for RGB and alpha.
    flip = indices[:, 0] >= len(weights) // 2
    indices[flip] = len(weights) - 1 - indices[flip]
    ends[flip] = ends[flip, ::-1]
    ends = ends.transpose(0, 2, 1).reshape(len(values), -1).astype(np.uint64)
    shifts = np.arange(ends.shape[1], dtype=np.uint64) * precision
    endpoints = (ends << shifts).sum(axis=1)
    bits = len(weights).bit_length() - 1
    shifts = np.maximum(0, np.arange(16) * bits - 1).astype(np.uint64)
    selectors = (indices.astype(np.uint64) << shifts).sum(axis=1)
    return endpoints, selectors, loss


def _bc7(blocks):
    """BC7 modes 4 and 5 keep hair coefficient RGB independent of the mask."""
    values = blocks.astype(np.int32)
    weights = (0, 21, 43, 64)
    fine = (0, 9, 18, 27, 37, 46, 55, 64)
    # Mode 5 has 7-bit RGB and 8-bit alpha endpoints, both with 2-bit indices.
    rgb, ci, rgb_loss = _bc7_plane(values[:, :, :3], 7, weights)
    alpha, ai, alpha_loss = _bc7_plane(values[:, :, 3:], 8, weights)
    low = 32 | (rgb << 8) | (alpha << 50)
    high = (alpha >> 14) | (ci << 2) | (ai << 33)

    # Mode 4 trades endpoint precision for 3-bit alpha indices. Both modes
    # use zero rotation. Pick the smaller decoded error for each 4x4 tile.
    rgb4, ci4, rgb_loss4 = _bc7_plane(values[:, :, :3], 5, weights)
    alpha4, ai4, alpha_loss4 = _bc7_plane(values[:, :, 3:], 6, fine)
    loss5 = rgb_loss + alpha_loss
    loss4 = rgb_loss4 + alpha_loss4
    use4 = loss4 < loss5
    low = np.where(use4, 16 | (rgb4 << 8) | (alpha4 << 38) | (ci4 << 50), low)
    high = np.where(use4, (ci4 >> 14) | (ai4 << 17), high)
    # DXT1 three-color midpoints can fall between the four RGB levels.
    # Try mode 4's alternate index order where RGB quantization is visible.
    candidates = np.flatnonzero(np.minimum(rgb_loss4, rgb_loss) > 64)
    if candidates.size:
        tiles = values[candidates]
        rgb, ci, rgb_loss = _bc7_plane(tiles[:, :, :3], 5, fine)
        alpha, ai, alpha_loss = _bc7_plane(tiles[:, :, 3:], 6, weights)
        better = rgb_loss + alpha_loss < np.minimum(loss4, loss5)[candidates]
        low[candidates[better]] = (144 | (rgb << 8) | (alpha << 38) | (ai << 50))[better]
        high[candidates[better]] = ((ai >> 14) | (ci << 17))[better]
    return np.column_stack((low, high)).astype("<u8").view("u1")


def _opaque_bc1(data):
    """Reuse the opaque RGB blocks of DXT3/5 in BC1 without changing colors."""
    blocks = np.frombuffer(data, dtype="<u4").reshape(-1, 4)
    colors, indices = blocks[:, 2], blocks[:, 3]
    a, b = colors & 65535, colors >> 16
    # BC1 requires descending endpoints to use the four-color palette.
    flip = a < b
    selectors = np.where(flip, indices ^ 0x55555555, indices)
    selectors[a == b] = 0
    colors = np.where(flip, b | (a << 16), colors)
    return np.column_stack((colors, selectors)).astype("<u4").tobytes()


def _encode(pixels, fmt, *, x_blocks=None):
    h, w, channels = pixels.shape
    if h % 4 or w % 4:
        pixels = np.pad(pixels, ((0, -h % 4), (0, -w % 4), (0, 0)), mode="edge")
    tiles = pixels.reshape((h+3)//4, 4, (w+3)//4, 4, channels).transpose(0, 2, 1, 3, 4)
    blocks = tiles.reshape(-1, 16, channels)
    # Bound temporary palette and distance arrays on higher resolution mods.
    result = bytearray()
    for start in range(0, len(blocks), 8192):
        chunk = blocks[start:start+8192]
        if fmt == BC7_UNORM:
            data = _bc7(chunk)
        elif fmt == BC4_UNORM:
            data = _bc4(chunk[:, :, 0])
        elif fmt == BC5_UNORM:
            # Each 4x4 tile stores an unsigned BC4 X block followed by BC4 Y.
            x = _bc4(chunk[:, :, 0]) if x_blocks is None else x_blocks[start:start+len(chunk)]
            data = np.column_stack((x, _bc4(chunk[:, :, 1])))
        else:
            data = _bc1(chunk[:, :, :3])
            if fmt == BC3_SRGB:
                data = np.column_stack((_bc4(chunk[:, :, 3]), data))
        result.extend(data.tobytes())
    return bytes(result)


def _mip_cells(pixels):
    h, w, c = pixels.shape
    # External images can have odd sides. Keep the DDS floor-halving rule.
    for axis, n in enumerate((h, w)):
        if n > 1 and n % 2:
            p = np.linspace(0, n-1, n-1, dtype=np.float32)
            lo = p.astype(int)
            frac = (p-lo).reshape((-1, 1, 1) if axis == 0 else (1, -1, 1))
            pixels = np.take(pixels, lo, axis) * (1-frac) + np.take(pixels, np.ceil(p).astype(int), axis) * frac
    return pixels.reshape(max(1, h//2), min(2, h), max(1, w//2), min(2, w), c)


def _half(pixels, srgb=False):
    a = _mip_cells(pixels)
    if srgb:
        # Only RGB is sRGB. Alpha represents linear coverage.
        alpha = a[..., 3:].mean(axis=(1, 3), dtype=np.float32) if pixels.shape[2] == 4 else None
        a = a[..., :3].astype(np.float32) / 255
        linear = np.where(a <= .04045, a / 12.92, ((a+.055) / 1.055) ** 2.4)
        mean = linear.mean(axis=(1, 3))
        mean = np.where(mean <= .0031308, mean * 12.92, 1.055 * mean ** (1/2.4) - .055) * 255
        if alpha is not None:
            mean = np.dstack((mean, alpha))
    else:
        mean = a.mean(axis=(1, 3), dtype=np.float32)
    return np.rint(mean).astype(np.uint8)


def _dds(fmt, width, height, levels):
    flags = 0x81007 | (0x20000 if len(levels) > 1 else 0)
    caps = 0x1000 | (0x400008 if len(levels) > 1 else 0)
    header = pack("<4s7I44x", b"DDS ", 124, flags, height, width, len(levels[0]), 0, len(levels))
    pixel_format = pack("<II4s20x", 32, 4, b"DX10")
    dx10 = pack("<5I", fmt, 3, 0, 1, 0)  # Texture2D, one slice
    return header + pixel_format + pack("<I16x", caps) + dx10 + b"".join(levels)


def is_dxt5nm(source, pixels):
    """Detect alpha/green packing from the name or unused red and blue planes."""
    if source.fmt != 2:
        return False
    if "dxt5nm" in source.name.replace("_", "").replace("-", ""):
        return True
    sample = pixels[::max(1, source.height//128), ::max(1, source.width//128)]
    red, green, blue = sample[:, :, :3].mean(axis=(0, 1))
    return (red > 248 or red < 7) and (blue < 7 or blue > 248) and abs(green-128) < 30


def _half_normal(xy):
    # Reconstruct positive Z, average in vector space and restore unit length.
    h, w = xy.shape[:2]
    vectors = xy.astype(np.float32) / 127.5 - 1
    z = np.sqrt(np.maximum(0, 1 - np.sum(vectors**2, axis=2)))
    xyz = np.dstack((vectors, z))
    mean = _mip_cells(xyz).mean(axis=(1, 3))
    length = np.linalg.norm(mean, axis=2, keepdims=True)
    unit_xy = mean[:, :, :2] / np.maximum(length, 1e-6)
    return np.rint((unit_xy + 1) * 127.5).astype(np.uint8)


def _normal_dds(source, pixels):
    if source is None:
        raise ValueError("Normal export requires an existing RX3 raster")
    height, width = pixels.shape[:2]
    packed = is_dxt5nm(source, pixels)
    levels = []
    for level, data in enumerate(source.levels or [None]):
        if level:
            pixels = decode(source.fmt, max(1, width >> level), max(1, height >> level), data)
        xy = pixels[:, :, [3, 1]] if packed else pixels[:, :, :2]
        # DXT5 alpha already uses the exact BC4 representation needed for X.
        x_blocks = np.frombuffer(data, dtype=np.uint8).reshape(-1, 16)[:, :8] if packed else None
        levels.append(data if source.fmt == 7 else _encode(xy, BC5_UNORM, x_blocks=x_blocks))
    while xy.shape[:2] != (1, 1):
        xy = _half_normal(xy)
        levels.append(_encode(xy, BC5_UNORM))
    return _dds(BC5_UNORM, width, height, levels)


def _coeff_dds(source, pixels, mask, *, keep_rgb=False):
    """Convert each supplied RGB level and keep or replace its alpha chain."""
    height, width = pixels.shape[:2]
    levels = []
    for level in range(len(source.levels) if source and source.levels else 1):
        if level:
            pixels = decode(source.fmt, max(1, width >> level), max(1, height >> level),
                            source.levels[level])
            if mask is not None:
                mask = _half(mask[:, :, None])[:, :, 0]
        if keep_rgb:
            rgba = pixels.copy()
        else:
            rgba = pixels[:, :, [0, 2, 1, 3]]
            rgba[:, :, 2] = 255
        if mask is not None:
            rgba[:, :, 3] = mask
        levels.append(_encode(rgba, BC7_UNORM))
    while rgba.shape[:2] != (1, 1):
        rgba = _half(rgba)
        levels.append(_encode(rgba, BC7_UNORM))
    return _dds(BC7_UNORM, width, height, levels)


def make_dds(role, pixels, source=None, *, coeff_mask=None, keep_coeff_rgb=False):
    """Keep compatible blocks verbatim. Complete missing mips down to 1x1."""
    fmt = FORMATS[role]
    if fmt == BC5_UNORM:
        return _normal_dds(source, pixels)
    if fmt == BC7_UNORM:
        return _coeff_dds(source, pixels, coeff_mask, keep_rgb=keep_coeff_rgb)
    height, width = pixels.shape[:2]
    levels = []
    if fmt == BC4_UNORM and source is not None and source.fmt == 4:
        # A supplied FC 26 scalar DDS is already in the requested block format.
        levels.extend(source.levels)
        last = len(levels) - 1
        pixels = decode(4, max(1, width >> last), max(1, height >> last), levels[-1])[:, :, :1]
        while pixels.shape[:2] != (1, 1):
            pixels = _half(pixels)
            levels.append(_encode(pixels, fmt))
        return _dds(fmt, width, height, levels)
    if source and (role, source.fmt) in (("color", 0), ("haircolor", 2)):
        levels.extend(source.levels)
    elif source and role == "color" and source.fmt in (1, 2):
        levels.extend(_opaque_bc1(data) for data in source.levels)
    if levels:
        if len(levels) == max(height, width).bit_length():
            return _dds(fmt, width, height, levels)
        last = len(levels) - 1
        pixels = decode(2 if role == "haircolor" else 0, max(1, width >> last),
                        max(1, height >> last), levels[-1])
    elif role in ("specmask", "ambient"):
        pixels = pixels[:, :, None]
    if role == "color":
        pixels = pixels[:, :, :3]
    if not levels:
        levels.append(_encode(pixels, fmt))
    while pixels.shape[:2] != (1, 1):
        pixels = _half(pixels, fmt in (BC1_SRGB, BC3_SRGB))
        levels.append(_encode(pixels, fmt))
    return _dds(fmt, width, height, levels)
