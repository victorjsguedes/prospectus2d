"""Combine geophysical sections and export their stored survey points."""
import csv
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
import os
import re

import numpy as np

from .dados import Section
from .grid_math import aligned


def joined_axis(axes):
    # Keep source coordinates and put a masked node between disjoint domains.
    ordered = sorted(axes, key=lambda axis: axis[0])
    end = ordered[0][-1]
    gaps = []
    step = ordered[0][1] - ordered[0][0]
    regular = all(np.allclose(np.diff(axis), step, rtol=1e-8, atol=0) for axis in axes)
    for axis in ordered[1:]:
        if axis[0] > end:
            gap = axis[0] - end
            n = gap / step
            if regular and 2 <= round(n) <= 100_000 and np.isclose(n, round(n), rtol=0, atol=1e-8):
                gaps.extend(end + step * np.arange(1, round(n)))
            else:
                gaps.append(end + gap / 2)
        end = max(end, axis[-1])
    return np.unique(np.concatenate([*axes, gaps]))


def concatenate_models(sections, name):
    if len(sections) < 2 or not name.strip():
        raise ValueError("Choose at least two products and enter a result name.")
    if len({s.kind for s in sections}) != 1:
        raise ValueError("Choose only sections or only maps to combine.")
    x = joined_axis([s.x for s in sections])
    y = joined_axis([s.y for s in sections])
    if len(x) * len(y) > 4_000_000:
        raise ValueError("The combined grid exceeds four million nodes.")
    totals = np.zeros((len(y), len(x)))
    counts = np.zeros_like(totals, dtype=np.int32)
    label = sections[0].property if all(s.property == sections[0].property for s in sections) else "Property"
    result = Section(name.strip(), label, np.empty((0, 2)), x, y, np.ma.array(totals), None,
                     clipped=False, kind=sections[0].kind, depth=all(s.depth for s in sections), interpolation="Combined grids: " + ", ".join(s.name for s in sections))
    for section in sections:
        grid = aligned(section, result)
        valid = np.isfinite(grid)
        np.add(totals, grid, out=totals, where=valid)
        counts += valid
    np.divide(totals, counts, where=counts > 0, out=totals)
    result.z = np.ma.array(totals, mask=counts == 0)
    if not result.z.count():
        raise ValueError("The selected grids have no valid nodes.")
    return result


def concatenate_topography(sections):
    points = np.vstack([s.topo for s in sections])
    x, indices, counts = np.unique(points[:, 0], return_inverse=True, return_counts=True)
    if len(x) < 2:
        raise ValueError("At least two distinct topographic distances are required.")
    return np.column_stack((x, np.bincount(indices, weights=points[:, 1]) / counts))


def has_samples(section):
    return section.samples is not None and len(section.samples) > 0


def sample_tables(sections):
    tables = []
    for section in sections:
        if section.source_xyz is not None:
            data = section.source_xyz
        elif section.sample_values is not None:
            data = np.column_stack((section.samples, section.sample_values))
        else:
            data = section.samples
        tables.append((section.name, data))
    return tables


def source_values(points, xyz):
    """Match measured values by physical coordinates, independently of source row order."""
    values = {}
    for x, y, z in xyz:
        key = (x, y)
        if values.setdefault(key, z) != z:
            raise ValueError("The source has conflicting property values at the same coordinates.")
    if len(values) != len(points):
        raise ValueError("The source and product have different numbers of distinct sample locations.")
    try:
        return np.array([values[tuple(point)] for point in points])
    except KeyError as exc:
        raise ValueError("The source coordinates do not match the product's saved sample locations.") from exc


def write_tables(path, tables, headers):
    destination = Path(path)
    fmt = destination.suffix.lower()
    with NamedTemporaryFile(dir=destination.parent, suffix=fmt, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        if fmt == ".xlsx":
            from openpyxl import Workbook
            if any(len(table[1]) >= 1048576 for table in tables):
                raise ValueError("The data exceed the Excel row limit. Choose TXT or CSV.")
            book = Workbook(write_only=True)
            used = set()
            for table in tables:
                name, data = table[:2]
                columns = table[2] if len(table) == 3 else headers
                stem = re.sub(r"[\\/*?:\[\]\x00-\x1f]", "_", name).strip("'") or "Product"
                title = stem[:31].rstrip("'")
                i = 1
                while title.casefold() in used:
                    i += 1
                    suffix = f" ({i})"
                    title = stem[:31-len(suffix)] + suffix
                used.add(title.casefold())
                sheet = book.create_sheet(title)
                sheet.append(columns)
                for row in data:
                    sheet.append(tuple(float(v) if np.isfinite(v) else None for v in row))
            book.save(staged)
        elif fmt == ".dxf":
            import ezdxf
            doc = ezdxf.new("R2010")
            doc.modelspace().add_lwpolyline(tables[0][1].tolist())
            doc.saveas(staged)
        elif fmt in (".txt", ".csv", ".dat"):
            sep = "," if fmt == ".csv" else "\t"
            with staged.open("w", encoding="utf-8", newline="") as stream:
                csv.writer(stream, delimiter=sep, lineterminator="\n").writerow(headers)
                for _, data in tables:
                    # XY-only samples keep an empty final field under the z header.
                    row_format = sep.join(["%.17g"] * data.shape[1] + [""] * (len(headers) - data.shape[1]))
                    np.savetxt(stream, data, fmt=row_format)
        else:
            raise ValueError("Choose a supported output format.")
        os.replace(staged, destination)
    finally:
        staged.unlink(missing_ok=True)


def separate_files(folder, sections, fmt):
    folder = Path(folder)
    with TemporaryDirectory(dir=folder) as tmp:
        stage = Path(tmp) / "Original data points"
        stage.mkdir()
        for i, section in enumerate(sections, 1):
            stem = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", section.name)[:95].rstrip(" .")
            write_tables(stage / f"{i:03d} - {stem}.{fmt}", sample_tables([section]), ("x", "y", "z"))
        dest = folder / stage.name
        i = 1
        while dest.exists():
            i += 1
            dest = folder / f"{stage.name} ({i})"
        stage.rename(dest)
        return dest

