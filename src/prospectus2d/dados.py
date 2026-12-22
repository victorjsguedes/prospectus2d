"""Importação e preparação da malha de uma seção geofísica."""
from .preleitura import read_rows, split, descriptor, guess
from dataclasses import dataclass
from pathlib import Path
import csv
import re
import shlex

import numpy as np
from matplotlib import colors
from .gridding import LINEAR, estimated_grid, suggested_geometry
from scipy.spatial import QhullError
from matplotlib.path import Path as MplPath


def records(path):
    raw = Path(path).read_bytes()
    try:
        body = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        body = raw.decode("cp1252")
    return [(i, s.strip()) for i, s in enumerate(body.splitlines(), 1)
            if s.strip() and not s.lstrip().startswith("#")]


def number(value):
    n = float(value.strip().replace(",", "."))
    if not np.isfinite(n):
        raise ValueError("nonfinite value")
    return n


def table(path, columns, mapping=None, *, depth=False):
    rows = list(read_rows(path))
    spec = mapping or guess(rows[:15], 0 if columns == 3 else 1, depth=depth)
    header = []
    result = []
    for index, (i, row) in enumerate(rows):
        try:
            parts = split(row, spec.sep)
            selected = [parts[j] for j in spec.columns]
            if index == 0 and spec.header:
                header = selected
            else:
                result.append([number(v) for v in selected])
        except (IndexError, ValueError, csv.Error) as exc:
            raise ValueError(f"Line {i}: check the separator and the selected columns.") from exc
    if not result:
        raise ValueError("The file contains no samples.")
    values = np.array(result)
    if depth:
        values[:, 1] = -np.abs(values[:, 1])
    return values, header

def rings(points):
    """Desmembra os anéis ligados por retornos ao primeiro vértice no BLN."""
    first = points[0]
    result = []
    i = 0
    while i < len(points):
        if result and points[i] == first:
            i += 1
            continue
        start = i
        try:
            end = points.index(points[start], start + 1)
        except ValueError as exc:
            raise ValueError("Open polygon. Repeat the first vertex at the end.") from exc
        ring = np.array(points[start:end + 1])
        if len(ring) < 4 or np.linalg.matrix_rank(ring - ring[0]) < 2:
            raise ValueError("The polygon has zero area.")
        result.append(ring)
        i = end + 1
    return result


def boundaries(path, mapping=None, *, depth=False):
    rows = list(read_rows(path))
    spec = mapping or guess(rows[:15], 2)
    if spec.header:
        rows = rows[1:]
    shapes = []
    i = 0
    while i < len(rows):
        line, s = rows[i]
        try:
            parts = descriptor(s)
            size, flag = (int(parts[k]) for k in spec.block)
            if flag not in (0, 1):
                raise ValueError
        except (IndexError, ValueError) as exc:
            raise ValueError(f"Line {line}: check the vertex count and the NoData Polygon block flag (0 or 1).") from exc
        i += 1
        if size < 4 or i + size > len(rows):
            raise ValueError(f"Line {line}: invalid vertex count.")
        points = []
        for j, row in rows[i:i + size]:
            try:
                parts = split(row, spec.sep)
                x, y = (number(parts[k]) for k in spec.columns)
                points.append((x, -abs(y) if depth else y))
            except (IndexError, ValueError) as exc:
                raise ValueError(f"Line {j}: check the NoData Polygon coordinate columns.") from exc
        shapes.append((flag, rings(points)))
        i += size
    if not shapes:
        raise ValueError("The boundary file is empty.")
    return shapes


def color(s):
    match = re.fullmatch(r"R(\d+)\s+G(\d+)\s+B(\d+)(?:\s+A(\d+))?", s, re.I)
    if match and max(int(v) for v in match.groups() if v is not None) <= 255:
        return tuple(int(v) / 255 for v in match.groups() if v is not None)
    try:
        return colors.to_rgba(s.lower().replace(" ", ""))
    except ValueError as exc:
        raise ValueError(f"Unknown color “{s}”. Use Rxxx Gyyy Bzzz.") from exc


@dataclass
class Level:
    value: float
    fill: tuple
    line: tuple
    width: float
    style: str
    label: bool


