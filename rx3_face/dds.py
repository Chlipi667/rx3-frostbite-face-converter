"""BC1 through BC4 texture blocks and DX10 DDS output. Uses Blender's NumPy."""
from struct import pack

import numpy as np


# DXGI_FORMAT values. The sRGB flag describes the stored color bytes.
BC1_UNORM, BC1_SRGB, BC2_UNORM, BC3_UNORM, BC4_UNORM = 71, 72, 74, 77, 80
NORMAL_FORMATS = {0: BC1_UNORM, 1: BC2_UNORM, 2: BC3_UNORM}
FORMATS = {"color": BC1_SRGB, "specmask": BC4_UNORM,
           "coeff": BC1_UNORM, "haircolor": BC3_UNORM}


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


def decode(fmt, width, height, payload):
    """Expand one DXT1 (0), DXT3 (1) or DXT5 (2) RX3 mip without color management."""
    columns, rows = (width + 3) // 4, (height + 3) // 4
    stride = 8 if fmt == 0 else 16
    if fmt not in (0, 1, 2) or len(payload) != columns * rows * stride:
        raise ValueError("Invalid RX3 DXT level")
    block = np.frombuffer(payload, dtype=np.uint8).reshape(-1, stride)
    color = block[:, -8:]
    endpoints = color[:, :4].view("<u2").astype(np.int32)
    indices = ((color[:, 4:, None] >> np.arange(0, 8, 2, dtype=np.uint8)) & 3).reshape(-1, 16)
    number = np.arange(len(block))[:, None]
    rgba = _palette(endpoints, fmt == 0)[number, indices].astype(np.uint8)
    if fmt == 1:
        rgba[:, :, 3] = ((block[:, :8, None] >> np.array([0, 4])) & 15).reshape(-1, 16) * 17
    elif fmt == 2:
        a, b = block[:, :2].astype(np.int32).T
        alpha = np.empty((len(block), 8), dtype=np.int32)
        alpha[:, :2] = block[:, :2]
        for j in range(1, 7):
            short = ((5 - j) * a + j * b) // 5 if j < 5 else (0 if j == 5 else 255)
            alpha[:, j+1] = np.where(a > b, ((7-j) * a + j * b) // 7, short)
        bits = block[:, :8].view("<u8") >> np.uint64(16)
        ix = (bits >> (3 * np.arange(16, dtype=np.uint64))) & 7
        rgba[:, :, 3] = alpha[number, ix]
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


def _remap_bc1(data, fmt, coeff):
    """Keep DXT color indices when converting to BC1, including 3-color blocks."""
    # DXT3/5 store an alpha block before each opaque four-color block.
    blocks = np.frombuffer(data, dtype="<u4").reshape(-1, 2 if fmt == 0 else 4)
    colors, indices = blocks[:, -2], blocks[:, -1]
    a, b = colors & 65535, colors >> 16
    three = (a <= b) & (fmt == 0)
    if coeff:
        # A transparent BC1 selector decodes to black, which needs a blue
        # output after inversion. Fall back to encoding the decoded pixels.
        if np.any(three & ((indices & (indices >> 1) & 0x55555555) != 0)):
            return None

        def swap(packed):
            # RGB565 -> (R, B expanded to 6 bits, inverted G reduced to 5).
            green, blue = (packed >> 5) & 63, packed & 31
            return (packed & 0xf800) | ((2*blue + (blue >> 4)) << 5) | (31 - (green >> 1))

        a, b = swap(a), swap(b)
    # In BC1 the endpoint order selects the palette. Swapping the endpoints
    # swaps 0/1 and, only in four-color mode, the interpolants 2/3.
    flip = (a < b) ^ three
    mask = np.where(three, ~(indices >> 1), np.uint32(0xffffffff)) & 0x55555555
    selectors = np.where(flip, indices ^ mask, indices)
    selectors[a == b] = 0
    colors = np.where(flip, b | (a << 16), a | (b << 16))
    return np.column_stack((colors, selectors)).astype("<u4").tobytes()


def _encode(pixels, fmt):
    h, w, channels = pixels.shape
    if h % 4 or w % 4:
        pixels = np.pad(pixels, ((0, -h % 4), (0, -w % 4), (0, 0)), mode="edge")
    tiles = pixels.reshape((h+3)//4, 4, (w+3)//4, 4, channels).transpose(0, 2, 1, 3, 4)
    blocks = tiles.reshape(-1, 16, channels)
    # Bound temporary palette and distance arrays on higher resolution mods.
    result = bytearray()
    for start in range(0, len(blocks), 8192):
        chunk = blocks[start:start+8192]
        if fmt == BC4_UNORM:
            data = _bc4(chunk[:, :, 0])
        else:
            data = _bc1(chunk[:, :, :3])
            if fmt == BC2_UNORM:
                # DXT3 stores explicit 4-bit alpha, low nibble first.
                alpha = (chunk[:, :, 3].astype(np.uint16) + 8) // 17
                packed = alpha[:, ::2] | (alpha[:, 1::2] << 4)
                data = np.column_stack((packed.astype(np.uint8), data))
            elif fmt == BC3_UNORM:
                data = np.column_stack((_bc4(chunk[:, :, 3]), data))
        result.extend(data.tobytes())
    return bytes(result)


def _half(pixels, srgb=False):
    h, w, c = pixels.shape
    # RX3 sides are powers of two. A side that reached one stays at one.
    a = pixels.reshape(max(1, h//2), min(2, h), max(1, w//2), min(2, w), c)
    if srgb:
        a = a.astype(np.float32) / 255
        linear = np.where(a <= .04045, a / 12.92, ((a+.055) / 1.055) ** 2.4)
        mean = linear.mean(axis=(1, 3))
        mean = np.where(mean <= .0031308, mean * 12.92, 1.055 * mean ** (1/2.4) - .055) * 255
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


def make_dds(role, pixels, source=None):
    """Keep compatible blocks verbatim. Complete missing mips down to 1x1."""
    height, width = pixels.shape[:2]
    levels = []
    if role == "normal":
        if source is None:
            raise ValueError("Normal export requires an existing RX3 raster")
        # Preserve the original linear format, including X in alpha for DXT5nm.
        fmt = NORMAL_FORMATS[source.fmt]
    else:
        fmt = FORMATS[role]
    if source and (role == "normal" or (role, source.fmt) in (("color", 0), ("haircolor", 2))):
        levels.extend(source.levels)
    elif source and role in ("color", "coeff"):
        for data in source.levels:
            remapped = _remap_bc1(data, source.fmt, role == "coeff")
            if remapped is None:
                break
            levels.append(remapped)
    if levels:
        if len(levels) == max(height, width).bit_length():
            return _dds(fmt, width, height, levels)
        last = len(levels) - 1
        pixels = decode(source.fmt if role in ("haircolor", "normal") else 0, max(1, width >> last),
                        max(1, height >> last), levels[-1])
        if role in ("color", "coeff"):
            pixels = pixels[:, :, :3]
    else:
        if role == "specmask":
            pixels = pixels[:, :, None]
        elif role == "coeff":
            pixels = pixels[:, :, [0, 2, 1]].copy()
            pixels[:, :, 2] = 255 - pixels[:, :, 2]
        elif role == "color":
            pixels = pixels[:, :, :3]
        levels.append(_encode(pixels, fmt))
    while pixels.shape[:2] != (1, 1):
        pixels = _half(pixels, fmt == BC1_SRGB)
        levels.append(_encode(pixels, fmt))
    return _dds(fmt, width, height, levels)
