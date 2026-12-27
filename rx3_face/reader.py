"""PC RX3 geometry, based on the layout in FIFA 3D Importer/Exporter 0.70a."""
from dataclasses import dataclass
from math import isfinite
import re
from struct import Struct, unpack_from

DESCRIPTION, VERTICES, INDICES = 3263271920, 5798561, 5798132
NAMES = 1285267122
RASTER = 2047566042
HAIR_BUFFER = re.compile(rb"geo_(haircap|hair)(?:_lash)?shape\.vertexbuffer\.\d+", re.I)
FORMATS = {"3f32": "3f", "4f16": "4e", "2f32": "2f", "2f16": "2e"}


@dataclass
class Part:
    positions: list
    faces: list
    channels: dict
    bone_index_format: str = ""


def _channels(description, vertices):
    length = unpack_from("<I", description, 4)[0]
    count, stride = unpack_from("<II", vertices, 4)
    if length > len(description)-16 or not count or not stride or count*stride > len(vertices)-16:
        raise ValueError("Invalid RX3 vertex buffer or description size")
    layout = bytes(description[16:16+length]).split(b"\0")[0].decode("ascii")
    channels = {}
    bone_format = ""
    for entry in layout.split():
        fields = entry.split(":")
        if fields[0] == "i0":
            bone_format = fields[-1]
        # Offsets are absolute within the vertex, so unrelated fields can be skipped.
        if fields[0] != "p0" and not fields[0].startswith("t"):
            continue
        if len(fields) != 5 or fields[4] not in FORMATS:
            raise ValueError(f"Unsupported RX3 field: {entry}")
        key, offset, stream, _, fmt = fields
        offset = int(offset, 16)
        codec = Struct("<" + FORMATS[fmt])
        if (key in channels or int(stream, 16) or offset < 0 or offset+codec.size > stride
                or key == "p0" and fmt not in ("3f32", "4f16")
                or key.startswith("t") and fmt not in ("2f16", "2f32")):
            raise ValueError(f"Invalid or unsupported RX3 layout: {entry}")
        values = [codec.unpack_from(vertices, 16+offset+i*stride) for i in range(count)]
        if not all(isfinite(x) for row in values for x in row):
            raise ValueError(f"Non-finite RX3 data in {key}")
        channels[key] = values
    if "p0" not in channels:
        raise ValueError("Missing RX3 positions")
    return channels, bone_format


def _faces(section, count, strip):
    size, width = unpack_from("<IB", section, 4)
    if width not in (2, 4) or size*width > len(section)-16 or (not strip and size % 3):
        raise ValueError("Invalid RX3 index buffer")
    triangle = Struct("<3H" if width == 2 else "<3I")
    faces = []
    for i in range(0, size-2, 1 if strip else 3):
        face = triangle.unpack_from(section, 16+i*width)
        if max(face) >= count:
            raise ValueError("RX3 index outside vertex buffer")
        if len(set(face)) == 3:
            faces.append(face[::-1] if strip and i % 2 else face)
    if not faces:
        raise ValueError("No triangles in RX3 mesh")
    return faces


def _repair_hair_faces(part):
    """Drop repeated triangles, keeping intentional back faces on separate vertices."""
    seen = set()
    back = {}
    faces = []
    for face in part.faces:
        # Cyclic permutations have the same winding.
        a, b, c = min(face, face[1:] + face[:1], face[2:] + face[:2])
        if (a, b, c) in seen:
            continue
        if (a, c, b) in seen:
            for i in face:
                if i not in back:
                    back[i] = len(part.positions)
                    part.positions.append(part.positions[i])
                    for values in part.channels.values():
                        values.append(values[i])
            face = tuple(back[i] for i in face)
        seen.add((a, b, c))
        faces.append(face)
    part.faces = faces


def source_year(head, eyes):
    if "t1" in eyes.channels:
        return "16"
    if head.bone_index_format == "4u8":
        return "14"
    if head.bone_index_format == "4u16":
        return "15"
    raise ValueError("Cannot detect FIFA edition. Select Source game manually.")


def parse(data, strip=False, *, hair=False):
    if data[:8] == b"chunkzip":
        raise ValueError("Compressed chunkzip RX3 is not supported yet")
    if len(data) < 16 or data[:4] != b"RX3l":
        raise ValueError("Expected uncompressed PC RX3 (RX3l)")
    total, count = unpack_from("<II", data, 8)
    start = 16 + 16*count
    if not start <= total <= len(data):
        raise ValueError("Invalid RX3 section table")
    sections = {DESCRIPTION: [], VERTICES: [], INDICES: []}
    roles = []
    for pos in range(16, start, 16):
        kind, offset, length = unpack_from("<III", data, pos)
        if hair and kind == NAMES and start <= offset and offset + length <= total:
            roles.extend(HAIR_BUFFER.findall(data[offset+16:offset+length].lower()))
        if kind in sections:
            if offset < start or length < 16 or offset+length > total:
                raise ValueError("Invalid RX3 geometry section")
            sections[kind].append(memoryview(data)[offset:offset+length])
    if not sections[VERTICES] or len({len(v) for v in sections.values()}) != 1:
        raise ValueError("Missing or mismatched RX3 mesh sections")
    parts = []
    for desc, verts, indices in zip(sections[DESCRIPTION], sections[VERTICES], sections[INDICES]):
        channels, bone_format = _channels(desc, verts)
        positions = [(x/100, -z/100, y/100) for x, y, z, *_ in channels.pop("p0")]
        parts.append(Part(positions, _faces(indices, len(positions), strip), channels, bone_format))
    if hair:
        # Retain the legacy order for unnamed buffers and the one-part cap case.
        if len(parts) == 2 and roles == [b"haircap", b"hair"]:
            parts.reverse()
        for part in parts:
            _repair_hair_faces(part)
    return parts