def level_records(path):
    rows = []
    for i, row in records(path):
        lexer = shlex.shlex(row, posix=True)
        lexer.whitespace += ","
        lexer.whitespace_split = True
        lexer.quotes = '"'
        lexer.commenters = "'"
        tokens = list(lexer)
        if tokens:
            rows.append((i, tokens))
    if not rows or rows[0][1] not in (["LVL2"], ["LVL3"]):
        raise ValueError("Invalid level file header. Choose a supported .lvl file.")
    result = []
    version = rows[0][1][0]
    for i, tokens in rows[1:]:
        try:
            if version == "LVL3":
                z, flags, lc, style, width, fv, fg, bg, pattern, dx, dy, sx, sy, angle, coverage = tokens
                if fv != "1" or coverage not in ("0", "1"):
                    raise ValueError("Invalid fill version or coverage.")
                for coordinate in (dx, dy, sx, sy, angle):
                    number(coordinate)
                color(bg)
            else:
                z, flags, lc, style, width, fg, bg, pattern, mode = tokens
            fill = color(fg)
            if pattern.lower() in ("none", "invisible"):
                fill = (0, 0, 0, 0)
            style = style.lower()
            linestyle = "--" if "dash" in style else ":" if "dot" in style else "-"
            line = (0, 0, 0, 0) if style in ("none", "invisible", "invisible line") else color(lc)
            level = Level(number(z), fill, line, max(.4, number(width) * .072), linestyle, bool(int(flags) & 1))
            result.append((level, tokens))
        except ValueError as exc:
            raise ValueError(f"Level file, line {i}: {exc}") from exc
    result.sort(key=lambda item: item[0].value)
    if len(result) < 2 or len({level.value for level, _ in result}) != len(result):
        raise ValueError("Enter at least two distinct levels. Each value must be unique.")
    return version, result


def levels_file(path):
    _, rows = level_records(path)
    return [level for level, _ in rows]


@dataclass
class Section:
    name: str
    property: str
    topo: np.ndarray
    x: np.ndarray
    y: np.ndarray
    z: np.ma.MaskedArray
    count: int | None
    clipped: bool = True
    samples: np.ndarray | None = None
    sample_values: np.ndarray | None = None
    source_stats: dict | None = None
    interpolation: str | None = None
    source_xyz: np.ndarray | None = None
    kind: str = 'section'
    representation: str = 'contours'
    depth: bool = False

    @property
    def method_label(self):
        # Older projects retain the original method description on disk.
        if self.interpolation == "Spectral derivative +|k| (Oasis montaj convention), reflected edges":
            return "Spectral derivative +|k|, reflected edges"
        return self.interpolation


def spacing_count(span, step):
    return np.maximum(1, np.ceil(np.nextafter(span / step, -np.inf))) + 1


def grid_axes(xy, nx, ny, spacing):
    low, high = xy.min(axis=0), xy.max(axis=0)
    if spacing is None:
        counts = [number(str(n)) for n in (nx, ny)]
        if any(n < 2 or not n.is_integer() for n in counts):
            raise ValueError("Enter at least two nodes on each axis using whole numbers.")
    else:
        steps = np.asarray([number(str(v)) for v in spacing])
        if np.any(steps <= 0):
            raise ValueError("X and Y spacing must be positive.")
        counts = spacing_count(high-low, steps)
        high = low + (counts-1)*steps
    if counts[0]*counts[1] > 4_000_000:
        raise ValueError("The grid exceeds four million nodes. Reduce the resolution.")
    return tuple(np.linspace(a, b, int(n)) for a, b, n in zip(low, high, counts))


def profile_limits(section):
    start, end = section.x[0], section.x[-1]
    if section.topo.size:
        start = min(start, section.topo[:, 0].min())
        end = max(end, section.topo[:, 0].max())
    return start, end


