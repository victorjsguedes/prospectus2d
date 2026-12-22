"""GRD file formats. Coordinates are node centers, in increasing X/Y."""
import os
from pathlib import Path
import struct
import zlib
from tempfile import NamedTemporaryFile

import numpy as np

from .dados import Section

BLANK = 1.70141e38
GEOMETRY = struct.Struct("<ii8d")


def dimensions(nx, ny):
    if nx < 2 or ny < 2 or nx * ny > 4_000_000:
        raise ValueError("A section needs at least 2 × 2 nodes and supports up to four million nodes.")


def read7(stream):
    def read(size):
        data = stream.read(size)
        if len(data) != size:
            raise ValueError("Truncated grid.")
        return data

    size, version = struct.unpack("<ii", read(8))
    if size != 4 or version not in (1, 2):
        raise ValueError("Unsupported DSRB header.")
    while True:
        tag, length = struct.unpack("<4si", read(8))
        if length < 0:
            raise ValueError("Invalid grid block length.")
        if tag == b"GRID":
            break
        stream.seek(length, 1)
    if length != GEOMETRY.size:
        raise ValueError("Invalid grid geometry.")
    ny, nx, x0, y0, dx, dy, _, _, rotation, blank = GEOMETRY.unpack(read(length))
    dimensions(nx, ny)
    if rotation != 0:
        raise ValueError("This grid is rotated. Resample to axis-aligned coordinates before importing.")
    if not np.isfinite(blank):
        raise ValueError("Invalid grid NoData marker.")
    if dx <= 0 or dy <= 0:
        raise ValueError("Grid spacing must be positive.")
    tag, length = struct.unpack("<4si", read(8))
    if tag != b"DATA" or length != 8 * nx * ny:
        raise ValueError("Invalid grid data length.")
    z = np.frombuffer(read(length), dtype="<f8").reshape(ny, nx)
    mask = z >= blank if version == 1 else z == blank
    return x0 + dx * np.arange(nx), y0 + dy * np.arange(ny), z, mask


def read6(stream, signature):
    if signature == b"DSBB":
        header = stream.read(52)
        if len(header) != 52:
            raise ValueError("Truncated DSBB header.")
        nx, ny, xmin, xmax, ymin, ymax, _, _ = struct.unpack("<hh6d", header)
        dimensions(nx, ny)
        z = np.fromfile(stream, dtype="<f4", count=nx * ny)
        if stream.read(1):
            raise ValueError("Unexpected trailing grid data.")
    else:
        stream.readline()
        nx, ny = map(int, stream.readline().split())
        dimensions(nx, ny)
        xmin, xmax = map(float, stream.readline().split())
        ymin, ymax = map(float, stream.readline().split())
        _, _ = map(float, stream.readline().split())  # Declared Z bounds omit NoData.
        tokens = (float(token) for line in stream for token in line.split())
        z = np.fromiter(tokens, dtype=float, count=nx * ny)
        if next(tokens, None) is not None:
            raise ValueError("Unexpected trailing grid data.")
    if z.size != nx * ny:
        raise ValueError("Grid dimensions do not match its values.")
    z = z.reshape(ny, nx)
    return np.linspace(xmin, xmax, nx), np.linspace(ymin, ymax, ny), z, z >= np.asarray(BLANK, dtype=z.dtype)


GEOSOFT_HEADER = struct.Struct("<5i7d")


def read_geosoft(stream):
    stream.seek(0)
    header = stream.read(512)
    if len(header) < 512:
        raise ValueError("Expected a supported .grd file.")
    size, sign, ne, nv, order, de, dv, x0, y0, rotation, base, factor = GEOSOFT_HEADER.unpack_from(header)
    compressed = size > 1024
    width = size - 1024 if compressed else size
    types = {0: ("u", (1, 2, 4)), 1: ("i", (1, 2, 4)), 2: ("f", (4, 8))}
    if sign not in types or width not in types[sign][1]:
        raise ValueError("Unrecognized GRD encoding. Choose a supported binary or ASCII grid.")
    dimensions(ne, nv)
    if order not in (-1, 1) or rotation != 0:
        raise ValueError("Resample the grid to unrotated X/Y axes before importing.")
    if not np.isfinite([base, factor]).all() or factor == 0:
        raise ValueError("Invalid grid Z scaling.")
    dtype = np.dtype(f"<{types[sign][0]}{width}")
    length = ne * nv * width
    if compressed:
        raw = read_geosoft_blocks(stream, nv, length)
    else:
        raw = stream.read(length)
    if len(raw) != length:
        raise ValueError("Truncated grid data.")
    stored = np.frombuffer(raw, dtype=dtype).reshape(nv, ne)
    if order == -1:
        stored = stored.T
        de, dv = dv, de
    if sign == 2:
        mask = stored <= dtype.type(-1e32)
    else:
        dummy = np.iinfo(dtype).max
        mask = stored == (dummy if sign == 0 else -dummy)
    ny, nx = stored.shape
    return x0 + de * np.arange(nx), y0 + dv * np.arange(ny), stored.astype(float) / factor + base, mask


