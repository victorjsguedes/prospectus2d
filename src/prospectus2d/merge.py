"""Resample rectangular grids without extrapolating and combine their valid nodes."""
import numpy as np

from .dados import Section, grid_axes

RESAMPLING = ("Bilinear interpolation", "Nearest neighbor", "Cubic convolution")
OVERLAP = ("Average", "First", "Last", "Minimum", "Maximum", "Sum")


def geometry(inputs):
    result = []
    for key in ("x", "y"):
        axes = [getattr(grid, key) for grid in inputs]
        result.append((min(axis[0] for axis in axes), max(axis[-1] for axis in axes),
                       min(float(np.median(np.diff(axis))) for axis in axes)))
    return result


def output_axes(bounds, density, spacing):
    low, high = np.asarray(bounds, dtype=float).T
    if not np.isfinite([low, high]).all() or np.any(high <= low):
        raise ValueError("Each maximum must exceed its minimum.")
    if spacing:
        steps = np.asarray(density, dtype=float)
        if not np.isfinite(steps).all() or np.any(steps <= 0):
            raise ValueError("Spacing must be positive.")
        # Keep both requested end coordinates, even for a non-integral number of intervals.
        density = np.ceil(np.round((high-low)/steps, 10)) + 1
    return grid_axes(np.array([low, high]), *density, None)


def weights(axis, target, method):
    position = np.interp(target, axis, np.arange(len(axis)))
    base = np.floor(position).astype(int)
    t = position - base
    if method == "Nearest neighbor":
        return [(base + (t >= .5), np.ones_like(t))]
    if method == "Bilinear interpolation":
        return [(base, 1-t), (np.minimum(base+1, len(axis)-1), t)]
    # Catmull-Rom cubic convolution, with linear interpolation at the outer cells.
    interior = (base >= 1) & (base+2 < len(axis))
    left = -.5*t*(1-t)**2
    right = -.5*t*t*(1-t)
    factors = (left, 1-2.5*t*t+1.5*t**3, .5*t+2*t*t-1.5*t**3, right)
    return [(np.clip(base+i-1, 0, len(axis)-1), np.where(interior, w, edge))
            for i, (w, edge) in enumerate(zip(factors, (0, 1-t, t, 0)))]


def resample(grid, x, y, method):
    source = np.ma.asarray(grid.z, dtype=float).filled(np.nan)
    columns = weights(grid.x, x, method)
    rows = weights(grid.y, y, method)
    for start in range(0, len(y), max(1, 131072//len(x))):
        strip = slice(start, start + max(1, 131072//len(x)))
        values = np.zeros((len(y[strip]), len(x)))
        for row, wy in rows:
            for col, wx in columns:
                weight = wy[strip, None] * wx
                samples = source[np.ix_(row[strip], col)]
                values += np.where(weight != 0, samples * weight, 0.)
        yield strip, values


def merge(inputs, x, y, method, overlap, name):
    if not inputs or not name.strip():
        raise ValueError("Choose input grids and enter a product name.")
    if len({(g.kind, g.depth) for g in inputs}) != 1:
        raise ValueError("Choose maps together, or sections with the same vertical coordinate type.")
    if method not in RESAMPLING or overlap not in OVERLAP:
        raise ValueError("Choose a resampling and overlap method.")
    z = np.zeros((len(y), len(x)))
    count = np.zeros(z.shape, dtype=np.int32)
    for grid in inputs:
        cols = np.flatnonzero((x >= grid.x[0]) & (x <= grid.x[-1]))
        rows = np.flatnonzero((y >= grid.y[0]) & (y <= grid.y[-1]))
        if not len(cols) or not len(rows):
            continue
        for strip, values in resample(grid, x[cols], y[rows], method):
            valid = np.isfinite(values)
            region = np.ix_(rows[strip], cols)
            old, n = z[region], count[region]
            if overlap in ("Average", "Sum"):
                old[valid] += values[valid]
            elif overlap == "Last":
                old[valid] = values[valid]
            else:
                take = n == 0
                if overlap == "Minimum":
                    take |= values < old
                elif overlap == "Maximum":
                    take |= values > old
                old[valid & take] = values[valid & take]
            z[region] = old
            count[region] = n + valid
    if not count.any():
        raise ValueError("The output grid contains no valid nodes. Check the extents and spacing.")
    if overlap == "Average":
        np.divide(z, count, out=z, where=count > 0)
    first = inputs[0]
    return Section(name.strip(), first.property, np.empty((0, 2)), x, y,
                   np.ma.array(z, mask=count == 0), None, clipped=False, kind=first.kind,
                   depth=first.depth, representation=first.representation,
                   interpolation=f"Merge · {method} · {overlap} · " + ", ".join(g.name for g in inputs))