def clip_grid(x, y, z, shapes):
    if shapes:
        xx, yy = np.meshgrid(x, y)
        queries = np.column_stack((xx.ravel(), yy.ravel()))
        keep = np.full(len(queries), not any(flag == 0 for flag, _ in shapes))
        holes = np.zeros(len(queries), dtype=bool)
        for flag, parts in shapes:
            region = np.zeros(len(queries), dtype=bool)
            for ring in parts:
                # Consistent orientation gives edge nodes a positive inclusion tolerance.
                local = ring - ring[0]
                area = np.sum(local[:-1, 0]*local[1:, 1] - local[1:, 0]*local[:-1, 1])
                radius = max(np.ptp(local, axis=0)) * 1e-12
                region ^= MplPath(ring if area > 0 else ring[::-1]).contains_points(queries, radius=radius)
            if flag:
                holes |= region
            else:
                keep |= region
        z = np.ma.masked_where(~(keep & ~holes).reshape(xx.shape), z)
    valid = ~np.ma.getmaskarray(z)
    if not np.any(valid[:-1, :-1].astype(int) + valid[1:, :-1] +
                  valid[:-1, 1:] + valid[1:, 1:] >= 3):
        raise ValueError("The clipped area contains no valid cells. Check the coordinates, units and NoData Polygon flags.")
    return z


def prepare(model, surface=None, bln=None, nx=None, ny=None, spacing=None, mappings=(None, None, None),
            kind="section", z_mode="none", z_bounds=None, method=LINEAR, representation="contours", depth=False):
    if representation not in ("contours", "image"):
        raise ValueError("Unknown product representation.")
    if kind not in ("section", "map"):
        raise ValueError("Choose Section or Map.")
    if kind == "map" and depth:
        raise ValueError("Depth coordinates are only available for sections.")
    if kind == "map" and surface:
        raise ValueError("Topography is a section layer.")
    try:
        xyz, header = table(model, 3, mappings[0], depth=depth)
        xy, index, reverse = np.unique(xyz[:, :2], axis=0, return_index=True,
                                       return_inverse=True)
        values = xyz[index, 2]
        reverse = reverse.ravel()
        differing = np.unique(reverse[values[reverse] != xyz[:, 2]])
        if len(differing):
            counts = np.bincount(reverse)
            means = np.bincount(reverse, weights=xyz[:, 2] / counts[reverse])
            values[differing] = means[differing]
        if len(xy) < 3 or np.linalg.matrix_rank(xy - xy[0]) < 2:
            raise ValueError("Provide at least three noncollinear positions.")
        if nx is None and ny is None and spacing is None:
            (nx, ny), _ = suggested_geometry(xy)
        x, y = grid_axes(xy, nx, ny, spacing)
        z = estimated_grid(xy, values, x, y, method)
    except (ValueError, QhullError) as exc:
        raise ValueError(f"Product · {exc}") from exc
    topo = np.empty((0, 2))
    if surface:
        try:
            topo, _ = table(surface, 2, mappings[1], depth=depth)
            if len(np.unique(topo[:, 0])) < 2:
                raise ValueError("Two distinct distances are required.")
            topo = topo[np.argsort(topo[:, 0], kind="stable")]
        except ValueError as exc:
            raise ValueError(f"Topography · {exc}") from exc
    try:
        shapes = boundaries(bln, mappings[2], depth=depth) if bln else []
    except ValueError as exc:
        raise ValueError(f"Boundaries · {exc}") from exc
    z = clip_grid(x, y, z, shapes)
    if z_mode == "data":
        z = np.ma.clip(z, xyz[:, 2].min(), xyz[:, 2].max())
    elif z_mode == "custom":
        if z_bounds is None or len(z_bounds) != 2:
            raise ValueError("Enter minimum and maximum grid Z values.")
        low, high = (number(str(value)) for value in z_bounds)
        if low >= high:
            raise ValueError("Grid Z maximum must exceed its minimum.")
        z = np.ma.clip(z, low, high)
    elif z_mode != "none":
        raise ValueError("Unknown grid Z limits.")
    stats = dict(count=len(xyz), minimum=float(xyz[:, 2].min()), maximum=float(xyz[:, 2].max()),
                 mean=float(xyz[:, 2].mean()))
    stats['averaged_locations'] = len(differing)
    if header:
        stats["property_column"] = header[2].strip()
    return Section(Path(model).stem, header[2] if header else "Property", topo, x, y, z, len(xy), bool(shapes), xy,
                   values, stats, method, xyz if len(differing) else None, kind, representation, depth)
