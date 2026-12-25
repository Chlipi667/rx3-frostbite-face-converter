"""Loose textures. Preserve channel values, including RGB under transparent hair."""
from dataclasses import dataclass
from pathlib import Path
from struct import unpack_from

import numpy as np

from .texture_rx3 import Raster

IMAGES = {".dds", ".png", ".tga", ".hdr", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".exr"}


@dataclass
class ImageMap:
    loose = True
    name: str
    rgba: np.ndarray
    ready_coeff: bytes = b""
    fmt = -1
    levels = ()

    def pixels(self):
        return self.rgba


class DDSMap(Raster):
    loose = True


def _dds_source(path):
    # Read common unsigned blocks directly, independent of Blender's color settings.
    with path.open("rb") as stream:
        header = stream.read(148)
        if len(header) < 128 or header[:4] != b"DDS ":
            raise ValueError(f"Invalid DDS header in {path.name}")
        h, w = unpack_from("<II", header, 12)
        count = max(1, unpack_from("<I", header, 28)[0])
        if not (0 < w <= 4096 and 0 < h <= 4096 and count <= max(w, h).bit_length()):
            raise ValueError(f"Unsupported DDS dimensions or mip count in {path.name}")
        code = header[84:88]
        if code == b"DX10":
            if len(header) != 148:
                raise ValueError("Incomplete DDS DX10 header")
            dxgi, dimension, flags, slices, _ = unpack_from("<5I", header, 128)
            if dimension != 3 or flags & 4 or slices != 1:
                raise ValueError("Expected one 2D DDS texture")
            fmt = {71: 0, 72: 0, 74: 1, 75: 1, 77: 2, 78: 2, 80: 4, 83: 7}.get(dxgi)
        else:
            stream.seek(128)
            fmt = {b"DXT1": 0, b"DXT3": 1, b"DXT5": 2, b"ATI1": 4,
                   b"BC4U": 4, b"ATI2": 7, b"BC5U": 7}.get(code)
        if fmt is None:
            return None
        levels = []
        for n in range(count):
            size = ((max(1, w >> n)+3)//4 * ((max(1, h >> n)+3)//4)
                    * (8 if fmt in (0, 4) else 16))
            data = stream.read(size)
            if len(data) != size:
                raise ValueError(f"Incomplete DDS mip {n} in {path.name}")
            levels.append(data)
        return DDSMap(path.stem.lower(), fmt, w, h, levels)


def read_image(path):
    path = Path(path)
    if path.suffix.lower() not in IMAGES:
        raise ValueError(f"Unsupported texture file {path.name}")
    if path.suffix.lower() == ".dds":
        raster = _dds_source(path)
        if raster:
            return raster
    import bpy
    image = bpy.data.images.load(str(path.resolve()), check_existing=False)
    try:
        image.alpha_mode = "CHANNEL_PACKED"
        image.colorspace_settings.name = "Non-Color"
        w, h = image.size
        if not 0 < max(w, h) <= 4096 or not min(w, h):
            raise ValueError(f"Unreadable or oversized image {path.name} ({w} x {h})")
        buf = np.empty(w*h*4, dtype=np.float32)
        image.pixels.foreach_get(buf)
        if not np.isfinite(buf).all():
            raise ValueError(f"Invalid pixels in {path.name}")
        # Blender returns bottom-up rows. DDS/RX3 store the top row first.
        pixels = np.rint(np.clip(buf, 0, 1)*255).astype(np.uint8).reshape(h, w, 4)
        ready = b""
        if path.suffix.lower() == ".dds":
            with path.open("rb") as stream:
                header = stream.read(148)
                if header[84:88] == b"DX10" and unpack_from("<I", header, 128)[0] == 98:
                    levels = unpack_from("<I", header, 28)[0]
                    expected = sum(((max(1, w >> n)+3)//4)*((max(1, h >> n)+3)//4)*16
                                   for n in range(levels))
                    data = stream.read(expected)
                    if len(data) != expected:
                        raise ValueError(f"Incomplete BC7 data in {path.name}")
                    if levels == max(w, h).bit_length():
                        ready = header + data
                    else:
                        # Already in FC channel order, with missing mips.
                        ready = header
        return ImageMap(path.stem.lower(), pixels[::-1].copy(), ready)
    finally:
        bpy.data.images.remove(image)
