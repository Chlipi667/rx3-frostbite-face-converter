"""PC RX3 texture containers, including EA's chunkzip wrapper."""
from dataclasses import dataclass
from pathlib import Path
from struct import unpack_from
import zlib

from .dds import decode
from .reader import NAMES, RASTER

MAX_BYTES = 128 * 1024 * 1024


@dataclass
class Raster:
    name: str
    fmt: int
    width: int
    height: int
    levels: list

    def pixels(self):
        return decode(self.fmt, self.width, self.height, self.levels[0])


def _inflate(data):
    if len(data) < 32:
        raise ValueError("Incomplete chunkzip header")
    version, total, block_size, count = unpack_from(">4I", data, 8)
    if (version != 2 or not 0 < total <= MAX_BYTES or not 0 < block_size <= MAX_BYTES
            or not 0 < count <= 4096):
        raise ValueError("Unsupported chunkzip header")
    result = bytearray()
    pos = 32
    for _ in range(count):
        pos = (pos + 3) & ~3
        while data[pos:pos+4] == bytes(4):
            pos += 4
        if pos + 8 > len(data):
            raise ValueError("Missing chunkzip block")
        length, method = unpack_from(">II", data, pos)
        pos += 8
        if method != 1 or not length or pos + length > len(data):
            raise ValueError("Invalid chunkzip block")
        decoder = zlib.decompressobj(-15)
        limit = min(block_size, total - len(result))
        try:
            part = decoder.decompress(data[pos:pos+length], limit+1)
        except zlib.error as exc:
            raise ValueError("Corrupt chunkzip data") from exc
        if not decoder.eof or not 0 < len(part) <= limit:
            raise ValueError("Invalid chunkzip decompressed size")
        result.extend(part)
        pos += length
    if len(result) != total:
        raise ValueError("Incomplete chunkzip data")
    return result


def _names(section):
    pos = 16
    for _ in range(unpack_from("<I", section, 4)[0]):
        if pos + 8 > len(section):
            return
        kind, length = unpack_from("<II", section, pos)
        pos += 8
        if pos + length > len(section):
            return
        if kind == RASTER:
            raw = bytes(section[pos:pos+length]).split(b"\0", 1)[0]
            yield raw.decode("ascii", "replace").lower().removesuffix(".raster")
        pos += length


def _raster(section, name):
    size, dim, fmt, _, w, h, slices, count = unpack_from("<IBB5H", section)
    if (dim != 1 or slices != 1 or size > len(section) or not 0 < w <= 4096
            or not 0 < h <= 4096 or w & (w-1) or h & (h-1)
            or not 1 <= count <= max(w, h).bit_length()):
        raise ValueError(f"Unsupported RX3 raster dimensions for {name} ({w} x {h})")
    if fmt not in (0, 1, 2, 7):
        raise ValueError(f"Unsupported RX3 texture encoding {fmt} for {name}")
    levels = []
    pos = 16
    for mip in range(count):
        if pos + 16 > size:
            raise ValueError("Missing RX3 mip header")
        length = unpack_from("<I", section, pos+8)[0]
        pos += 16
        columns = (max(1, w >> mip)+3)//4
        rows = (max(1, h >> mip)+3)//4
        if pos + length > size or length != columns * rows * (8 if fmt == 0 else 16):
            raise ValueError(f"Invalid RX3 mip size for {name} at level {mip}")
        levels.append(section[pos:pos+length])
        pos += length
    return Raster(name, fmt, w, h, levels)


def parse_textures(data):
    if data[:8] == b"chunkzip":
        data = _inflate(data)
    if len(data) < 16 or data[:4] != b"RX3l":
        raise ValueError("Expected PC RX3 textures")
    total, count = unpack_from("<II", data, 8)
    start = 16 + 16*count
    if not start <= total <= len(data) or count > 4096:
        raise ValueError("Invalid texture section table")
    names, sections = [], []
    for pos in range(16, start, 16):
        kind, offset, length = unpack_from("<III", data, pos)
        if kind not in (NAMES, RASTER):
            continue
        # Some editors omit the table size from 'total'. Bound each section
        # against the real file size, including the final name table.
        if offset < start or length < 16 or offset + length > len(data):
            raise ValueError("Invalid RX3 texture section")
        section = memoryview(data)[offset:offset+length]
        if kind == NAMES:
            names.extend(_names(section))
        else:
            sections.append(section)
    if not sections:
        raise ValueError("RX3 contains no texture data")
    if len(names) != len(sections):
        names = [""] * len(sections)
    return [_raster(section, name) for section, name in zip(sections, names)]


def read_textures(path):
    with Path(path).open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("Texture RX3 exceeds 128 MiB")
    return parse_textures(data)