def read_geosoft_blocks(stream, vectors, length):
    def read_exact(n):
        data = stream.read(n)
        if len(data) != n:
            raise ValueError("Truncated grid compression block.")
        return data

    signature, codec, count, per_block = struct.unpack("<I3i", read_exact(16))
    if (signature != 0xF8E7D8C7 or codec != 2 or per_block <= 0
            or count != (vectors + per_block - 1) // per_block):
        raise ValueError("Unsupported grid compression header.")
    offsets = struct.unpack(f"<{count}q", read_exact(8 * count))
    sizes = struct.unpack(f"<{count}i", read_exact(4 * count))
    raw = bytearray()
    previous_end = stream.tell()
    for i, (offset, size) in enumerate(zip(offsets, sizes)):
        expected = min(per_block, vectors - i * per_block) * (length // vectors)
        if offset < previous_end or not 16 < size <= expected * 2 + 1024:
            raise ValueError("Invalid compressed grid block bounds.")
        stream.seek(offset + 16)
        decoder = zlib.decompressobj()
        try:
            block = decoder.decompress(read_exact(size - 16), expected + 1)
        except zlib.error as exc:
            raise ValueError("Invalid compressed grid data.") from exc
        if len(block) != expected or not decoder.eof:
            raise ValueError("Incorrect decompressed grid block length.")
        raw.extend(block)
        previous_end = offset + size
    return raw


def read_grid(path):
    path = Path(path)
    with path.open("rb") as stream:
        signature = stream.read(4)
        if signature == b"DSRB":
            x, y, z, mask = read7(stream)
        elif signature in (b"DSAA", b"DSBB"):
            x, y, z, mask = read6(stream, signature)
        else:
            x, y, z, mask = read_geosoft(stream)
    if any(not np.isfinite(axis).all() or np.any(np.diff(axis) <= 0) for axis in (x, y)):
        raise ValueError("Invalid grid coordinates.")
    grid = np.ma.array(z, mask=mask | ~np.isfinite(z))
    if not grid.count():
        raise ValueError("The grid contains only NoData nodes.")
    return Section(path.stem, "Property", np.empty((0, 2)), x, y, grid, None, False)


def write_grid(path, section, *, geosoft=False):
    z = np.ma.masked_invalid(section.z.astype("<f8"))
    ny, nx = z.shape
    dimensions(nx, ny)
    dx, dy = (np.diff(axis) for axis in (section.x, section.y))
    if any(not np.allclose(d, d[0], rtol=1e-8, atol=0) or d[0] <= 0 for d in (dx, dy)):
        raise ValueError("GRD requires evenly spaced nodes.")
    blank = BLANK
    while np.any(z.compressed() == blank):
        blank = np.nextafter(blank, np.inf)
    header = GEOMETRY.pack(ny, nx, section.x[0], section.y[0], dx[0], dy[0],
                           z.min(), z.max(), 0., blank)
    with NamedTemporaryFile(dir=Path(path).parent, delete=False) as stream:
        temp = Path(stream.name)
    try:
        with temp.open("wb") as stream:
            if geosoft:
                if np.any(z.compressed() <= -1e32):
                    raise ValueError("This grid encoding reserves values at or below -1e32 for NoData.")
                geom = GEOSOFT_HEADER.pack(8, 2, nx, ny, 1, dx[0], dy[0], section.x[0],
                                           section.y[0], 0., 0., 1.)
                stream.write(geom.ljust(512, bytes(1)))
                z.filled(-1e32).tofile(stream)
            else:
                stream.write(struct.pack("<4sii4si", b"DSRB", 4, 2, b"GRID", len(header)))
                stream.write(header)
                stream.write(struct.pack("<4si", b"DATA", nx * ny * 8))
                z.filled(blank).tofile(stream)
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)

